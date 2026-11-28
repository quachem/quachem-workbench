import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime

import httpx

from qchem_workbench import __version__
from qchem_workbench.executors.base import ExecutorDefaults
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import (
    Prober,
    Ticker,
    build_service,
    read_service_file,
    rebuild_if_needed,
    run_service,
)
from qchem_workbench.service.lock import InstanceLock
from qchem_workbench.service.settings import SettingsStore
from qchem_workbench.storage.folders import FolderStorage


class RecordingInhibitor:
    def __init__(self):
        self.calls = []

    def set_active(self, active, reason):
        self.calls.append(active)

    def release(self):
        self.calls.append("released")

    def status(self):
        return "recording"


def _wait_for_service(home, thread=None, process=None, seconds=20):
    """The service file once the service answers /health, or None."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if thread is not None and not thread.is_alive():
            return None
        if process is not None and process.poll() is not None:
            return None
        info = read_service_file(home)
        if info:
            try:
                if httpx.get(info["url"] + "/api/v1/health", timeout=1).status_code == 200:
                    return info
            except httpx.TransportError:
                pass
        time.sleep(0.1)
    return None


def _start_in_thread(home, tmp_path, **options):
    inhibitor = RecordingInhibitor()
    thread = threading.Thread(target=run_service, args=(home,),
                              kwargs={"executors": {}, "inhibitor": inhibitor,
                                      "signin_folder": tmp_path / "signin", **options},
                              daemon=True)
    thread.start()
    return thread, inhibitor


def test_a_second_lock_on_the_same_file_is_refused_while_the_first_is_held(tmp_path):
    first, second = InstanceLock(tmp_path / "service.lock"), InstanceLock(tmp_path / "service.lock")
    assert first.acquire() is True
    assert second.acquire() is False
    first.release()
    assert second.acquire() is True
    second.release()


def test_build_service_rebuilds_an_index_whose_last_run_did_not_stop_cleanly(tmp_path,
                                                                            job_spec):
    home = Home(tmp_path / "home")
    home.ensure()
    store = FolderStorage(home.index, home.registry)
    project = store.create_project("P", tmp_path / "p", route="cli")
    store.create_jobs([job_spec(project_id=project.record.project_id)])
    store.mark_clean(False)
    store.close()
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=tmp_path / "signin")
    # build_service leaves the rebuild to the scheduler thread, so the service listens first.
    assert ctx.rebuilding_index is True and ctx.startup_report is None
    rebuild_if_needed(ctx)
    assert ctx.rebuilding_index is False and ctx.startup_report.jobs == 1
    assert ctx.storage.index_clean() is False  # in use until a clean stop
    ctx.storage.close()


def test_while_the_index_is_rebuilt_the_api_answers_service_status_and_503_for_the_rest(
        tmp_path, job_spec):
    from fastapi.testclient import TestClient

    from qchem_workbench.api.app import create_app

    home = Home(tmp_path / "home")
    home.ensure()
    store = FolderStorage(home.index, home.registry)
    project = store.create_project("P", tmp_path / "p", route="cli")
    store.create_jobs([job_spec(project_id=project.record.project_id)])
    store.mark_clean(False)
    store.close()
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=tmp_path / "signin")
    try:
        client = TestClient(create_app(ctx), base_url=ctx.info.url)
        auth = {"Authorization": f"Bearer {home.token.read_text().strip()}"}
        assert client.get("/api/v1/health").status_code == 200
        service = client.get("/api/v1/service", headers=auth).json()
        assert service["rebuilding_index"] is True
        jobs = client.get("/api/v1/jobs", headers=auth)
        assert (jobs.status_code, jobs.json()["reason"]) == (503, "not_ready")
        assert "rebuilding the job index" in jobs.json()["detail"]
        rebuild_if_needed(ctx)
        assert client.get("/api/v1/jobs", headers=auth).json()["total"] == 1
    finally:
        ctx.storage.close()


def test_a_command_waits_while_the_service_answers_not_ready_then_gets_its_answer():
    import httpx as httpx_module

    from qchem_workbench.cli.client import ServiceClient

    answers = [httpx_module.Response(503, json={"detail": "rebuilding", "reason": "not_ready"}),
               httpx_module.Response(503, json={"detail": "rebuilding", "reason": "not_ready"}),
               httpx_module.Response(200, json={"total": 1})]
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return answers.pop(0)
    http = httpx_module.Client(transport=httpx_module.MockTransport(handler),
                               base_url="http://127.0.0.1:1")
    client = ServiceClient(http)
    import qchem_workbench.cli.client as client_module

    sleeps = []
    original = client_module.time.sleep
    client_module.time.sleep = sleeps.append
    try:
        assert client.get("/jobs") == {"total": 1}
    finally:
        client_module.time.sleep = original
    assert seen == ["/api/v1/jobs"] * 3 and sleeps == [1.0, 1.0]


def test_build_service_chooses_a_port_once_and_keeps_it(tmp_path):
    home = Home(tmp_path / "home")
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=tmp_path / "signin")
    port = ctx.info.port
    ctx.storage.close()
    assert SettingsStore(home.settings).load().port == port
    again = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                          signin_folder=tmp_path / "signin")
    assert again.info.port == port
    again.storage.close()


def test_build_service_moves_to_a_new_port_when_the_kept_one_is_taken(tmp_path):
    home = Home(tmp_path / "home")
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        SettingsStore(home.settings).update(port=taken)
        ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                            signin_folder=tmp_path / "signin")
        assert ctx.info.port != taken
        assert SettingsStore(home.settings).load().port == ctx.info.port
        ctx.storage.close()


def test_build_service_deletes_sign_in_files_that_an_earlier_run_left(tmp_path):
    folder = tmp_path / "signin"
    folder.mkdir()
    (folder / "signin-0123456789abcdef.html").write_text("old code", encoding="utf-8")
    (folder / "notes.txt").write_text("kept", encoding="utf-8")
    ctx = build_service(Home(tmp_path / "home"), executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=folder)
    assert sorted(p.name for p in folder.iterdir()) == ["notes.txt"]
    assert ctx.sign_in_files.folder == folder and ctx.sign_in_files.port == ctx.info.port
    ctx.storage.close()


def test_a_demonstration_service_lists_the_stub_target_and_builds_its_stub_executor(tmp_path):
    from fastapi.testclient import TestClient

    from qchem_workbench.api.app import create_app
    from qchem_workbench.executors.local import LocalDockerExecutor
    from qchem_workbench.executors.stub import StubExecutor

    home = Home(tmp_path / "home")
    ctx = build_service(home, inhibitor=RecordingInhibitor(), signin_folder=tmp_path / "signin",
                        demo=True)
    try:
        client = TestClient(create_app(ctx), base_url=ctx.info.url)
        token = home.token.read_text().strip()
        targets = client.get("/api/v1/targets",
                             headers={"Authorization": f"Bearer {token}"}).json()
        assert [(t["name"], t["config"]["kind"]) for t in targets] == [
            ("local", "local-docker"), ("stub", "stub")]
        assert isinstance(ctx.manager.executors["stub"], StubExecutor)
        assert isinstance(ctx.manager.executors["local"], LocalDockerExecutor)
        assert not home.targets.exists()  # the demonstration target is not saved
    finally:
        ctx.storage.close()


def test_a_service_started_without_demo_does_not_list_the_stub_target(tmp_path):
    from fastapi.testclient import TestClient

    from qchem_workbench.api.app import create_app

    home = Home(tmp_path / "home")
    ctx = build_service(home, inhibitor=RecordingInhibitor(), signin_folder=tmp_path / "signin")
    try:
        client = TestClient(create_app(ctx), base_url=ctx.info.url)
        token = home.token.read_text().strip()
        targets = client.get("/api/v1/targets",
                             headers={"Authorization": f"Bearer {token}"}).json()
        assert [t["name"] for t in targets] == ["local"]
        assert "stub" not in ctx.manager.executors
    finally:
        ctx.storage.close()


def test_the_ticker_reconciles_first_then_passes_and_sets_the_sleep_request():
    calls = []

    class Manager:
        def reconcile_at_startup(self):
            calls.append("reconcile")

        def tick(self):
            calls.append("tick")

        def active(self):
            return True

    inhibitor = RecordingInhibitor()
    ticker = Ticker(Manager(), inhibitor, interval=0.01)
    ticker.start()
    time.sleep(0.1)
    ticker.stop()
    ticker.join(timeout=2)
    assert calls[0] == "reconcile" and "tick" in calls
    assert True in inhibitor.calls


def test_the_check_thread_serves_target_check_requests_until_it_is_stopped():
    served = []

    class Manager:
        def serve_probe_requests(self, stop, *, wait_seconds):
            served.append(wait_seconds)
            stop.wait(5)

    prober = Prober(Manager())
    prober.start()
    time.sleep(0.05)
    thread = prober.thread
    assert thread.is_alive() and thread.daemon and thread.name == "qcw-target-checks"
    prober.stop()
    prober.join(timeout=2)
    assert not thread.is_alive() and served == [0.5]


def test_the_ticker_does_not_reconcile_again_when_start_up_already_reconciled():
    calls = []

    class Manager:
        reconciled = True

        def reconcile_at_startup(self):
            calls.append("reconcile")

        def tick(self):
            calls.append("tick")

        def active(self):
            return False

    ticker = Ticker(Manager(), RecordingInhibitor(), interval=0.01)
    ticker.start()
    time.sleep(0.1)
    ticker.stop()
    ticker.join(timeout=2)
    assert "reconcile" not in calls and "tick" in calls


def test_the_running_service_answers_writes_its_service_file_and_cleans_up_on_stop(tmp_path):
    home = Home(tmp_path / "home")
    thread, inhibitor = _start_in_thread(home, tmp_path)
    info = _wait_for_service(home, thread=thread)
    assert info is not None and info["version"] == __version__
    token = home.token.read_text().strip()
    service = httpx.get(info["url"] + "/api/v1/service",
                        headers={"Authorization": f"Bearer {token}"}, timeout=5).json()
    assert service["version"] == __version__
    r = httpx.post(info["url"] + "/api/v1/service/stop",
                   headers={"Authorization": f"Bearer {token}"}, timeout=5)
    assert r.status_code == 202
    thread.join(timeout=20)
    assert not thread.is_alive()
    assert read_service_file(home) is None
    assert inhibitor.calls[-1] == "released"
    store = FolderStorage(home.index, home.registry)
    assert store.index_clean() is True
    store.close()


def test_a_stop_ends_within_seconds_while_a_live_update_stream_is_open(tmp_path):
    home = Home(tmp_path / "home")
    thread, _ = _start_in_thread(home, tmp_path)
    info = _wait_for_service(home, thread=thread)
    assert info is not None
    headers = {"Authorization": f"Bearer {home.token.read_text().strip()}"}
    opened = threading.Event()

    def listen():
        try:
            with httpx.stream("GET", info["url"] + "/api/v1/events", headers=headers,
                              timeout=30) as response:
                opened.set()
                for _ in response.iter_bytes():
                    pass
        except httpx.HTTPError:
            pass

    threading.Thread(target=listen, daemon=True).start()
    assert opened.wait(10)
    started = time.monotonic()
    assert httpx.post(info["url"] + "/api/v1/service/stop", headers=headers,
                      timeout=5).status_code == 202
    thread.join(timeout=14)
    assert not thread.is_alive() and time.monotonic() - started < 14
    assert read_service_file(home) is None


def test_a_second_service_on_the_same_data_folder_exits_with_code_3(tmp_path):
    home = Home(tmp_path / "home")
    home.ensure()
    lock = InstanceLock(home.lock)
    assert lock.acquire()
    try:
        assert run_service(home, executors={}, inhibitor=RecordingInhibitor(),
                           signin_folder=tmp_path / "signin") == 3
    finally:
        lock.release()


def test_the_service_file_holds_the_url_port_pid_version_and_code_folder(tmp_path):
    from datetime import UTC, datetime

    from qchem_workbench.api.context import ServiceInfo
    from qchem_workbench.service.host import write_service_file

    home = Home(tmp_path / "home")
    home.ensure()
    write_service_file(home, ServiceInfo(version="9.9", pid=77, port=48211,
                                         started_at=datetime(2026, 11, 24, tzinfo=UTC),
                                         instance="5f3a9c",
                                         code_dir=r"C:\work\qcw\src\qchem_workbench"))
    assert json.loads(home.service_file.read_text()) == {
        "schema_version": 1, "url": "http://127.0.0.1:48211", "port": 48211, "pid": 77,
        "version": "9.9", "instance": "5f3a9c", "code_dir": r"C:\work\qcw\src\qchem_workbench",
        "started_at": "2026-11-24T00:00:00+00:00"}


def test_the_run_command_passes_the_data_folder_and_the_demo_option(tmp_path, monkeypatch):
    from qchem_workbench.service import __main__ as entry

    seen = []
    monkeypatch.setattr(entry, "run_service",
                        lambda home, **options: seen.append((home, options)) or 0)
    assert entry.main(["run", "--home", str(tmp_path / "h"), "--demo"]) == 0
    assert entry.main(["run", "--home", str(tmp_path / "h")]) == 0
    assert seen == [(Home(tmp_path / "h"), {"demo": True}), (Home(tmp_path / "h"), {"demo": False})]


def test_a_stop_signal_stops_the_service_process_cleanly(tmp_path):
    """SIGTERM on Linux and macOS, CTRL_BREAK on Windows: the process exits 0, removes
    service.json and marks the index clean."""
    home = Home(tmp_path / "home")
    home.ensure()
    # Only the stub target, so the scheduler passes never call Docker.
    home.targets.write_text(json.dumps({"schema_version": 1, "targets": [
        {"name": "stub", "kind": "stub"}]}), encoding="utf-8")
    user = tmp_path / "user"  # the sign-in folder is created under the user's home folder
    user.mkdir()
    env = {**os.environ, "HOME": str(user), "USERPROFILE": str(user)}
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    process = subprocess.Popen([sys.executable, "-m", "qchem_workbench.service", "run",
                                "--home", str(home.root)], env=env, creationflags=flags,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        info = _wait_for_service(home, process=process, seconds=60)
        assert info is not None, process.communicate(timeout=5)[0]
        if sys.platform == "win32":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            process.send_signal(signal.SIGTERM)
        output = process.communicate(timeout=30)[0]
        assert process.returncode == 0, output
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    assert read_service_file(home) is None
    store = FolderStorage(home.index, home.registry)
    assert store.index_clean() is True
    store.close()


def test_a_port_taken_after_it_was_chosen_ends_the_start_with_code_1(tmp_path, monkeypatch):
    from qchem_workbench.service import host

    home = Home(tmp_path / "home")
    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    try:
        port = busy.getsockname()[1]
        monkeypatch.setattr(host, "_free_port", lambda: port)  # chosen, then found taken
        assert run_service(home, executors={}, inhibitor=RecordingInhibitor(),
                           signin_folder=tmp_path / "signin") == 1
    finally:
        busy.close()
    assert read_service_file(home) is None
    store = FolderStorage(home.index, home.registry)
    assert store.index_clean() is True
    store.close()


def test_reading_the_service_file_retries_while_another_process_has_it_open(tmp_path,
                                                                           monkeypatch):
    from pathlib import Path

    from qchem_workbench.service import host

    home = Home(tmp_path / "home")
    home.ensure()
    home.service_file.write_text('{"port": 48211}', encoding="utf-8")
    monkeypatch.setattr(host, "RETRY_SHARING", True)
    monkeypatch.setattr(host, "SHARING_RETRY_SECONDS", 0)
    real, refusals = Path.read_text, []

    def busy_twice(self, *args, **kwargs):
        if len(refusals) < 2:
            refusals.append(self)
            raise PermissionError(13, "the file is open in another process")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", busy_twice)
    assert read_service_file(home) == {"port": 48211} and len(refusals) == 2


class BlockingReconcileExecutor(ExecutorDefaults):
    """An executor whose find_submission, which start-up reconciliation calls for a job that
    was being submitted, waits until the test releases it, as a Docker command that hangs
    would."""

    name = "local"
    owns_delayed_start = False
    min_poll_seconds = 0.0
    last_error = None

    def __init__(self):
        self.release = threading.Event()
        self.asked = threading.Event()

    def find_submission(self, job_id):
        self.asked.set()
        self.release.wait(30)
        return None

    def image_reference(self):
        from qchem_workbench.executors.base import EngineUnavailable
        raise EngineUnavailable("Docker Desktop is not running")

    capacity = image_reference


def test_the_api_answers_while_start_up_reconciliation_waits_on_the_engine(tmp_path, job_spec):
    home = Home(tmp_path / "home")
    home.ensure()
    store = FolderStorage(home.index, home.registry)
    project = store.create_project("P", tmp_path / "p", route="cli")
    spec = job_spec(project_id=project.record.project_id)
    store.create_jobs([spec])
    store.append(spec.job_id, "submit_started", route="service")  # the start was cut short
    store.close()
    executor = BlockingReconcileExecutor()
    thread, _ = _start_in_thread(home, tmp_path, executors={"local": executor})
    try:
        info = _wait_for_service(home, thread=thread)
        assert info is not None and executor.asked.wait(10)
        token = home.token.read_text().strip()
        headers = {"Authorization": f"Bearer {token}"}
        service = httpx.get(info["url"] + "/api/v1/service", headers=headers, timeout=5).json()
        job = httpx.get(f"{info['url']}/api/v1/jobs/{spec.job_id}", headers=headers,
                        timeout=5).json()
        assert service["reconciled"] is False
        assert job["state"] == "queued" and job["confirmed_current"] is False
        # Last confirmed when the job's last event was recorded, before this service started.
        assert (datetime.fromisoformat(job["last_confirmed_at"])
                < datetime.fromisoformat(service["started_at"]))
        executor.release.set()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not httpx.get(
                info["url"] + "/api/v1/service", headers=headers, timeout=5).json()["reconciled"]:
            time.sleep(0.05)
        httpx.post(info["url"] + "/api/v1/service/stop", headers=headers, timeout=5)
    finally:
        executor.release.set()
        thread.join(timeout=20)
    assert not thread.is_alive()


def test_the_service_sends_its_notices_to_the_desktop_and_email_notifier(tmp_path):
    from qchem_workbench.service.notify import Notifier

    home = Home(tmp_path / "home")
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=tmp_path / "signin")
    try:
        assert isinstance(ctx.notifier, Notifier)
        assert ctx.notifier.send in ctx.manager.notice_listeners
        assert ctx.notifier.status() == "notifications by desktop"
    finally:
        ctx.notifier.close()
        ctx.storage.close()


def test_a_service_starts_with_the_defaults_after_moving_an_unusable_settings_file_aside(
        tmp_path, caplog):
    home = Home(tmp_path / "home")
    home.ensure()
    home.settings.write_text("{not json", encoding="utf-8")
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=tmp_path / "signin")
    try:
        assert ctx.settings.load().port == ctx.info.port  # the defaults, with the chosen port
        [moved] = home.root.glob("settings.json.corrupt-*")
        assert moved.read_text(encoding="utf-8") == "{not json"
        assert "was unusable" in caplog.text and "Traceback" in caplog.text
    finally:
        ctx.storage.close()


def test_reading_the_settings_through_the_api_never_moves_an_unusable_file(api_env):
    api_env.ctx.settings.path.write_text("{not json", encoding="utf-8")
    response = api_env.client.get("/api/v1/settings", headers=api_env.auth())
    assert response.status_code == 503 and "is unusable" in response.json()["detail"]
    assert api_env.ctx.settings.path.read_text(encoding="utf-8") == "{not json"


def test_a_stop_while_a_scheduler_pass_still_runs_leaves_the_index_marked_unclean(
        tmp_path, monkeypatch):
    from qchem_workbench.service import host

    release = threading.Event()

    class StuckTicker(threading.Thread):
        def __init__(self, manager, inhibitor, interval, prepare=None):
            super().__init__(daemon=True)

        def run(self):
            release.wait(30)

        def stop(self):
            pass

    monkeypatch.setattr(host, "Ticker", StuckTicker)
    monkeypatch.setattr(host, "TICKER_JOIN_SECONDS", 0.1)
    home = Home(tmp_path / "home")
    thread, _ = _start_in_thread(home, tmp_path)
    info = _wait_for_service(home, thread=thread)
    token = home.token.read_text().strip()
    httpx.post(info["url"] + "/api/v1/service/stop",
               headers={"Authorization": f"Bearer {token}"}, timeout=5)
    thread.join(timeout=20)
    release.set()
    store = FolderStorage(home.index, home.registry)
    assert store.index_clean() is False
    store.close()


# Remote targets in the service (Plan 3, Task 13) ----------------------------------------------

def _saved_slurm_target(home):
    from qchem_workbench.jobs.targets import (
        RemoteConfig,
        SlurmConfig,
        TargetConfig,
        save_targets,
    )

    hpc = TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="hpc.example.org", username="clg_x", remote_root="/home/clg_x/qcw",
        slurm=SlurmConfig(partition="compute")))
    home.ensure()
    save_targets(home.targets, {"local": TargetConfig(name="local"), "hpc": hpc})


def test_a_service_builds_the_slurm_executor_of_a_saved_target_and_opens_no_connection(
        tmp_path):
    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.service.host import close_remote

    home = Home(tmp_path / "home")
    _saved_slurm_target(home)
    ctx = build_service(home, inhibitor=RecordingInhibitor(), signin_folder=tmp_path / "signin")
    try:
        assert isinstance(ctx.manager.executors["hpc"], SlurmExecutor)
        assert ctx.remote.hub.names() == ["hpc"]
        assert not ctx.remote.hub.loop.started
        assert not [t for t in threading.enumerate() if t.name in ("qcw-ssh", "qcw-targets")]
    finally:
        close_remote(ctx)
        ctx.storage.close()


def test_closing_the_remote_services_stops_the_target_events_thread(tmp_path):
    from qchem_workbench.service.host import close_remote

    home = Home(tmp_path / "home")
    _saved_slurm_target(home)
    ctx = build_service(home, inhibitor=RecordingInhibitor(), signin_folder=tmp_path / "signin")
    try:
        ctx.target_events.notify("hpc")
        assert [t for t in threading.enumerate() if t.name == "qcw-targets"]
    finally:
        close_remote(ctx)
        ctx.storage.close()
    assert not [t for t in threading.enumerate()
                if t.name == "qcw-targets" and t.is_alive()]


def test_an_image_loaded_on_a_docker_workstation_becomes_the_saved_image_of_its_target(
        tmp_path):
    from qchem_workbench.jobs.targets import (
        RemoteConfig,
        TargetConfig,
        load_targets,
        save_targets,
    )
    from qchem_workbench.service.host import close_remote

    home = Home(tmp_path / "home")
    home.ensure()
    ws = TargetConfig(name="ws", kind="ssh", remote=RemoteConfig(
        host="ws.example.org", username="alex", remote_root="/home/alex/qcw", runtime="docker",
        image="qcw-engine:0.1.0"))
    save_targets(home.targets, {"local": TargetConfig(name="local"), "ws": ws})
    ctx = build_service(home, inhibitor=RecordingInhibitor(), signin_folder=tmp_path / "signin")
    try:
        ctx.remote.images._on_ready("ws", "qcw-engine:0.2.0")
        assert ctx.manager.targets["ws"].remote.image == "qcw-engine:0.2.0"
        assert ctx.remote.hub.config("ws").remote.image == "qcw-engine:0.2.0"
        assert load_targets(home.targets)["ws"].remote.image == "qcw-engine:0.2.0"
    finally:
        close_remote(ctx)
        ctx.storage.close()


def test_the_service_keeps_the_pubchem_cache_in_its_data_folder_and_honours_the_setting(tmp_path):
    import pytest

    from qchem_workbench.chem.pubchem import LookupTurnedOff

    home = Home(tmp_path / "home")
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                        signin_folder=tmp_path / "signin")
    try:
        assert ctx.pubchem.cache_path == home.root / "pubchem-cache.json"
        ctx.settings.update(name_lookup=False)
        with pytest.raises(LookupTurnedOff):
            ctx.pubchem.lookup("benzene")  # refused before anything is sent
    finally:
        ctx.storage.close()


def test_a_ctrl_c_that_the_interrupt_hook_takes_over_does_not_stop_the_service():
    import uvicorn

    from qchem_workbench.service.host import _Server

    taken = _Server(uvicorn.Config(lambda scope, receive, send: None), on_interrupt=lambda: True)
    taken.handle_exit(signal.SIGINT, None)
    assert taken.should_exit is False
    taken.handle_exit(signal.SIGTERM, None)  # only Ctrl+C goes to the hook
    assert taken.should_exit is True


def test_a_ctrl_c_that_the_interrupt_hook_leaves_stops_the_service():
    import uvicorn

    from qchem_workbench.service.host import _Server

    left = _Server(uvicorn.Config(lambda scope, receive, send: None), on_interrupt=lambda: False)
    left.handle_exit(signal.SIGINT, None)
    assert left.should_exit is True


def _route_rdkit_to_a_fresh_logger():
    import logging

    from qchem_workbench.service.host import route_rdkit_log
    route_rdkit_log()
    return logging.getLogger("rdkit")


def test_an_rdkit_parse_error_goes_to_the_log_and_not_the_terminal(capfd, caplog):
    from rdkit import Chem
    _route_rdkit_to_a_fresh_logger()
    with caplog.at_level("INFO"):
        assert Chem.MolFromSmiles("O2") is None
    out, err = capfd.readouterr()
    assert "SMILES Parse Error" not in out + err
    assert any("SMILES Parse Error" in r.getMessage() for r in caplog.records)


def test_an_rdkit_sanitisation_message_goes_to_the_log_and_not_the_terminal(capfd, caplog):
    from rdkit import Chem
    _route_rdkit_to_a_fresh_logger()
    with caplog.at_level("INFO"):
        assert Chem.MolFromSmiles("C(C)(C)(C)(C)C") is None
    out, err = capfd.readouterr()
    assert "Explicit valence" not in out + err
    assert any("Explicit valence" in r.getMessage() for r in caplog.records)


def test_with_the_service_log_configured_an_rdkit_error_is_written_to_service_log_only(
        tmp_path, capfd):
    import logging

    from rdkit import Chem

    from qchem_workbench.service.host import _configure_logging
    home = Home(tmp_path / "home")
    home.ensure()
    handler = _configure_logging(home)
    root_handlers = logging.getLogger().handlers[:]
    logging.getLogger().handlers.clear()  # the service's root has none; pytest's own are removed
    try:
        assert Chem.MolFromSmiles("O2") is None
        handler.flush()
    finally:
        logging.getLogger().handlers[:] = root_handlers
        for name in ("qchem_workbench", "uvicorn", "rdkit"):
            logging.getLogger(name).removeHandler(handler)
        handler.close()
    out, err = capfd.readouterr()
    assert "SMILES Parse Error" not in out + err
    assert "SMILES Parse Error" in (home.logs / "service.log").read_text(encoding="utf-8")
