"""The command line's client for the workbench service.

connect() reads the service's address from service.json and its token from the token file in
the data folder, starts the service when it is not running, and refuses a service of another
version. It waits only for GET /health, which the service answers before start-up
reconciliation finishes and whether or not Docker is running. Everything a command needs comes
from options, the environment or these files; the one question, whether to restart a service
whose code comes from another folder (code_mismatch), is asked by cli/stale.py only of a
person at an interactive terminal.

The process ID in service.json is the service's own (os.getpid() in the service). On Windows the
process that start_detached launches can be a virtual environment's launcher, which starts the
real interpreter as a child, so its ID is not the service's; commands that need the service's
process read it from service.json, and wait_until_stopped() waits on the data folder's lock,
which the service holds until its process ends.
"""

import hmac
import json
import os
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx

from .. import __version__
from ..api.security import ACTOR_HEADER
from ..core.processes import CREATE_NEW_PROCESS_GROUP, hidden_window_options
from ..service.auth import health_proof
from ..service.autostart import service_command, windows_python
from ..service.home import Home
from ..service.lock import InstanceLock

# The service's own exit code when another service already holds the data folder's lock
# (service/host.py, EXIT_ALREADY_RUNNING).
ALREADY_RUNNING = 3
START_LOG = "service-start.log"


class ServiceUnavailable(Exception):
    """The workbench service is not running and could not be started, or does not answer."""


class ServiceNotRunning(ServiceUnavailable):
    """No workbench service answers for this data folder, and none was started."""


class ServiceTimeout(Exception):
    """The command's --timeout passed while the service was not ready."""


class ApiError(Exception):
    """An error response: its status, its message and, for a 503 or 507, its reason."""

    def __init__(self, status: int, message: str, reason: str | None = None):
        super().__init__(message)
        self.status, self.message, self.reason = status, message, reason


# The service sends a keep-alive comment every 15 s (api/events.py); a stream that stays silent
# for this long is taken as broken.
EVENT_READ_TIMEOUT = 45.0
# How long a request waits for a service that answers 503 not_ready: a rebuild of the search
# index after an unclean stop takes about 15 s per 1000 jobs on Windows.
READY_WAIT_SECONDS = 600.0
# A download connects within 10 s and then waits as long as the service takes to send.
DOWNLOAD_TIMEOUT = httpx.Timeout(connect=10.0, read=None, write=30.0, pool=30.0)


