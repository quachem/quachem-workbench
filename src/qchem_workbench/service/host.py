"""The background service (spec section 4, component service).

One process hosts the job manager, a scheduler thread and the HTTP API. It runs without the
browser open. Engine containers run detached from it, so stopping the service never stops a
job; the next start reconciles every job before showing it as current.

Start-up order (run_service): take the data folder's lock, build the service (choose the port,
sweep stale sign-in files), open the listening socket, start the scheduler thread, write
service.json, and serve the API. When the last run did not stop cleanly, the scheduler thread
first rebuilds the search index, and until it ends the API answers only /health, /service and
/service/stop, with 503 not_ready for the rest. It then reconciles every unfinished job before
its first pass, while the API already answers: reconciliation can wait on Docker for each job
that was being submitted, and until it finishes the API shows those jobs as unconfirmed, with
the time they were last confirmed.
Stopping reverses it: the API stops, the scheduler thread ends, the sleep request is released,
the index is marked clean and service.json is removed.
"""

import contextlib
import json
import logging
import logging.handlers
import os
import signal
import socket
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex

import uvicorn
from uvicorn.server import HANDLED_SIGNALS

from .. import __version__
from ..api.app import create_app, publish_jobs, start_target_events
from ..api.context import ApiContext, ServiceInfo
from ..api.events import EventBus
from ..chem.pubchem import PubChemClient
from ..jobs.manager import JobManager
from ..jobs.targets import TargetConfig, build_executors, load_targets, save_targets
from ..remote.cluster_setup import ClusterSetupService
from ..remote.environment import EnvironmentService
from ..remote.hub import ConnectionHub
from ..remote.images import ImageProvisioner
from ..remote.services import RemoteServices
from ..storage.files import replace_text
from ..storage.folders import FolderStorage
from .auth import Credentials
from .home import Home
from .lock import InstanceLock
from .policy import load_policy
from .settings import SettingsStore, SettingsUnusable
from .signin import SignInFiles, default_signin_folder

log = logging.getLogger("qchem_workbench.service")
EXIT_FAILED = 1
EXIT_ALREADY_RUNNING = 3
# How long a stop waits for open responses, such as a browser's live-update stream, before it
# closes them.
SHUTDOWN_GRACE_SECONDS = 5
# How long a stop waits for a scheduler pass that is still talking to Docker.
TICKER_JOIN_SECONDS = 60
PROBER_JOIN_SECONDS = 5  # a check still waiting on Docker is a daemon thread and ends with us
# How long a starting service tries for the data folder's lock before it reports that another
# service holds it.
LOCK_RETRY_SECONDS = 2.0
SHARING_RETRIES = 20
SHARING_RETRY_SECONDS = 0.05
# Windows refuses to open, replace or delete a file while another process has it open.
RETRY_SHARING = os.name == "nt"


def _default_inhibitor():
    from .inhibit import make_inhibitor

    return make_inhibitor()


def _default_notifier(settings: SettingsStore):
    from .notify import Notifier

    return Notifier(settings)


