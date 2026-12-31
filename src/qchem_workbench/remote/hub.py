"""The connection hub: every SSH session of every remote target, and the routing of every
remote command (spec section 3).

Each target has one interactive session, which the researcher opens and approves once, and,
for a Slurm target with an automation host, one automation session that the hub opens with the
restricted key when it needs it. run() sends a command over the interactive session when it is
open. Otherwise it uses the automation session, but only for a command that the guard grammar
allows and only for work that carries no actor label; anything else raises NotConnected or
NeedsInteractiveLogin. The hub never opens an unattended connection to the interactive host
unless the target's auto_reconnect setting is on, and such an attempt stops at the first prompt.
An automatic attempt that fails because the host could not be reached is tried again after the
next wait in retry_delays; one that meets a prompt, a refused login or a host-key problem is not
tried again, and the target waits for the researcher.

The hub itself never polls. The executors decide when to ask a target about its jobs (Task 9)
and report each check with record_check().
"""

import asyncio
import dataclasses
import logging
import os
import re
import shutil
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path
from typing import BinaryIO, Literal

import asyncssh

from ..executors.base import EngineUnavailable, NeedsInteractiveLogin
from ..jobs.scheduler import format_local
from ..jobs.targets import TARGET_NAME_PATTERN, TargetConfig
from ..storage.folders import utc_now
from .auth import AuthBroker
from .commands import (
    GUARD_VERSION,
    RemoteFacts,
    allowed_on_automation,
    parse_probe,
    probe_command,
    to_command,
)
from .hostkeys import DEFAULT_USER_KNOWN_HOSTS, HostKeys, UnsafeKnownHosts
from .local_session import LocalSession
from .loginflow import login_pod_state
from .loop import LoopThread
from .polling import PollGate
from .portal_session import PortalSession
from .session import CommandResult, Endpoint, SessionClosed, SshSession

log = logging.getLogger("qchem_workbench.remote")

# Provisional: waits between automatic reconnect attempts (docs/decisions.md, "Host keys,
# prompts and keepalive").
RETRY_DELAYS = (30.0, 60.0, 120.0, 300.0, 600.0)
PROBE_TIMEOUT_SECONDS = 60.0  # provisional
AUTOMATION_LOGIN_SECONDS = 60.0  # provisional: a key login needs no person
INSTALL_IDLE_SECONDS = 120.0
TARGETS_FOLDER = "targets"  # provisional, as TRANSFER_IDLE_SECONDS


class NotConnected(EngineUnavailable):
    """No connection can carry this command now; the message says what to do."""


def _login(config: TargetConfig) -> tuple:
    """The settings the interactive session depends on; other changes (polling, image, Slurm
    options, the automation host) keep it open."""
    r = config.remote
    return (r.connection, r.portal_url, r.portal_description, r.host, r.port,
            r.username, r.identity_file, r.use_agent, r.use_ssh_config)


