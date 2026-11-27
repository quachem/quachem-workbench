"""When a remote target may be polled next (spec section 3: no more often than every two
minutes, backing off while nothing changes).

A poll is one refresh of a target: one squeue, and at most one sacct (or the scontrol and
job-folder fallbacks) for the jobs that left the queue. started() records the poll's start
before any command is sent, so a failed or cut-off poll also counts. The interval doubles after
a poll that found no change, up to max_seconds, and returns to min_seconds after a change, a
submission or a cancel; it is never shorter than min_seconds after the last poll. The last
poll time is saved, so a restart of the service does not poll early.

Several parties share a target's gate: the target's executor polls its jobs ("jobs"), and the
image-build watcher checks a running build ("image-build", remote/images.py). They take turns.
A party that asks while another party's poll holds the gate is owed the next due poll, and the
party that polled last is refused that poll for up to min_seconds after it falls due, so that
the owed party can claim it. The executor asks on every pass of the job manager (every 5 s) and
the watcher only every check_seconds (120 s), so without turns the executor took nearly every
due poll and a build that ended while jobs ran on the target went unnoticed for hours. A party
that stops asking (a watcher whose build ended) withdraws, and an owed poll that nobody claims
within min_seconds goes to whoever asks next.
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
        self._last_party: str | None = None  # the party whose poll started last
        self._owed: set[str] = set()  # parties that asked since that poll started
        self._active: set[str] = set()  # parties that asked and have not withdrawn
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

    def ready_for(self, party: str = "jobs") -> bool:
        """Whether a poll by `party` may start now: it is due and it is that party's turn (see
        the module's description). Asking counts: a party refused while another party's poll
        holds the gate is owed the next due poll."""
        with self._lock:
            self._active.add(party)
            if not self.due():
                if self.last is not None and party != self._last_party:
                    self._owed.add(party)
                return False
            others = self._owed - {party}
            return not (others and party == self._last_party
                        and self._clock() <= self.next_at + timedelta(seconds=self.min_seconds))

    def begin_if_due(self, party: str = "jobs") -> bool:
        """Start a poll for `party` when ready_for(party), as one step: of several threads that
        ask at once, only one gets True."""
        with self._lock:
            if not self.ready_for(party):
                return False
            self.started()
            self._last_party = party
            self._owed.clear()
            return True

    def withdraw(self, party: str) -> None:
        """`party` asks no more (its build ended), so it is owed no poll."""
        with self._lock:
            self._owed.discard(party)
            self._active.discard(party)

    def next_at_for(self, party: str = "jobs") -> datetime | None:
        """When `party` polls next at the latest. Without another party that is the time the
        next poll falls due. When `party` polled last and another party takes part (it asked and
        has not withdrawn), the next due poll is held for that party for up to min_seconds, so
        `party` polls no later than that much after it falls due."""
        with self._lock:
            if self.next_at is None:
                return None
            if party == self._last_party and self._active - {party}:
                return self.next_at + timedelta(seconds=self.min_seconds)
            return self.next_at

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