def _bind(port: int) -> socket.socket:
    """A socket bound to 127.0.0.1:port that no other program can share. On Windows,
    SO_EXCLUSIVEADDRUSE stops another program from binding the same port (Microsoft Learn,
    "Using SO_REUSEADDR and SO_EXCLUSIVEADDRUSE"). On Linux and macOS, SO_REUSEADDR lets a
    restarted service take back its port while closed connections wait in TIME_WAIT, and still
    refuses a port that another socket listens on."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
    except OSError:
        sock.close()
        raise
    return sock


def _port_free(port: int) -> bool:
    try:
        _bind(port).close()
    except OSError:
        return False
    return True


def _free_port() -> int:
    with _bind(0) as s:
        return s.getsockname()[1]


def route_rdkit_log() -> None:
    """Send RDKit's messages (parse errors, sanitisation warnings) to Python's logging, where
    they reach the service log with the request that caused them, and never the terminal of
    qcw start. The interface shows the researcher the plain explanation (chem/smiles_help.py)."""
    from rdkit import RDLogger, rdBase

    rdBase.LogToPythonLogger()
    RDLogger.logger().setLevel(RDLogger.INFO)
    # LogToPythonLogger adds its own handler that writes to stderr; remove it, so that only the
    # handlers the caller adds (the service log's file) receive the messages.
    rdkit_logger = logging.getLogger("rdkit")
    for handler in list(rdkit_logger.handlers):
        if (isinstance(handler, logging.StreamHandler)
                and not isinstance(handler, logging.FileHandler)):
            rdkit_logger.removeHandler(handler)
    # With no handler and no propagation Python prints each record on stderr (logging's last
    # resort), so the messages propagate to the logging root, where a handler always exists
    # while the service runs (the service log's, added in _configure_logging).
    rdkit_logger.propagate = True


def _configure_logging(home: Home) -> logging.Handler:
    handler = logging.handlers.RotatingFileHandler(home.logs / "service.log",
                                                   maxBytes=5 * 2**20, backupCount=3,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger("qchem_workbench")
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    # uvicorn's own warnings and errors go to the same file. Without a handler, Python prints
    # them, with any traceback, on the terminal that runs the service (qcw start).
    logging.getLogger("uvicorn").addHandler(handler)
    # RDKit's messages, once routed to logging, go to the same file and not to the terminal.
    route_rdkit_log()
    logging.getLogger("rdkit").addHandler(handler)
    return handler


def _lookup_allowed(settings_store: SettingsStore) -> bool:
    """Whether the researcher has name lookup on. Settings that cannot be read count as on only
    when the file is missing; an unreadable file raises, so no name is sent on a guess."""
    return settings_store.load().name_lookup


def build_service(home: Home, *, executors=None, inhibitor=None, notifier=None,
                  tick_seconds: float = 5.0, signin_folder: Path | None = None,
                  demo: bool = False) -> ApiContext:
    """The service's parts, connected. With demo=True the stub demonstration target is offered
    for this run (jobs/targets.py, load_targets)."""
    home.ensure()
    settings_store = SettingsStore(home.settings)
    try:
        settings = settings_store.load()
    except SettingsUnusable:
        # An unusable file must not keep autostart from starting the service: move it aside,
        # log why with the traceback, and start from the defaults.
        settings, moved = settings_store.load_or_recover()
        log.exception("the settings file %s was unusable; it was moved to %s and the service "
                      "starts from the default settings", home.settings, moved)
    storage = FolderStorage(home.index, home.registry)
    # After an unclean stop the index is rebuilt on the scheduler thread (rebuild_if_needed),
    # because a rebuild takes about 15 s per 1000 jobs on Windows and the service must answer
    # /health within the command line's 30-second start wait.
    rebuild = not storage.index_clean()
    if rebuild and not storage.registered_projects():
        storage.rebuild_index()  # nothing to read: a new data folder
        rebuild = False
    if not rebuild:
        storage.mark_clean(False)
    targets = load_targets(home.targets, demo=demo)
    # The hub holds every SSH session (remote/hub.py). Its loop thread starts only when a
    # remote target is first used.
    hub = ConnectionHub(home.root / "remote")
    if executors is None:
        executors = build_executors(targets, settings.engine_image, hub=hub,
                                    bundle_dir_of=storage.bundle_dir)
    else:
        for config in targets.values():  # executors given by a test: the hub still knows them
            if config.remote is not None:
                hub.set_config(config)
    def reference_folder() -> Path:
        """Where the "NMR references" project is created: the researcher's projects folder."""
        from ..jobs.references import REFERENCE_FOLDER_NAME
        from .home import default_projects_root

        root = settings_store.load().projects_root
        return (Path(root) if root else default_projects_root()) / REFERENCE_FOLDER_NAME

    manager = JobManager(storage, executors, targets, tick_seconds=tick_seconds,
                         reference_folder=reference_folder)
    port = settings.port
    if port == 0 or not _port_free(port):
        if port:
            log.warning("port %s is in use by another program; moving to a new port", port)
        port = _free_port()
        settings_store.update(port=port)
    info = ServiceInfo(version=__version__, pid=os.getpid(), port=port,
                       started_at=datetime.now(UTC))
    notifier = notifier if notifier is not None else _default_notifier(settings_store)
    ctx = ApiContext(home=home, storage=storage, manager=manager, settings=settings_store,
                     credentials=Credentials(home.token), bus=EventBus(epoch=token_hex(4)),
                     info=info, inhibitor=inhibitor if inhibitor is not None
                     else _default_inhibitor(), notifier=notifier,
                     rebuilding_index=rebuild,
                     pubchem=PubChemClient(
                         home.root / "pubchem-cache.json",
                         allowed=lambda: _lookup_allowed(settings_store)),
                     sign_in_files=SignInFiles(signin_folder or default_signin_folder(home.root),
                                               port=port))
    ctx.sign_in_files.remove_all()  # files of codes from an earlier run
    ctx.policy, ctx.policy_problem = load_policy()
    if ctx.policy_problem is not None:
        log.error("%s; the workbench applies every restriction the policy file can make",
                  ctx.policy_problem)
    manager.script_rules = ctx.script_rules
    publish_jobs(ctx)
    manager.notice_listeners.append(notifier.send)

    def image_loaded(name: str, reference: str) -> None:
        # A Docker workstation loaded the image: record it as the target's image.
        with ctx.targets_lock:
            config = ctx.manager.targets.get(name)
            if config is None or config.remote is None:
                return
            updated = TargetConfig.model_validate({
                **config.model_dump(), "remote": {**config.remote.model_dump(),
                                                  "image": reference}})
            saved = load_targets(home.targets)
            ctx.manager.set_target(updated)
            if name in saved:
                save_targets(home.targets, {**saved, name: updated})
            hub.set_config(updated)

    def environment_set_up(name: str, plan) -> None:
        # The setup chose the modules and made ~/quachem/env: record them as the target's.
        with ctx.targets_lock:
            config = ctx.manager.targets.get(name)
            if config is None or config.remote is None:
                return
            updated = TargetConfig.model_validate({
                **config.model_dump(), "remote": {**config.remote.model_dump(),
                                                  "modules": list(plan.modules),
                                                  "environment": None,
                                                  "environment_kind": "venv"}})
            saved = load_targets(home.targets)
            ctx.manager.set_target(updated)
            if name in saved:
                save_targets(home.targets, {**saved, name: updated})
            hub.set_config(updated)

    environments = EnvironmentService(hub, on_setup=environment_set_up)
    ctx.remote = RemoteServices(hub=hub, images=ImageProvisioner(hub, on_ready=image_loaded),
                                environments=environments,
                                setups=ClusterSetupService(hub, environments))
    start_target_events(ctx)
    # A build recorded as running when the last service stopped is followed again.
    ctx.remote.images.resume()
    return ctx