def _duration(seconds: float) -> str:
    if seconds % 60 == 0:
        minutes = int(seconds // 60)
        return "1 minute" if minutes == 1 else f"{minutes} minutes"
    return f"{seconds:g} seconds"


@dataclass(frozen=True)
class LinkSnapshot:
    target: str
    interactive: Literal["closed", "connecting", "waiting_for_answer", "open"]
    automation: Literal["not_configured", "idle", "open", "failed"]
    summary: Literal["connected", "automation_only", "connecting", "waiting_for_you",
                     "waiting_for_capacity", "disconnected"]
    message: str
    connected_since: datetime | None
    last_error: str | None
    automation_error: str | None
    last_checked_at: datetime | None
    next_check_at: datetime | None
    facts: RemoteFacts | None
    waiting_prompts: int
    # A login pod that Slurm schedules after the sign-in (remote/loginflow.py): waiting for
    # room, or unavailable when the last login ended for lack of capacity; None otherwise.
    login_pod: Literal["waiting", "unavailable"] | None = None
    automation_check: "AutomationCheck | None" = None


@dataclass(frozen=True)
class AutomationCheck:
    """One check of the automation host (ConnectionHub.check_automation): when it started, and
    once it has ended whether the host answered and, if not, why. A new check replaces the
    last one's outcome, so a reader never takes an earlier result for this one."""

    started_at: datetime
    finished_at: datetime | None = None
    ok: bool | None = None
    error: str | None = None


@dataclass
class _Link:
    interactive: SshSession | None = None
    automation: SshSession | None = None
    facts: RemoteFacts | None = None
    last_error: str | None = None
    last_checked_at: datetime | None = None
    next_check_at: datetime | None = None
    manual_close: bool = False
    automation_check: AutomationCheck | None = None
    # The session that connect() asked to open, until its open() has returned: it counts as
    # connecting from the request on, before the loop thread starts the login.
    requested: SshSession | None = None
    retry: int = 0
    tasks: list = field(default_factory=list)
    # Held while the automation session opens, so two callers never open it twice.
    automation_lock: threading.Lock = field(default_factory=threading.Lock)

    def add_task(self, task) -> None:
        self.tasks = [t for t in self.tasks if not t.done()]
        self.tasks.append(task)


class ConnectionHub:
    def __init__(self, data_dir: Path, *, broker: AuthBroker | None = None,
                 clock: Callable[[], datetime] = utc_now,
                 user_known_hosts: Path | None = DEFAULT_USER_KNOWN_HOSTS,
                 load_default_keys: bool = True, loop: LoopThread | None = None,
                 tz: tzinfo | None = None):
        self.data_dir = Path(data_dir)
        # Each target's folder is in targets/, so no target name can collide with the hub's
        # own files (known_hosts).
        self.targets_dir = self.data_dir / TARGETS_FOLDER
        self.targets_dir.mkdir(parents=True, exist_ok=True)
        self._move_old_target_folders()
        self._owns_loop = loop is None
        self.loop = loop or LoopThread()
        self.broker = broker or AuthBroker(clock=clock)
        self.hostkeys = HostKeys(self.data_dir / "known_hosts", user_known_hosts)
        self._clock = clock
        self._tz = tz
        self._load_default_keys = load_default_keys
        self._configs: dict[str, TargetConfig] = {}
        self._links: dict[str, _Link] = {}
        self._gates: dict[str, PollGate] = {}
        self._lock = threading.RLock()
        self.listeners: list[Callable[[str], None]] = []
        # Called with the target's name once a login has opened and the host has been probed, so
        # that whoever keeps the target's availability checks it at once.
        self.connected_listeners: list[Callable[[str], None]] = []
        # Target -> the newest version its automation host's qcw-remote-guard can be, for the
        # targets whose guard refused a command this workbench's guard allows (an outdated
        # copy), until a newer command is allowed there or the guard is reinstalled.
        self._guard_outdated: dict[str, int] = {}
        self.retry_delays: Sequence[float] = RETRY_DELAYS
        self.automation_login_seconds = AUTOMATION_LOGIN_SECONDS
        self.broker.listeners.append(self._announce)

    @property
    def clock(self) -> Callable[[], datetime]:
        """The hub's clock, which the remote executors share (jobs/targets.py)."""
        return self._clock

    # Settings -------------------------------------------------------------------------------

    def set_config(self, config: TargetConfig) -> None:
        if config.remote is None:
            return
        with self._lock:
            old = self._configs.get(config.name)
            self._configs[config.name] = config
            link = self._links.setdefault(config.name, _Link())
        if old is not None and _login(old) != _login(config):
            # The host, user or key changed: the old sessions no longer match. Jobs keep
            # running; the researcher connects again.
            self.broker.cancel_target(config.name, f"the settings of target {config.name} "
                                                   "changed")
            self._close_sessions(config.name, link)
        elif old is not None and old.remote.automation != config.remote.automation:
            # Only the automation host changed (for example a new automation key): only its
            # session closes, and the researcher's login and any upload over it go on.
            self._close_automation(config.name, link)
        if config.remote.connection == "local" and not link.manual_close:
            # There is nothing to sign in to, so the connection opens by itself.
            self.connect(config.name, requested_by="service")
        self._announce(config.name)

    def poll_gate(self, name: str) -> PollGate:
        """The target's one PollGate (remote/polling.py). Its executor and the image-build
        watcher both ask it before they check the target, so every check counts against the
        same budget: no more often than every poll_seconds, at least two minutes (spec section
        3). Its state is saved in the target's folder, so a restart does not check early."""
        remote = self.config(name).remote
        with self._lock:
            gate = self._gates.get(name)
            if gate is None:
                gate = self._gates[name] = PollGate(
                    remote.poll_seconds, remote.max_poll_seconds, self._clock,
                    state_file=self.target_dir(name) / "poll.json")
        gate.set_limits(remote.poll_seconds, remote.max_poll_seconds)
        return gate

    def remove(self, name: str) -> None:
        with self._lock:
            self._configs.pop(name, None)
            self._gates.pop(name, None)
            link = self._links.pop(name, None)
        if link is not None:
            link.manual_close = True
            self.broker.cancel_target(name, f"target {name} was removed")
            self._close_sessions(name, link)

    def config(self, name: str) -> TargetConfig:
        with self._lock:
            return self._configs[name]

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._configs)

    def _move_old_target_folders(self) -> None:
        """Before the Plan 3 review fixes, a target's folder was data_dir/<name>. Move each
        such folder into targets/, unless one of that name is already there."""
        for entry in self.data_dir.iterdir():
            if (entry.name == TARGETS_FOLDER or entry.is_symlink() or not entry.is_dir()
                    or not re.fullmatch(TARGET_NAME_PATTERN, entry.name)):
                continue
            destination = self.targets_dir / entry.name
            if destination.exists():
                log.warning("the old target folder %s was left in place, because %s exists",
                            entry, destination)
                continue
            entry.rename(destination)

    def target_dir(self, name: str) -> Path:
        path = self.targets_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def remove_data(self, name: str) -> None:
        """Delete the target's folder in the data folder: its automation key, image records and
        any leftover upload. Call it after remove(). The name must be a target name, so the
        folder is one plain folder directly in data_dir. A link (or Windows junction) in the
        folder's place is removed itself and never followed, and shutil.rmtree removes links
        inside the folder without following them. Raises OSError when the folder cannot be
        deleted; the message names the path, never a file's content."""
        if len(name) > 64 or not re.fullmatch(TARGET_NAME_PATTERN, name):
            raise ValueError(f"{name!r} is not a target name")
        path = self.targets_dir / name
        if path.is_symlink():
            path.unlink()
            return
        if os.path.isjunction(path):
            os.rmdir(path)  # removes the junction only
            return
        if not path.exists():
            return
        if path.resolve().parent != self.targets_dir.resolve():
            raise ValueError(f"{path} is not inside {self.targets_dir}")
        shutil.rmtree(path)

    # Sessions -------------------------------------------------------------------------------

    def _endpoint(self, config: TargetConfig, *, automation: bool,
                  unattended: bool) -> Endpoint:
        remote = config.remote
        assert remote is not None
        if automation:
            auto = remote.automation
            assert auto is not None
            return Endpoint(host=auto.host, port=auto.port,
                            username=auto.username or remote.username,
                            identity_file=auto.identity_file, use_agent=False,
                            use_ssh_config=remote.use_ssh_config, unattended=True,
                            load_default_keys=False, family=auto.address_family)
        return Endpoint(host=remote.host, port=remote.port, username=remote.username,
                        identity_file=remote.identity_file, use_agent=remote.use_agent,
                        use_ssh_config=remote.use_ssh_config, unattended=unattended,
                        load_default_keys=self._load_default_keys)

    def _new_session(self, name: str, role: str,
                     endpoint: Endpoint) -> SshSession | LocalSession | PortalSession:
        made: list[SshSession | LocalSession | PortalSession] = []
        remote = self.config(name).remote
        if remote.connection == "portal":
            session = PortalSession(name, endpoint, remote.portal_url,
                                    own_description=remote.portal_description,
                                    on_change=lambda: self._session_changed(name, made[0]),
                                    clock=self._clock)
            made.append(session)
            return session
        if remote.connection == "local":
            session = LocalSession(name, endpoint,
                                   on_change=lambda: self._session_changed(name, made[0]),
                                   clock=self._clock)
            made.append(session)
            return session
        session = SshSession(name, role, endpoint, self.broker, self.hostkeys,
                             on_change=lambda: self._session_changed(name, made[0]),
                             clock=self._clock)
        made.append(session)
        return session

    def connect(self, name: str, *, requested_by: str) -> LinkSnapshot:
        config = self.config(name)
        with self._lock:
            link = self._links.setdefault(name, _Link())
            link.manual_close = False
            if link.interactive is not None and (
                    link.interactive.state in ("open", "connecting")
                    or link.requested is link.interactive):
                return self.snapshot(name)
            link.interactive = self._new_session(
                name, "interactive", self._endpoint(config, automation=False, unattended=False))
            session = link.requested = link.interactive
        link.add_task(self.loop.submit(self._open_and_probe(name, session, requested_by)))
        self._announce(name)
        return self.snapshot(name)

    async def _open_and_probe(self, name: str, session: SshSession, requested_by: str) -> None:
        try:
            await session.open(requested_by)
        finally:
            with self._lock:
                link = self._links.get(name)
                if link is not None and link.requested is session:
                    link.requested = None
        if session.state != "open":
            with self._lock:
                link = self._links.get(name)
                if link is not None and session.met_prompt:
                    link.last_error = (
                        f"The login to {session.endpoint.host} asks for a password or code, "
                        "so the workbench did not reconnect by itself. Connect from the "
                        "workbench window.")
                elif link is not None:
                    link.last_error = session.last_error
                    if (requested_by == "service" and session.retryable
                            and not link.manual_close and link.interactive is session):
                        self._schedule_reconnect(name, link)
            self._announce(name)
            return
        with self._lock:
            link = self._links.get(name)
            if link is not None:
                link.retry = 0
                link.last_error = None
        await self._probe(name, session)
        if session.state == "open":
            # The probe is the first check of the target, so a new login does not wait for a
            # later poll to show when the target was last checked.
            self.record_check(name, self._clock(), None)
            for listener in list(self.connected_listeners):
                try:
                    listener(name)
                except Exception:
                    log.exception("a connection listener failed")
        self._announce(name)

    async def _probe(self, name: str, session: SshSession, image: str | None = None) -> None:
        with self._lock:
            config = self._configs.get(name)
        if config is None:  # the target was removed while its login opened
            return
        remote = config.remote
        assert remote is not None
        image = image or self.image_path(name)
        try:
            result = await session.run(probe_command(remote.modules, image),
                                       timeout=PROBE_TIMEOUT_SECONDS)
        except SessionClosed:
            return
        pod = login_pod_state(result.text + "\n" + result.stderr)
        if pod is not None and pod.state == "unavailable":
            # A host whose login pod starts with the first command, and found no room: the
            # sign-in worked, the login cannot be used, and connecting again later can.
            session._note(result.stderr or result.text)
            with self._lock:
                link = self._links.get(name)
                if link is not None:
                    link.last_error = pod.message(remote.host)
            await session.close()
            return
        with self._lock:
            link = self._links.get(name)
            if link is not None:
                link.facts = parse_probe(result.text)

    def image_path(self, name: str) -> str | None:
        """The image file an Apptainer target (a SIF file) or an enroot target (a .sqsh file)
        runs: the one in its settings, or the last one the workbench built and checked
        (remote/images.py, ready_state). A rebuild that runs or failed leaves that one in use,
        and a partial file is never used. A Docker target runs an image reference instead."""
        from .images import ready_state

        remote = self.config(name).remote
        assert remote is not None
        if remote.runtime not in ("apptainer", "enroot"):
            return None
        if remote.image is not None:
            return remote.image
        state = ready_state(self, name)
        return state.reference if state is not None else None

    def wait_until_settled(self, name: str, timeout: float) -> LinkSnapshot:
        """Wait until the interactive login is open or closed (tests and `qcw targets connect
        --wait`)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            snap = self.snapshot(name)
            with self._lock:
                link = self._links.get(name)
                busy = any(not t.done() for t in link.tasks) if link else False
            if snap.interactive in ("open", "closed") and not busy:
                return snap
            time.sleep(0.02)
        return self.snapshot(name)

    def disconnect(self, name: str) -> LinkSnapshot:
        with self._lock:
            link = self._links.get(name)
        if link is not None:
            link.manual_close = True
            self.broker.cancel_target(name, f"the login to target {name} was cancelled")
            self._close_sessions(name, link)
        self._announce(name)
        return self.snapshot(name)

    def _close_sessions(self, name: str, link: _Link) -> None:
        # Every session is asked to close, a closed one too: a login that connect() requested
        # but the loop has not started yet must never start afterwards.
        sessions = {id(s): s for s in (link.interactive, link.automation, link.requested)
                    if s is not None}
        for session in sessions.values():
            try:
                self.loop.run(session.close(), 10)
            except Exception:
                log.exception("closing a session of target %s failed", name)
        with self._lock:
            link.interactive = link.automation = link.requested = None
            link.facts = None

    def _close_automation(self, name: str, link: _Link) -> None:
        with link.automation_lock:
            with self._lock:
                session, link.automation = link.automation, None
            if session is not None:
                try:
                    self.loop.run(session.close(), 10)
                except Exception:
                    log.exception("closing the automation session of target %s failed", name)

    def _session_changed(self, name: str, session: SshSession) -> None:
        with self._lock:
            link = self._links.get(name)
            config = self._configs.get(name)
            if link is None or config is None:
                return
            if (session.role == "interactive" and link.interactive is session
                    and session.state == "closed" and session.dropped):
                link.last_error = session.last_error
                link.facts = None
                if config.remote.auto_reconnect and not link.manual_close:
                    self._schedule_reconnect(name, link)
        self._announce(name)

    def _schedule_reconnect(self, name: str, link: _Link) -> None:
        delay = self.retry_delays[min(link.retry, len(self.retry_delays) - 1)]
        link.retry += 1

        async def later() -> None:
            await asyncio.sleep(delay)
            with self._lock:
                current = self._links.get(name)
                if current is not link or link.manual_close:
                    return
                if link.interactive is not None and link.interactive.state != "closed":
                    return
                # Unattended: an automatic attempt never shows a prompt.
                link.interactive = self._new_session(
                    name, "interactive",
                    self._endpoint(self.config(name), automation=False, unattended=True))
                session = link.interactive
            await self._open_and_probe(name, session, "service")
        link.add_task(self.loop.submit(later()))

    def require_reachable(self, name: str) -> None:
        """Raise NotConnected when no connection could carry a command now: the interactive
        login is closed and the target has no automation host. Executors call it from
        capacity() and image_reference(), which the scheduler uses to see whether a target can
        take jobs. An automation host whose last login failed for a reason that a retry does
        not cure (its key refused, its host key untrusted or changed) counts as no route, so
        the target does not read as available between two failed polls; the researcher's
        "Check the automation host" or a new key tries it again."""
        remote = self.config(name).remote
        if self.interactive_open(name):
            return
        with self._lock:
            link = self._links.get(name)
            auto = link.automation if link else None
        if remote.automation is not None:
            if (auto is not None and auto.state == "closed" and auto.last_error
                    and not auto.retryable):
                raise NotConnected(self._closed_message(
                    remote.host, f"The automation host {remote.automation.host} could not be "
                                 f"used: {auto.last_error}"))
            return
        wait = self.login_wait(name)
        if wait is not None:
            raise NotConnected(wait)
        with self._lock:
            link = self._links.get(name)
        raise NotConnected(self._closed_message(remote.host, link.last_error if link else None))

    def login_wait(self, name: str) -> str | None:
        """The message of an interactive login that has signed in and waits for the cluster
        to start a login pod (a cluster, 2026-11-26), or None. It reads only the session's state,
        so the target-check thread and a scheduler pass can both call it at any time."""
        with self._lock:
            link = self._links.get(name)
            session = link.interactive if link else None
        if session is None or session.state != "connecting":
            return None
        pod = session.login_pod
        if pod is None or pod.state != "waiting":
            return None
        return pod.message(self.config(name).remote.host)

    def interactive_open(self, name: str) -> bool:
        with self._lock:
            link = self._links.get(name)
            return bool(link and link.interactive and link.interactive.state == "open")

    def facts(self, name: str) -> RemoteFacts | None:
        with self._lock:
            link = self._links.get(name)
            return link.facts if link else None

    # Commands -------------------------------------------------------------------------------

    def run(self, name: str, command: Sequence[str] | str, *, input: bytes | None = None,
            agent: bool, timeout: float | None = None,
            interactive_only: bool = False) -> CommandResult:
        config = self.config(name)
        remote = config.remote
        assert remote is not None
        text = command if isinstance(command, str) else to_command(command)
        limit = timeout or remote.command_timeout_seconds
        session = self._route(name, config, command, agent=agent,
                              interactive_only=interactive_only)
        try:
            return self.loop.run(session.run(text, input=input, timeout=limit), limit + 10)
        except (SessionClosed, TimeoutError) as exc:
            self._announce(name)
            raise NotConnected(str(exc)) from exc

    def upload(self, name: str, command: Sequence[str], data: bytes, *, agent: bool,
               idle_seconds: float) -> CommandResult:
        """Run command with data on its standard input (SshSession.upload), routed as run()
        routes it. There is no limit on the total time; the upload fails only when no bytes
        are accepted for idle_seconds (TransferStalled)."""
        config = self.config(name)
        session = self._route(name, config, command, agent=agent, interactive_only=False)
        try:
            return self.loop.run(session.upload(to_command(command), data,
                                                idle_seconds=idle_seconds))
        except SessionClosed as exc:
            self._announce(name)
            raise NotConnected(str(exc)) from exc

    def stream_in(self, name: str, command: Sequence[str] | str, chunks, *,
                  idle_seconds: float, progress=None) -> CommandResult:
        """Run command over the interactive login only, with its standard input fed from the
        iterator chunks (SshSession.stream_in), for uploads too large to hold in memory, such
        as an engine image. There is no limit on the total time."""
        remote = self.config(name).remote
        if not self.interactive_open(name):
            raise NotConnected(self._closed_message(remote.host, None))
        with self._lock:
            session = self._links[name].interactive
        text = command if isinstance(command, str) else to_command(command)
        try:
            return self.loop.run(session.stream_in(text, chunks, idle_seconds=idle_seconds,
                                                   progress=progress))
        except SessionClosed as exc:
            self._announce(name)
            raise NotConnected(str(exc)) from exc

    def refresh_facts(self, name: str, image: str | None = None) -> None:
        """Run the probe again over the open interactive login, for example after an image
        build, so the facts name the new SIF file. image names the file to check when the
        target's own image path does not name it yet (a build that is being recorded)."""
        remote = self.config(name).remote
        if not self.interactive_open(name):
            raise NotConnected(self._closed_message(remote.host, None))
        with self._lock:
            session = self._links[name].interactive
        self.loop.run(self._probe(name, session, image), PROBE_TIMEOUT_SECONDS + 10)
        self._announce(name)

    def check_automation(self, name: str, *, requested_by: str) -> LinkSnapshot:
        """Trust the automation host's key through the browser if it is new, then log in with
        the restricted key and run one squeue, in the background."""
        from .auth import AuthCancelled
        from .session import ConnectFailed

        config = self.config(name)
        auto = config.remote.automation
        if auto is None:
            raise NotConnected(f"Target {name} has no automation host.")
        attended = dataclasses.replace(self._endpoint(config, automation=True, unattended=True),
                                       unattended=False)
        checker = self._new_session(name, "automation", attended)

        started = AutomationCheck(started_at=self._clock())

        def finish(ok: bool, error: str | None = None) -> None:
            with self._lock:
                link = self._links.get(name)
                if link is not None and link.automation_check is started:
                    link.automation_check = AutomationCheck(
                        started_at=started.started_at, finished_at=self._clock(), ok=ok,
                        error=error)

        async def check() -> None:
            try:
                await checker.check_host_key(requested_by)
            except (ConnectFailed, AuthCancelled, UnsafeKnownHosts) as exc:
                with self._lock:
                    link = self._links.get(name)
                    if link is not None:
                        link.automation = checker
                checker.last_error = str(exc)
                finish(False, str(exc))
                self._announce(name)
                return
            except (OSError, asyncssh.Error, TimeoutError) as exc:
                with self._lock:
                    link = self._links.get(name)
                    if link is not None:
                        link.automation = checker
                checker.retryable = True  # the network may come back; require_reachable waits
                checker.last_error = (f"The workbench could not reach the automation host "
                                      f"{auto.host}: {type(exc).__name__}: {exc}")
                finish(False, checker.last_error)
                self._announce(name)
                return
            with self._lock:
                link = self._links.get(name)
                if link is None or self._configs.get(name) is not config:
                    return  # removed, or its settings changed, during the host-key check
                link.automation = self._new_session(
                    name, "automation", self._endpoint(config, automation=True,
                                                       unattended=True))
                session = link.automation
            await session.open("service")
            if session.state != "open":
                finish(False, session.last_error
                       or f"The automation host {auto.host} did not accept the login.")
            else:
                remote = config.remote
                try:
                    result = await session.run(
                        to_command(["squeue", "-u", auto.username or remote.username, "-h",
                                    "-o", "%i:%j:%T:%r"]),
                        timeout=remote.command_timeout_seconds)
                except (SessionClosed, EngineUnavailable) as exc:
                    log.warning("the check of the automation host of %s failed: %s", name, exc)
                    finish(False, f"The automation host {auto.host} closed the connection "
                                  f"during the check: {exc}")
                else:
                    if result.exit_status == 0:
                        finish(True)
                    else:
                        reason = (result.stderr or result.text).strip() or "no reason was given"
                        finish(False, f"squeue on the automation host {auto.host} failed "
                                      f"(exit {result.exit_status}): {reason}")
            self._announce(name)

        with self._lock:
            link = self._links.setdefault(name, _Link())
            link.automation_check = started  # clears the last outcome
            link.add_task(self.loop.submit(check()))
        return self.snapshot(name)

    def record_guard_refusal(self, name: str, needs: int) -> bool:
        """Record that the target's automation guard refused a command that guard version
        `needs` first allows, so the installed copy is older. Returns True when this is news,
        and then announces the target."""
        with self._lock:
            known = self._guard_outdated.get(name)
            new = known is None or needs - 1 < known
            if new:
                self._guard_outdated[name] = needs - 1
        if new:
            self._announce(name)
        return new

    def record_guard_allowed(self, name: str, version: int = GUARD_VERSION) -> None:
        """Record that the target's automation guard allowed a command that guard version
        `version` first allows. A guard recorded as older was reinstalled meanwhile, so its
        record is dropped until a command is refused again."""
        with self._lock:
            known = self._guard_outdated.get(name)
            dropped = known is not None and known < version
            if dropped:
                del self._guard_outdated[name]
        if dropped:
            self._announce(name)

    def guard_outdated(self, name: str) -> bool:
        with self._lock:
            return name in self._guard_outdated

    def guard_installed_version(self, name: str) -> int | None:
        """The newest version the target's outdated guard can be; None when it is not known to
        be outdated."""
        with self._lock:
            return self._guard_outdated.get(name)

    def install_guard(self, name: str) -> str:
        """Copy qcw-remote-guard to <remote_root>/bin over the interactive login."""
        from .automation import guard_path, guard_script
        from .commands import GUARD, mkdir, untar_into
        from .transfer import pack_stage_in

        remote = self.config(name).remote
        if not self.interactive_open(name):
            raise NotConnected(f"Installing the guard needs your interactive login to "
                               f"{remote.host}. Connect from the workbench window.")
        folder = f"{remote.remote_root}/bin"
        archive = pack_stage_in({GUARD: (guard_script().encode(), 0o755)}, folders=False)
        result = self.run(name, mkdir(folder), agent=False, interactive_only=True)
        if result.exit_status == 0:
            result = self.upload(name, untar_into(folder), archive, agent=False,
                                 idle_seconds=INSTALL_IDLE_SECONDS)
        if result.exit_status != 0:
            raise NotConnected(f"Installing {GUARD} failed on {remote.host} (exit "
                               f"{result.exit_status}): {result.stderr.strip()}")
        self.record_guard_allowed(name)  # the copy installed is this workbench's version
        return guard_path(remote.remote_root)

    def stream(self, name: str, command: Sequence[str] | str, sink: BinaryIO, *, agent: bool,
               idle_seconds: float, max_bytes: int) -> CommandResult:
        """Run command and write its output to sink as it arrives (SshSession.stream), routed
        as run() routes it. There is no limit on the total time; the copy fails only when no
        bytes arrive for idle_seconds (TransferStalled) or the output passes max_bytes
        (OutputTooLarge)."""
        config = self.config(name)
        session = self._route(name, config, command, agent=agent, interactive_only=False)
        try:
            text = command if isinstance(command, str) else to_command(command)
            return self.loop.run(session.stream(text, sink,
                                                idle_seconds=idle_seconds, max_bytes=max_bytes))
        except SessionClosed as exc:
            self._announce(name)
            raise NotConnected(str(exc)) from exc

    def _route(self, name: str, config: TargetConfig, command: Sequence[str] | str, *,
               agent: bool, interactive_only: bool) -> SshSession:
        remote = config.remote
        assert remote is not None
        with self._lock:
            link = self._links.setdefault(name, _Link())
            if link.interactive is not None and link.interactive.state == "open":
                return link.interactive
        host = remote.host
        auto = remote.automation
        if auto is None:
            # No route at all: the whole target is unreachable, for every job.
            raise NotConnected(self._closed_message(remote.host, link.last_error))
        if agent:
            raise NeedsInteractiveLogin(
                f"This job carries an actor label, so it uses only your interactive login to "
                f"{host}, never the automation host (docs/decisions.md, \"Agent-labelled jobs "
                "and automation hosts\"). Connect from the workbench window.")
        user = auto.username or remote.username
        if (interactive_only or isinstance(command, str)
                or not allowed_on_automation(command, remote.remote_root, user)):
            raise NotConnected(f"This operation needs your interactive login to {host}. "
                               "Connect from the workbench window.")
        with link.automation_lock:
            with self._lock:
                if link.automation is None or link.automation.state == "closed":
                    link.automation = self._new_session(
                        name, "automation", self._endpoint(config, automation=True,
                                                           unattended=True))
                session = link.automation
            if session.state != "open":
                # The automation endpoint is unattended: this login never asks anything.
                try:
                    self.loop.run(session.open("service"), self.automation_login_seconds)
                except TimeoutError:
                    raise NotConnected(
                        f"The automation host {auto.host} did not complete the login within "
                        f"{self.automation_login_seconds:g} s.") from None
                if session.state != "open":
                    raise NotConnected(f"The automation host {auto.host} could not be "
                                       f"reached: {session.last_error}")
        return session

    def record_check(self, name: str, at: datetime, next_at: datetime | None) -> None:
        with self._lock:
            link = self._links.setdefault(name, _Link())
            link.last_checked_at, link.next_check_at = at, next_at
        self._announce(name)

    # State ----------------------------------------------------------------------------------

    def _closed_message(self, host: str, error: str | None) -> str:
        text = (f"Not connected to {host}. Jobs keep running there and show their last known "
                "state; connect to update them.")
        return f"{text} {error}" if error else text

    def snapshot(self, name: str) -> LinkSnapshot:
        config = self.config(name)
        remote = config.remote
        assert remote is not None
        with self._lock:
            link = self._links.setdefault(name, _Link())
            inter, auto = link.interactive, link.automation
            requested = inter is not None and link.requested is inter
        waiting = len(self.broker.pending(name))
        pod = inter.login_pod if inter is not None else None
        if inter is not None and inter.state == "open":
            interactive = "open"
        elif inter is not None and (inter.state == "connecting" or requested):
            interactive = "waiting_for_answer" if waiting else "connecting"
        else:
            interactive = "closed"
        if remote.automation is None:
            automation = "not_configured"
        elif auto is not None and auto.state == "open":
            automation = "open"
        elif auto is not None and auto.last_error:
            automation = "failed"
        else:
            automation = "idle"
        host = remote.host
        if interactive == "open":
            summary = "connected"
            since = format_local(inter.connected_since, self._tz) if inter.connected_since \
                else "now"
            how = (f"The workbench runs on {host} and uses its Slurm directly."
                   if remote.connection == "local"
                   else f"Connected through the portal {host} as {remote.username} since {since}."
                   if remote.connection == "portal"
                   else f"Connected to {host} as {remote.username} since {since}.")
            message = (f"{how} The workbench checks this target's jobs no more often than every "
                       f"{_duration(remote.poll_seconds)}.")
        elif interactive == "waiting_for_answer":
            summary = "waiting_for_you"
            message = (f"The login to {host} waits for your answer in the workbench window. "
                       "Jobs keep running on the host meanwhile.")
        elif interactive == "connecting" and pod is not None and pod.state == "waiting":
            summary, message = "waiting_for_capacity", pod.message(host)
        elif interactive == "connecting" and remote.connection == "portal":
            summary = "connecting"
            message = (f"Sign in to {host} in the browser window that opened. The window closes "
                       "by itself once you are signed in.")
        elif interactive == "connecting":
            summary, message = "connecting", f"Connecting to {host}."
        elif automation in ("idle", "open"):
            summary = "automation_only"
            message = (f"Your login to {host} is closed. The workbench submits and checks jobs "
                       f"without an actor label through the automation host "
                       f"{remote.automation.host}. Jobs with an actor label, such as jobs from "
                       "an agent, wait until you connect.")
        else:
            summary = "disconnected"
            message = self._closed_message(host, None)
            if automation == "failed":
                message += (f" The automation host {remote.automation.host} could not be "
                            f"reached: {auto.last_error}")
        return LinkSnapshot(
            target=name, interactive=interactive, automation=automation, summary=summary,
            message=message, connected_since=inter.connected_since if inter else None,
            last_error=link.last_error or (inter.last_error if inter else None),
            automation_error=auto.last_error if auto else None,
            last_checked_at=link.last_checked_at, next_check_at=link.next_check_at,
            facts=link.facts, waiting_prompts=waiting, automation_check=link.automation_check,
            login_pod=(None if pod is None or interactive == "open"
                       else "waiting" if summary == "waiting_for_capacity"
                       else pod.state if interactive == "closed" else None))

    def announce(self, name: str) -> None:
        """Tell the listeners that something about the target changed (for example its
        environment, remote/environment.py)."""
        self._announce(name)

    def _announce(self, name: str) -> None:
        for listener in list(self.listeners):
            try:
                listener(name)
            except Exception:
                log.exception("a connection listener failed")

    def close(self) -> None:
        """Close every session (jobs keep running on the hosts), and stop the loop when the
        hub made it."""
        with self._lock:
            links = list(self._links.items())
        for name, link in links:
            link.manual_close = True
            self.broker.cancel_target(name, "the workbench service is stopping")
            self._close_sessions(name, link)
        if self._owns_loop:
            self.loop.stop()
