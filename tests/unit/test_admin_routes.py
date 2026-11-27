import json

import pytest

from qchem_workbench.api import admin
from qchem_workbench.service.autostart import AutostartError


@pytest.fixture
def applied(monkeypatch):
    """Replace the commands that change the computer with a record of the plans that would run."""
    plans = []
    monkeypatch.setattr(admin, "apply_plan", lambda plan: plans.append((plan.action, plan.mode)))
    return plans


def _platform(monkeypatch, name, elevated=False):
    monkeypatch.setattr(admin, "_platform", lambda: name)
    monkeypatch.setattr(admin, "is_elevated", lambda: elevated)


def _changes(api_env):
    path = api_env.ctx.home.changes
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] \
        if path.exists() else []


def _put(api_env, mode, client=None):
    return (client or api_env.browser()).put("/api/v1/service/start-mode", json={"mode": mode})


def test_the_start_mode_comes_with_the_caveats_of_each_choice(api_env, monkeypatch):
    _platform(monkeypatch, "win32")
    body = api_env.client.get("/api/v1/service/start-mode", headers=api_env.auth()).json()
    assert body["mode"] == "none" and "administrator rights" in body["help"]["boot"]
    assert "Credential Manager" in body["help"]["boot"]
    assert body["boot_can_be_set_here"] is False
    assert "administrator terminal" in body["boot_command"]


def test_on_linux_and_macos_the_boot_command_is_sudo(api_env, monkeypatch):
    for name in ("linux", "darwin"):
        _platform(monkeypatch, name)
        body = api_env.browser().get("/api/v1/service/start-mode").json()
        assert body["boot_command"] == "sudo qcw service install --at-boot"
        assert body["boot_can_be_set_here"] is False


def test_only_the_browser_changes_how_the_service_starts(api_env, applied):
    r = api_env.client.put("/api/v1/service/start-mode", json={"mode": "login"},
                           headers=api_env.auth())
    assert r.status_code == 403 and applied == []
    unsigned = api_env.client.put("/api/v1/service/start-mode", json={"mode": "login"})
    assert unsigned.status_code == 401


def test_a_browser_installs_the_login_start_and_the_change_is_logged_with_route_and_actor(
        api_env, applied, monkeypatch):
    _platform(monkeypatch, "linux")
    r = _put(api_env, "login")
    assert r.status_code == 200 and r.json()["start_mode"] == "login"
    assert applied == [("install", "login")]
    assert api_env.ctx.settings.load().start_mode == "login"
    (entry,) = _changes(api_env)
    assert (entry["route"], entry["kind"], entry["data"]) == (
        "interface", "settings", {"start_mode": "login"})
    assert "actor" in entry


def test_the_login_start_is_removed_with_none(api_env, applied, monkeypatch):
    _platform(monkeypatch, "linux")
    _put(api_env, "login")
    r = _put(api_env, "none")
    assert r.json()["start_mode"] == "none"
    assert applied == [("install", "login"), ("uninstall", "login")]


def test_choosing_the_mode_already_set_changes_nothing_and_logs_nothing(api_env, applied,
                                                                         monkeypatch):
    _platform(monkeypatch, "linux")
    assert _put(api_env, "none").status_code == 200
    _put(api_env, "login")
    applied.clear()
    before = len(_changes(api_env))
    assert _put(api_env, "login").status_code == 200
    assert applied == [] and len(_changes(api_env)) == before


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_boot_on_linux_and_macos_is_refused_with_the_sudo_command_and_nothing_changes(
        api_env, applied, monkeypatch, platform):
    _platform(monkeypatch, platform)
    r = _put(api_env, "boot")
    assert r.status_code == 409
    assert "sudo qcw service install --at-boot" in r.json()["detail"]
    assert applied == [] and api_env.ctx.settings.load().start_mode == "none"
    assert _changes(api_env) == []


def test_leaving_the_boot_mode_on_linux_is_refused_with_the_sudo_uninstall_command(
        api_env, applied, monkeypatch):
    _platform(monkeypatch, "linux")
    api_env.ctx.settings.update(start_mode="boot")
    r = _put(api_env, "login")
    assert r.status_code == 409 and "sudo qcw service uninstall --at-boot" in r.json()["detail"]
    assert applied == [] and api_env.ctx.settings.load().start_mode == "boot"


def test_boot_on_windows_needs_an_administrator_terminal_unless_the_service_has_those_rights(
        api_env, applied, monkeypatch):
    _platform(monkeypatch, "win32", elevated=False)
    r = _put(api_env, "boot")
    assert r.status_code == 409 and "administrator terminal" in r.json()["detail"]
    assert "qcw service install --at-boot" in r.json()["detail"] and applied == []
    _platform(monkeypatch, "win32", elevated=True)
    ok = _put(api_env, "boot")
    assert ok.status_code == 200 and ok.json()["start_mode"] == "boot"
    assert applied == [("install", "boot")]


