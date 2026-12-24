import json

from typer.testing import CliRunner

from qchem_workbench.cli import common, service_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import (
    ApiError,
    ServiceClient,
    ServiceUnavailable,
    connect,
    service_running,
    wait_until_stopped,
)
from qchem_workbench.cli.common import count_line, fetch_page
from qchem_workbench.service.home import Home

runner = CliRunner()


HEALTH = "0.1.0"  # the version a service that proved itself answers


def _pretend_a_service_started(home, held):
    """What a starting service does that connect() checks: hold the data folder's lock, and
    write its token and service.json with its instance."""
    from qchem_workbench.service.lock import InstanceLock

    lock = InstanceLock(home.lock)
    assert lock.acquire()
    held.append(lock)
    home.token.write_text("t" * 43)
    home.service_file.write_text(json.dumps({"url": "http://127.0.0.1:1", "port": 1,
                                             "instance": "i-1"}))


class StillRunning:
    """A started service process that has not exited."""

    def poll(self):
        return None


class Exited:
    def __init__(self, code):
        self.code = code

    def poll(self):
        return self.code


def _json(result):
    return json.loads(result.stdout)


def test_service_status_reports_the_running_service(cli_client):
    result = runner.invoke(cli.app, ["service", "status", "--json"])
    body = _json(result)
    assert result.exit_code == 0 and body["schema"] == "qcw.service.v1"
    assert body["running"] is True and body["service"]["port"] == 8765


def test_service_status_when_nothing_runs_reports_not_running_and_exits_0(monkeypatch):
    def unavailable(actor, autostart=True, demo=False):
        raise ServiceUnavailable("the workbench service is not running")
    monkeypatch.setattr(common, "CLIENT_FACTORY", unavailable)
    result = runner.invoke(cli.app, ["service", "status", "--json"])
    assert result.exit_code == 0
    assert _json(result) == {"schema": "qcw.service.v1", "running": False, "service": None}


def test_a_command_that_needs_the_service_exits_5_when_it_cannot_start(monkeypatch):
    def unavailable(actor, autostart=True, demo=False):
        raise ServiceUnavailable("the workbench service did not start within 30 s")
    monkeypatch.setattr(common, "CLIENT_FACTORY", unavailable)
    result = runner.invoke(cli.app, ["project", "list", "--json"])
    assert result.exit_code == 5
    assert _json(result) == {"schema": "qcw.error.v1", "code": 5,
                             "error": "the workbench service did not start within 30 s"}


def test_service_stop_asks_the_service_to_stop(cli_client):
    stopped = []
    cli_client.ctx.shutdown = lambda: stopped.append(True)
    result = runner.invoke(cli.app, ["service", "stop", "--json"])
    assert result.exit_code == 0 and stopped == [True]
    assert _json(result)["running"] is False


def test_service_install_applies_the_plan_for_this_system(monkeypatch, tmp_path):
    applied = []
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(service_cmds, "apply_plan", lambda plan: applied.append(plan))
    result = runner.invoke(cli.app, ["service", "install", "--json"])
    body = _json(result)
    assert result.exit_code == 0 and body["schema"] == "qcw.autostart.v1"
    assert body["action"] == "install" and body["installed"] is True
    assert (body["mode"], applied[0].mode) == ("login", "login")
    from qchem_workbench.service.settings import SettingsStore

    assert SettingsStore(tmp_path / "data" / "settings.json").load().start_mode == "login"


def test_project_create_records_the_actor_from_qcw_actor(cli_client, tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "claude-code")
    result = runner.invoke(cli.app, ["project", "create", "Keto", "--path",
                                     str(tmp_path / "keto"), "--json"])
    body = _json(result)
    assert result.exit_code == 0 and body["schema"] == "qcw.project.v1"
    assert (body["project"]["name"], body["project"]["actor"]) == ("Keto", "claude-code")


def test_project_create_with_a_name_in_use_exits_2_with_the_reason(cli_client, tmp_path):
    result = runner.invoke(cli.app, ["project", "create", "test", "--path",
                                     str(tmp_path / "x"), "--json"])
    assert result.exit_code == 2
    assert "a project named 'Test' already exists" in _json(result)["error"]


def test_project_list_lists_every_registered_project(cli_client):
    result = runner.invoke(cli.app, ["project", "list", "--json"])
    assert [p["name"] for p in _json(result)["projects"]] == ["Test"]


