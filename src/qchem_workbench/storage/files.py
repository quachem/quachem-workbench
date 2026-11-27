import errno
import os
import tempfile
from pathlib import Path

from .base import StorageFull


def _full(path: Path, exc: OSError) -> StorageFull:
    return StorageFull(f"the disk that holds {path} is full ({exc.strerror}); free some space "
                       "and the workbench will retry")


def _temporary(path: Path, text: str) -> Path:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp", mode="w",
                                     encoding="utf-8", newline="\n") as fh:
        tmp = Path(fh.name)
        try:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        except BaseException:
            fh.close()
            tmp.unlink(missing_ok=True)
            raise
    return tmp


def write_new_text(path: Path, text: str) -> None:
    """Create path holding text, atomically. An existing file is never overwritten."""
    path = Path(path)
    try:
        tmp = _temporary(path, text)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise _full(path, exc) from exc
        raise
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise
        except OSError:
            # Some filesystems lack hard links. Each file has one writer, the service, so the
            # window between the check and the replace is acceptable.
            if path.exists():
                raise FileExistsError(path) from None
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def replace_text(path: Path, text: str) -> None:
    """Replace path with text, atomically."""
    path = Path(path)
    try:
        tmp = _temporary(path, text)
        os.replace(tmp, path)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise _full(path, exc) from exc
        raise


# O_NOFOLLOW where the system has it (Linux and macOS): opening a symbolic link fails with
# ELOOP, so a process running as root under sudo never writes through a link that someone
# placed in a researcher's folder.
O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_BINARY = getattr(os, "O_BINARY", 0)


def open_no_follow(path: Path, *, create: bool = False, exclusive: bool = False):
    """Open path for reading and writing in binary, without following a symbolic link at its
    last part. create makes the file when it is missing; exclusive refuses an existing one."""
    flags = os.O_RDWR | O_NOFOLLOW | _BINARY
    if create:
        flags |= os.O_CREAT
    if exclusive:
        flags |= os.O_CREAT | os.O_EXCL
    return os.fdopen(os.open(path, flags, 0o600), "r+b")