def close_remote(ctx: ApiContext) -> None:
    """Stop the target events and close every SSH session; jobs keep running on the hosts."""
    if ctx.target_events is not None:
        ctx.target_events.stop()
    if ctx.remote is not None:
        ctx.remote.hub.close()


def index_trusted(ctx: ApiContext, ticker: threading.Thread | None) -> bool:
    """Whether a stop may mark the index clean: no scheduler pass can still write to it, the
    start-up rebuild ran and succeeded, and no index write has failed since (index_stale)."""
    return ((ticker is None or not ticker.is_alive()) and not ctx.rebuilding_index
            and not ctx.rebuild_failed and not ctx.storage.index_stale)


def rebuild_if_needed(ctx: ApiContext) -> None:
    """Rebuild the search index when the last run did not stop cleanly, then let the API answer
    every route. The scheduler thread runs this before it reconciles."""
    if not ctx.rebuilding_index:
        return
    started = time.monotonic()
    try:
        try:
            report = ctx.storage.rebuild_index()
        except BaseException:
            ctx.rebuild_failed = True
            raise
        ctx.startup_report = report
        log.info("rebuilt the search index in %.1f s: %s projects, %s jobs, %s problems",
                 time.monotonic() - started, report.projects, report.jobs,
                 len(report.problems))
    finally:
        ctx.storage.mark_clean(False)  # in use until a clean stop
        ctx.rebuilding_index = False


