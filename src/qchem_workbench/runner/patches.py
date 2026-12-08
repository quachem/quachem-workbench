"""Read the engine image's patch record (container/engine/Dockerfile writes it)."""

import hashlib
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from ..core.patches import parse_patch_record, patch_libraries
from ..core.result import EnginePatch

RECORD = Path("/opt/qcw/engine-patches.json")


def _site_packages() -> Path:
    """The engine's site-packages, found through PySCF, which every engine image installs; the
    record's libraries (gpu4pyscf/..., pyscf/...) are paths inside it."""
    try:
        return Path(distribution("pyscf").locate_file(""))
    except PackageNotFoundError as exc:
        raise ValueError("the engine patch record names a library, but pyscf is not "
                         "installed") from exc


def installed_patches(path: Path | None = None,
                      site: Path | None = None) -> tuple[EnginePatch, ...]:
    """The patches the image applied; () when the image has no record. A record that cannot be
    read, or whose library is missing or differs from the SHA-256 it records, raises
    ValueError, because the installed library may then not be the patched one."""
    path = RECORD if path is None else path
    if not path.is_file():
        return ()
    text = path.read_text(encoding="utf-8")
    patches = parse_patch_record(text)
    libraries = patch_libraries(text)
    root = site if site is not None else (_site_packages() if libraries else None)
    for library, digest in libraries:
        target = root / library
        if not target.is_file():
            raise ValueError(f"the engine patch record names {library}, which is not installed")
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError(f"the installed {library} is not the library the engine patch "
                             "record names (its SHA-256 differs)")
    return patches
