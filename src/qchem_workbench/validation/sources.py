"""The reference files the validation suite downloads, with their checksums and citations.

``data/sources.toml`` lists every file that has a fixed SHA-256. CCCBDB pages change from
request to request, so ``data/cccbdb.lock.toml`` holds the checksum of what the suite reads
from each page (cccbdb.record_checksum) instead.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

DATA_DIR = Path(__file__).parent / "data"
SOURCES_FILE = DATA_DIR / "sources.toml"
CCCBDB_LOCK_FILE = DATA_DIR / "cccbdb.lock.toml"
_SHA256 = re.compile(r"[0-9a-f]{64}")


def check_key(key: str) -> str:
    """Return ``key`` when it is a relative path that stays inside the cache folder."""
    parts = key.split("/")
    if (not key or "\\" in key or ":" in key or PurePosixPath(key).is_absolute()
            or any(part in ("", ".", "..") for part in parts)):
        raise ValueError(f"cache key {key!r} must be a relative path without '..' or empty parts")
    return key


@dataclass(frozen=True)
class Dataset:
    key: str
    citation: str
    terms: str
    terms_source: str


@dataclass(frozen=True)
class Source:
    key: str  # the file's path inside the download cache, for example "gmtkn55/ISO34.tar"
    url: str
    sha256: str
    dataset: str


def load_datasets(path: Path = SOURCES_FILE) -> dict[str, Dataset]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return {key: Dataset(key, d["citation"], d["terms"], d["terms_source"])
            for key, d in data["dataset"].items()}


def load_sources(path: Path = SOURCES_FILE) -> dict[str, Source]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    datasets = set(data["dataset"])
    sources: dict[str, Source] = {}
    for entry in data["file"]:
        source = Source(check_key(entry["key"]), entry["url"], entry["sha256"], entry["dataset"])
        if not _SHA256.fullmatch(source.sha256):
            raise ValueError(f"{source.key}: sha256 must be 64 lower-case hexadecimal digits")
        if source.dataset not in datasets:
            raise ValueError(f"{source.key}: unknown dataset {source.dataset!r}")
        if source.key in sources:
            raise ValueError(f"{source.key} is listed twice")
        sources[source.key] = source
    return sources


def load_cccbdb_lock(path: Path = CCCBDB_LOCK_FILE) -> dict[str, str]:
    if not Path(path).is_file():
        return {}
    return dict(tomllib.loads(Path(path).read_text(encoding="utf-8")).get("records", {}))


def update_cccbdb_lock(records: dict[str, str], path: Path = CCCBDB_LOCK_FILE) -> None:
    """Record these checksums and keep those of the molecules of other profiles."""
    write_cccbdb_lock({**load_cccbdb_lock(path), **records}, path)


def write_cccbdb_lock(records: dict[str, str], path: Path = CCCBDB_LOCK_FILE) -> None:
    lines = ["# Checksums of the records the validation suite reads from CCCBDB pages",
             "# (validation/cccbdb.py, record_checksum). Written by",
             "# `python -m qchem_workbench.validation fetch --update-cccbdb-lock`.",
             "", "[records]"]
    lines += [f'"{key}" = "{value}"' for key, value in sorted(records.items())]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
