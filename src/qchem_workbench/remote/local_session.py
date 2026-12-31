"""Commands on this computer, with the same methods as an SSH session (remote/session.py).

A workbench that runs on the cluster itself, such as one started from Open OnDemand, reaches
Slurm without SSH. The connection hub gives a target whose connection is "local" this session, and
the Slurm executor, the polling and the file copies use it as they use an SSH one. Nothing is
asked and nothing can drop, so it opens at once and stays open until it is closed.

Each command runs in the environment of a fresh login. A workbench inside a Slurm job has that
job's SLURM_ and SBATCH_ variables, and sbatch and srun read many of them as options, so a job
submitted with them would take over the memory, CPUs and nodes of the workbench's own job. It also
has the workbench's own Python environment and loaded modules, which a login over SSH does not.
open() therefore starts one login shell from an empty environment and keeps what it sets.
"""

import asyncio
import contextlib
import logging
import os
import signal
import sys
from collections.abc import Callable, Iterator, Mapping
from datetime import datetime
from typing import BinaryIO, Literal

from ..core.processes import hidden_window_options
from ..storage.folders import utc_now
from .session import (
    STREAM_CHUNK_BYTES,
    STREAM_TICK_SECONDS,
    UPLOAD_CHUNK_BYTES,
    CommandResult,
    CommandTimedOut,
    Endpoint,
    OutputTooLarge,
    SessionClosed,
    TransferStalled,
)

log = logging.getLogger("qchem_workbench.remote")

SHELL = "/bin/bash"
# What a login shell is given to start from; the login files set the rest.
KEPT = ("HOME", "USER", "LOGNAME", "LANG", "TZ")
BASE_PATH = "/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin"
# Provisional: how long the login files may take, for example on a slow shared file system.
LOGIN_SHELL_SECONDS = 60.0
# Printed before the environment, because login files can print text of their own.
MARK = b"qcw-login-environment\0"


def starting_environment(environ: Mapping[str, str]) -> dict[str, str]:
    """The few variables a login shell starts from."""
    kept = {name: environ[name] for name in KEPT if name in environ}
    return {**kept, "SHELL": SHELL, "PATH": BASE_PATH, "TERM": "dumb"}


def parse_environment(output: bytes) -> dict[str, str]:
    """The variables `env -0` printed after MARK. Raises ValueError without the mark."""
    _, mark, listed = output.partition(MARK)
    if not mark:
        raise ValueError("the login shell did not report its environment")
    pairs = (entry.partition(b"=") for entry in listed.split(b"\0") if b"=" in entry)
    return {os.fsdecode(name): os.fsdecode(value) for name, _, value in pairs}


