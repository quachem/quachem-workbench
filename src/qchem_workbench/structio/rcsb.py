"""Fetching a structure from the RCSB Protein Data Bank by its PDB ID (docs/decisions.md,
"Fetching from the RCSB").

Only the ID is sent: a GET of https://files.rcsb.org/download/<ID>.cif with a generic
User-Agent and no cookie or token. The RCSB serves every entry as mmCIF, large ones only so, and
its data are CC0. The answer is untrusted text: it is read up to MAX_RESPONSE_CHARS and then
parsed by the mmCIF reader like any file the researcher opens. Like the PubChem name lookup, a
fetch is refused while lookups are turned off in the settings.
"""

import re
from collections.abc import Callable

import httpx

from .. import __version__
from ..editor.errors import FileError

DOWNLOAD = "https://files.rcsb.org/download/{}.cif"
# Classic four-character IDs, and the extended IDs the wwPDB introduces (pdb_ and eight
# characters).
PDB_ID = re.compile(r"^([0-9][A-Za-z0-9]{3}|pdb_[0-9][A-Za-z0-9]{7})$", re.IGNORECASE)
TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)
# The editor's file limit (api/editor_models.py, MAX_EDITOR_FILE_CHARS).
MAX_RESPONSE_CHARS = 12_000_000
USER_AGENT = f"qchem-workbench/{__version__}"


def check_pdb_id(text: str) -> str:
    pdb_id = text.strip()
    if not PDB_ID.match(pdb_id):
        raise FileError(f'"{pdb_id[:20]}" is not a PDB ID: four characters starting with a '
                        "digit, such as 1L2Y, or pdb_ and eight characters")
    return pdb_id.upper() if len(pdb_id) == 4 else pdb_id.lower()


def fetch_mmcif(text: str, client_factory: Callable[[], httpx.Client] | None = None) -> tuple[
        str, str]:
    """The file name and mmCIF text of an entry."""
    pdb_id = check_pdb_id(text)
    factory = client_factory or (lambda: httpx.Client(timeout=TIMEOUT, follow_redirects=True,
                                                      headers={"User-Agent": USER_AGENT}))
    try:
        with factory() as client, client.stream("GET", DOWNLOAD.format(pdb_id)) as response:
            if response.status_code == 404:
                raise FileError(f"the RCSB has no entry {pdb_id}")
            if response.status_code != 200:
                raise FileError(f"the RCSB answered HTTP {response.status_code} for {pdb_id}; "
                                "try again later")
            chunks, size = [], 0
            for chunk in response.iter_text():
                size += len(chunk)
                if size > MAX_RESPONSE_CHARS:
                    raise FileError(f"the entry {pdb_id} is larger than the "
                                    f"{MAX_RESPONSE_CHARS:,} characters the editor opens")
                chunks.append(chunk)
    except httpx.HTTPError as exc:
        raise FileError(f"the RCSB did not answer ({exc.__class__.__name__}); check the "
                        "network connection and try again") from None
    return f"{pdb_id}.cif", "".join(chunks)
