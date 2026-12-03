"""One authenticated SSH connection to one host (spec section 3: "The workbench holds one
authenticated SSH connection per compute target").

open() checks the host key (asking the researcher about an unknown key), loads the key file
(asking for its passphrase when it is encrypted), and logs in, relaying keyboard-interactive
and password prompts through the AuthBroker. Only a login that a person started from the
browser or the command line (requested_by "interface" or "cli") may ask anything. An unattended
endpoint, or a login the service starts by itself (requested_by "service", such as an automatic
reconnect or an automation host), never asks: it records met_prompt and stops, so an automation
host must log in with its key alone. Commands run as exec channels on the one connection. A
dropped connection closes the session and calls on_change; nothing here retries.

Prompt answers and passphrases pass through local variables only. They are never logged,
stored or put in an exception message, and the passphrase errors raised here drop their cause.
asyncssh's own packet logging (asyncssh.set_debug_level(3)) would write the packets that carry
them; the workbench never turns it on (docs/decisions.md, "Host keys, prompts and keepalive").
"""

import asyncio
import logging
import socket
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Literal

import asyncssh
from asyncssh.config import ConfigParseError

from ..core.ids import new_id
from ..executors.base import EngineUnavailable
from ..storage.folders import utc_now
from .auth import AuthBroker, AuthCancelled, HostKeyInfo, PromptField
from .hostkeys import HostKeys, UnsafeKnownHosts
from .localuser import ensure_local_user_name
from .loginflow import LoginPod, device_login_url, login_pod_state

log = logging.getLogger("qchem_workbench.remote")

# Provisional (docs/decisions.md, "Host keys, prompts and keepalive"): a dead connection is
# noticed after about KEEPALIVE_SECONDS * KEEPALIVE_COUNT = 2 minutes.
KEEPALIVE_SECONDS = 30.0
KEEPALIVE_COUNT = 4
# Longer than a prompt's 300 s, so a researcher who answers just in time still logs in.
# Provisional: a login may wait for a device-code sign-in and then for a login pod that Slurm
# schedules when it has room (a cluster, 2026-11-26), so it is given half an hour; the researcher
# can cancel it from the workbench window at any time.
LOGIN_TIMEOUT_SECONDS = 1800.0
# Provisional: how long the host has to answer and finish the key exchange. It ends when the
# sign-in starts, so a researcher's sign-in is bounded only by LOGIN_TIMEOUT_SECONDS.
CONNECT_TIMEOUT_SECONDS = 30.0
# A streamed copy checks for progress this often, and reads at most this much at a time.
STREAM_TICK_SECONDS = 0.25
# Provisional: the most data that can be on its way to the host after the last write returns:
# asyncssh's default channel window of 2 MiB (asyncssh/connection.py, which the workbench does not
# change), and as much again for the far side's own buffers before the command reads it.
IN_FLIGHT_BYTES = 4 * 1024 * 1024
# Provisional: the rate assumed for that data when nothing shows the link's own rate.
SLOW_LINK_BYTES_PER_SECOND = 10 * 1024
STREAM_CHUNK_BYTES = 1 << 20
UPLOAD_CHUNK_BYTES = 256 << 10
# Logins that a person started and may therefore ask that person a question.
ATTENDED_REQUESTERS = frozenset({"interface", "cli"})
_FAMILY = {"any": (), "ipv4": socket.AF_INET, "ipv6": socket.AF_INET6}


@dataclass(frozen=True)
class Endpoint:
    host: str
    port: int
    username: str
    identity_file: str | None = None
    use_agent: bool = True
    use_ssh_config: bool = True
    unattended: bool = False  # never answer a prompt
    load_default_keys: bool = True  # offer ~/.ssh/id_* when no identity_file is set
    family: Literal["any", "ipv4", "ipv6"] = "any"


@dataclass(frozen=True)
class CommandResult:
    exit_status: int
    stdout: bytes
    stderr: str
    via: Literal["interactive", "automation"]

    @property
    def text(self) -> str:
        return self.stdout.decode("utf-8", errors="replace")


class SessionClosed(Exception):
    """The session is not open, or the connection was lost during the command."""


class ConnectFailed(Exception):
    """The login did not succeed; the message says why in plain words."""


class CommandTimedOut(EngineUnavailable):
    """A command did not finish in time. Only its channel was closed; the session stays open."""


