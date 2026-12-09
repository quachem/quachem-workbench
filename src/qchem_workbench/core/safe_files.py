"""Opening a file in a job's output folder that a script job could have touched.

A script can put a symbolic link, a FIFO or a very large file under any name in output/, and
the service reads some of those names (result.json, progress.jsonl). open_regular opens such a
file only when it is a regular file reached without a link: it checks the entry with lstat,
opens it with O_NOFOLLOW and O_NONBLOCK where the system has them, so a link put in place after
the check fails and a FIFO never blocks, and checks again that the open file is the regular
file it looked at. A refused file raises FileRefused, an OSError, so callers that already handle
a missing or unreadable file handle it too."""

import os
import stat
from pathlib import Path

# The largest result file the service reads (provisional): far above any result the runner
# writes, whose own bounds keep it to a few megabytes (runner/script.py).
MAX_RESULT_BYTES = 64 * 1024 * 1024

_FLAGS = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
          | getattr(os, "O_BINARY", 0))


class FileRefused(OSError):
    """The file is not a regular file reached without a link, or is too large to read."""


def open_regular(path: Path) -> int:
    """Open `path` for reading as described in the module docstring and return the descriptor.
    FileNotFoundError when nothing is there; FileRefused for a link, a special file or an entry
    that changed while it was opened."""
    path = Path(path)
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0):
        raise FileRefused(f"{path} is a link, which the workbench does not follow")
    if not stat.S_ISREG(info.st_mode):
        raise FileRefused(f"{path} is not a regular file")
    try:
        fd = os.open(path, _FLAGS)
    except OSError as exc:  # ELOOP: a link put in place after the check
        raise FileRefused(f"{path} cannot be opened ({exc.strerror or exc})") from None
    opened = os.fstat(fd)
    if not stat.S_ISREG(opened.st_mode) or (
            info.st_ino and opened.st_ino
            and (info.st_ino, info.st_dev) != (opened.st_ino, opened.st_dev)):
        os.close(fd)
        raise FileRefused(f"{path} changed while it was opened")
    return fd


def read_regular(path: Path, max_bytes: int) -> bytes:
    """The whole content of a regular file reached without a link (open_regular), refused with
    FileRefused when it is larger than max_bytes."""
    fd = open_regular(path)
    try:
        if os.fstat(fd).st_size > max_bytes:
            raise FileRefused(f"{path} is larger than {max_bytes} bytes")
        chunks, total = [], 0
        while chunk := os.read(fd, 1024 * 1024):
            total += len(chunk)
            if total > max_bytes:  # it grew after the size check
                raise FileRefused(f"{path} is larger than {max_bytes} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def read_result_file(path: Path) -> bytes:
    """A job's result.json, read under MAX_RESULT_BYTES (read at call time, so tests can lower
    it)."""
    return read_regular(path, MAX_RESULT_BYTES)
