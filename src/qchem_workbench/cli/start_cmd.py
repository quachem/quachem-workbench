"""qcw start: the researcher's everyday way into the workbench.

It runs the service in the foreground of the researcher's terminal through run_service, the
code that qcw service run and autostart use. Once the service answers, it opens the browser
signed in, as qcw open does, and prints a line for each job and target change from the
service's event stream (cli/activity.py). Ctrl+C stops the service, after a warning when jobs
are pending (activity.StopGuard).

When a service already runs for this data folder, qcw start opens the browser and follows that
service's activity instead of starting a second one, and Ctrl+C then only stops following. If
that service runs code from another folder than this command line (cli/stale.py), qcw start
says so, prints what a stop would do to the pending jobs, and offers to restart it; a restart
stops the running service and runs this install's service in this terminal.

In a source checkout, qcw start first rebuilds an interface bundle that is older than its source
(cli/interface_build.py), so a pull or a branch change never leaves the browser on an old interface.

The service's console children (docker and the other commands it runs) start with
hidden_window_options (core/processes.py) as they do under autostart, so each gets a console
with no window: no window opens, and a Ctrl+C in this terminal never reaches a docker command
that is still running.
"""

import logging
import logging.handlers
import signal
import threading
import time
from typing import Annotated

import typer

from ..service.home import Home, resolve_home
from ..service.host import EXIT_ALREADY_RUNNING, run_service
from .activity import (
    PENDING_WAIT_SECONDS,
    Pending,
    StopGuard,
    fetch_stop_pending,
    first_line,
    follow_activity,
    log,
    service_line,
)
from .activity import _now as now
from .admin_cmds import NO_BROWSER, open_in_browser, signed_in_url
from .client import (
    ApiError,
    ServiceClient,
    ServiceUnavailable,
    _answering,
    connect,
    service_running,
)
from .common import EXIT_SERVICE, fail
from .interface_build import ensure_current, serves_checkout_bundle
from .service_cmds import DemoOption, _stop, has_demo_target, stop_warning
from .stale import offer_restart

# How long qcw start waits for a service that holds the data folder but does not answer yet,
# such as one that autostart has just started.
ANSWER_WAIT_SECONDS = 30.0
ACTIVITY_LOG = "activity.log"


def echo(line: str) -> None:
    typer.echo(line)


