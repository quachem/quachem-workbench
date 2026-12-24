"""Reading a script job's output files without following a link.

The download route (api/scripts.py), the download for a paper (storage/paper.py) and the project
archive (storage/archive.py) read a script job's output files through these helpers. A file is
opened inside the job's output folder one path part at a time, and any part that is a symbolic
link (or on Windows a reparse point), a folder that is not a folder, or a last part that is not a
regular file is refused, so a link the script left in output/files is never followed. A file the
result lists is read only while its size and SHA-256 match the result's record."""

import hashlib
import os
import stat
from collections.abc import Iterator
from pathlib import Path

from ..core.bundle import FILES_DIR
from ..core.script_result import OutputFile

CHUNK = 256 * 1024
# O_NOFOLLOW where the system has it; elsewhere the lstat of every part stands alone.
# O_NONBLOCK, so a FIFO put in place after the lstat never blocks the open (the fstat check
# below then refuses it).
_OPEN_FLAGS = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
               | getattr(os, "O_BINARY", 0))
CHANGED = ("has changed since the job finished: its size or SHA-256 differs from the result's "
           "record")


class OutputFileRefused(Exception):
    """The file cannot be read: the message says why, as a phrase that follows its name. `path`
    is the listed file's path inside output/files, when the file is one the result lists."""

    def __init__(self, message: str, path: str | None = None):
        super().__init__(message)
        self.path = path


def open_inside(base: Path, parts: list[str]) -> tuple[int, int]:
    """Open base/parts... for reading, refusing a part that is a symbolic link, a folder that is
    not a folder, and a last part that is not a regular file. `base` itself must be a real
    folder. Returns the open descriptor and the file's size."""
    current = base
    for index, part in enumerate(["", *parts]):
        current = current / part if part else current
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            raise OutputFileRefused("is missing") from None
        except OSError as exc:
            raise OutputFileRefused(f"cannot be read ({exc.strerror or exc})") from None
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0):
            raise OutputFileRefused("is reached through a link, which the workbench does not "
                                    "follow")
        last = index == len(parts)
        if not last and not stat.S_ISDIR(info.st_mode):
            raise OutputFileRefused("is reached through a part that is not a folder")
        if last and not stat.S_ISREG(info.st_mode):
            raise OutputFileRefused("is not a regular file")
    try:
        fd = os.open(current, _OPEN_FLAGS)
    except OSError as exc:  # ELOOP: a link put in place after the check
        raise OutputFileRefused(f"cannot be opened ({exc.strerror or exc})") from None
    opened = os.fstat(fd)
    if not stat.S_ISREG(opened.st_mode) or (
            info.st_ino and opened.st_ino and (info.st_ino, info.st_dev)
            != (opened.st_ino, opened.st_dev)):
        os.close(fd)
        raise OutputFileRefused("changed while it was opened")
    return fd, opened.st_size


def file_digest(fd: int) -> str:
    """The SHA-256 of an open file, read from its start; the file is left at its start."""
    sha = hashlib.sha256()
    os.lseek(fd, 0, os.SEEK_SET)
    while chunk := os.read(fd, CHUNK):
        sha.update(chunk)
    os.lseek(fd, 0, os.SEEK_SET)
    return sha.hexdigest()


def open_listed(output: Path, record: OutputFile) -> tuple[int, int]:
    """Open the output file `record` lists, inside output/files, after checking that its size
    and SHA-256 match the record. Returns the open descriptor, at the file's start, and the
    size; OutputFileRefused otherwise."""
    try:
        fd, size = open_inside(output, [FILES_DIR, *record.path.split("/")])
    except OutputFileRefused as exc:
        raise OutputFileRefused(str(exc), record.path) from None
    try:
        if size != record.bytes or file_digest(fd) != record.sha256:
            raise OutputFileRefused(CHANGED, record.path)
    except BaseException:
        os.close(fd)
        raise
    return fd, size


def read_listed(output: Path, record: OutputFile) -> Iterator[bytes]:
    """The bytes of a listed output file in chunks, checked before the first chunk (open_listed)
    and again over the bytes read, so a file rewritten in between raises OutputFileRefused after
    its last chunk."""
    fd, _ = open_listed(output, record)
    sha, total = hashlib.sha256(), 0
    try:
        while chunk := os.read(fd, CHUNK):
            sha.update(chunk)
            total += len(chunk)
            yield chunk
    finally:
        os.close(fd)
    if total != record.bytes or sha.hexdigest() != record.sha256:
        raise OutputFileRefused(CHANGED, record.path)