class Ticker(threading.Thread):
    """The scheduler thread: run `prepare` (the index rebuild), reconcile once unless that is
    already done, then one pass per interval."""

    def __init__(self, manager, inhibitor, interval: float, prepare=None):
        super().__init__(daemon=True, name="qcw-scheduler")
        self.manager, self.inhibitor, self.interval = manager, inhibitor, interval
        self.prepare = prepare
        self._stopping = threading.Event()

    def run(self) -> None:
        if self.prepare is not None:
            try:
                self.prepare()
            except Exception:
                log.exception("the search index could not be rebuilt; a query rebuilds it")
            if self._stopping.is_set():
                return  # a stop came during the rebuild: reconcile at the next start
        if not getattr(self.manager, "reconciled", False):
            try:
                self.manager.reconcile_at_startup()
            except Exception:
                log.exception("start-up reconciliation failed; the scheduler continues")
        while True:
            try:
                self.inhibitor.set_active(self.manager.active(),
                                          "workbench jobs are queued or running")
            except Exception:
                log.exception("the sleep request could not be updated")
            if self._stopping.wait(self.interval):
                return
            try:
                self.manager.tick()
            except Exception:
                log.exception("a scheduler pass failed; the next pass retries")

    def stop(self) -> None:
        self._stopping.set()


class Prober:
    """The target-check thread: it runs each check that GET /targets requests as soon as it is
    asked for, so the connection display never waits behind a scheduler pass that is busy
    starting a job (the first `docker run` of the engine image after Docker Desktop starts can
    take minutes) or reconciling at start-up. A check reads the targets and writes nothing to
    storage, so a stop need not wait for it."""

    def __init__(self, manager):
        self._stopping = threading.Event()
        self.thread = threading.Thread(
            target=manager.serve_probe_requests, args=(self._stopping,),
            kwargs={"wait_seconds": 0.5}, daemon=True, name="qcw-target-checks")

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self._stopping.set()

    def join(self, timeout: float | None = None) -> None:
        self.thread.join(timeout)


class _Server(uvicorn.Server):
    """uvicorn's server, except that a stop signal is not raised again once the server has
    stopped. uvicorn raises it again so the process ends the way the signal asks, which for
    SIGTERM ends the process before run_service can mark the index clean and remove
    service.json.

    With on_interrupt, Ctrl+C (SIGINT) goes to that function first: when it returns True it has
    taken the Ctrl+C over and the server keeps running, and when it returns False the server
    stops as it does without it. qcw start uses this to warn about pending jobs before it stops
    the service (cli/activity.py, StopGuard). The function runs in the signal handler on the
    main thread, so it must return at once."""

    def __init__(self, config: uvicorn.Config,
                 on_interrupt: Callable[[], bool] | None = None):
        super().__init__(config)
        self.on_interrupt = on_interrupt

    def handle_exit(self, sig: int, frame) -> None:
        if sig == signal.SIGINT and self.on_interrupt is not None and self.on_interrupt():
            return
        super().handle_exit(sig, frame)

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        if threading.current_thread() is not threading.main_thread():
            yield  # signals reach only the main thread; a test runs the service in another
            return
        original = {sig: signal.signal(sig, self.handle_exit) for sig in HANDLED_SIGNALS}
        try:
            yield
        finally:
            for sig, handler in original.items():
                signal.signal(sig, handler)


def _sharing_retry[T](action: Callable[[], T]) -> T:
    """Run a file action again while Windows refuses it because another process has the file
    open, which a command reading service.json or a virus scanner checking the new file does for
    a moment. After about a second the error is raised."""
    for _ in range(SHARING_RETRIES):
        try:
            return action()
        except PermissionError:
            if not RETRY_SHARING:
                raise
            time.sleep(SHARING_RETRY_SECONDS)
    return action()


def write_service_file(home: Home, info: ServiceInfo) -> None:
    text = json.dumps({
        "schema_version": 1, "url": info.url, "port": info.port, "pid": info.pid,
        "version": info.version, "instance": info.instance, "code_dir": info.code_dir,
        "started_at": info.started_at.isoformat()}, indent=2)
    _sharing_retry(lambda: replace_text(home.service_file, text))