class TransferStalled(EngineUnavailable):
    """No data arrived during a copy for the idle limit. Only its channel was closed."""


class OutputTooLarge(Exception):
    """A copy passed its size limit. Only its channel was closed."""

    def __init__(self, size: int, limit: int):
        super().__init__(f"the output is larger than {limit} bytes (at least {size} bytes)")
        self.size, self.limit = size, limit


def _sentence(reason: str) -> str:
    reason = reason.strip()
    if not reason:
        return "The login was cancelled."
    reason = reason[0].upper() + reason[1:]
    return reason if reason.endswith(".") else reason + "."


async def until_reached(connecting, reached: asyncio.Event, timeout: float):
    """Await a connection, allowing `timeout` seconds until `reached` is set and no limit after
    it. asyncssh's own connect_timeout would also cover the sign-in, which a researcher may take
    minutes over."""
    task = asyncio.ensure_future(connecting)
    waiter = asyncio.ensure_future(reached.wait())
    try:
        done, _ = await asyncio.wait({task, waiter}, timeout=timeout,
                                     return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise TimeoutError(f"the host did not answer within {timeout:g} s")
        return await task
    finally:
        waiter.cancel()
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


class _Client(asyncssh.SSHClient):
    """Each prompted method is tried once per login: asyncssh would otherwise ask again
    after every refusal for as long as the server allows. A researcher who mistyped connects
    again from the workbench window."""

    def __init__(self, session: "SshSession", requested_by: str,
                 reached: asyncio.Event | None = None):
        self._session = session
        self._requested_by = requested_by
        self._reached = reached
        self._kbdint_tried = False
        self._password_tried = False

    def begin_auth(self, username):
        # The host answered and the key exchange finished: the connect timeout no longer applies.
        if self._reached is not None:
            self._reached.set()

    def kbdint_auth_requested(self):
        # asyncssh calls this only when the server offers keyboard-interactive login.
        if self._kbdint_tried or not self._session._may_ask(self._requested_by):
            return None
        self._kbdint_tried = True
        return ""

    def auth_banner_received(self, msg, lang):
        self._session._note(msg)

    async def kbdint_challenge_received(self, name, instructions, lang, prompts):
        if not prompts:
            text = "\n".join(t for t in (name, instructions) if t)
            if device_login_url(text) is None:
                # A message with no question: a banner, or a login's progress, such as a login
                # pod that waits for capacity (remote/loginflow.py). It is answered at once.
                self._session._note(text)
                return []
            # A device-code sign-in (CILogon): the researcher opens the URL in the workbench
            # window and says when it is done; the login waits for that.
            if not self._session._may_ask(self._requested_by):
                return None
            await self._session._ask(self._requested_by, "keyboard_interactive", name=name,
                                     instructions=instructions, fields=())
            return []
        if not self._session._may_ask(self._requested_by):
            return None
        return await self._session._ask(
            self._requested_by, "keyboard_interactive", name=name, instructions=instructions,
            fields=tuple(PromptField(text, echo) for text, echo in prompts))

    async def password_auth_requested(self):
        if self._password_tried or not self._session._may_ask(self._requested_by):
            return None
        self._password_tried = True
        ep = self._session.endpoint
        answers = await self._session._ask(
            self._requested_by, "password",
            fields=(PromptField(f"Password for {ep.username}@{ep.host}", False),))
        return answers[0]

    def connection_lost(self, exc):
        self._session._lost()


class SshSession:
    def __init__(self, target: str, role: Literal["interactive", "automation"],
                 endpoint: Endpoint, broker: AuthBroker, hostkeys: HostKeys, *,
                 on_change: Callable[[], None] | None = None,
                 clock: Callable[[], datetime] = utc_now):
        self.target, self.role, self.endpoint = target, role, endpoint
        self.broker, self.hostkeys = broker, hostkeys
        self._on_change = on_change or (lambda: None)
        self._clock = clock
        self.state: Literal["closed", "connecting", "open"] = "closed"
        self.last_error: str | None = None
        self.connected_since: datetime | None = None
        self.met_prompt = False
        # True after an open session lost its connection (rather than being closed).
        self.dropped = False
        # True when the last open() failed in a way a later attempt may not meet: the host
        # could not be reached or the connection broke. A refused login, a prompt, a host-key
        # problem or a cancelled login is not retryable.
        self.retryable = False
        self._conn: asyncssh.SSHClientConnection | None = None
        self._closing = False
        self._prompt_ids: set[str] = set()  # this session's pending prompts
        # What the login said without asking anything (banners and progress messages), in
        # order; the hub reads a login pod's state from it (remote/loginflow.py).
        self.login_notes: list[str] = []

    @property
    def login_pod(self) -> LoginPod | None:
        return login_pod_state("\n".join(self.login_notes))

    def _note(self, text: str) -> None:
        if text and text.strip():
            self.login_notes.append(text.strip())
            self._on_change()

    def _set(self, state, error: str | None = None) -> None:
        self.state = state
        if error is not None or state == "open":
            self.last_error = error
        self._on_change()

    def _lost(self) -> None:
        if self.state == "open" and not self._closing:
            log.info("the %s connection of target %s was lost", self.role, self.target)
            self._conn = None
            self.connected_since = None
            self.dropped = True
            self._set("closed", f"The connection to {self.endpoint.host} was lost.")

    # Prompts --------------------------------------------------------------------------------

    def _may_ask(self, requested_by: str) -> bool:
        """Whether this login may put a question to the researcher. When it may not, the
        session records that it met a prompt, so the hub can say a person must connect."""
        if self.endpoint.unattended or requested_by not in ATTENDED_REQUESTERS:
            self.met_prompt = True
            return False
        return True

    async def _ask(self, requested_by: str, kind, **fields):
        if self._closing:
            raise AuthCancelled(f"the login to target {self.target} was cancelled")
        prompt_id = new_id()
        self._prompt_ids.add(prompt_id)
        try:
            return await self.broker.ask(self.target, kind, requested_by=requested_by,
                                         prompt_id=prompt_id, **fields)
        finally:
            self._prompt_ids.discard(prompt_id)

    # Opening and closing --------------------------------------------------------------------

    async def open(self, requested_by: str) -> None:
        """Log in. A session is opened at most once after close() was asked for: a close
        request, even one made before open() started, ends the login before its next step, so
        a disconnect never lets a login reach the password or Duo step afterwards."""
        if self.state in ("open", "connecting") or self._closing:
            return
        self.met_prompt = False
        self.dropped = False
        self.retryable = False
        self.login_notes = []
        self._set("connecting")
        ep = self.endpoint
        conn = None
        try:
            host_key = await self._host_key(requested_by)
            if self._closing:
                return
            client_keys = await self._client_keys(requested_by)
            if self._closing:
                return
            ensure_local_user_name()
            reached = asyncio.Event()
            conn, _ = await until_reached(asyncssh.create_connection(
                lambda: _Client(self, requested_by, reached), ep.host, ep.port,
                username=ep.username,
                known_hosts=([host_key], [], []), client_keys=client_keys,
                agent_path=() if ep.use_agent else None,
                config=() if ep.use_ssh_config else None,
                preferred_auth="publickey,keyboard-interactive,password",
                family=_FAMILY[ep.family],
                keepalive_interval=KEEPALIVE_SECONDS, keepalive_count_max=KEEPALIVE_COUNT,
                login_timeout=LOGIN_TIMEOUT_SECONDS), reached, CONNECT_TIMEOUT_SECONDS)
        except asyncio.CancelledError:
            self._set("closed", f"The login to {ep.host} was stopped before it finished.")
            raise
        except (ConnectFailed, UnsafeKnownHosts) as exc:
            self._set("closed", str(exc))
            return
        except AuthCancelled as exc:
            self._set("closed", _sentence(str(exc)))
            return
        except asyncssh.HostKeyNotVerifiable:
            # The key the server showed during the login differs from the one checked a moment
            # before it, which only an attacker in the path or a key change in that moment does.
            self._set("closed", f"The host key of {ep.host} changed while the workbench was "
                                "logging in, so the workbench refused to connect.")
            return
        except asyncssh.PermissionDenied:
            pod = self.login_pod
            if pod is not None and pod.state == "unavailable":
                # The cluster had no room for a login pod: the sign-in worked, and connecting
                # again later can succeed.
                self.retryable = True
                self._set("closed", pod.message(ep.host))
            else:
                self._set("closed", self._refused_message())
            return
        except (OSError, asyncssh.Error, TimeoutError) as exc:
            self.retryable = True
            self._set("closed", f"The workbench could not connect to {ep.host}: "
                                f"{type(exc).__name__}: {exc}")
            return
        except ConfigParseError as exc:
            self._set("closed", f"The workbench could not read your SSH configuration "
                                f"(~/.ssh/config) for {ep.host}: {exc}. Correct the file, or "
                                "turn off use_ssh_config in this target's settings, then "
                                "connect again.")
            return
        except Exception as exc:
            # Any other failure still ends the login, so the target never stays "connecting".
            log.exception("the %s login of target %s failed", self.role, self.target)
            self._set("closed", f"The login to {ep.host} failed: {type(exc).__name__}. The "
                                "service log has the details.")
            return
        if self._closing:
            # close() was called while the login was finishing.
            conn.close()
            await conn.wait_closed()
            self._set("closed", None)
            return
        self._conn = conn
        self.connected_since = self._clock()
        log.info("the %s connection of target %s is open", self.role, self.target)
        self._set("open")

    def _refused_message(self) -> str:
        ep = self.endpoint
        if self.met_prompt:
            return (f"The login to {ep.host} as {ep.username} asks for a password or code, "
                    "which this connection does not answer.")
        return f"The login to {ep.host} as {ep.username} was refused."

    async def _fetch_host_key(self, algorithms: list[str]) -> asyncssh.SSHKey | None:
        ep = self.endpoint
        ensure_local_user_name()
        try:
            return await asyncio.wait_for(asyncssh.get_server_host_key(
                ep.host, ep.port, family=_FAMILY[ep.family],
                config=() if ep.use_ssh_config else None,
                server_host_key_algs=algorithms or ()), CONNECT_TIMEOUT_SECONDS)
        except TimeoutError:
            raise TimeoutError(f"the host did not answer within {CONNECT_TIMEOUT_SECONDS:g} s"
                               ) from None

    async def _host_key(self, requested_by: str) -> asyncssh.SSHKey:
        ep = self.endpoint
        algorithms = self.hostkeys.host_key_algorithms(ep.host, ep.port)
        try:
            # Ask for a key of a type the workbench already trusts, so a host that has several
            # keys is checked against the one the researcher accepted.
            key = await self._fetch_host_key(algorithms)
        except asyncssh.KeyExchangeFailed:
            if not algorithms:
                raise
            key = await self._fetch_host_key([])  # the host no longer offers that type
        if key is None:
            raise ConnectFailed(f"{ep.host} sent no host key.")
        verdict = self.hostkeys.check(ep.host, ep.port, key)
        if verdict == "trusted":
            return key
        fingerprint = key.get_fingerprint("sha256")
        if verdict == "changed":
            raise ConnectFailed(
                f"The host key of {ep.host} has changed: it is now {fingerprint}, which differs "
                "from the key the workbench trusts. The workbench refused to connect. If the "
                "host's administrators announced a new key, remove the old one in the "
                "workbench window and connect again.")
        if not self._may_ask(requested_by):
            raise ConnectFailed(f"The host key of {ep.host} is not trusted yet. Connect once "
                                "from the workbench window to check and trust it.")
        accepted = await self._ask(
            requested_by, "host_key",
            host_key=HostKeyInfo(ep.host, ep.port, key.get_algorithm(), fingerprint))
        if not accepted:
            raise ConnectFailed(f"You did not trust the host key of {ep.host}, so the "
                                "workbench did not connect.")
        self.hostkeys.trust(ep.host, ep.port, key)
        log.info("the researcher trusted the %s host key %s of %s", key.get_algorithm(),
                 fingerprint, ep.host)
        return key

    async def _client_keys(self, requested_by: str):
        ep = self.endpoint
        if ep.identity_file is None:
            return () if ep.load_default_keys else None
        path = Path(ep.identity_file).expanduser()
        try:
            return [asyncssh.read_private_key(path)]
        except FileNotFoundError:
            raise ConnectFailed(f"The key file {path} does not exist.") from None
        except asyncssh.KeyImportError as exc:
            if "Passphrase must be specified" not in str(exc):
                raise ConnectFailed(f"The key file {path} could not be read: {exc}") from None
        if not self._may_ask(requested_by):
            raise ConnectFailed(f"The key file {path} is encrypted, and this connection cannot "
                                "ask for its passphrase.")
        answers = await self._ask(
            requested_by, "passphrase",
            fields=(PromptField(f"Passphrase for {path.name}", False),))
        try:
            return [asyncssh.read_private_key(path, answers[0])]
        except (asyncssh.KeyEncryptionError, asyncssh.KeyImportError):
            raise ConnectFailed(f"The passphrase for {path.name} was not accepted.") from None
        finally:
            answers = None

    # Commands -------------------------------------------------------------------------------

    def _open_conn(self) -> asyncssh.SSHClientConnection:
        conn = self._conn
        if self.state != "open" or conn is None:
            raise SessionClosed(self.last_error or f"Not connected to {self.endpoint.host}.")
        return conn

    async def _start(self, command: str, input: bytes | None):
        """Open an exec channel for command and send its input. A channel that cannot be
        opened, or a connection that breaks while the input is sent, closes the session."""
        conn = self._open_conn()
        try:
            process = await conn.create_process(command, encoding=None)
        except (asyncssh.ChannelOpenError, asyncssh.Error, OSError) as exc:
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        try:
            if input:
                process.stdin.write(input)
            process.stdin.write_eof()
        except (asyncssh.Error, OSError) as exc:
            process.close()
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        return process

    def _result(self, exit_status, stdout: bytes, stderr: bytes | None) -> CommandResult:
        # No exit status means the channel closed without one: the connection broke during the
        # command (NO_EXIT_STATUS in executors/remote_common.py).
        return CommandResult(exit_status=exit_status if exit_status is not None else 255,
                             stdout=stdout or b"",
                             stderr=(stderr or b"").decode("utf-8", errors="replace"),
                             via=self.role)

    async def run(self, command: str, *, input: bytes | None = None,
                  timeout: float) -> CommandResult:
        """Run command on its own exec channel. A command that does not finish within timeout
        has only its channel closed and raises CommandTimedOut: the connection, and with it the
        researcher's login, stays open, because the keepalive (not a slow command) decides
        whether the link is dead."""
        process = await self._start(command, input)
        try:
            result = await process.wait(timeout=timeout)
        except asyncssh.TimeoutError:
            process.close()
            raise CommandTimedOut(
                f"A command on {self.endpoint.host} did not finish within {timeout:g} s, so the "
                "workbench stopped it. The connection stays open, and the workbench tries "
                "again on its next check.") from None
        except asyncio.CancelledError:
            process.close()
            raise
        except (asyncssh.Error, OSError) as exc:
            process.close()
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        return self._result(result.exit_status, result.stdout, result.stderr)

    async def _with_progress(self, process, awaitable, since: datetime, idle_seconds: float,
                             what: str, allowance: float = 0.0):
        """Await awaitable, checking on the session's clock that it finishes within
        idle_seconds (plus allowance, for data still on its way) of `since`. When it does not,
        close the command's channel and raise TransferStalled, naming idle_seconds."""
        task = asyncio.ensure_future(awaitable)
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=STREAM_TICK_SECONDS)
                if done:
                    return task.result()
                if (self._clock() - since).total_seconds() >= idle_seconds + allowance:
                    process.close()
                    raise TransferStalled(
                        f"{what} {self.endpoint.host} made no progress for {idle_seconds:g} s, "
                        "so the workbench stopped it; it tries again on its next check.")
        finally:
            if not task.done():
                task.cancel()

    async def upload(self, command: str, data: bytes, *, idle_seconds: float) -> CommandResult:
        """Run command with data on its standard input, for archives sent to the remote host.
        There is no limit on the total time: the upload fails only when the host accepts no
        bytes for idle_seconds, or when the command does not end within idle_seconds after the
        last byte, plus the time the data still in flight takes at the upload's rate
        (TransferStalled). Either closes only the command's channel."""
        pieces = (data[start:start + UPLOAD_CHUNK_BYTES]
                  for start in range(0, len(data), UPLOAD_CHUNK_BYTES))
        return await self.stream_in(command, pieces, idle_seconds=idle_seconds)

    async def stream_in(self, command: str, chunks: Iterator[bytes], *, idle_seconds: float,
                        progress: Callable[[int], None] | None = None) -> CommandResult:
        """Run command with its standard input fed from the blocking iterator chunks, which is
        read in a worker thread so the loop never blocks; for uploads too large to hold in
        memory, read from a file. The same progress limit as upload() applies, and progress,
        when given, hears the number of bytes sent after each piece."""
        conn = self._open_conn()
        try:
            process = await conn.create_process(command, encoding=None)
        except (asyncssh.ChannelOpenError, asyncssh.Error, OSError) as exc:
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        loop = asyncio.get_running_loop()
        chunks = iter(chunks)
        try:
            last = started = self._clock()
            sent = 0
            while chunk := await loop.run_in_executor(None, next, chunks, b""):
                process.stdin.write(chunk)
                await self._with_progress(process, process.stdin.drain(), last, idle_seconds,
                                          "The upload to")
                last = self._clock()
                sent += len(chunk)
                if progress is not None:
                    progress(sent)
            process.stdin.write_eof()
            # The last write returns once its bytes are in the channel's window, so up to a
            # window of data can still be on its way: on a slow link the host reads it for
            # longer than idle_seconds. The wait for the command allows for that, at the rate
            # at which the host has read the rest; when the whole upload fit in the window,
            # that rate is unknown and SLOW_LINK_BYTES_PER_SECOND stands in for it.
            elapsed = max((last - started).total_seconds(), 1.0)
            pending = min(sent, IN_FLIGHT_BYTES)
            read = sent - pending
            rate = read / elapsed if read > 0 else SLOW_LINK_BYTES_PER_SECOND
            in_flight = pending / rate
            result = await self._with_progress(process, process.wait(), last, idle_seconds,
                                               "The command that received the upload on",
                                               allowance=in_flight)
        except asyncio.CancelledError:
            process.close()
            raise
        except TransferStalled:
            raise
        except (asyncssh.Error, OSError) as exc:
            process.close()
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        except Exception:
            process.close()  # the source of the chunks failed; the half-sent input is abandoned
            raise
        return self._result(result.exit_status, result.stdout, result.stderr)

    async def check_host_key(self, requested_by: str) -> None:
        """The host-key step of open() on its own, so the researcher can trust an automation
        host's key from the browser before the unattended session first logs in."""
        await self._host_key(requested_by)

    async def stream(self, command: str, sink: BinaryIO, *, idle_seconds: float,
                     max_bytes: int) -> CommandResult:
        """Run command and write its standard output to sink as it arrives, for archives that
        may be large or slow. There is no limit on the total time: the command fails only when
        no bytes arrive for idle_seconds (TransferStalled), or when its output passes max_bytes
        (OutputTooLarge). Either closes only the command's channel. The returned result's
        stdout is empty."""
        process = await self._start(command, None)
        total = 0
        last = self._clock()
        read = asyncio.ensure_future(process.stdout.read(STREAM_CHUNK_BYTES))
        try:
            while True:
                done, _ = await asyncio.wait({read}, timeout=STREAM_TICK_SECONDS)
                if not done:
                    if (self._clock() - last).total_seconds() >= idle_seconds:
                        process.close()
                        raise TransferStalled(
                            f"No data arrived from {self.endpoint.host} for "
                            f"{idle_seconds:g} s, so the workbench stopped the copy after "
                            f"{total} bytes; it tries again on its next check.")
                    continue
                chunk = read.result()
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    process.close()
                    raise OutputTooLarge(total, max_bytes)
                sink.write(chunk)
                last = self._clock()
                read = asyncio.ensure_future(process.stdout.read(STREAM_CHUNK_BYTES))
            result = await process.wait(timeout=idle_seconds)
        except asyncssh.TimeoutError:
            process.close()
            raise TransferStalled(f"The copy from {self.endpoint.host} ended without an exit "
                                  "status; the workbench tries again on its next check."
                                  ) from None
        except asyncio.CancelledError:
            process.close()
            raise
        except (asyncssh.Error, OSError) as exc:
            process.close()
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        finally:
            if not read.done():
                read.cancel()
        return self._result(result.exit_status, b"", result.stderr)

    async def close(self) -> None:
        conn, self._conn = self._conn, None
        self._closing = True
        for prompt_id in list(self._prompt_ids):
            try:
                self.broker.cancel(prompt_id, f"the login to target {self.target} was cancelled")
            except KeyError:
                pass  # answered meanwhile
        if conn is not None:
            conn.close()
            await conn.wait_closed()
        self.connected_since = None
        if self.state != "closed":
            self._set("closed", None)
