import plistlib
import shlex
import subprocess
from pathlib import Path

import pytest

from qchem_workbench.service.autostart import (
    LABEL,
    RUN_VALUE,
    AutostartError,
    apply_plan,
    plan_install,
    plan_uninstall,
    service_command,
)
from qchem_workbench.service.home import Home


class FakeRegistry:
    def __init__(self):
        self.values = {}

    def set(self, name, value):
        self.values[name] = value

    def delete(self, name):
        self.values.pop(name, None)

    def get(self, name):
        return self.values.get(name)


class FakeRunner:
    def __init__(self, fail=()):
        self.calls, self.fail = [], set(fail)

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        code = 1 if args[0] in self.fail else 0
        return subprocess.CompletedProcess(args, code, stdout="", stderr="refused")


def test_the_service_command_runs_the_service_module_for_the_data_folder(tmp_path):
    home = Home(tmp_path / "data")
    assert service_command(Path("python3"), home) == [
        "python3", "-m", "qchem_workbench.service", "run", "--home", str(home.root)]


def test_windows_runs_pythonw_from_the_run_key_so_no_console_window_opens(tmp_path):
    (tmp_path / "python.exe").write_text("")
    (tmp_path / "pythonw.exe").write_text("")
    home = Home(tmp_path / "data")
    plan = plan_install("win32", python=tmp_path / "python.exe", home=home, user_home=tmp_path)
    assert plan.registry_set == (RUN_VALUE, subprocess.list2cmdline(
        [str(tmp_path / "pythonw.exe"), "-m", "qchem_workbench.service", "run", "--home",
         str(home.root), "--if-not-running"]))
    assert plan.starts_now is False  # the Run value starts it at the next login


def test_macos_writes_a_launch_agent_that_starts_at_login_and_restarts_after_a_crash(tmp_path):
    home = Home(tmp_path / "data")
    plan = plan_install("darwin", python=Path("/usr/bin/python3"), home=home,
                        user_home=tmp_path, uid=501)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    agent = plistlib.loads(content.encode())
    assert agent["RunAtLoad"] is True and agent["KeepAlive"] == {"SuccessfulExit": False}
    assert agent["ProgramArguments"][1:4] == ["-m", "qchem_workbench.service", "run"]
    assert plan.commands == (("launchctl", "bootstrap", "gui/501", str(path)),)


def test_linux_writes_a_user_unit_that_restarts_on_failure_and_enables_it(tmp_path):
    home = Home(tmp_path / "data")
    plan = plan_install("linux", python=Path("python3"), home=home, user_home=tmp_path)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / ".config" / "systemd" / "user" / "qchem-workbench.service"
    assert "Restart=on-failure" in content and "WantedBy=default.target" in content
    command = shlex.join(["python3", "-m", "qchem_workbench.service", "run", "--home",
                          str(home.root), "--if-not-running"])
    assert f"ExecStart={command}\n" in content
    assert "RestartPreventExitStatus=3\n" in content and plan.starts_now is True
    assert plan.commands == (("systemctl", "--user", "daemon-reload"),
                             ("systemctl", "--user", "enable", "--now",
                              "qchem-workbench.service"))


def test_windows_boot_mode_creates_a_scheduled_task_that_runs_at_boot_as_the_researcher(
    tmp_path,
):
    home = Home(tmp_path / "data")
    plan = plan_install("win32", python=tmp_path / "python.exe", home=home, user_home=tmp_path,
                        user="ada", mode="boot")
    [(xml_path, xml)] = plan.write.items()
    assert xml_path == home.root / "boot-task.xml" and plan.needs_admin is True
    assert "<BootTrigger>" in xml and "<UserId>ada</UserId>" in xml
    assert "<LogonType>S4U</LogonType>" in xml and "<RestartOnFailure>" in xml
    assert "-m qchem_workbench.service run --home" in xml
    assert plan.commands == (("schtasks", "/Create", "/TN", "qchem-workbench", "/XML",
                              str(xml_path), "/F"),
                             ("schtasks", "/Run", "/TN", "qchem-workbench"))
    assert "--if-not-running</Arguments>" in xml
    assert "Docker Desktop" in plan.description and "administrator" in plan.description


