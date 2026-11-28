import sys

from qchem_workbench.service.inhibit import (
    CommandInhibitor,
    NullInhibitor,
    WindowsInhibitor,
    make_inhibitor,
)

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


class FakeKernel32:
    def __init__(self):
        self.calls = []

    def SetThreadExecutionState(self, flags):  # noqa: N802 (the Windows API name)
        self.calls.append(flags)
        return ES_CONTINUOUS


class FakeProc:
    def __init__(self, args):
        self.args, self.alive, self.stdin = args, True, self

    def close(self):
        self.stdin_closed = True

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.alive = False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.alive = False


class FakePopen:
    def __init__(self):
        self.started = []

    def __call__(self, args, **kwargs):
        proc = FakeProc(args)
        self.started.append(proc)
        return proc


def test_windows_requests_system_required_while_active_and_clears_it_when_idle():
    kernel32 = FakeKernel32()
    inhibitor = WindowsInhibitor(kernel32)
    inhibitor.set_active(True, "jobs are running")
    inhibitor.set_active(True, "jobs are running")  # unchanged, so no second call
    inhibitor.set_active(False, "")
    inhibitor.release()
    assert kernel32.calls == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS, ES_CONTINUOUS]


def test_the_sleep_line_names_no_operating_system_function():
    inhibitor = WindowsInhibitor(FakeKernel32())
    inhibitor.set_active(True, "jobs are running")
    line = inhibitor.status()
    inhibitor.release()
    assert line == ("the computer is kept from going to sleep on its own while jobs are "
                    "queued or running")


def test_macos_runs_caffeinate_for_the_service_process_only_while_active():
    popen = FakePopen()
    inhibitor = make_inhibitor("darwin", popen=popen, which=lambda name: "/usr/bin/" + name,
                               pid=4242)
    inhibitor.set_active(True, "jobs are running")
    assert popen.started[0].args == ["caffeinate", "-i", "-w", "4242"]
    assert inhibitor.status() == ("the computer is kept from going to sleep on its own while "
                                  "jobs are queued or running")
    inhibitor.set_active(False, "")
    assert popen.started[0].alive is False
    assert inhibitor.status() == "sleep is allowed: no job is queued or running"


def test_linux_holds_a_systemd_inhibitor_lock_that_ends_with_the_service():
    popen = FakePopen()
    inhibitor = make_inhibitor("linux", popen=popen, which=lambda name: "/usr/bin/" + name)
    inhibitor.set_active(True, "workbench jobs are queued or running")
    assert popen.started[0].args == [
        "systemd-inhibit", "--what=sleep:idle", "--who=qchem-workbench",
        "--why=workbench jobs are queued or running", "--mode=block",
        sys.executable, "-c", "import sys; sys.stdin.read()"]
    inhibitor.release()
    assert popen.started[0].alive is False


def test_a_child_that_ended_on_its_own_is_started_again_when_jobs_are_still_active():
    popen = FakePopen()
    inhibitor = CommandInhibitor(lambda reason: ["keep-awake"], "keep-awake", popen)
    inhibitor.set_active(True, "x")
    popen.started[0].alive = False
    inhibitor.set_active(True, "x")
    assert len(popen.started) == 2


def test_linux_without_systemd_inhibit_reports_that_sleep_cannot_be_prevented():
    inhibitor = make_inhibitor("linux", which=lambda name: None)
    assert isinstance(inhibitor, NullInhibitor)
    assert inhibitor.status() == ("systemd-inhibit was not found, so the computer may sleep "
                                  "while jobs run")


def test_make_inhibitor_uses_the_windows_api_on_windows():
    inhibitor = make_inhibitor("win32", kernel32=FakeKernel32())
    assert isinstance(inhibitor, WindowsInhibitor)
    inhibitor.release()


def test_windows_keeps_nothing_awake_when_a_late_pass_asks_after_release():
    kernel32 = FakeKernel32()
    inhibitor = WindowsInhibitor(kernel32)
    inhibitor.set_active(True, "jobs are running")
    inhibitor.release()
    inhibitor.set_active(True, "jobs are running")  # a scheduler pass that ended late
    inhibitor.release()
    assert kernel32.calls == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS]
    assert inhibitor.status() == "sleep is allowed: no job is queued or running"


def test_a_command_inhibitor_starts_no_child_after_release():
    popen = FakePopen()
    inhibitor = CommandInhibitor(lambda reason: ["caffeinate", "-i"], "caffeinate -i", popen)
    inhibitor.set_active(True, "jobs are running")
    inhibitor.release()
    inhibitor.set_active(True, "jobs are running")
    assert len(popen.started) == 1 and popen.started[0].alive is False
