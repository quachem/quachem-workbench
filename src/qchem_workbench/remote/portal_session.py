"""Commands on a cluster through its Open OnDemand portal, with the methods of an SSH session
(remote/session.py), so the Slurm executor, the polling and the file copies use it unchanged.

The portal's terminal page is a shell on the login node. The session keeps one open and sends it
one command at a time. A terminal mixes a command's output with its own text, so each command's
output travels as base64 between two marks that carry a random number, followed by the exit
status and the error text. Files to send go through the portal's file page into a private folder
on the cluster, from which the command reads them.
"""

import asyncio
import base64
import logging
import re
import secrets
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Literal

from ..storage.folders import utc_now
from .portal_browser import PortalBrowser, PortalError, SignedOut
from .session import (
    ATTENDED_REQUESTERS,
    CommandResult,
    CommandTimedOut,
    Endpoint,
    OutputTooLarge,
    SessionClosed,
    TransferStalled,
)

log = logging.getLogger("qchem_workbench.remote")

READY_SECONDS = 60.0
QUIET_SECONDS = 1.0  # the login text has ended when nothing arrives for this long
LINE_CHARS = 700  # a terminal accepts lines of at most 4095 characters
MAX_ERROR_BYTES = 64 << 10
FOLDER = ".quachem-portal"
_ESCAPES = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
# A login node that asks something of its own. Nothing may be typed into such a question.
_QUESTION = re.compile(r"(password|passphrase|passcode|verification code|yes/no)[^\n]*$", re.I)


def plain(text: str) -> str:
    return _ESCAPES.sub("", text).replace("\r", "")


def setup_lines(mark: str) -> str:
    """Make the login shell a quiet bash and report its user and home folder. mark is printed in two
    pieces, so the terminal's echo of this line is never taken for the answer."""
    return ("exec bash -l\n"
            "stty -echo -onlcr; unset PROMPT_COMMAND HISTFILE; PS1=; PS2=; "
            f"mkdir -p -m 700 ~/{FOLDER}; cd; printf '\\n%s%s:%s:%s\\n' QCW-READY- {mark} "
            "\"$(id -un)\" \"$PWD\"\n")


def command_lines(command: str, mark: str, stdin: str | None) -> str:
    """The lines that run one command: its text as base64, then its output, exit status and error
    text between the marks."""
    encoded = base64.b64encode(command.encode()).decode()
    lines = [encoded[i:i + LINE_CHARS] for i in range(0, len(encoded), LINE_CHARS)]
    source = f"~/{FOLDER}/{stdin}" if stdin else "/dev/null"
    remove = f"rm -f {source}; " if stdin else ""
    return "\n".join([
        "QCW_C=$(base64 -d <<'QCW-END'", *lines, "QCW-END", ")",
        "QCW_E=$(mktemp)",
        f"printf '\\n%s%s\\n' QCW-BEGIN- {mark}; "
        f"bash -c \"$QCW_C\" < {source} 2> \"$QCW_E\" | base64; QCW_S=${{PIPESTATUS[0]}}; "
        f"{remove}printf '\\n%s%s:%s:%s\\n' QCW-STOP- {mark} \"$QCW_S\" "
        f"\"$(head -c {MAX_ERROR_BYTES} \"$QCW_E\" | base64 | tr -d '\\n')\"; rm -f \"$QCW_E\"",
        ""])


class Answer:
    """Reads one command's answer from the terminal's text, as it arrives in pieces."""

    def __init__(self, mark: str, on_output: Callable[[bytes], None]):
        self._begin, self._stop = f"QCW-BEGIN-{mark}", f"QCW-STOP-{mark}:"
        self._on_output = on_output
        self._rest = ""
        self._begun = False
        self.exit_status: int | None = None
        self.errors = b""

    def feed(self, text: str) -> bool:
        """Take the next piece. True once the command has ended."""
        self._rest += text
        while "\n" in self._rest and self.exit_status is None:
            line, self._rest = self._rest.split("\n", 1)
            line = plain(line).strip()
            if not self._begun:
                self._begun = line == self._begin
            elif line.startswith(self._stop):
                status, errors = line[len(self._stop):].split(":", 1)
                self.exit_status, self.errors = int(status), base64.b64decode(errors)
            elif line:
                self._on_output(base64.b64decode(line))
        return self.exit_status is not None


