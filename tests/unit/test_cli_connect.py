"""The command line sends its token only to this data folder's running service, which proves
itself through the health challenge, and never through a proxy."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from qchem_workbench import __version__
from qchem_workbench.cli.client import (
    ServiceUnavailable,
    _answering,
    _healthy,
    connect,
    parse_events,
    service_running,
)
from qchem_workbench.service.auth import health_proof
from qchem_workbench.service.home import Home
from qchem_workbench.service.lock import InstanceLock

TOKEN = "secret-token-" + "t" * 30
INSTANCE = "5f3a9c0d1e2b4a6f8c7d9e0f1a2b3c4d"
RECORDED = "a" * 64  # a proof recorded from an earlier health answer


class Listener:
    """A local HTTP server that records each request's path and Authorization header.

    honest: it holds the token and answers /health with the proof for the nonce it is sent.
    replay: it answers /health with a recorded answer, whatever the nonce.
    proxy: it answers 502 to everything."""

    def __init__(self, mode="honest", instance=INSTANCE):
        self.requests = []
        listener = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                listener.requests.append((self.path, self.headers.get("Authorization")))
                if mode == "proxy":
                    self.send_response(502)
                    self.end_headers()
                    return
                path = urlsplit(self.path).path
                if path.endswith("/api/v1/health"):
                    nonce = parse_qs(urlsplit(self.path).query).get("nonce", [""])[0]
                    proof = (health_proof(TOKEN, nonce, instance, listener.port)
                             if mode == "honest" else RECORDED)
                    body = json.dumps({"status": "ok", "version": __version__,
                                       "instance": instance, "proof": proof}).encode()
                    self._send(body, "application/json")
                elif path.endswith("/api/v1/events"):
                    self._send(b'event: job\ndata: {"job_id": "a"}\n\n', "text/event-stream")
                else:
                    self._send(b"{}", "application/json")

            def _send(self, body, kind):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def listeners():
    made = []

    def make(**options):
        made.append(Listener(**options))
        return made[-1]
    yield make
    for listener in made:
        listener.close()


def _service_files(home, listener, instance=INSTANCE):
    home.ensure()
    home.token.write_text(TOKEN, encoding="utf-8")
    home.service_file.write_text(json.dumps({"url": listener.url, "port": listener.port,
                                             "instance": instance}), encoding="utf-8")


@pytest.fixture
def held(tmp_path):
    """A data folder whose lock a (pretend) service holds."""
    home = Home(tmp_path / "home")
    home.ensure()
    lock = InstanceLock(home.lock)
    assert lock.acquire()
    yield home
    lock.release()


def test_the_command_line_never_sends_a_request_through_a_proxy(held, monkeypatch, listeners):
    service, proxy = listeners(), listeners(mode="proxy")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy",
                 "all_proxy"):
        monkeypatch.setenv(name, proxy.url)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    _service_files(held, service)
    client = connect(held, None, autostart=False)
    client.get("/service")
    with client.open_events() as response:
        assert list(parse_events(response.iter_lines())) == [("job", {"job_id": "a"})]
    assert proxy.requests == []
    assert [urlsplit(p).path for p, _ in service.requests] == [
        "/api/v1/health", "/api/v1/service", "/api/v1/events"]
    assert [a for _, a in service.requests] == [None, f"Bearer {TOKEN}", f"Bearer {TOKEN}"]


def test_a_service_that_proves_itself_with_the_token_is_accepted(listeners):
    service = listeners()
    assert _healthy(service.url, TOKEN, INSTANCE, service.port) == __version__
    [(path, auth)] = service.requests
    assert auth is None and len(parse_qs(urlsplit(path).query)["nonce"][0]) == 32


def test_a_listener_that_replays_a_recorded_health_answer_never_receives_the_token(
        held, listeners):
    replayer = listeners(mode="replay")
    _service_files(held, replayer)  # it even answers the instance service.json names
    with pytest.raises(ServiceUnavailable, match="starting or does not answer"):
        connect(held, None, autostart=False)
    assert [(urlsplit(p).path, a) for p, a in replayer.requests] == [("/api/v1/health", None)]


def test_each_health_check_sends_a_new_nonce(listeners):
    service = listeners()
    for _ in range(2):
        _healthy(service.url, TOKEN, INSTANCE, service.port)
    nonces = {parse_qs(urlsplit(p).query)["nonce"][0] for p, _ in service.requests}
    assert len(nonces) == 2


def test_a_proof_for_another_port_or_token_is_refused(listeners):
    service = listeners()
    assert _healthy(service.url, TOKEN, INSTANCE, service.port + 1) is None
    assert _healthy(service.url, "another-token-" + "x" * 29, INSTANCE, service.port) is None


def test_a_stale_service_file_without_a_running_service_is_never_trusted(tmp_path, listeners):
    stranger = listeners()
    home = Home(tmp_path / "home")
    _service_files(home, stranger)  # no process holds the lock
    with pytest.raises(ServiceUnavailable, match="not running"):
        connect(home, None, autostart=False)
    assert stranger.requests == []


def test_a_new_service_deletes_a_stale_service_file_as_soon_as_it_holds_the_lock(
        tmp_path, monkeypatch, listeners):
    from qchem_workbench.service import host

    stale = listeners(mode="replay")
    home = Home(tmp_path / "home")
    _service_files(home, stale)
    seen = {}

    def build_service(home_, **options):
        seen["service.json during start-up"] = home_.service_file.exists()
        seen["answering"] = _answering(home_)
        raise RuntimeError("stop here")
    monkeypatch.setattr(host, "build_service", build_service)
    with pytest.raises(RuntimeError, match="stop here"):
        host.run_service(home)
    assert seen == {"service.json during start-up": False, "answering": None}
    assert stale.requests == []


def test_checking_for_a_running_service_never_creates_the_lock_file(tmp_path):
    home = Home(tmp_path / "home")
    home.ensure()
    assert service_running(home) is False
    assert not home.lock.exists()


# The service's code folder ---------------------------------------------------------------------

def test_the_same_code_folder_is_no_mismatch(tmp_path):
    from qchem_workbench.cli.client import code_mismatch

    here = tmp_path / "src" / "qchem_workbench"
    here.mkdir(parents=True)
    assert code_mismatch({"code_dir": str(here)}, here) is None


def test_a_service_from_a_deleted_folder_is_named_as_gone(tmp_path):
    from qchem_workbench.cli.client import code_mismatch

    here = tmp_path / "now" / "qchem_workbench"
    here.mkdir(parents=True)
    gone = tmp_path / "old-tree" / "src" / "qchem_workbench"
    assert code_mismatch({"code_dir": str(gone)}, here) == (
        f"The running workbench service was started from {gone}, which no longer exists, so it "
        "may fail in ways this command cannot fix.")


def test_a_service_from_another_install_names_both_folders(tmp_path):
    from qchem_workbench.cli.client import code_mismatch

    here, other = tmp_path / "a" / "qchem_workbench", tmp_path / "b" / "qchem_workbench"
    here.mkdir(parents=True)
    other.mkdir(parents=True)
    assert code_mismatch({"code_dir": str(other)}, here) == (
        f"The running workbench service runs the code in {other}, and this command line runs "
        f"the code in {here}.")


def test_a_service_that_does_not_say_its_code_folder_is_asked_to_restart(tmp_path):
    from qchem_workbench.cli.client import code_mismatch

    assert code_mismatch({}, tmp_path) == (
        "The running workbench service does not say which code it runs; restart it so it runs "
        "this install's code.")


def test_the_service_answers_the_folder_of_the_code_it_runs(api_env):
    from pathlib import Path

    import qchem_workbench

    body = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert body["code_dir"] == str(Path(qchem_workbench.__file__).resolve().parent)
