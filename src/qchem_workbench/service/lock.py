"""One service per data folder: an exclusive lock on service.lock, released when the process
ends, so a crashed service never leaves a stale lock."""

import os
from pathlib import Path


class InstanceLock:
    def __init__(self, path: Path, *, create: bool = True):
        """With create=False the lock file is never created: a missing file means no one
        holds the lock, and acquire() returns True without holding anything."""
        self.path = Path(path)
        self.create = create
        self._fh = None

    def acquire(self) -> bool:
        if self.create:
            fh = open(self.path, "a+")
        else:
            try:
                fh = open(self.path, "r+")
            except FileNotFoundError:
                return True
        try:
            if os.name == "nt":
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self._fh = fh
        return True

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None