class LocalSession:
    role: Literal["interactive"] = "interactive"
    login_pod = None  # no login, so no login pod that Slurm must start
    met_prompt = False
    dropped = False
    retryable = False

    def __init__(self, target: str, endpoint: Endpoint, *,
                 on_change: Callable[[], None] | None = None,
                 clock: Callable[[], datetime] = utc_now):
        self.target, self.endpoint = target, endpoint
        self._on_change = on_change or (lambda: None)
        self._clock = clock
        self.state: Literal["closed", "connecting", "open"] = "closed"
        self.last_error: str | None = None
        self.connected_since: datetime | None = None
        self.login_notes: list[str] = []
        self._environment: dict[str, str] = {}
        self._closing = False

    def _set(self, state, error: str | None = None) -> None:
        self.state, self.last_error = state, error
        self._on_change()

    def _note(self, text: str) -> None:
        self.login_notes.append(text.strip())

    async def open(self, requested_by: str) -> None:
        if self.state != "closed" or self._closing:
            return
        self._set("connecting")
        if sys.platform == "win32":
            self._set("closed", "The workbench can use Slurm without SSH only when it runs on "
                                "the cluster itself.")
            return
        try:
            self._environment = await self._login_environment()
        except asyncio.CancelledError:
            self._set("closed", "Opening the connection was stopped before it finished.")
            raise
        except TimeoutError:
            self._set("closed", f"Your login files on {self.endpoint.host} did not finish within "
                                f"{LOGIN_SHELL_SECONDS:g} s, so the workbench stopped them.")
            return
        except (OSError, ValueError) as exc:
            self._set("closed", f"The workbench could not start a login shell on "
                                f"{self.endpoint.host}: {exc}")
            return
        if self._closing:
            self._set("closed")
            return
        self.connected_since = self._clock()
        log.info("target %s runs its commands on this computer", self.target)
        self._set("open")

    async def _login_environment(self) -> dict[str, str]:
        process = await self._spawn([SHELL, "-lc", "printf 'qcw-login-environment\\0'; env -0"],
                                    starting_environment(os.environ))
        try:
            process.stdin.close()
            stdout, _ = await asyncio.wait_for(process.communicate(), LOGIN_SHELL_SECONDS)
        finally:
            _stop(process)
        return parse_environment(stdout)

    # Commands -------------------------------------------------------------------------------

    @staticmethod
    async def _spawn(argv: list[str], env: Mapping[str, str]) -> asyncio.subprocess.Process:
        # A session of its own, so that stopping a command also stops what it started.
        return await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=dict(env), start_new_session=True,
            cwd=env.get("HOME") or "/", **hidden_window_options())

    async def _start(self, command: str) -> asyncio.subprocess.Process:
        if self.state != "open":
            raise SessionClosed(self.last_error or f"Not connected to {self.endpoint.host}.")
        try:
            return await self._spawn([SHELL, "-c", command], self._environment)
        except OSError as exc:
            raise SessionClosed(f"A command could not start on {self.endpoint.host}: {exc}"
                                ) from exc

    def _result(self, process: asyncio.subprocess.Process, stdout: bytes,
                stderr: bytes) -> CommandResult:
        # A command that a signal ended has a negative return code; a shell reports 128 + n.
        code = process.returncode
        return CommandResult(exit_status=code if code >= 0 else 128 - code, stdout=stdout,
                             stderr=stderr.decode("utf-8", errors="replace"), via=self.role)

    async def run(self, command: str, *, input: bytes | None = None,
                  timeout: float) -> CommandResult:
        """Run command. One that does not finish within timeout is stopped and raises
        CommandTimedOut."""
        process = await self._start(command)
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(input or b""), timeout)
        except TimeoutError:
            raise CommandTimedOut(
                f"A command on {self.endpoint.host} did not finish within {timeout:g} s, so the "
                "workbench stopped it. The workbench tries again on its next check.") from None
        finally:
            _stop(process)
        return self._result(process, stdout, stderr)

    async def upload(self, command: str, data: bytes, *, idle_seconds: float) -> CommandResult:
        pieces = (data[start:start + UPLOAD_CHUNK_BYTES]
                  for start in range(0, len(data), UPLOAD_CHUNK_BYTES))
        return await self.stream_in(command, pieces, idle_seconds=idle_seconds)

    async def stream_in(self, command: str, chunks: Iterator[bytes], *, idle_seconds: float,
                        progress: Callable[[int], None] | None = None) -> CommandResult:
        """Run command with its standard input fed from the blocking iterator chunks, which a
        worker thread reads. It is stopped with TransferStalled when it accepts no data, or does
        not end after the last piece, for idle_seconds."""
        process = await self._start(command)
        # Read while writing, so a command that prints a lot never blocks on a full pipe.
        outputs = asyncio.gather(process.stdout.read(), process.stderr.read())
        loop = asyncio.get_running_loop()
        chunks = iter(chunks)
        sent = 0
        try:
            # A command that ends without reading all its input closes the pipe; its exit status
            # and message say why.
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                while chunk := await loop.run_in_executor(None, next, chunks, b""):
                    process.stdin.write(chunk)
                    await asyncio.wait_for(process.stdin.drain(), idle_seconds)
                    sent += len(chunk)
                    if progress is not None:
                        progress(sent)
            process.stdin.close()
            stdout, stderr = await asyncio.wait_for(outputs, idle_seconds)
            await asyncio.wait_for(process.wait(), idle_seconds)
        except TimeoutError:
            raise TransferStalled(
                f"The upload to {self.endpoint.host} made no progress for {idle_seconds:g} s, so "
                "the workbench stopped it; it tries again on its next check.") from None
        finally:
            outputs.cancel()
            _stop(process)
        return self._result(process, stdout, stderr)

    async def stream(self, command: str, sink: BinaryIO, *, idle_seconds: float,
                     max_bytes: int) -> CommandResult:
        """Run command and write its standard output to sink as it arrives. It is stopped when no
        data arrives for idle_seconds (TransferStalled) or its output passes max_bytes
        (OutputTooLarge). The returned result's stdout is empty."""
        process = await self._start(command)
        process.stdin.close()
        errors = asyncio.ensure_future(process.stderr.read())
        read = None
        total = 0
        last = self._clock()
        try:
            while True:
                read = read or asyncio.ensure_future(process.stdout.read(STREAM_CHUNK_BYTES))
                done, _ = await asyncio.wait({read}, timeout=STREAM_TICK_SECONDS)
                if not done:
                    if (self._clock() - last).total_seconds() >= idle_seconds:
                        raise TransferStalled(
                            f"No data arrived from {self.endpoint.host} for {idle_seconds:g} s, "
                            f"so the workbench stopped the copy after {total} bytes; it tries "
                            "again on its next check.")
                    continue
                chunk, read = read.result(), None
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise OutputTooLarge(total, max_bytes)
                sink.write(chunk)
                last = self._clock()
            stderr = await asyncio.wait_for(errors, idle_seconds)
            await asyncio.wait_for(process.wait(), idle_seconds)
        except TimeoutError:
            raise TransferStalled(f"The copy from {self.endpoint.host} did not end; the "
                                  "workbench tries again on its next check.") from None
        finally:
            for task in (read, errors):
                if task is not None:
                    task.cancel()
            _stop(process)
        return self._result(process, b"", stderr)

    async def check_host_key(self, requested_by: str) -> None:
        """There is no host key: the commands run on this computer."""

    async def close(self) -> None:
        self._closing = True
        self.connected_since = None
        if self.state != "closed":
            self._set("closed")


def _stop(process: asyncio.subprocess.Process) -> None:
    """End a command that is still running, with everything it started."""
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