def _log_to(home: Home) -> logging.Handler:
    """Write the full detail of anything qcw start reports in one line to logs/activity.log.
    The file is its own, so this process never shares the service's rotating service.log with
    a service in another process. The caller removes the handler when the command ends."""
    home.ensure()
    handler = logging.handlers.RotatingFileHandler(home.logs / ACTIVITY_LOG, maxBytes=2**20,
                                                   backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    return handler


def running_client(home: Home) -> ServiceClient | None:
    """A client for this data folder's running service, or None when none runs. A service that
    holds the data folder but does not answer yet is waited for, up to ANSWER_WAIT_SECONDS.
    Raises ServiceUnavailable for a service of another version or one that never answers."""
    deadline = time.monotonic() + ANSWER_WAIT_SECONDS
    while True:
        if _answering(home) is not None:
            return connect(home, None, autostart=False)
        if not service_running(home):
            return None
        if time.monotonic() >= deadline:
            raise ServiceUnavailable(
                f"a workbench service holds the data folder {home.root} but has not answered "
                f"for {ANSWER_WAIT_SECONDS:.0f} s; see {home.logs / 'service.log'}")
        time.sleep(0.25)


def wait_for_service(home: Home, stopping: threading.Event) -> ServiceClient | None:
    """A client once the service this process runs answers, or None if it stops first."""
    while not stopping.is_set():
        if _answering(home) is not None:
            try:
                return connect(home, None, autostart=False)
            except ServiceUnavailable:
                pass
        stopping.wait(0.1)
    return None


def fetch_pending(client: ServiceClient) -> Pending:
    """The service's queued, scheduled and running jobs. It waits at most PENDING_WAIT_SECONDS
    for a service that answers not ready, such as one that rebuilds its index."""
    client.deadline = time.monotonic() + PENDING_WAIT_SECONDS
    try:
        return fetch_stop_pending(client)
    finally:
        client.deadline = None


def _open_browser(client: ServiceClient, no_browser: bool) -> None:
    if no_browser:
        return
    try:
        url = signed_in_url(client)
    except (ApiError, ServiceUnavailable) as exc:
        log.warning("the browser could not be signed in: %s", exc)
        echo(f"the browser could not be signed in ({first_line(str(exc))}); run qcw open")
        return
    if open_in_browser(url):
        echo("opened the workbench window in the browser")
    else:
        echo(NO_BROWSER)


def _attach(client: ServiceClient, no_browser: bool, demo: bool) -> None:
    url = client.get("/service")["url"]
    echo(f"the workbench service is already running at {url}, so this command follows its "
         "activity. Ctrl+C stops following and leaves the service running.")
    if demo and not has_demo_target(client):
        echo("this service runs without the demonstration target; to add it, stop the service "
             "with qcw service stop and run qcw start --demo")
    _open_browser(client, no_browser)
    try:
        follow_activity(client, echo, announce_stop=True)
    except KeyboardInterrupt:
        echo(f"stopped following; the workbench service keeps running at {url}")


def _foreground(home: Home, no_browser: bool, demo: bool) -> int:
    echo(f"starting the workbench service in this terminal for the data folder {home.root}; "
         "Ctrl+C stops it")
    stopping = threading.Event()

    # The Ctrl+C check and the stop each connect afresh, so a slow answer never holds up the
    # follower's own requests.
    def stop() -> None:
        stopping.set()  # the follower closes its stream, so the stop need not wait for it
        try:
            connect(home, None, autostart=False).post("/service/stop")
        except Exception:
            # The same stop as Ctrl+C without the guard: the service's own handler.
            log.exception("POST /service/stop failed; stopping through the Ctrl+C handler")
            signal.raise_signal(signal.SIGINT)

    guard = StopGuard(lambda: fetch_pending(connect(home, None, autostart=False)), stop, echo)

    def activity() -> None:
        try:
            client = wait_for_service(home, stopping)
            if client is None:
                return
            guard.armed = True
            url = client.get("/service")["url"]
            echo(service_line(f"the workbench service is running at {url}", now=now()))
            _open_browser(client, no_browser)
            echo(f"job activity follows; full error details are written to "
                 f"{home.logs / ACTIVITY_LOG}")
            follow_activity(client, echo, stop=stopping, announce_stop=False)
        except Exception as exc:
            log.exception("following the service's activity failed")
            echo(service_line(f"the activity can no longer be shown ({type(exc).__name__}: "
                              f"{first_line(str(exc))}); the service keeps running",
                              now=now()))

    follower = threading.Thread(target=activity, daemon=True, name="qcw-activity")
    follower.start()
    try:
        code = run_service(home, demo=demo, on_interrupt=guard.on_sigint)
    finally:
        stopping.set()
        follower.join(timeout=5)
    if code == 0:
        echo(service_line("the workbench service has stopped", now=now()))
    return code


def stop_stale_service() -> None:
    """Stop the running service the way qcw service stop does. The caller has printed the
    pending-jobs warning already."""
    _stop(False, warn=False)


def _stop_if_stale(client: ServiceClient, restart_if_stale: bool) -> bool | None:
    """None when the running service stays. When it ran other code and was stopped, so that
    this command starts this install's service, whether it had the demonstration target.
    The folders are compared first, so a service that rebuilds its index (and answers its
    other routes with 503) is still checked."""
    try:
        service = client.get("/service")
    except (ApiError, ServiceUnavailable) as exc:
        log.warning("the running service's code folder could not be read: %s", exc)
        return None
    had_demo: list[bool] = []

    def restart() -> None:
        try:
            had_demo.append(has_demo_target(client))
        except (ApiError, ServiceUnavailable) as exc:
            log.warning("the running service's targets could not be read: %s", exc)
            had_demo.append(False)
        stop_stale_service()

    if not offer_restart(service, echo, restart, warning=lambda: stop_warning(client),
                         assume_yes=restart_if_stale):
        return None
    return had_demo[0]


def start(no_browser: Annotated[bool, typer.Option(
              "--no-browser", help="Do not open the browser; open it later with qcw open")
          ] = False,
          demo: DemoOption = False,
          restart_if_stale: Annotated[bool, typer.Option(
              "--restart-if-stale", help="Restart a running service whose code comes from "
              "a folder other than this command line's, without asking, for scripts")
          ] = False) -> None:
    home = resolve_home()
    handler = _log_to(home)
    try:
        _start(home, no_browser, demo, restart_if_stale)
    finally:
        log.removeHandler(handler)
        handler.close()


def _start(home: Home, no_browser: bool, demo: bool, restart_if_stale: bool = False) -> None:
    try:
        client = running_client(home)
    except ServiceUnavailable as exc:
        fail(str(exc), EXIT_SERVICE, False)
    if client is not None and (had_demo := _stop_if_stale(client, restart_if_stale)) is not None:
        demo, client = demo or had_demo, None
    if client is not None:
        _attach(client, no_browser, demo)
        return
    if serves_checkout_bundle() and (problem := ensure_current(echo)) is not None:
        fail(f"the workbench cannot show the current interface: {problem}", EXIT_SERVICE, False)
    code = _foreground(home, no_browser, demo)
    if code == EXIT_ALREADY_RUNNING:  # another service took the data folder meanwhile
        try:
            client = running_client(home)
        except ServiceUnavailable as exc:
            fail(str(exc), EXIT_SERVICE, False)
        if client is not None:
            _attach(client, no_browser, demo)
            return
    raise typer.Exit(code)


def register(app: typer.Typer) -> None:
    app.command("start", help="Start the workbench in this terminal: run the service here, open "
                "the browser signed in, and print each job's activity as it happens (submitted, "
                "started, finished, failed, cancelled, waiting for approval, approved or "
                "rejected) and each target connecting or dropping. Ctrl+C stops the service; "
                "running jobs continue in their containers and are checked at the next start, "
                "running jobs on the demonstration target end with the service, and queued and "
                "scheduled jobs wait until then, so when any are pending it says "
                "so and a second Ctrl+C within 5 s stops it. If a service already runs for this "
                "data folder, it follows that one, and Ctrl+C only stops following; when that "
                "service runs code from another folder, it offers to restart it when a person "
                "at a console runs it, and otherwise prints the restart commands. This "
                "command is for people; agents and scripts use qcw service start and the --json "
                "commands. Example: qcw start")(start)
