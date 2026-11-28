"""qcw service ...: run, start, stop and install the background service."""

import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer

from ..service.audit import record_change
from ..service.autostart import (
    AutostartError,
    apply_plan,
    current_user,
    plan_install,
    plan_uninstall,
)
from ..service.home import APP_NAME, Home, resolve_home
from ..service.settings import SettingsStore
from . import common
from .client import ApiError, ServiceTimeout, ServiceUnavailable, wait_until_stopped
from .common import (
    EXIT_INPUT,
    EXIT_SERVICE,
    EXIT_TIMEOUT,
    ActorOption,
    JsonOption,
    api,
    emit,
    fail,
)
from .documents import document

# How long stop and restart wait for the service's process to end: the service waits up to
# 5 s for open responses and up to 60 s for a scheduler pass that is still talking to Docker
# (service/host.py, SHUTDOWN_GRACE_SECONDS and TICKER_JOIN_SECONDS).
STOP_WAIT_SECONDS = 75.0
# How long install waits for the managed service that autostart has just started.
MANAGED_START_SECONDS = 30.0
DEMO_KIND = "stub"

service_app = typer.Typer(no_args_is_help=True,
                          help="Run, start, stop and install the background service.")

DemoOption = Annotated[bool, typer.Option(
    "--demo", help="Also offer the stub demonstration target, which writes labelled stand-in "
                   "results without running a calculation, until the service stops")]


def _status_document(as_json: bool) -> dict:
    try:
        client = common.CLIENT_FACTORY(None, False)
    except ServiceUnavailable:
        return document("qcw.service.v1", running=False, service=None)
    status = api(as_json, lambda: client.get("/service"))
    return document("qcw.service.v1", running=True, service=status)


def _print_status(doc: dict) -> None:
    if not doc["running"]:
        typer.echo("the workbench service is not running")
        return
    s = doc["service"]
    typer.echo(f"the workbench service {s['version']} runs at {s['url']} (process {s['pid']})")
    if s["rebuilding_index"]:
        typer.echo("  rebuilding the job index after an unclean stop; job commands wait until "
                   "it ends")
    if not s["reconciled"]:
        typer.echo("  checking the jobs of the last run; until then they are shown as "
                   "unconfirmed")
    typer.echo(f"  {s['sleep']}")
    typer.echo(f"  {s['notifications']}")
    if s["storage_problem"]:
        typer.echo(f"  storage problem: {s['storage_problem']}")
    for target, reason in s["unavailable_targets"].items():
        typer.echo(f"  target {target} cannot be reached: {reason}")


@service_app.command("status", help="Show whether the service runs, where, and whether it keeps "
                     "the computer awake. Never starts the service. Example: qcw service status "
                     "--json")
def status(as_json: JsonOption = False) -> None:
    doc = _status_document(as_json)
    emit(doc, as_json, lambda: _print_status(doc))


def _start(as_json: bool, demo: bool) -> None:
    client = common.service(None, as_json, autostart=True, demo=demo)
    if demo:
        targets = api(as_json, lambda: client.get("/targets"))
        if not any(t["config"]["kind"] == DEMO_KIND for t in targets):
            fail("the workbench service already runs without the demonstration target; "
                 "restart it with: qcw service restart --demo", EXIT_INPUT, as_json)
    doc = document("qcw.service.v1", running=True,
                   service=api(as_json, lambda: client.get("/service")))
    emit(doc, as_json, lambda: _print_status(doc))


@service_app.command("start", help="Start the service in the background if it is not running, "
                     "and wait until it answers (at most 30 s). It does not wait for the jobs of "
                     "the last run to be checked, and it starts while Docker is not running; "
                     "jobs then wait, shown as target unavailable. Example: qcw service start "
                     "--demo")
def start(demo: DemoOption = False, as_json: JsonOption = False) -> None:
    _start(as_json, demo)


def stop_warning(client) -> str | None:
    """What a stop does to the service's queued, scheduled and running jobs, or None when it
    has none. When the jobs cannot be listed within PENDING_WAIT_SECONDS (the service may be
    rebuilding its index), it says so and what a stop does to each kind of job."""
    from .activity import (
        PENDING_WAIT_SECONDS,
        fetch_stop_pending,
        first_line,
        stop_effect,
        unknown_stop_effect,
    )

    previous = getattr(client, "deadline", None)
    client.deadline = time.monotonic() + PENDING_WAIT_SECONDS
    try:
        return stop_effect(fetch_stop_pending(client))
    except ServiceTimeout:
        return unknown_stop_effect(f"the service did not answer within "
                                   f"{PENDING_WAIT_SECONDS:g} s")
    except (ApiError, ServiceUnavailable) as exc:
        return unknown_stop_effect(first_line(str(exc)) or type(exc).__name__)
    finally:
        client.deadline = previous