class PortalSession:
    role: Literal["interactive"] = "interactive"
    login_pod = None
    retryable = False

    def __init__(self, target: str, endpoint: Endpoint, url: str, *,
                 own_description: str | None = None, browser: PortalBrowser | None = None,
                 fill=None,
                 on_change: Callable[[], None] | None = None,
                 clock: Callable[[], datetime] = utc_now):
        self.target, self.endpoint = target, endpoint
        self.browser = browser or PortalBrowser(
            url, own_description=Path(own_description) if own_description else None)
        self._fill = fill
        self._on_change = on_change or (lambda: None)
        self._clock = clock
        self.state: Literal["closed", "connecting", "open"] = "closed"
        self.last_error: str | None = None
        self.connected_since: datetime | None = None
        self.met_prompt = False
        self.dropped = False
        self.login_notes: list[str] = []
        self._closing = False
        self._terminal = None
        self._home = ""
        self._text: asyncio.Queue[str | None] = asyncio.Queue()
        self._one_at_a_time = asyncio.Lock()

    def _set(self, state, error: str | None = None) -> None:
        self.state, self.last_error = state, error
        self._on_change()

    def _note(self, text: str) -> None:
        self.login_notes.append(text.strip())

    async def open(self, requested_by: str) -> None:
        if self.state != "closed" or self._closing:
            return
        if requested_by not in ATTENDED_REQUESTERS:
            self.met_prompt = True  # signing in needs the researcher
            self._set("closed", "Signing in to the portal needs you. Connect from the workbench "
                                "window.")
            return
        self.met_prompt = self.dropped = False
        self._set("connecting")
        try:
            await self.browser.sign_in(self._fill)
            await self._open_terminal()
        except asyncio.CancelledError:
            await self.browser.close()
            self._set("closed", "The sign-in was stopped before it finished.")
            raise
        except PortalError as exc:
            await self.browser.close()
            self._set("closed", str(exc))
            return
        except Exception as exc:
            log.exception("the portal login of target %s failed", self.target)
            await self.browser.close()
            self._set("closed", f"The portal could not be used: {type(exc).__name__}. The "
                                "service log has the details.")
            return
        if self._closing:
            await self.browser.close()
            self._set("closed")
            return
        self.connected_since = self._clock()
        self._set("open")

    # The terminal ---------------------------------------------------------------------------

    async def _open_terminal(self) -> None:
        text = self._text = asyncio.Queue()
        self._terminal = await self.browser.open_terminal(
            text.put_nowait, lambda reason: text.put_nowait(None))
        shown = await self._next(READY_SECONDS, "")
        while True:
            try:
                shown += await self._next(QUIET_SECONDS, shown)
            except TimeoutError:
                break
        last = plain(shown).rstrip().rsplit("\n", 1)[-1]
        if _QUESTION.search(last):
            await self._drop_terminal()
            raise PortalError("The portal's terminal asks for a sign-in of its own "
                              f"(\"{last.strip()[-80:]}\"), which the workbench does not answer.")
        mark = secrets.token_hex(8)
        await self._terminal.send(setup_lines(mark))
        shown = ""
        # The whole line, wherever the piece of text that brought it ends: bash may already have
        # written the control codes of its next prompt.
        ready = re.compile(rf"^QCW-READY-{mark}:([^:]*):(/.*)\n", re.M)
        try:
            async with asyncio.timeout(READY_SECONDS):
                while (found := ready.search(plain(shown))) is None:
                    shown += await self._next(READY_SECONDS, shown)
        except TimeoutError:
            await self._drop_terminal()
            raise PortalError("The portal's terminal opened, but its shell did not answer."
                              ) from None
        user, self._home = found.groups()
        if self.endpoint.username not in ("", user):
            await self._drop_terminal()
            raise PortalError(f"You signed in to the portal as {user}, and this target names the "
                              f"user {self.endpoint.username}. Correct the user name.")

    async def _next(self, seconds: float, shown: str) -> str:
        piece = await asyncio.wait_for(self._text.get(), seconds)
        if piece is None:
            await self._drop_terminal()
            last = plain(shown).strip().rsplit("\n", 1)[-1]
            raise PortalError("The portal closed its terminal" + (f": {last}" if last else "."))
        return piece

    async def _drop_terminal(self) -> None:
        terminal, self._terminal = self._terminal, None
        if terminal is not None:
            await terminal.close()  # the portal ends the shell and what it runs

    def _lost(self, error: str) -> None:
        self.connected_since = None
        self.dropped = True
        self._set("closed", f"{error} Jobs keep running on the cluster. Connect again to sign in.")

    async def _command(self, command: str, on_output: Callable[[bytes], None], *,
                       stdin: bytes | None = None, total: float | None = None,
                       idle: float | None = None) -> CommandResult:
        """Run one command. total limits the whole command, and idle the time without any text
        from the terminal; whichever passes raises TimeoutError and ends the command."""
        async with self._one_at_a_time:
            if self.state != "open":
                raise SessionClosed(self.last_error or f"Not connected to {self.endpoint.host}.")
            try:
                name = None
                if stdin:
                    name = secrets.token_hex(8)
                    await self.browser.upload(f"{self._home}/{FOLDER}", name, stdin)
                if self._terminal is None or not self._terminal_alive():
                    await self._drop_terminal()
                    await self._open_terminal()
                mark = secrets.token_hex(8)
                answer = Answer(mark, on_output)
                await self._terminal.send(command_lines(command, mark, name))
                async with asyncio.timeout(total):
                    while not answer.feed(await self._next(idle or total or READY_SECONDS, "")):
                        pass
            except SignedOut as exc:
                self._lost(str(exc))
                raise SessionClosed(self.last_error) from exc
            except PortalError as exc:
                raise SessionClosed(str(exc)) from exc
            except BaseException:
                # The command may still run, or its output still arrive: end the shell, so the
                # next command starts in a clean one.
                await self._drop_terminal()
                raise
        return CommandResult(exit_status=answer.exit_status, stdout=b"",
                             stderr=answer.errors.decode("utf-8", errors="replace"),
                             via=self.role)

    def _terminal_alive(self) -> bool:
        """False when the portal ended the terminal while nothing ran, as it does after some
        minutes without use."""
        while not self._text.empty():
            if self._text.get_nowait() is None:
                return False
        return True

    # The methods of a session ---------------------------------------------------------------

    async def run(self, command: str, *, input: bytes | None = None,
                  timeout: float) -> CommandResult:
        pieces: list[bytes] = []
        try:
            result = await self._command(command, pieces.append, stdin=input, total=timeout)
        except TimeoutError:
            raise CommandTimedOut(
                f"A command on {self.endpoint.host} did not finish within {timeout:g} s, so the "
                "workbench stopped it. The workbench tries again on its next check.") from None
        return CommandResult(result.exit_status, b"".join(pieces), result.stderr, result.via)

    async def upload(self, command: str, data: bytes, *, idle_seconds: float) -> CommandResult:
        return await self.stream_in(command, iter([data]), idle_seconds=idle_seconds)

    async def stream_in(self, command: str, chunks: Iterator[bytes], *, idle_seconds: float,
                        progress: Callable[[int], None] | None = None) -> CommandResult:
        data = await asyncio.get_running_loop().run_in_executor(None, b"".join, chunks)
        pieces: list[bytes] = []
        try:
            result = await self._command(command, pieces.append, stdin=data, idle=idle_seconds)
        except TimeoutError:
            raise TransferStalled(
                f"The upload to {self.endpoint.host} made no progress for {idle_seconds:g} s, so "
                "the workbench stopped it; it tries again on its next check.") from None
        if progress is not None:
            progress(len(data))
        return CommandResult(result.exit_status, b"".join(pieces), result.stderr, result.via)

    async def stream(self, command: str, sink: BinaryIO, *, idle_seconds: float,
                     max_bytes: int) -> CommandResult:
        total = 0

        def write(piece: bytes) -> None:
            nonlocal total
            total += len(piece)
            if total > max_bytes:
                raise OutputTooLarge(total, max_bytes)
            sink.write(piece)

        try:
            return await self._command(command, write, idle=idle_seconds)
        except TimeoutError:
            raise TransferStalled(
                f"No data arrived from {self.endpoint.host} for {idle_seconds:g} s, so the "
                f"workbench stopped the copy after {total} bytes; it tries again on its next "
                "check.") from None

    async def check_host_key(self, requested_by: str) -> None:
        """There is no host key: the browser checks the portal's certificate."""

    async def close(self) -> None:
        self._closing = True
        self.connected_since = None
        await self._drop_terminal()
        await self.browser.close()
        if self.state != "closed":
            self._set("closed")