class ServiceClient:
    """Requests to the service's API. home is the data folder of the service this client talks
    to, or None for a test client. streams is True when the client can hold the event stream
    open (a real connection; a test client buffers whole responses). started is True when
    connect() started the service for this client."""

    def __init__(self, http: httpx.Client, actor: str | None = None, home: Home | None = None,
                 *, streams: bool = False, started: bool = False):
        self.http, self.actor, self.home, self.streams = http, actor, home, streams
        self.started = started
        self._told_waiting = False
        # A command with --timeout sets this (time.monotonic()): waiting for a service that is
        # not ready then ends there too, with ServiceTimeout.
        self.deadline: float | None = None

    def reconnect(self) -> None:
        """Connect again through service.json, for example after the service restarted on a
        new port. Raises ServiceUnavailable while it is not back; a test client (no home)
        stays as it is."""
        if self.home is None:
            return
        fresh = connect(self.home, self.actor, autostart=False)
        old, self.http = self.http, fresh.http
        old.close()

    def open_events(self):
        """A context manager for the response of GET /events, held open. Its lines are the
        Server-Sent Events messages (parse_events)."""
        return self.http.stream("GET", "/api/v1/events", timeout=httpx.Timeout(
            10.0, read=EVENT_READ_TIMEOUT))

    def request(self, method: str, path: str, *, raw: bool = False, **kwargs) -> Any:
        """One API request. While the service answers 503 not_ready (it is starting, or
        rebuilding its index after an unclean stop) the request is sent again every second
        for up to READY_WAIT_SECONDS; the service refuses it before doing anything, so sending
        it again is safe for every method. With raw=True the answer is the response itself, for
        a route that returns a file."""
        give_up = None
        while True:
            response = self._send(method, path, kwargs)
            if response.status_code != 503 or _reason(response) != "not_ready":
                break
            give_up = give_up or time.monotonic() + READY_WAIT_SECONDS
            if self.deadline is not None and time.monotonic() >= self.deadline:
                raise ServiceTimeout(f"stopped waiting at the command's --timeout; "
                                     f"{_not_ready_text(response)}")
            if time.monotonic() >= give_up:
                break
            if not self._told_waiting:
                self._told_waiting = True
                print(f"qcw: {_not_ready_text(response)}; waiting for it", file=sys.stderr)
            time.sleep(1.0)
        if response.status_code >= 400:
            raise _api_error(response)
        if raw:
            return response
        return response.json() if response.content else None

    def download(self, path: str, sink) -> httpx.Headers:
        """GET a route that returns a file and write its body to `sink`, a binary file, as it
        arrives, so a file of any size needs no memory. The connection has a timeout to be made
        and none while the body is read: the service builds a large archive as it sends it, and
        a pause while it compresses is not a failure. A body that ends early, because the service
        stopped or the archive could not be finished, is ServiceUnavailable, never a short file
        taken for a whole one. While the service answers 503 not_ready the request is sent
        again, as request() does."""
        give_up = None
        headers = {ACTOR_HEADER: self.actor} if self.actor else {}
        while True:
            try:
                with self.http.stream("GET", f"/api/v1{path}", headers=headers,
                                      timeout=DOWNLOAD_TIMEOUT) as response:
                    if response.status_code >= 400:
                        response.read()
                        if response.status_code == 503 and _reason(response) == "not_ready":
                            give_up = give_up or time.monotonic() + READY_WAIT_SECONDS
                            if self.deadline is not None and time.monotonic() >= self.deadline:
                                raise ServiceTimeout("stopped waiting at the command's --timeout; "
                                                     f"{_not_ready_text(response)}")
                            if time.monotonic() < give_up:
                                time.sleep(1.0)
                                continue
                        raise _api_error(response)
                    for chunk in response.iter_bytes():
                        sink.write(chunk)
                    return response.headers
            except httpx.TransportError as exc:
                raise ServiceUnavailable("the workbench service stopped sending the file before it "
                                         f"was complete ({type(exc).__name__}: {exc})") from exc

    def _send(self, method: str, path: str, kwargs: dict) -> httpx.Response:
        headers = dict(kwargs.get("headers") or {})
        if self.actor:
            headers[ACTOR_HEADER] = self.actor
        options = {k: v for k, v in kwargs.items() if k != "headers"}
        try:
            return self.http.request(method, f"/api/v1{path}", headers=headers, **options)
        except httpx.TransportError as exc:
            raise ServiceUnavailable(f"the workbench service did not answer ({exc})") from exc

    def get(self, path: str, **params) -> Any:
        params = {k: v for k, v in params.items() if v is not None}
        return self.request("GET", path, params=params or None)

    def post(self, path: str, body: Any = None) -> Any:
        return self.request("POST", path, json=body)

    def patch(self, path: str, body: Any) -> Any:
        return self.request("PATCH", path, json=body)

    def put(self, path: str, body: Any) -> Any:
        return self.request("PUT", path, json=body)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)


def _api_error(response: httpx.Response) -> "ApiError":
    body = _body(response)
    detail = body.get("detail", response.text) if isinstance(body, dict) else (
        response.text or f"HTTP {response.status_code}")
    if isinstance(detail, list):  # FastAPI's own request validation errors
        detail = "; ".join(f"{'.'.join(str(p) for p in d.get('loc', []))}: "
                           f"{d.get('msg')}" for d in detail)
    reason = body.get("reason") if isinstance(body, dict) else None
    return ApiError(response.status_code, str(detail), reason if isinstance(reason, str) else None)


