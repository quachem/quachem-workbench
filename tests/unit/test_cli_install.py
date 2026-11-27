"""qcw service install and uninstall: whom they install for, the hand-over from a service a
command started, and how the start mode is recorded."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli import service_cmds
from qchem_workbench.service.audit import read_changes
from qchem_workbench.service.home import Home
from qchem_workbench.service.settings import SettingsStore

runner = CliRunner()


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _sudo(monkeypatch, tmp_path, user="ada"):
    """Pretend to run as root through sudo from `user`, on Linux, with no service running."""
    user_home = tmp_path / "home" / user
    monkeypatch.setattr(service_cmds, "_geteuid", lambda: 0)
    monkeypatch.setattr(service_cmds, "_platform", lambda: "linux")
    monkeypatch.setattr(service_cmds, "_getpwnam", lambda name: SimpleNamespace(
        pw_dir=str(user_home), pw_uid=1000, pw_gid=1000))
    monkeypatch.setattr(service_cmds, "_running_client", lambda home, wait_seconds=0.0: None)
    monkeypatch.setenv("SUDO_USER", user)
    monkeypatch.delenv("QCW_HOME", raising=False)
    return user_home


def test_sudo_install_at_boot_installs_for_the_account_that_ran_sudo(monkeypatch, tmp_path):
    user_home = _sudo(monkeypatch, tmp_path)
    applied, chowned = [], []
    monkeypatch.setattr(service_cmds, "apply_plan", applied.append)
    monkeypatch.setattr(os, "chown", lambda path, uid, gid, *, follow_symlinks=True: chowned.append(
        (Path(path), uid, gid, follow_symlinks)), raising=False)
    code, body = _invoke("service", "install", "--at-boot")
    assert code == 0, body
    data = user_home / ".local" / "share" / "qchem-workbench"
    [plan] = applied
    [unit] = plan.write.values()
    assert "User=ada\n" in unit and f"--home {data}" in unit.replace("'", "")
    assert SettingsStore(data / "settings.json").load().start_mode == "boot"
    assert (data / "settings.json", 1000, 1000, False) in chowned
    assert (data / "changes.jsonl", 1000, 1000, False) in chowned
    assert all(follow is False for *_, follow in chowned)


def test_install_run_as_root_without_sudo_is_refused(monkeypatch, tmp_path):
    _sudo(monkeypatch, tmp_path)
    monkeypatch.delenv("SUDO_USER")
    code, body = _invoke("service", "install", "--at-boot")
    assert code == 2 and body["error"] == (
        "the workbench service must not run as root; run qcw service install from your own "
        "account (with sudo for --at-boot)")


def test_a_login_install_under_sudo_is_refused(monkeypatch, tmp_path):
    _sudo(monkeypatch, tmp_path)
    code, body = _invoke("service", "install")
    assert code == 2 and body["error"].startswith("run qcw service install without sudo")


class FakeService:
    def __init__(self, events):
        self.events, self.actor = events, None

    def post(self, path, body=None):
        self.events.append(("post", path))
        return {"stopping": True}

    def patch(self, path, body):
        self.events.append(("patch", path, body, self.actor))
        return {}


def test_install_stops_a_command_started_service_before_the_managed_one_starts(monkeypatch,
                                                                               tmp_path):
    events = []
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(service_cmds, "_platform", lambda: "linux")
    monkeypatch.setattr(service_cmds, "_running_client",
                        lambda home, wait_seconds=0.0: FakeService(events))
    monkeypatch.setattr(service_cmds, "wait_until_stopped",
                        lambda home, seconds: events.append(("stopped",)) or True)
    monkeypatch.setattr(service_cmds, "apply_plan",
                        lambda plan: events.append(("apply", plan.commands[-1])))
    monkeypatch.setenv("QCW_ACTOR", "setup-script")
    code, body = _invoke("service", "install")
    assert code == 0, body
    assert events == [
        ("post", "/service/stop"), ("stopped",),
        ("apply", ("systemctl", "--user", "enable", "--now", "qchem-workbench.service")),
        ("patch", "/settings", {"start_mode": "login"}, "setup-script")]


def test_install_with_no_service_running_records_the_start_mode_in_the_change_log(
        monkeypatch, tmp_path):
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(service_cmds, "apply_plan", lambda plan: None)
    monkeypatch.setenv("QCW_ACTOR", "setup-script")
    code, body = _invoke("service", "install")
    assert code == 0, body
    home = Home(tmp_path / "data")
    assert [(c["route"], c["actor"], c["kind"], c["data"]) for c in read_changes(home.changes)] \
        == [("cli", "setup-script", "settings", {"start_mode": "login"})]
    code, body = _invoke("service", "uninstall")
    assert SettingsStore(home.settings).load().start_mode == "none"
    assert [c["data"] for c in read_changes(home.changes)] == [{"start_mode": "login"},
                                                               {"start_mode": "none"}]


def test_the_api_records_a_start_mode_change_with_the_callers_route(api_env):
    response = api_env.client.patch("/api/v1/settings", json={"start_mode": "boot"},
                                    headers=api_env.auth("setup-script"))
    assert response.status_code == 200 and response.json()["start_mode"] == "boot"
    [change] = read_changes(api_env.ctx.home.changes)
    assert (change["route"], change["actor"], change["data"]) == ("cli", "setup-script",
                                                                  {"start_mode": "boot"})


def test_an_unknown_sudo_user_exits_2_with_the_reason(monkeypatch, tmp_path):
    _sudo(monkeypatch, tmp_path, user="nobody-here")

    def unknown(name):
        raise KeyError(f"getpwnam(): name not found: '{name}'")
    monkeypatch.setattr(service_cmds, "_getpwnam", unknown)
    code, body = _invoke("service", "install", "--at-boot")
    assert (code, body["error"]) == (2, "SUDO_USER is 'nobody-here', which names no account on "
                                        "this computer; run sudo qcw service install --at-boot "
                                        "from your own account")


def test_root_never_writes_through_a_symbolic_link_in_the_data_folder(monkeypatch, tmp_path):
    import pytest

    user_home = _sudo(monkeypatch, tmp_path)
    data = user_home / ".local" / "share" / "qchem-workbench"
    data.mkdir(parents=True)
    target = tmp_path / "elsewhere.json"
    target.write_text("{}", encoding="utf-8")
    try:
        (data / "settings.json").symlink_to(target)
    except OSError:
        pytest.skip("this account cannot create symbolic links")
    applied = []
    monkeypatch.setattr(service_cmds, "apply_plan", applied.append)
    code, body = _invoke("service", "install", "--at-boot")
    assert code == 2 and body["error"].startswith(f"{data / 'settings.json'} is a symbolic link")
    assert applied == [] and target.read_text(encoding="utf-8") == "{}"


def test_the_change_log_is_never_written_through_a_symbolic_link(tmp_path):
    import pytest

    from qchem_workbench.service.audit import record_change
    from qchem_workbench.storage.files import O_NOFOLLOW

    if not O_NOFOLLOW:
        pytest.skip("this system has no O_NOFOLLOW")
    target = tmp_path / "elsewhere"
    target.write_text("", encoding="utf-8")
    (tmp_path / "changes.jsonl").symlink_to(target)
    with pytest.raises(OSError):
        record_change(tmp_path / "changes.jsonl", route="cli", actor=None, kind="settings",
                      data={"start_mode": "boot"})
    assert target.read_text(encoding="utf-8") == ""
