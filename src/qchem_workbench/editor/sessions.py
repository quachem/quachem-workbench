"""The editor sessions the service holds: one for each open editor, each with its session, its
typed command line and a lock, so requests for one session run one at a time in the order they
arrive. Sessions are kept in memory. A restart of the service ends them, and the browser then
offers to reopen the structures it last showed (docs/decisions.md, "The 3D editor's command
language runs on the service")."""

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .commandline import CommandLine
from .commands import Registry
from .errors import EditorError
from .session import Session
from .state import scene_state
from .vocabulary import default_registry

MAX_SESSIONS = 32
IDLE_SECONDS = 24 * 3600
# When MAX_SESSIONS are open, a new session ends the one used longest ago, but only when it has
# been unused for this long; otherwise the new session is refused (SessionsFull).
EVICT_AFTER_SECONDS = 30 * 60


class SessionNotFound(EditorError):
    pass


class SessionsFull(Exception):
    """Every session slot holds a session used within EVICT_AFTER_SECONDS. The API answers 503
    with reason editor_sessions_full."""


@dataclass
class EditorHandle:
    session_id: str
    session: Session
    line: CommandLine
    last_used: float
    lock: threading.Lock = field(default_factory=threading.Lock)
    # Set when the session is closed, expires or is evicted; a replay checks it between lines.
    closed: threading.Event = field(default_factory=threading.Event)
    # What the file reader left out or changed when the session opened (structio/common.py).
    notes: tuple[str, ...] = ()
    # The structures this session's client holds, by entry ID: (id of the Structure, whether its
    # chemistry check was done), so answers leave out what the client already has
    # (api/editor.py, structures_out). keep holds those structures so their ids stay theirs.
    sent: dict = field(default_factory=dict)
    keep: tuple = ()


class EditorSessions:
    def __init__(self, *, limit: int = MAX_SESSIONS, idle_seconds: float = IDLE_SECONDS,
                 evict_after_seconds: float = EVICT_AFTER_SECONDS,
                 clock: Callable[[], float] = time.monotonic, registry: Registry | None = None):
        self.limit, self.idle_seconds, self._clock = limit, idle_seconds, clock
        self.evict_after_seconds = evict_after_seconds
        self.registry = registry or default_registry()
        self._handles: dict[str, EditorHandle] = {}
        self._lock = threading.Lock()

    def create(self, structures=(), notes=(), systems=()) -> EditorHandle:
        """A new session on the given structures, or on one empty structure. When the limit is
        reached, the session used longest ago ends to make room if it has been unused for
        evict_after_seconds; otherwise SessionsFull is raised and no session ends."""
        session = Session(self.registry, scene_state(structures, systems))
        with self._lock:
            now = self._clock()
            self._expire(now)
            if len(self._handles) >= self.limit:
                oldest = min(self._handles.values(), key=lambda h: h.last_used)
                if now - oldest.last_used < self.evict_after_seconds:
                    raise SessionsFull(
                        f"the service holds {self.limit} editor sessions, each used in the last "
                        f"{self.evict_after_seconds / 60:g} minutes; close an editor, or try "
                        "again when one has been unused that long")
                self._end(oldest.session_id)
            # 32 lowercase hexadecimal characters, which match the workbench's ID rule
            # (core/ids.py).
            handle = EditorHandle(secrets.token_hex(16), session, CommandLine(session), now,
                                  notes=tuple(notes))
            self._handles[handle.session_id] = handle
            return handle

    def get(self, session_id: str) -> EditorHandle:
        """The open session, which counts as used now."""
        with self._lock:
            now = self._clock()
            self._expire(now)
            handle = self._handles.get(session_id)
            if handle is None:
                raise SessionNotFound(f"there is no editor session {session_id}; it was closed, "
                                      "it expired, or the service restarted")
            handle.last_used = now
            return handle

    def close(self, session_id: str) -> None:
        with self._lock:
            self._expire(self._clock())
            if session_id not in self._handles:
                raise SessionNotFound(f"there is no editor session {session_id}; it was closed, "
                                      "it expired, or the service restarted")
            self._end(session_id)

    def __len__(self) -> int:
        with self._lock:
            self._expire(self._clock())
            return len(self._handles)

    def _end(self, session_id: str) -> None:
        self._handles.pop(session_id).closed.set()

    def _expire(self, now: float) -> None:
        for session_id in [h.session_id for h in self._handles.values()
                           if now - h.last_used > self.idle_seconds]:
            self._end(session_id)
