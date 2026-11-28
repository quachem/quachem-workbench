"""Keeping the computer awake while workbench jobs are queued or running (spec section 3).

Each system's own mechanism is used:
- Windows: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED), from one long-lived
  thread, because the request belongs to the thread that made it (Microsoft Learn,
  "SetThreadExecutionState function").
- macOS: caffeinate -i -w <service pid>, which prevents idle sleep until it is stopped or the
  service process exits (man caffeinate).
- Linux: systemd-inhibit --what=sleep:idle --mode=block around a child that exits when the
  service's pipe to it closes, so the lock never outlives the service (man systemd-inhibit).
Windows and macOS still sleep when the researcher chooses sleep or closes a laptop lid; logind on
Linux also blocks a requested suspend while the lock is held. A start time missed while the
computer slept is handled when it wakes (jobs/manager.py, late_start).
"""

import ctypes
import logging
import os
import queue
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable

from ..core.processes import hidden_window_options

_ALLOWED = "sleep is allowed: no job is queued or running"
# The researcher reads this line in Settings and in qcw service status, so it names no system call.
_AWAKE = ("the computer is kept from going to sleep on its own while jobs are queued or "
          "running")
_BLOCKED = "sleep is blocked while jobs are queued or running"
_FAILED = "the computer could not be kept awake, so it may sleep"
log = logging.getLogger(__name__)


class NullInhibitor:
    """Used where the system offers no sleep prevention; status() says why."""

    def __init__(self, reason: str):
        self.reason = reason

    def set_active(self, active: bool, reason: str) -> None:
        return None

    def release(self) -> None:
        return None

    def status(self) -> str:
        return self.reason


class WindowsInhibitor:
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001

    def __init__(self, kernel32=None):
        if kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
            kernel32.SetThreadExecutionState.restype = ctypes.c_uint32
        self._kernel32 = kernel32
        self._requests: queue.Queue = queue.Queue()
        self._active = False
        self._released = False
        self._lock = threading.Lock()
        self.error: str | None = None
        self._thread = threading.Thread(target=self._run, daemon=True, name="qcw-keep-awake")
        self._thread.start()

    def _run(self) -> None:
        while True:
            active = self._requests.get()
            if active is None:
                self._kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
                return
            flags = self.ES_CONTINUOUS | (self.ES_SYSTEM_REQUIRED if active else 0)
            ok = self._kernel32.SetThreadExecutionState(flags)
            if not ok:
                log.warning("SetThreadExecutionState(%#x) failed", flags)
            self.error = None if ok else _FAILED

    def set_active(self, active: bool, reason: str) -> None:
        """After release() this does nothing, so a scheduler pass that ends late never keeps
        the computer awake after the service has stopped."""
        with self._lock:
            if self._released or active == self._active:
                return
            self._active = active
            self._requests.put(active)

    def release(self) -> None:
        with self._lock:
            if self._released:
                return
            self._released = True
            self._active = False
            self._requests.put(None)
        self._thread.join(timeout=5)

    def status(self) -> str:
        if self.error:
            return self.error
        return _AWAKE if self._active else _ALLOWED


class CommandInhibitor:
    """Runs a child command for as long as the computer must stay awake."""

    def __init__(self, command: Callable[[str], list[str]], description: str,
                 popen=subprocess.Popen, awake: str = _AWAKE):
        self._command, self._description, self._popen = command, description, popen
        self._awake = awake
        self._proc = None
        self._released = False
        self._lock = threading.Lock()
        self.error: str | None = None

    def set_active(self, active: bool, reason: str) -> None:
        """After release() this does nothing, so a late scheduler pass never starts the child
        again after the service has stopped."""
        with self._lock:
            if self._released:
                return
            self._set_active(active, reason)

    def _set_active(self, active: bool, reason: str) -> None:
        if self._proc is not None and self._proc.poll() is not None:
            self._proc = None  # the child ended on its own
        if active and self._proc is None:
            try:
                self._proc = self._popen(self._command(reason), stdin=subprocess.PIPE,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         **hidden_window_options())
                self.error = None
            except OSError as exc:
                log.warning("%s could not start: %s", self._description, exc)
                self.error = _FAILED
        elif not active and self._proc is not None:
            self._stop()

    def _stop(self) -> None:
        proc, self._proc = self._proc, None
        try:
            if proc.stdin is not None:
                proc.stdin.close()
            proc.terminate()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()

    def release(self) -> None:
        with self._lock:
            self._released = True
            if self._proc is not None:
                self._stop()

    def status(self) -> str:
        if self.error:
            return self.error
        if self._proc is not None and self._proc.poll() is None:
            return self._awake
        return _ALLOWED


def make_inhibitor(platform: str = sys.platform, *, popen=subprocess.Popen, which=shutil.which,
                   pid: int | None = None, kernel32=None):
    if platform == "win32":
        return WindowsInhibitor(kernel32)
    if platform == "darwin":
        if which("caffeinate") is None:
            return NullInhibitor("caffeinate was not found, so the computer may sleep while "
                                 "jobs run")
        owner = str(pid or os.getpid())
        return CommandInhibitor(lambda reason: ["caffeinate", "-i", "-w", owner],
                                "caffeinate -i", popen)
    if platform.startswith("linux"):
        if which("systemd-inhibit") is None:
            return NullInhibitor("systemd-inhibit was not found, so the computer may sleep "
                                 "while jobs run")
        return CommandInhibitor(
            lambda reason: ["systemd-inhibit", "--what=sleep:idle", "--who=qchem-workbench",
                            f"--why={reason}", "--mode=block", sys.executable, "-c",
                            "import sys; sys.stdin.read()"],
            "systemd-inhibit", popen, awake=_BLOCKED)
    return NullInhibitor(f"sleep prevention is not available on {platform}")