def _stop(as_json: bool, *, warn: bool = True) -> bool:
    """Ask the service to stop and wait for its process to end. False when none was running.
    In text output with warn set, it first prints what the stop does to pending jobs; a caller
    that printed that already passes warn=False."""
    try:
        client = common.CLIENT_FACTORY(None, False)
    except ServiceUnavailable:
        return False
    if warn and not as_json and (effect := stop_warning(client)) is not None:
        typer.echo(effect)
    api(as_json, lambda: client.post("/service/stop"))
    if client.home is not None and not wait_until_stopped(client.home, STOP_WAIT_SECONDS):
        fail(f"the workbench service was asked to stop but still runs after "
             f"{STOP_WAIT_SECONDS:.0f} s; see {client.home.logs / 'service.log'}",
             EXIT_TIMEOUT, as_json)
    return True


@service_app.command("stop", help="Stop the service and wait for it to end. It first says how "
                     "many jobs are running, queued or scheduled. Running jobs continue in their "
                     "containers and are checked at the next start, and running jobs on "
                     "the demonstration target end with the service. Example: qcw service "
                     "stop")
def stop(as_json: JsonOption = False) -> None:
    was_running = _stop(as_json)
    doc = document("qcw.service.v1", running=False, service=None)
    emit(doc, as_json, lambda: typer.echo("the workbench service has stopped" if was_running
                                          else "the workbench service is not running"))


@service_app.command("restart", help="Stop the service, wait for it to end, and start it "
                     "again, for example after an upgrade. Example: qcw service restart")
def restart(demo: DemoOption = False, as_json: JsonOption = False) -> None:
    _stop(as_json)
    _start(as_json, demo)


def has_demo_target(client) -> bool:
    return any(t["config"]["kind"] == DEMO_KIND for t in client.get("/targets"))


def restart_in_background(client, as_json: bool):
    """The steps of qcw service restart, for qcw open, whose caller has already printed the
    pending-jobs warning: stop the running service, start it again in the background, with the
    demonstration target when the stopped one had it, and return a client for the new
    service."""
    demo = api(as_json, lambda: has_demo_target(client))
    _stop(as_json, warn=False)
    return common.service(None, as_json, autostart=True, demo=demo)


@service_app.command("run", help="Run the service in the foreground until it is stopped; "
                     "autostart uses this. Example: qcw service run")
def run(demo: DemoOption = False, as_json: JsonOption = False) -> None:
    from ..service.host import run_service

    code = run_service(resolve_home(), demo=demo)
    if as_json:
        typer.echo(json.dumps(document("qcw.service.v1", running=False, service=None)))
    raise typer.Exit(code)


@dataclass(frozen=True)
class Account:
    """Whom autostart runs the service as, and where that account keeps its files. Under sudo
    this is the account that ran sudo, never root."""

    user: str
    user_home: Path
    uid: int | None
    gid: int | None
    home: Home
    via_sudo: bool


def _platform() -> str:
    return sys.platform


def _geteuid() -> int | None:
    return os.geteuid() if hasattr(os, "geteuid") else None


def _getpwnam(name: str):
    import pwd

    return pwd.getpwnam(name)


def _user() -> str:
    return current_user()


def _data_folder_for(user_home: Path, platform: str) -> Home:
    """The data folder of another account (resolve_home's, for that account's home folder).
    QCW_HOME wins, as it does for resolve_home."""
    if os.environ.get("QCW_HOME"):
        return Home(Path(os.environ["QCW_HOME"]).expanduser())
    if platform == "darwin":
        return Home(user_home / "Library" / "Application Support" / APP_NAME)
    return Home(user_home / ".local" / "share" / APP_NAME)


def _account(mode: str, as_json: bool) -> Account:
    if _geteuid() != 0:
        return Account(_user(), Path.home(), _geteuid(), None, resolve_home(), False)
    sudo_user = os.environ.get("SUDO_USER")
    if not sudo_user or sudo_user == "root":
        fail("the workbench service must not run as root; run qcw service install from your "
             "own account (with sudo for --at-boot)", EXIT_INPUT, as_json)
    if mode == "login":
        fail("run qcw service install without sudo: starting at login installs for your own "
             "account and needs no administrator rights", EXIT_INPUT, as_json)
    try:
        entry = _getpwnam(sudo_user)
    except KeyError:
        fail(f"SUDO_USER is {sudo_user!r}, which names no account on this computer; run sudo "
             "qcw service install --at-boot from your own account", EXIT_INPUT, as_json)
    user_home = Path(entry.pw_dir)
    return Account(sudo_user, user_home, entry.pw_uid, entry.pw_gid,
                   _data_folder_for(user_home, _platform()), True)


def _written_by_install(home: Home) -> list[Path]:
    return [home.root, home.logs, home.settings, home.settings.with_name("settings.json.lock"),
            home.changes]


def _refuse_links(account: Account, as_json: bool) -> None:
    """Under sudo, refuse to write through a symbolic link in the researcher's data folder:
    root would otherwise write or change the ownership of whatever the link names."""
    if not account.via_sudo:
        return
    for path in _written_by_install(account.home):
        if path.is_symlink():
            fail(f"{path} is a symbolic link; as root, qcw service install does not write "
                 "through it. Replace it with a real file or folder and run the command again",
                 EXIT_INPUT, as_json)


