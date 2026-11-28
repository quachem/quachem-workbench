"""Molecule name lookup through PubChem's PUG REST service (spec section 4, "Molecule name
lookup"; docs/decisions.md, "Molecule name lookup").

This is the workbench's only call to an outside service with a researcher's input. The name typed
in the interface is sent to PubChem (National Library of Medicine, NCBI) over HTTPS, which the
interface states beside the name field, and the researcher can turn lookup off in the settings.
Only the name is sent: the request is a POST to PubChem's fixed address whose body is
"name=<the name>", with a generic User-Agent and no cookie, token, structure, project name or
identifier. SMILES strings and structure files never reach this module.

PubChem's usage policy (https://pubchem.ncbi.nlm.nih.gov/docs/programmatic-access, read on
2026-11-25) asks for at most 5 requests a second per user, and its dynamic request throttling
(https://pubchem.ncbi.nlm.nih.gov/docs/dynamic-request-throttling) reports the user's standing
in the X-Throttling-Control header: Green below 50 % of the limit, Yellow 50 to 75 %, Red above
75 %, Black blocked, and it asks clients to slow down to the worst status they see. The client
keeps requests at least 0.2 s apart, waits after a Yellow, Red or Black status, stops for a while
after an HTTP 429 or 503, and sends at most 60 requests a minute, so a loop in a client of the
service cannot flood PubChem.

Everything PubChem answers is untrusted data: the answer is read up to MAX_RESPONSE_BYTES, parsed
as JSON, and every field is checked (identifier, SMILES, formula, charge, title) before it is used
or cached; an answer that fails is refused. The cache file holds only names and what passed those
checks, and each entry is checked again when the file is read. The service sends these fields as
JSON, and the interface shows them as text, never as HTML.
"""

import json
import logging
import re
import threading
import time
import unicodedata
from collections import deque
from collections.abc import Callable
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict

from .. import __version__
from ..core.errors import InputError
from ..service.auth import UnsafeTokenFile, read_private_file, write_private_file

log = logging.getLogger(__name__)

PUG_REST = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
COMPOUND_PAGE = "https://pubchem.ncbi.nlm.nih.gov/compound/"
# "SMILES" is the full SMILES with stereochemistry (PUG REST documentation, "Compound Property
# Tables"); a live answer for "acetaldehyde" confirmed these four fields on 2026-11-25.
PROPERTIES = "Title,SMILES,MolecularFormula,Charge"
MIN_INTERVAL_S = 0.2  # PubChem's limit is five requests a second
# PubChem's own limit for a request is 30 s. Each phase of ours is shorter, and a whole lookup
# has a deadline, so a slow or silent network ends a lookup long before PubChem's limit.
REQUEST_TIMEOUT = httpx.Timeout(connect=5.0, read=5.0, write=5.0, pool=5.0)
LOOKUP_DEADLINE_S = 20.0
SLOT_WAIT_S = 3.0  # the longest a lookup waits for its turn before it is refused
MAX_CONCURRENT = 2  # lookups on their way to PubChem at once
# Workbench choices, provisional: how long to wait after each throttling status, and the bounds
# that keep one client of the service from flooding PubChem or filling the disk.
PAUSE_S = {"Yellow": 1.0, "Red": 10.0, "Black": 60.0}
REFUSED_PAUSE_S = 30.0  # after an HTTP 429 or 503 without a status that says more
MAX_LOOKUPS_PER_MINUTE = 60
MAX_NAME_CHARS = 200
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CACHE_ENTRIES = 2000
MAX_CACHE_BYTES = 5 * 1024 * 1024
MAX_MATCHES = 5  # compounds kept from one answer; a workbench choice, provisional
MAX_SMILES_CHARS = 2000
MAX_TITLE_CHARS = 200
_STATUS = re.compile(r"(Green|Yellow|Red|Black)")
_SMILES_CHARS = re.compile(r"[A-Za-z0-9@+\-\[\]()=#$:/\\.%*]+")
_FORMULA = re.compile(r"[A-Za-z0-9.+\-()\[\]]{0,100}")
USER_AGENT = f"qchem-workbench/{__version__}"


class NameMatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    cid: int
    title: str
    smiles: str
    formula: str
    charge: int
    url: str
    attribution: str


class NameLookup(NameMatch):
    """The first match's fields, as before, plus every match (at most MAX_MATCHES) in PubChem's
    order."""

    query: str
    matches: list[NameMatch]


class LookupNotFound(InputError):
    """PubChem has no compound with this name (404)."""


class LookupRejected(InputError):
    """PubChem cannot use this name (HTTP 400): it is not a name PubChem accepts (422)."""


class LookupUnavailable(Exception):
    """PubChem did not answer, is busy, asked clients to pause, or answered with data the
    workbench cannot use (503)."""


class LookupTurnedOff(Exception):
    """The researcher turned name lookup off in the settings (409)."""


def throttle_pause(header: str | None) -> float:
    """Seconds to wait before the next request, from the worst status in X-Throttling-Control,
    for example "Request Count status: Green (0%), Request Time status: Yellow (52%), Service
    status: Green (43%)"."""
    if not header:
        return 0.0
    return max((PAUSE_S.get(s, 0.0) for s in _STATUS.findall(header)), default=0.0)


def _attribution(cid: int) -> str:
    return f"Structure from PubChem (National Library of Medicine), compound {cid}"


def _unusable(why: str) -> LookupUnavailable:
    return LookupUnavailable(f"PubChem answered with data this workbench cannot use ({why}); "
                             "nothing was kept")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _printable(text: str) -> str:
    return "".join(c for c in text if c.isprintable()).strip()


def _checked_smiles(smiles: object) -> str:
    from rdkit import Chem

    if (not isinstance(smiles, str) or not 0 < len(smiles) <= MAX_SMILES_CHARS
            or _SMILES_CHARS.fullmatch(smiles) is None or Chem.MolFromSmiles(smiles) is None):
        raise ValueError("the SMILES string is not valid")
    return smiles


def _from_row(query: str, row: object) -> NameMatch:
    """The match a property row holds, or ValueError when any field fails its check."""
    if not isinstance(row, dict):
        raise ValueError("the compound is not an object")
    cid = row.get("CID")
    if not _is_int(cid) or not 0 < cid < 10**10:
        raise ValueError("the compound identifier is not a positive integer")
    smiles = _checked_smiles(row.get("SMILES"))
    formula = row.get("MolecularFormula", "")
    if not isinstance(formula, str) or _FORMULA.fullmatch(formula) is None:
        raise ValueError("the molecular formula is not valid")
    charge = row.get("Charge", 0)
    if not _is_int(charge) or not -20 <= charge <= 20:
        raise ValueError("the charge is not valid")
    title = row.get("Title", query)
    if not isinstance(title, str):
        raise ValueError("the title is not text")
    return NameMatch(cid=cid, title=_printable(title)[:MAX_TITLE_CHARS] or query,
                     smiles=smiles, formula=formula, charge=charge,
                     url=f"{COMPOUND_PAGE}{cid}", attribution=_attribution(cid))


def _lookup_of(query: str, matches: list[NameMatch]) -> NameLookup:
    return NameLookup(query=query, matches=matches, **matches[0].model_dump())


def _match_from_cache(entry: object) -> NameMatch:
    """A cached match, checked again as when it was made; ValueError when it was changed."""
    if not isinstance(entry, dict) or not set(entry) >= set(NameMatch.model_fields):
        raise ValueError("not a match")
    found = _from_row("", {"CID": entry["cid"], "SMILES": entry["smiles"],
                           "Title": entry["title"] or "x", "MolecularFormula": entry["formula"],
                           "Charge": entry["charge"]})
    if found.url != entry["url"] or found.attribution != entry["attribution"]:
        raise ValueError("the link or the attribution was changed")
    return found


def _from_cache(entry: object) -> NameLookup:
    """A cache entry, checked again as when it was made; ValueError when it was changed. An
    entry written before matches existed is one match with the query beside it."""
    if not isinstance(entry, dict):
        raise ValueError("not a lookup")
    rows = entry.get("matches")
    if rows is None:
        rows = [entry]  # the earlier form: one compound's fields and the query
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_MATCHES:
        raise ValueError("not a list of matches")
    return _lookup_of(str(entry.get("query", "")), [_match_from_cache(r) for r in rows])