def _body(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def _reason(response: httpx.Response) -> str | None:
    body = _body(response)
    return body.get("reason") if isinstance(body, dict) else None


def _not_ready_text(response: httpx.Response) -> str:
    body = _body(response)
    detail = str(body.get("detail")) if isinstance(body, dict) else response.text
    if "rebuilding" in detail:
        return "the workbench service is rebuilding the job index after an unclean stop"
    return f"the workbench service is still starting ({detail})"


def read_service_file(home: Home) -> dict | None:
    """service.json, or None when it is missing or unreadable (for example while the service
    replaces it)."""
    try:
        info = json.loads(home.service_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and isinstance(info.get("url"), str) else None


def _healthy(url: str, token: str, instance: str, port: int) -> str | None:
    """The version of this data folder's service answering at url, or None. The request sends
    a fresh random nonce and no credential, and the answer must carry the proof that only a
    holder of the token can make: HMAC-SHA256 under the token of the nonce, the instance and
    the port (service/auth.py, health_proof). A program that recorded an earlier answer, or
    that merely knows the instance, cannot make it, and the token never leaves this process
    in the exchange. Proxies are never used (trust_env=False): httpx does not bypass a proxy
    for 127.0.0.1, and on Windows the system proxy in the registry would also apply."""
    nonce = secrets.token_hex(16)
    try:
        response = httpx.get(f"{url}/api/v1/health", params={"nonce": nonce}, timeout=2.0,
                             trust_env=False)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    try:
        body = response.json()
    except ValueError:  # another program answers on the port
        return None
    if not isinstance(body, dict):
        return None
    version, proof = body.get("version"), body.get("proof")
    if not isinstance(version, str) or not isinstance(proof, str):
        return None
    expected = health_proof(token, nonce, instance, port)
    if not hmac.compare_digest(proof.encode(), expected.encode()):
        return None
    return version


def _answering(home: Home) -> tuple[dict, str] | None:
    """(service.json, version) when this data folder's service is running and proves it. The
    file is trusted only while a process holds the data folder's lock: the service deletes a
    stale file as soon as it takes the lock, so a held lock means the file is current or
    absent. The service at the file's address must then answer the health challenge
    (_healthy), so a stale port that another program now holds never receives the token."""
    if not service_running(home):
        return None
    info = read_service_file(home)
    if info is None:
        return None
    instance, port = info.get("instance"), info.get("port")
    if not isinstance(instance, str) or not instance or not isinstance(port, int):
        return None
    if info["url"] != f"http://127.0.0.1:{port}":
        return None
    try:
        token = home.token.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    version = _healthy(info["url"], token, instance, port)
    return (info, version) if version is not None else None


def start_detached(home: Home, popen=subprocess.Popen, *, demo: bool = False):
    """Start `python -m qchem_workbench.service run --home <home>` detached from this command,
    and return its process handle. Its own output goes to logs/service-start.log, which holds
    what a service that fails before its log is open prints."""
    home.ensure()
    python = Path(sys.executable)
    command = service_command(windows_python(python) if os.name == "nt" else python, home)
    if demo:
        command.append("--demo")
    options: dict[str, Any] = {"stdin": subprocess.DEVNULL, "close_fds": True}
    if sys.platform != "win32":
        options["start_new_session"] = True
    # On Windows the service runs under pythonw.exe, which has no console, when pythonw.exe is
    # installed beside the interpreter. A console python.exe started with CREATE_NO_WINDOW gets
    # a console of its own with no window, so it survives the terminal that started it closing
    # (Windows sends the close event only to the processes attached to the closing console), and
    # its console children share that windowless console. DETACHED_PROCESS is not used, because
    # Windows ignores CREATE_NO_WINDOW with it (Microsoft Learn, "Process Creation Flags"), and
    # a service with no console gives each console child a new, visible window.
    # CREATE_NEW_PROCESS_GROUP keeps Ctrl+C in the terminal from reaching the service.
    with open(home.logs / START_LOG, "wb") as output:
        return popen(command, stdout=output, stderr=subprocess.STDOUT, **options,
                     **hidden_window_options(CREATE_NEW_PROCESS_GROUP))


def _exited(process) -> int | None:
    poll = getattr(process, "poll", None)
    return poll() if poll is not None else None


def connect(home: Home, actor: str | None, *, autostart: bool = True, demo: bool = False,
            wait_seconds: float = 30.0, popen=subprocess.Popen, sleep=time.sleep
            ) -> ServiceClient:
    """A client for the service of this data folder. With autostart (and QCW_NO_AUTOSTART not
    set to 1) a service that is not running is started, with the demonstration target when demo
    is true, and connect waits up to wait_seconds for it to answer GET /health."""
    found = _answering(home)
    started = found is None
    if found is None:
        if not autostart or os.environ.get("QCW_NO_AUTOSTART") == "1":
            if service_running(home):
                # A process holds the data folder's lock but does not answer: a service that
                # is still starting, or one that hangs. Nothing may write its files meanwhile.
                raise ServiceUnavailable("the workbench service is starting or does not "
                                         "answer; try again in a moment, or restart it with: "
                                         "qcw service restart")
            raise ServiceNotRunning("the workbench service is not running; start it with: "
                                    "qcw service start")
        process = start_detached(home, popen, demo=demo)
        deadline = time.monotonic() + wait_seconds
        while found is None and time.monotonic() < deadline:
            sleep(0.25)
            found = _answering(home)
            if found is None and (code := _exited(process)) is not None:
                raise ServiceUnavailable(_start_failure(home, code))
        if found is None:
            raise ServiceUnavailable(f"the workbench service did not start within "
                                     f"{wait_seconds:.0f} s; see "
                                     f"{home.logs / 'service.log'} and "
                                     f"{home.logs / START_LOG}")
    info, version = found
    if version != __version__:
        raise ServiceUnavailable(f"the running workbench service is version {version} and this "
                                 f"command line is {__version__}; restart it with: "
                                 "qcw service restart")
    try:
        token = home.token.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ServiceUnavailable(f"the workbench service's token {home.token} cannot be read "
                                 f"({exc.strerror or exc})") from exc
    # No proxy ever sees the token: see _healthy.
    http = httpx.Client(base_url=info["url"], headers={"Authorization": f"Bearer {token}"},
                        timeout=60.0, trust_env=False)
    return ServiceClient(http, actor, home, streams=True, started=started)


# The folder of the qchem_workbench package this command line runs.
CODE_DIR = Path(__file__).resolve().parent.parent


def code_mismatch(info: dict, here: Path) -> str | None:
    """Why the running service's code differs from this command line's, or None when both run
    the code in the same folder. info is GET /service's answer (or service.json), whose
    code_dir names the folder the service loaded the qchem_workbench package from; here is
    this command line's folder. Two installs can carry the same version string, so connect()'s
    version check cannot tell them apart."""
    code_dir = info.get("code_dir")
    if not isinstance(code_dir, str) or not code_dir:
        return ("The running workbench service does not say which code it runs; restart it so "
                "it runs this install's code.")
    theirs = Path(code_dir)
    if not theirs.exists():
        return (f"The running workbench service was started from {code_dir}, which no longer "
                "exists, so it may fail in ways this command cannot fix.")
    if theirs.resolve() == here.resolve():
        return None
    return (f"The running workbench service runs the code in {code_dir}, and this command line "
            f"runs the code in {here}.")


def parse_events(lines) -> Iterator[tuple[str, dict]]:
    """(event, data) for each Server-Sent Events message in lines. Comments such as keep-alives
    and messages without data are skipped."""
    kind, data = None, []
    for line in lines:
        if line == "":
            if kind is not None and data:
                try:
                    yield kind, json.loads("\n".join(data))
                except ValueError:
                    pass
            kind, data = None, []
        elif line.startswith(":"):
            continue
        elif line.startswith("event:"):
            kind = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())


def _start_failure(home: Home, code: int) -> str:
    if code == ALREADY_RUNNING:
        return (f"another workbench service holds the data folder {home.root} but does not "
                f"answer as this version expects; it may still be starting or stopping. Try "
                f"again in a minute, or see {home.logs / 'service.log'}")
    return (f"the workbench service stopped during start-up with exit code {code}; see "
            f"{home.logs / START_LOG} and {home.logs / 'service.log'}")


def service_running(home: Home) -> bool:
    """Whether a service process holds this data folder's lock. Taking the lock for a moment
    is the check, so it is correct whatever process ID service.json names. The check never
    creates the lock file (a missing file means that no service runs), so a command run as
    root under sudo never leaves a root-owned lock in the researcher's data folder."""
    lock = InstanceLock(home.lock, create=False)
    if not home.root.is_dir():
        return False
    if lock.acquire():
        lock.release()
        return False
    return True


def wait_until_stopped(home: Home, timeout: float, sleep=time.sleep) -> bool:
    """Wait until no service process holds this data folder's lock. True when none does."""
    deadline = time.monotonic() + timeout
    while service_running(home):
        if time.monotonic() >= deadline:
            return False
        sleep(0.25)
    return True