def test_a_new_start_is_installed_before_the_old_one_is_removed(api_env, applied, monkeypatch):
    _platform(monkeypatch, "win32", elevated=True)
    _put(api_env, "login")
    applied.clear()
    assert _put(api_env, "boot").status_code == 200
    assert applied == [("install", "boot"), ("uninstall", "login")]


def test_a_failed_autostart_command_is_409_with_its_message_and_leaves_the_setting(
        api_env, monkeypatch):
    _platform(monkeypatch, "linux")

    def fail(plan):
        raise AutostartError("systemctl --user enable --now qchem-workbench.service failed: "
                             "no such file")

    monkeypatch.setattr(admin, "apply_plan", fail)
    r = _put(api_env, "login")
    assert r.status_code == 409 and "systemctl --user enable" in r.json()["detail"]
    assert api_env.ctx.settings.load().start_mode == "none" and _changes(api_env) == []


def test_a_platform_without_autostart_is_409_with_the_reason(api_env, monkeypatch):
    _platform(monkeypatch, "freebsd14")
    r = _put(api_env, "login")
    assert r.status_code == 409 and "not supported on freebsd14" in r.json()["detail"]


def test_the_route_takes_a_mode_and_nothing_else_so_it_never_accepts_a_password(api_env, applied):
    browser = api_env.browser()
    for body in ({"mode": "login", "password": "x"}, {"mode": "sometimes"}, {}):
        assert browser.put("/api/v1/service/start-mode", json=body).status_code == 422
    assert applied == []


def test_the_user_is_not_asked_for_anything_the_boot_command_runs_in_their_own_terminal():
    assert "sudo" in admin.BOOT_COMMANDS["linux"] and "sudo" in admin.BOOT_COMMANDS["darwin"]
    assert "password" not in " ".join(admin.BOOT_COMMANDS.values()).lower()


def test_when_the_settings_cannot_be_written_the_new_start_is_removed_again(
        api_env, applied, monkeypatch):
    _platform(monkeypatch, "linux")

    def broken(**changes):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(api_env.ctx.settings, "update", broken)
    r = _put_unraised(api_env, "login")
    assert r.status_code == 507
    assert applied == [("install", "login"), ("uninstall", "login")]
    assert api_env.ctx.settings.load().start_mode == "none"


def _put_unraised(api_env, mode):
    from fastapi.testclient import TestClient

    creds = api_env.ctx.credentials
    session = creds.redeem_code(creds.issue_code())
    browser = TestClient(api_env.client.app, base_url="http://127.0.0.1:8765",
                         raise_server_exceptions=False,
                         headers={"Origin": "http://127.0.0.1:8765",
                                  "X-QCW-Session-Key": session.key},
                         cookies={"qcw_session": session.session})
    return browser.put("/api/v1/service/start-mode", json={"mode": mode})


def test_when_the_second_step_of_a_switch_fails_the_first_is_undone_too(api_env, monkeypatch):
    _platform(monkeypatch, "win32", elevated=True)
    ran = []

    def apply(plan):
        ran.append((plan.action, plan.mode))
        if (plan.action, plan.mode) == ("uninstall", "login") and ran.count(
                ("uninstall", "login")) == 1:
            raise AutostartError("reg delete failed")

    monkeypatch.setattr(admin, "apply_plan", apply)
    api_env.ctx.settings.update(start_mode="login")
    r = _put(api_env, "boot")
    assert r.status_code == 409 and "reg delete failed" in r.json()["detail"]
    # install boot, the failed removal of login, then the undo in reverse order
    assert ran == [("install", "boot"), ("uninstall", "login"), ("install", "login"),
                   ("uninstall", "boot")]
    assert api_env.ctx.settings.load().start_mode == "login"


def test_when_the_change_log_cannot_be_written_the_entry_and_the_setting_are_put_back(
        api_env, applied, monkeypatch):
    _platform(monkeypatch, "linux")

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(admin, "record_change", full)
    assert _put_unraised(api_env, "login").status_code == 507
    assert applied == [("install", "login"), ("uninstall", "login")]
    assert api_env.ctx.settings.load().start_mode == "none"


def test_a_failure_while_undoing_is_logged_and_does_not_hide_the_original_error(
        api_env, monkeypatch, caplog):
    _platform(monkeypatch, "linux")
    calls = []

    def apply(plan):
        calls.append(plan.action)
        if plan.action == "uninstall":
            raise AutostartError("cannot undo")

    monkeypatch.setattr(admin, "apply_plan", apply)
    monkeypatch.setattr(api_env.ctx.settings, "update",
                        lambda **c: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with caplog.at_level("ERROR", logger="qchem_workbench.service"):
        r = _put_unraised(api_env, "login")
    assert r.status_code == 507 and calls == ["install", "uninstall"]
    assert "could not undo" in caplog.text
