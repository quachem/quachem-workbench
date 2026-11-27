"""Downloads into a local cache, each file verified against its recorded checksum."""

import hashlib
import http.client
import os
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .sources import Source, check_key

# A generic client name; the suite sends nothing that identifies the researcher.
USER_AGENT = "qchem-workbench-validation"
# CCCBDB answered Cloudflare "error code: 1015" (rate limited) after about twenty requests two
# seconds apart on 2026-11-24, and served every page with fifteen seconds between requests.
MIN_INTERVAL_SECONDS = {"cccbdb.nist.gov": 15.0}
RATE_LIMIT_WAIT_SECONDS = 120.0
ATTEMPTS = 3
# Cloudflare challenge and block pages. CCCBDB pages have no fixed checksum, so these are
# recognised by their text and never cached.
_CLOUDFLARE_MARKERS = (b"Just a moment", b"cf-chl", b"Attention Required")


class ChecksumMismatch(Exception):
    """A downloaded or cached file does not have its recorded SHA-256."""


class FetchError(Exception):
    """A file could not be downloaded."""


class RateLimited(Exception):
    """The server asked the client to slow down."""


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (429, 503):
            raise RateLimited(f"{url}: HTTP {exc.code}") from exc
        raise FetchError(f"{url}: HTTP {exc.code} {exc.reason}") from exc
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
        raise FetchError(f"{url}: {type(exc).__name__}: {exc}") from exc
    if body.startswith(b"error code: 1015"):
        raise RateLimited(f"{url}: Cloudflare error 1015")
    return body


def _write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".part") as fh:
        tmp = Path(fh.name)
        try:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        except BaseException:
            fh.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


@dataclass
class Fetcher:
    cache_dir: Path
    get: Callable[[str], bytes] = http_get
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    _last_request: dict[str, float] = field(init=False, default_factory=dict)

    def file(self, source: Source) -> Path:
        """Return the cached path of ``source``, downloading it first when it is missing. The
        file is checked against its recorded SHA-256 every time, and a download that does not
        match is kept beside the cache as ``<name>.rejected`` and never used."""
        path = Path(self.cache_dir) / check_key(source.key)
        if path.is_file():
            actual = sha256_of(path.read_bytes())
            if actual != source.sha256:
                raise ChecksumMismatch(
                    f"{path}: SHA-256 {actual} does not match the recorded {source.sha256}; "
                    "delete the file to download it again")
            return path
        data = self.download(source.url)
        actual = sha256_of(data)
        if actual != source.sha256:
            rejected = path.with_name(path.name + ".rejected")
            _write_atomically(rejected, data)
            raise ChecksumMismatch(
                f"{source.url}: SHA-256 {actual} does not match the recorded {source.sha256}; "
                f"the download was kept as {rejected} and not used")
        _write_atomically(path, data)
        path.with_name(path.name + ".rejected").unlink(missing_ok=True)
        return path

    def page(self, url: str, key: str) -> Path:
        """Return a cached page that has no fixed checksum (CCCBDB), downloading it when it is
        missing. The caller checks what it reads from the page against the CCCBDB lock."""
        path = Path(self.cache_dir) / check_key(key)
        if not path.is_file():
            body = self.download(url)
            if not body.strip():
                raise FetchError(f"{url}: the server returned an empty page; it was not cached")
            if body.startswith(b"error code: 1015"):
                raise RateLimited(f"{url}: Cloudflare error 1015; the page was not cached")
            if any(marker in body for marker in _CLOUDFLARE_MARKERS):
                raise FetchError(f"{url}: the server returned a Cloudflare challenge or block "
                                 "page; it was not cached")
            _write_atomically(path, body)
        return path

    def download(self, url: str) -> bytes:
        host = urlsplit(url).hostname or ""
        for attempt in range(1, ATTEMPTS + 1):
            interval = MIN_INTERVAL_SECONDS.get(host, 0.0)
            last = self._last_request.get(host)
            if last is not None and self.clock() - last < interval:
                self.sleep(interval - (self.clock() - last))
            self._last_request[host] = self.clock()
            try:
                return self.get(url)
            except RateLimited:
                if attempt == ATTEMPTS:
                    raise FetchError(f"{url}: still rate limited after {ATTEMPTS} attempts; "
                                     "wait and run the command again") from None
                self.sleep(RATE_LIMIT_WAIT_SECONDS)
        raise AssertionError("unreachable")