def test_macos_boot_mode_writes_a_launch_daemon_that_runs_as_the_researcher(tmp_path):
    plan = plan_install("darwin", python=Path("/usr/bin/python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path, user="ada", mode="boot", system_root=tmp_path)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / "Library" / "LaunchDaemons" / f"{LABEL}.plist"
    daemon = plistlib.loads(content.encode())
    assert daemon["UserName"] == "ada" and daemon["RunAtLoad"] is True
    assert plan.commands == (("launchctl", "bootstrap", "system", str(path)),)
    assert plan.needs_admin is True


def test_linux_boot_mode_writes_a_system_unit_that_runs_as_the_researcher(tmp_path):
    plan = plan_install("linux", python=Path("python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path, user="ada", mode="boot", system_root=tmp_path)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / "etc" / "systemd" / "system" / "qchem-workbench.service"
    assert "User=ada" in content and "WantedBy=multi-user.target" in content
    assert "After=network-online.target docker.service" in content
    assert plan.commands == (("systemctl", "daemon-reload"),
                             ("systemctl", "enable", "--now", "qchem-workbench.service"))


def test_a_boot_install_without_administrator_rights_names_the_rights_it_needs(tmp_path,
                                                                             monkeypatch):
    plan = plan_install("linux", python=Path("python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path, user="ada", mode="boot", system_root=tmp_path)

    def refused(self, *args, **kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(Path, "write_text", refused)
    with pytest.raises(AutostartError, match="needs administrator rights"):
        apply_plan(plan, runner=FakeRunner(), registry=FakeRegistry())


def test_applying_a_plan_writes_its_files_sets_the_registry_and_runs_its_commands(tmp_path):
    registry, runner = FakeRegistry(), FakeRunner()
    linux = plan_install("linux", python=Path("/usr/bin/python3"), home=Home(tmp_path / "d"),
                         user_home=tmp_path)
    apply_plan(linux, runner=runner, registry=registry)
    assert next(iter(linux.write)).is_file()
    assert runner.calls[-1] == ["systemctl", "--user", "enable", "--now",
                                "qchem-workbench.service"]
    windows = plan_install("win32", python=tmp_path / "python.exe", home=Home(tmp_path / "d"),
                           user_home=tmp_path)
    apply_plan(windows, runner=runner, registry=registry)
    assert registry.get(RUN_VALUE) == windows.registry_set[1]


def test_uninstalling_removes_what_installing_created_in_either_mode(tmp_path):
    registry, runner = FakeRegistry(), FakeRunner()
    home = Home(tmp_path / "d")
    for mode in ("login", "boot"):
        for platform in ("win32", "linux", "darwin"):
            apply_plan(plan_install(platform, python=tmp_path / "python.exe", home=home,
                                    user_home=tmp_path, uid=501, user="ada", mode=mode,
                                    system_root=tmp_path), runner=runner, registry=registry)
            apply_plan(plan_uninstall(platform, home=home, user_home=tmp_path, uid=501,
                                      mode=mode, system_root=tmp_path),
                       runner=runner, registry=registry)
    assert registry.values == {}
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
    assert ["schtasks", "/Delete", "/TN", "qchem-workbench", "/F"] in runner.calls


def test_a_failed_required_command_raises_with_its_error(tmp_path):
    plan = plan_install("linux", python=Path("/usr/bin/python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path)
    with pytest.raises(AutostartError, match="systemctl --user daemon-reload failed: refused"):
        apply_plan(plan, runner=FakeRunner(fail={"systemctl"}), registry=FakeRegistry())


def test_a_managed_service_command_exits_0_when_another_service_holds_the_data_folder(
        tmp_path, monkeypatch):
    from qchem_workbench.service import __main__ as entry

    monkeypatch.setattr(entry, "run_service", lambda home, demo: 3)
    assert entry.main(["run", "--home", str(tmp_path), "--if-not-running"]) == 0
    assert entry.main(["run", "--home", str(tmp_path)]) == 3


def test_the_macos_agent_and_daemon_run_the_command_that_exits_0_when_a_service_runs(
        tmp_path):
    home = Home(tmp_path / "data")
    for mode in ("login", "boot"):
        plan = plan_install("darwin", python=Path("/usr/bin/python3"), home=home,
                            user_home=tmp_path, uid=501, user="ada", mode=mode,
                            system_root=tmp_path)
        [content] = plan.write.values()
        agent = plistlib.loads(content.encode())
        assert agent["ProgramArguments"] == [str(Path("/usr/bin/python3")), "-m",
                                             "qchem_workbench.service", "run", "--home",
                                             str(home.root), "--if-not-running"]
        assert agent["KeepAlive"] == {"SuccessfulExit": False}


def test_the_linux_system_unit_does_not_restart_a_service_that_found_another_running(
        tmp_path):
    home = Home(tmp_path / "data")
    plan = plan_install("linux", python=Path("python3"), home=home, user_home=tmp_path,
                        user="ada", mode="boot", system_root=tmp_path)
    [content] = plan.write.values()
    assert "User=ada\n" in content and "RestartPreventExitStatus=3\n" in content
    assert "--if-not-running\n" in content


def test_the_windows_boot_caveat_names_the_credential_manager_limit(tmp_path):
    plan = plan_install("win32", python=tmp_path / "python.exe", home=Home(tmp_path / "data"),
                        user_home=tmp_path, user="ada", mode="boot")
    assert ("probably cannot read the SMTP password from Windows Credential Manager"
            in plan.description)