def test_connect_starts_the_service_when_it_is_not_running_and_waits_for_it(tmp_path,
                                                                           monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    started = []

    def popen(command, **kwargs):
        started.append(command)
        _pretend_a_service_started(home, held)
        return StillRunning()

    held = []
    versions = iter([None, None, HEALTH])
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda *args: next(versions))
    monkeypatch.setattr("qchem_workbench.cli.client.__version__", "0.1.0")
    try:
        client = connect(home, "agent", popen=popen, sleep=lambda s: None)
    finally:
        held[0].release()
    assert started[0][1:4] == ["-m", "qchem_workbench.service", "run"]
    assert client.actor == "agent"


def test_connect_refuses_a_service_of_another_version(tmp_path, monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    held = []
    _pretend_a_service_started(home, held)
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda *args: "0.0.9")
    try:
        connect(home, None, autostart=False)
    except ServiceUnavailable as exc:
        assert "restart it with: qcw service restart" in str(exc)
    else:
        raise AssertionError("connect accepted a service of another version")
    finally:
        held[0].release()


def test_connect_passes_demo_through_to_the_service_command(tmp_path, monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    started = []

    def popen(command, **kwargs):
        started.append(command)
        _pretend_a_service_started(home, held)
        return StillRunning()

    held = []
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda *args: HEALTH)
    monkeypatch.setattr("qchem_workbench.cli.client.__version__", "0.1.0")
    try:
        connect(home, None, demo=True, popen=popen, sleep=lambda s: None)
    finally:
        held[0].release()
    assert started[0][3:] == ["run", "--home", str(home.root), "--demo"]


def test_connect_reports_at_once_a_service_that_exits_during_start_up(tmp_path, monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda *args: None)
    try:
        connect(home, None, popen=lambda command, **kwargs: Exited(1), sleep=lambda s: None,
                wait_seconds=3600)
    except ServiceUnavailable as exc:
        assert "stopped during start-up with exit code 1" in str(exc)
        assert "service-start.log" in str(exc)
    else:
        raise AssertionError("connect waited for a service that had exited")


def test_connect_names_a_stopping_service_when_the_new_one_finds_the_lock_held(tmp_path,
                                                                             monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda *args: None)
    try:
        connect(home, None, popen=lambda command, **kwargs: Exited(3), sleep=lambda s: None)
    except ServiceUnavailable as exc:
        assert "another workbench service holds the data folder" in str(exc)
    else:
        raise AssertionError("connect accepted a service that did not start")


def test_connect_without_autostart_does_not_start_the_service(tmp_path):
    home = Home(tmp_path / "data")
    home.ensure()
    started = []
    try:
        connect(home, None, autostart=False, popen=lambda c, **k: started.append(c))
    except ServiceUnavailable as exc:
        assert str(exc) == ("the workbench service is not running; start it with: "
                            "qcw service start")
    else:
        raise AssertionError("connect returned without a service")
    assert started == []


def test_service_running_is_true_only_while_a_process_holds_the_lock(tmp_path):
    from qchem_workbench.service.lock import InstanceLock

    home = Home(tmp_path / "data")
    home.ensure()
    assert service_running(home) is False
    lock = InstanceLock(home.lock)
    assert lock.acquire()
    try:
        assert service_running(home) is True
        assert wait_until_stopped(home, 0.0, sleep=lambda s: None) is False
    finally:
        lock.release()
    assert wait_until_stopped(home, 0.0) is True


def test_service_start_with_demo_refuses_a_running_service_without_the_demo_target(cli_client):
    result = runner.invoke(cli.app, ["service", "start", "--demo", "--json"])
    assert result.exit_code == 2
    assert _json(result)["error"] == ("the workbench service already runs without the "
                                      "demonstration target; restart it with: qcw service "
                                      "restart --demo")


def test_service_start_reports_a_running_service(cli_client):
    result = runner.invoke(cli.app, ["service", "start", "--json"])
    assert result.exit_code == 0 and _json(result)["running"] is True


def test_service_status_text_says_where_the_service_runs(cli_client):
    result = runner.invoke(cli.app, ["service", "status"])
    assert result.exit_code == 0
    assert "runs at http://127.0.0.1:8765" in result.stdout


def test_project_show_finds_a_project_by_name_in_any_letter_case(cli_client):
    result = runner.invoke(cli.app, ["project", "show", "TEST", "--json"])
    assert result.exit_code == 0
    assert _json(result)["project"]["project_id"] == cli_client.project_id


