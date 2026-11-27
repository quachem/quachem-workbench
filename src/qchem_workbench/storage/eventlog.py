"""A job's append-only event log: one JSON event per line.

Each append is flushed and synced before it returns, so an acknowledged event survives a crash
or a power cut. A crash during a write can leave a torn last line. Readers ignore it, and the
next append cuts it off first, because an event whose write did not finish was never
acknowledged to anyone.
"""

import errno
import os
from pathlib import Path

from pydantic import ValidationError

from ..jobs.model import JobEvent
from ..jobs.statemachine import CorruptJobHistory
from .base import StorageFull


def _open_for_append(path: Path):
    try:
        return open(path, "r+b")
    except FileNotFoundError:
        return open(path, "x+b")


def _truncate(fh, size: int) -> None:
    """Cut the file back to size; a failure here is left to the next append, which cuts off a
    torn last line, so it never replaces the error being raised."""
    try:
        fh.truncate(size)
        os.fsync(fh.fileno())
    except OSError:
        pass


def append_event(path: Path, event: JobEvent) -> None:
    line = (event.model_dump_json() + "\n").encode("utf-8")
    try:
        with _open_for_append(Path(path)) as fh:
            size = fh.seek(0, os.SEEK_END)
            if size:
                fh.seek(size - 1)
                if fh.read(1) != b"\n":
                    fh.seek(0)
                    keep = fh.read().rfind(b"\n") + 1
                    fh.truncate(keep)
            start = fh.seek(0, os.SEEK_END)
            try:
                fh.write(line)
                fh.flush()
                os.fsync(fh.fileno())
            except BaseException:
                # The event was not acknowledged. Cut the file back so that a partial or
                # unsynced line cannot reappear beside the retried event with the same sequence
                # number.
                _truncate(fh, start)
                raise
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise StorageFull(f"the disk that holds {path} is full ({exc.strerror}); the event "
                              "was not recorded, and the workbench will retry") from exc
        raise


def read_events(path: Path) -> list[JobEvent]:
    lines = Path(path).read_bytes().split(b"\n")
    events = []
    # The last element is empty when the file ends with a newline; otherwise it is a torn line.
    for number, raw in enumerate(lines[:-1], start=1):
        try:
            events.append(JobEvent.model_validate_json(raw))
        except ValidationError as exc:
            raise CorruptJobHistory(f"{path}: line {number} is not a valid event "
                                    f"({exc.error_count()} validation errors)") from exc
    return events