def read_service_file(home: Home) -> dict | None:
    try:
        return json.loads(_sharing_retry(
            lambda: home.service_file.read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        return None


def _remove_service_file(home: Home) -> None:
    try:
        _sharing_retry(lambda: home.service_file.unlink(missing_ok=True))
    except OSError as exc:
        # Commands check /health before they trust the file, so a leftover file only costs them
        # one failed connection.
        log.error("could not remove %s: %s", home.service_file, exc)


def _acquire(lock: InstanceLock, seconds: float = LOCK_RETRY_SECONDS) -> bool:
    """Take the data folder's lock, trying again for a moment: a command checks whether a
    service runs by taking the lock for an instant (cli/client.py, service_running)."""
    deadline = time.monotonic() + seconds
    while not lock.acquire():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def run_service(home: Home, *, on_interrupt: Callable[[], bool] | None = None,
                **build_options) -> int:
    """Run the service in the foreground until POST /service/stop or a stop signal. Returns 0
    after a clean stop, 3 when another service holds this data folder's lock, and 1 when the
    chosen port was taken between choosing it and listening on it. on_interrupt sees each
    Ctrl+C first (_Server)."""
    home.ensure()
    lock = InstanceLock(home.lock)
    if not _acquire(lock):
        print(f"qcw: a workbench service already runs for {home.root}")
        return EXIT_ALREADY_RUNNING
    # A service.json left by a run that did not stop cleanly names an old port and instance.
    # It goes before anything else, so while the lock is held the file is this run's or absent.
    _remove_service_file(home)
    handler = _configure_logging(home)
    try:
        ctx = build_service(home, **build_options)
        listener: socket.socket | None = None
        ticker: Ticker | None = None
        prober: Prober | None = None
        try:
            try:
                listener = _bind(ctx.info.port)
                listener.listen(128)
            except OSError as exc:
                log.error("could not listen on port %s: %s", ctx.info.port, exc)
                print(f"qcw: port {ctx.info.port} was taken by another program while the "
                      f"service started ({exc}); start the service again to choose a new port")
                return EXIT_FAILED
            config = uvicorn.Config(create_app(ctx), host="127.0.0.1", port=ctx.info.port,
                                    log_config=None, access_log=False, lifespan="off",
                                    timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS)
            server = _Server(config, on_interrupt=on_interrupt)
            ctx.shutdown = lambda: setattr(server, "should_exit", True)
            # The scheduler thread reconciles every unfinished job before it starts new ones; a
            # failure is logged, and the first scheduler pass tries again.
            ticker = Ticker(ctx.manager, ctx.inhibitor, ctx.manager.tick_seconds,
                            prepare=lambda: rebuild_if_needed(ctx))
            ticker.start()
            prober = Prober(ctx.manager)
            prober.start()
            write_service_file(home, ctx.info)
            log.info("service %s listening on %s", __version__, ctx.info.url)
            server.run(sockets=[listener])
        finally:
            if prober is not None:
                prober.stop()
            if ticker is not None:
                ticker.stop()
                ticker.join(timeout=TICKER_JOIN_SECONDS)
            if prober is not None:
                prober.join(timeout=PROBER_JOIN_SECONDS)
            if listener is not None:
                listener.close()
            try:
                close_remote(ctx)
            except Exception:
                log.exception("closing the SSH sessions failed; jobs keep running on the hosts")
            ctx.inhibitor.release()
            close = getattr(ctx.notifier, "close", None)
            if close is not None:
                close()
            # The index is clean only when no scheduler pass can still write to it; a pass that
            # outlived the join leaves the index marked unclean, so the next start rebuilds it.
            if index_trusted(ctx, ticker):
                ctx.storage.mark_clean(True)
            else:
                log.warning("the search index is not known to be complete (a scheduler pass "
                            "or the start-up rebuild did not finish, or an index write "
                            "failed), so it is rebuilt at the next start")
            ctx.storage.close()
            _remove_service_file(home)
            log.info("service stopped")
    finally:
        logging.getLogger("qchem_workbench").removeHandler(handler)
        logging.getLogger("uvicorn").removeHandler(handler)
        handler.close()
        lock.release()
    return 0
