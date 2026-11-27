"""Every child process the workbench starts asks Windows for no console window
(core/processes.py), and passes no Windows option on other systems."""

import subprocess
import sys
from types import SimpleNamespace

import pytest

from qchem_workbench.cli import client
from qchem_workbench.core.processes import (
    CREATE_NEW_PROCESS_GROUP,
    CREATE_NO_WINDOW,
    DETACHED_PROCESS,
    hidden_window_options,
)
from qchem_workbench.executors import local
from qchem_workbench.runner import device
from qchem_workbench.service.autostart import AutostartPlan, apply_plan
from qchem_workbench.service.home import Home
from qchem_workbench.service.inhibit import CommandInhibitor


class Recorder:
    """A stand-in for subprocess.run or subprocess.Popen that records each call's options."""

    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(args=args, returncode=0, stdout="", stderr="",
                               poll=lambda: None, stdin=None)


@pytest.fixture(params=["win32", "linux", "darwin"])
def platform(request, monkeypatch):
    monkeypatch.setattr(sys, "platform", request.param)
    return request.param


def _expected_flags(platform, extra=0):
    return CREATE_NO_WINDOW | extra if platform == "win32" else None


def test_the_windows_flag_values_are_microsofts():
    assert (CREATE_NO_WINDOW, CREATE_NEW_PROCESS_GROUP, DETACHED_PROCESS) == (
        0x08000000, 0x00000200, 0x00000008)
    if sys.platform == "win32":
        assert (CREATE_NO_WINDOW, CREATE_NEW_PROCESS_GROUP, DETACHED_PROCESS) == (
            subprocess.CREATE_NO_WINDOW, subprocess.CREATE_NEW_PROCESS_GROUP,
            subprocess.DETACHED_PROCESS)


def test_hidden_window_options_on_windows_ask_for_no_console_window(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert hidden_window_options() == {"creationflags": 0x08000000}


def test_hidden_window_options_on_windows_add_the_extra_flags_given(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    assert hidden_window_options(CREATE_NEW_PROCESS_GROUP) == {"creationflags": 0x08000200}


@pytest.mark.parametrize("name", ["linux", "darwin"])
def test_hidden_window_options_elsewhere_are_empty_even_with_extra_windows_flags(monkeypatch,
                                                                                  name):
    monkeypatch.setattr(sys, "platform", name)
    assert hidden_window_options() == {}
    assert hidden_window_options(CREATE_NEW_PROCESS_GROUP) == {}


def test_docker_commands_start_with_no_window_on_windows_and_no_flags_elsewhere(platform,
                                                                              monkeypatch):
    run = Recorder()
    monkeypatch.setattr(local.subprocess, "run", run)
    local._default_runner(["docker", "ps"])
    (options,) = run.calls
    assert options.get("creationflags") == _expected_flags(platform)
    assert options["capture_output"] is True and options["timeout"] == 60.0


def test_the_gpu_probe_starts_with_no_window_on_windows_and_no_flags_elsewhere(platform,
                                                                             monkeypatch):
    run = Recorder()
    monkeypatch.setattr(device.subprocess, "run", run)
    device.probe_gpu_detailed()
    (options,) = run.calls
    assert options.get("creationflags") == _expected_flags(platform)
    assert options["capture_output"] is True and options["timeout"] == 180


def test_the_sleep_inhibitor_child_starts_with_no_window_on_windows_and_no_flags_elsewhere(
        platform):
    popen = Recorder()
    inhibitor = CommandInhibitor(lambda reason: ["caffeinate", "-i"], "caffeinate -i", popen)
    inhibitor.set_active(True, "jobs are running")
    (options,) = popen.calls
    assert options.get("creationflags") == _expected_flags(platform)
    assert options["stdin"] is subprocess.PIPE


def test_autostart_commands_start_with_no_window_on_windows_and_no_flags_elsewhere(platform):
    runner = Recorder()
    plan = AutostartPlan(platform="win32", action="install", mode="boot",
                         description="test", optional_commands=(("schtasks", "/End"),),
                         commands=(("schtasks", "/Run"),))
    apply_plan(plan, runner=runner)
    assert [options.get("creationflags") for options in runner.calls] == [
        _expected_flags(platform)] * 2
    assert all(options["capture_output"] is True for options in runner.calls)


def test_the_detached_service_on_windows_has_no_window_and_its_own_process_group_without_detaching(  # noqa: E501
        monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    popen = Recorder()
    client.start_detached(Home(tmp_path / "data"), popen)
    (options,) = popen.calls
    assert options["creationflags"] == CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    assert not options["creationflags"] & DETACHED_PROCESS
    assert "start_new_session" not in options and options["stdin"] is subprocess.DEVNULL


@pytest.mark.parametrize("name", ["linux", "darwin"])
def test_the_detached_service_elsewhere_starts_a_new_session_with_no_windows_flags(
        monkeypatch, tmp_path, name):
    monkeypatch.setattr(sys, "platform", name)
    popen = Recorder()
    client.start_detached(Home(tmp_path / "data"), popen)
    (options,) = popen.calls
    assert options["start_new_session"] is True and "creationflags" not in options


def test_a_docker_command_started_with_no_window_still_returns_its_output_and_exit_code():
    done = local._default_runner([sys.executable, "-c",
                                  "import sys; print('out'); print('err', file=sys.stderr); "
                                  "sys.exit(3)"])
    assert (done.stdout, done.stderr, done.returncode) == ("out\n", "err\n", 3)


def test_a_docker_command_started_with_no_window_still_stops_at_its_timeout(monkeypatch):
    monkeypatch.setattr(local, "command_timeout", lambda args: 0.5)
    with pytest.raises(local.CommandTimedOut, match="did not finish within 0.5 s"):
        local._default_runner([sys.executable, "-c", "import time; time.sleep(30)"])