def _clean_name(name: str) -> str:
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn") for c in name):
        raise InputError("a molecule name is text without control characters")
    query = " ".join(name.split())
    if not query:
        raise InputError("type a molecule name to look up")
    if len(query) > MAX_NAME_CHARS:
        raise InputError(f"a molecule name has at most {MAX_NAME_CHARS} characters")
    return query


class PubChemClient:
    def __init__(self, cache_path: Path, *, transport: httpx.BaseTransport | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep,
                 allowed: Callable[[], bool] = lambda: True, max_entries: int = MAX_CACHE_ENTRIES,
                 slot_wait_s: float = SLOT_WAIT_S, deadline_s: float = LOOKUP_DEADLINE_S):
        """`allowed` says whether the researcher has name lookup turned on; while it says no,
        nothing is sent and the cache file is not read. `transport` is for tests, which use a
        fake PubChem; the real client verifies PubChem's certificate (httpx's default).

        Concurrency: a lock held only for an instant guards the rate and throttling state and the
        cache, and a lookup that must go to PubChem takes one of MAX_CONCURRENT slots. The network
        call, every wait and every sleep happen outside the lock, so a lookup that is stuck on
        the network never delays a cached name, and a lookup that cannot get a slot within
        `slot_wait_s` is refused instead of holding a thread."""
        self.cache_path = Path(cache_path)
        self._client = httpx.Client(transport=transport, timeout=REQUEST_TIMEOUT, verify=True,
                                    follow_redirects=False, headers={"User-Agent": USER_AGENT})
        self._clock = clock
        self._sleep = sleep
        self._allowed = allowed
        self._max_entries = max_entries
        self._slot_wait_s = slot_wait_s
        self._deadline_s = deadline_s
        self._state = threading.Lock()
        self._slots = threading.BoundedSemaphore(MAX_CONCURRENT)
        self._next_at = 0.0
        self._paused_until = 0.0
        self._sent: deque[float] = deque()
        self._cache: dict[str, dict] | None = None  # read at the first allowed lookup

    def _read_cache(self) -> dict[str, dict]:
        try:
            if self.cache_path.stat().st_size > MAX_CACHE_BYTES:
                return {}
            data = json.loads(read_private_file(self.cache_path))
        except (OSError, ValueError, UnsafeTokenFile):
            return {}  # missing, unreadable or loose: ignored, and replaced at the next write
        if not isinstance(data, dict):
            return {}
        kept: dict[str, dict] = {}
        for key, entry in data.items():
            try:
                found = _from_cache(entry)
                kept[str(key)] = {"query": found.query,
                                  "matches": [m.model_dump() for m in found.matches]}
            except (ValueError, KeyError):
                continue
        return kept

    def _cached(self, key: str) -> dict | None:
        """The cache entry for `key`; reads the cache file the first time (state lock held)."""
        if self._cache is None:
            self._cache = self._read_cache()
        return self._cache.get(key)

    def _remember(self, key: str, found: NameLookup) -> None:
        with self._state:
            self._cached(key)  # make sure the file was read before it is replaced
            assert self._cache is not None
            self._cache.pop(key, None)
            self._cache[key] = {"query": found.query,
                                "matches": [m.model_dump() for m in found.matches]}
            while len(self._cache) > self._max_entries:
                del self._cache[next(iter(self._cache))]
            try:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                write_private_file(self.cache_path,
                                   json.dumps(self._cache, indent=1, sort_keys=True))
            except OSError:
                pass  # the answer is still good; it will be asked for again

    def _post(self, query: str, deadline: float) -> tuple[int, dict[str, str], bytes]:
        """One request. The whole exchange must end by `deadline` (httpx's timeouts apply to each
        phase, so a trickling answer is also stopped between chunks)."""
        url = f"{PUG_REST}/compound/name/property/{PROPERTIES}/JSON"
        too_slow = LookupUnavailable(f"PubChem did not finish answering within "
                                     f"{self._deadline_s:.0f} seconds; try again later")
        try:
            with self._client.stream("POST", url, data={"name": query}) as response:
                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
                    raise LookupUnavailable(f"PubChem's answer is larger than "
                                            f"{MAX_RESPONSE_BYTES} bytes; it was not read")
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise LookupUnavailable(f"PubChem's answer is larger than "
                                                f"{MAX_RESPONSE_BYTES} bytes; it was not read")
                    if self._clock() > deadline:
                        raise too_slow
                if self._clock() > deadline:
                    raise too_slow
                return response.status_code, dict(response.headers), bytes(body)
        except httpx.HTTPError as exc:
            raise LookupUnavailable(f"PubChem did not answer: {type(exc).__name__}") from exc

    def _reserve(self) -> float:
        """Take the next send time under the rate rules and return how long to wait for it."""
        with self._state:
            now = self._clock()
            if now < self._paused_until:
                raise LookupUnavailable("PubChem asked clients to pause; try again in "
                                        f"{self._paused_until - now:.0f} s")
            while self._sent and now - self._sent[0] >= 60:
                self._sent.popleft()
            if len(self._sent) >= MAX_LOOKUPS_PER_MINUTE:
                raise LookupUnavailable(f"too many name lookups in the last minute (at most "
                                        f"{MAX_LOOKUPS_PER_MINUTE}); try again shortly")
            start = max(now, self._next_at)
            if start - now > self._slot_wait_s:
                raise LookupUnavailable("PubChem asked clients to slow down; try again in "
                                        f"{start - now:.0f} s")
            self._next_at = start + MIN_INTERVAL_S
            self._sent.append(start)
            return start - now

    def _note_throttling(self, status: int, headers: dict[str, str]) -> None:
        pause = throttle_pause({k.lower(): v for k, v in headers.items()}.get(
            "x-throttling-control"))
        if status in (429, 503):
            pause = max(pause, REFUSED_PAUSE_S)
        with self._state:
            now = self._clock()
            if pause >= REFUSED_PAUSE_S:
                self._paused_until = now + pause
            elif pause > 0:
                self._next_at = max(self._next_at, now + pause)

    def lookup(self, name: str) -> NameLookup:
        query = _clean_name(name)
        if not self._allowed():
            raise LookupTurnedOff("name lookup is turned off in the settings, so no name is sent "
                                  "to PubChem; turn it on in the settings to look names up")
        key = query.lower()
        with self._state:
            entry = self._cached(key)
        if entry is not None:
            return _from_cache(entry)
        if not self._slots.acquire(timeout=self._slot_wait_s):
            raise LookupUnavailable("a PubChem lookup is already waiting; try again shortly")
        try:
            wait = self._reserve()
            if wait > 0:
                self._sleep(wait)
            status, headers, body = self._post(query, self._clock() + self._deadline_s)
        finally:
            self._slots.release()
        self._note_throttling(status, headers)
        if status == 404:
            raise LookupNotFound(f"PubChem has no compound named {query!r}")
        if status == 400:
            raise LookupRejected(f"PubChem cannot use this name ({query!r}); check how it is "
                                 "spelled")
        if status != 200:
            raise LookupUnavailable(f"PubChem answered with HTTP {status}; try again later")
        try:
            rows = json.loads(body)["PropertyTable"]["Properties"]
            if not isinstance(rows, list) or not rows:
                raise ValueError("the answer holds no compound")
            matches: list[NameMatch] = []
            refused = ""
            for row in rows[:MAX_MATCHES]:
                try:
                    matches.append(_from_row(query, row))
                except ValueError as exc:
                    refused = str(exc)  # this compound is dropped; the others may be usable
                    log.warning("a PubChem compound for %r was dropped: %s", query, refused)
            if not matches:
                raise ValueError(refused)
            found = _lookup_of(query, matches)
        except (ValueError, KeyError, IndexError, TypeError, RecursionError) as exc:
            raise _unusable(str(exc) if isinstance(exc, ValueError) and body[:1] == b"{"
                            else "the answer is not the expected JSON") from exc
        self._remember(key, found)
        return found