def _give_back(account: Account) -> None:
    """Under sudo, hand the files this command created in the data folder back to the account
    that ran sudo, so the service never meets a root-owned settings file. A symbolic link is
    never followed."""
    if not account.via_sudo:
        return
    for path in _written_by_install(account.home):
        if path.exists() and not path.is_symlink():
            os.chown(path, account.uid, account.gid, follow_symlinks=False)


def _running_client(home: Home, wait_seconds: float = 0.0):
    """A client for this data folder's running service, or None. With wait_seconds, wait that
    long for a service that is starting, such as one that autostart has just started."""
    from .client import connect

    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            return connect(home, None, autostart=False)
        except ServiceUnavailable:
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.25)


def _stop_running(home: Home, as_json: bool) -> bool:
    """Stop a service that a command started, so the managed one can take the data folder.
    True when one was stopped."""
    client = _running_client(home)
    if client is None:
        return False
    api(as_json, lambda: client.post("/service/stop"))
    if not wait_until_stopped(home, STOP_WAIT_SECONDS):
        fail(f"the running workbench service did not stop within {STOP_WAIT_SECONDS:.0f} s, "
             "so autostart was not changed; see " + str(home.logs / "service.log"),
             EXIT_TIMEOUT, as_json)
    return True


def _record_start_mode(account: Account, mode: str, actor: str | None, as_json: bool,
                       wait_seconds: float) -> None:
    """Record the start mode. A running service records it through the API, which logs the
    change; otherwise this command writes the settings and the change-log entry itself."""
    client = _running_client(account.home, wait_seconds)
    if client is not None:
        client.actor = actor
        api(as_json, lambda: client.patch("/settings", {"start_mode": mode}))
        return
    _refuse_links(account, as_json)
    account.home.ensure()
    SettingsStore(account.home.settings).update(start_mode=mode)
    record_change(account.home.changes, route="cli", actor=actor, kind="settings",
                  data={"start_mode": mode})
    _give_back(account)


@service_app.command("install", help="Start the service automatically. By default it starts "
                     "when you log in (Windows registry Run value, macOS LaunchAgent, Linux "
                     "systemd user unit), which needs no administrator rights. --at-boot starts "
                     "it when the computer starts, without a login, for machines that must "
                     "resume after an unattended reboot; it needs administrator rights (sudo on "
                     "macOS and Linux, which installs for the account that ran sudo), and on "
                     "Windows and macOS Docker Desktop still starts only at login, so jobs wait "
                     "until someone logs in. A service that a command started is stopped and "
                     "the managed one takes over. Example: qcw service install")
def install(at_boot: Annotated[bool, typer.Option("--at-boot", help="Start at boot as you "
            "(Windows scheduled task, macOS LaunchDaemon, Linux systemd system unit); needs "
            "administrator rights")] = False,
            actor: ActorOption = None, as_json: JsonOption = False) -> None:
    mode = "boot" if at_boot else "login"
    account = _account(mode, as_json)
    _refuse_links(account, as_json)  # before anything changes
    try:
        plan = plan_install(_platform(), python=Path(sys.executable), home=account.home,
                            user_home=account.user_home, uid=account.uid, user=account.user,
                            mode=mode)
        if plan.starts_now:
            _stop_running(account.home, as_json)
        apply_plan(plan)
    except AutostartError as exc:
        fail(str(exc), EXIT_SERVICE, as_json)
    _record_start_mode(account, mode, actor, as_json,
                       wait_seconds=MANAGED_START_SECONDS if plan.starts_now else 0.0)
    doc = document("qcw.autostart.v1", platform=plan.platform, action="install", mode=mode,
                   installed=True, description=plan.description)
    emit(doc, as_json, lambda: typer.echo(plan.description))


@service_app.command("uninstall", help="Stop starting the service automatically. Give "
                     "--at-boot to remove the boot mode, which needs administrator rights. "
                     "Example: qcw service uninstall")
def uninstall(at_boot: Annotated[bool, typer.Option("--at-boot", help="Remove the boot "
              "mode")] = False,
              actor: ActorOption = None, as_json: JsonOption = False) -> None:
    mode = "boot" if at_boot else "login"
    account = _account(mode, as_json)
    _refuse_links(account, as_json)  # before anything changes
    try:
        plan = plan_uninstall(_platform(), home=account.home, user_home=account.user_home,
                              uid=account.uid, mode=mode)
        apply_plan(plan)
    except AutostartError as exc:
        fail(str(exc), EXIT_SERVICE, as_json)
    _record_start_mode(account, "none", actor, as_json, wait_seconds=0.0)
    doc = document("qcw.autostart.v1", platform=plan.platform, action="uninstall", mode=mode,
                   installed=False, description=plan.description)
    emit(doc, as_json, lambda: typer.echo(plan.description))


def register(app: typer.Typer) -> None:
    app.add_typer(service_app, name="service")
