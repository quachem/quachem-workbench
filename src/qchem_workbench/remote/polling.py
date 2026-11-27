"""When a remote target may be polled next (spec section 3: no more often than every two
minutes, backing off while nothing changes).

A poll is one refresh of a target: one squeue, and at most one sacct (or the scontrol and
job-folder fallbacks) for the jobs that left the queue. started() records the poll's start
before any command is sent, so a failed or cut-off poll also counts. The interval doubles after
a poll that found no change, up to max_seconds, and returns to min_seconds after a change, a
submission or a cancel; it is never shorter than min_seconds after the last poll. The last
poll time is saved, so a restart of the service does not poll early.
"""

import json
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from ..storage.files import replace_text


class PollGate:
    def __init__(self, min_seconds: float, max_seconds: float, clock: Callable[[], datetime],
                 state_file: Path | None = None):
        self.min_seconds, self.max_seconds = float(min_seconds), float(max_seconds)
        self._clock = clock
        self._file = state_file
        self.last: datetime | None = None
        self.interval = self.min_seconds
        # Executors are called from the manager's thread and the API's threads; the lock keeps
        # two of them from both starting a poll (begin_if_due).
        self._lock = threading.RLock()
        self._load()

    def _load(self) -> None:
        if self._file is None:
            return
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            self.last = datetime.fromisoformat(data["last"])
            self.interval = min(max(float(data["interval"]), self.min_seconds),
                                self.max_seconds)
        except (FileNotFoundError, KeyError, ValueError, TypeError):
            pass

    def _save(self) -> None:
        if self._file is not None and self.last is not None:
            replace_text(self._file, json.dumps({"last": self.last.isoformat(),
                                                 "interval": self.interval}))

    def set_limits(self, min_seconds: float, max_seconds: float) -> None:
        with self._lock:
            self.min_seconds, self.max_seconds = float(min_seconds), float(max_seconds)
            self.interval = min(max(self.interval, self.min_seconds), self.max_seconds)

    @property
    def next_at(self) -> datetime | None:
        if self.last is None:
            return None
        return self.last + timedelta(seconds=self.interval)

    def due(self) -> bool:
        with self._lock:
            return self.last is None or self._clock() >= self.next_at

    def started(self) -> None:
        with self._lock:
            self.last = self._clock()
            self._save()

    def begin_if_due(self) -> bool:
        """Start a poll when one is due, as one step: of several threads that ask at once,
        only one gets True."""
        with self._lock:
            if not self.due():
                return False
            self.started()
            return True

    def finished(self, changed: bool) -> None:
        with self._lock:
            self.interval = (self.min_seconds if changed
                             else min(self.interval * 2, self.max_seconds))
            self._save()

    def nudge(self) -> None:
        """Something changed on the workbench's side (a submission or a cancel): check again
        after the minimum interval from the last poll."""
        with self._lock:
            self.interval = self.min_seconds
            self._save()