def test_project_show_of_an_unknown_project_exits_2(cli_client):
    result = runner.invoke(cli.app, ["project", "show", "nobody", "--json"])
    assert result.exit_code == 2 and _json(result)["code"] == 2


def test_project_register_registers_an_existing_project_folder(cli_client, tmp_path):
    created = runner.invoke(cli.app, ["project", "create", "Moved", "--path",
                                      str(tmp_path / "moved"), "--json"])
    assert created.exit_code == 0
    result = runner.invoke(cli.app, ["project", "register", str(tmp_path / "moved"), "--json"])
    assert result.exit_code == 0 and _json(result)["project"]["name"] == "Moved"


class Pages:
    """A listing of the items a to e, answered a page at a time like GET /jobs."""

    def __init__(self):
        self.calls = []

    def get(self, path, limit, offset, **params):
        self.calls.append((limit, offset))
        items = ["a", "b", "c", "d", "e"]
        return {"items": items[offset:offset + limit], "total": 5, "limit": limit,
                "offset": offset}


def test_fetch_page_with_all_fetches_every_page_from_the_first():
    pages = Pages()
    items, total, offset = fetch_page(pages, "/jobs", False, limit=1, offset=3, every=True,
                                      page_size=2)
    assert (items, total, offset) == (["a", "b", "c", "d", "e"], 5, 0)
    assert pages.calls == [(2, 0), (2, 2), (2, 4)]


def test_fetch_page_fetches_one_window_from_the_offset():
    items, total, offset = fetch_page(Pages(), "/jobs", False, limit=2, offset=1, every=False,
                                      page_size=200)
    assert (items, total, offset) == (["b", "c"], 5, 1)


def test_fetch_page_splits_a_limit_above_the_page_size_into_pages():
    pages = Pages()
    items, _, _ = fetch_page(pages, "/jobs", False, limit=4, offset=0, every=False, page_size=3)
    assert items == ["a", "b", "c", "d"] and pages.calls == [(3, 0), (1, 3)]


def test_count_line_shows_n_of_total():
    assert count_line(3, 12, 0, "jobs") == "3 of 12 jobs"
    assert count_line(3, 12, 5, "jobs") == "3 of 12 jobs, from number 6"


def test_service_client_turns_an_error_response_into_api_error_with_its_detail(cli_client):
    from fastapi.testclient import TestClient

    http = TestClient(cli_client.client.app, base_url="http://127.0.0.1:8765",
                      headers=cli_client.auth())
    try:
        ServiceClient(http).get("/projects/nobody")
    except ApiError as exc:
        assert exc.status == 404 and "nobody" in exc.message
    else:
        raise AssertionError("a 404 was not raised")


def test_qcw_project_rename_prints_the_new_name(cli_client):
    result = runner.invoke(cli.app, ["project", "rename", "Test", "Thesis"])
    assert (result.exit_code, result.output.strip()) == (0, "project Test is now named Thesis")


def test_qcw_project_rename_to_a_name_in_use_exits_2(cli_client, tmp_path):
    runner.invoke(cli.app, ["project", "create", "Other", "--path", str(tmp_path / "o")])
    result = runner.invoke(cli.app, ["project", "rename", "Test", "Other", "--json"])
    assert result.exit_code == 2
    assert "a project named Other already exists" in _json(result)["error"]


def test_service_stop_says_first_what_the_stop_does_to_a_running_job(cli_client, monkeypatch):
    from qchem_workbench.cli import activity

    cli_client.ctx.shutdown = lambda: None
    monkeypatch.setattr(activity, "open_jobs", lambda client: [
        {"state": "running", "not_before": None}])
    result = runner.invoke(cli.app, ["service", "stop"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [
        "1 job is running. If the service stops now, running jobs continue in their containers "
        "and are checked at the next start.",
        "the workbench service has stopped"]


def test_a_windows_folder_without_a_drive_is_refused_instead_of_landing_at_the_drive_root():
    from pathlib import Path

    import pytest
    import typer

    with pytest.raises(typer.Exit):
        common.folder_path(Path("/qcw/projects"), False, windows=True)


def test_a_folder_with_a_drive_or_on_another_system_is_resolved(tmp_path):
    from pathlib import Path

    with_drive = Path("C:/qcw/projects")
    assert common.folder_path(with_drive, False, windows=True) == with_drive.resolve()
    assert common.folder_path(tmp_path, False, windows=False) == tmp_path.resolve()
