import shutil
import subprocess

import pytest
from test_remote_commands import ALLOWED, JOB_DIR, REFUSED, ROOT

from qchem_workbench.remote.automation import guard_script
from qchem_workbench.remote.commands import allowed_on_automation

SH = shutil.which("sh")
pytestmark = pytest.mark.skipif(SH is None, reason="needs a POSIX sh")
STUBS = ("mkdir", "tar", "sbatch", "squeue", "sacct", "scancel", "scontrol", "tail", "rm", "bash",
         "id")
INJECTIONS = [
    "scancel 4242; rm -rf ~",
    "squeue -u clg_test -h -o %i:%j:%T:%r && id",
    f"mkdir -p {ROOT}/jobs/*",
    f"tar -xf - -C {ROOT}/jobs/../../x",
    "scancel $(id)",
    "scancel 4242\nid",
    "",
    "scancel  4242",  # an empty word between two spaces
    " scancel 4242",
    "scancel 4242 ",
    "sacct -j 1234567890123 -X -n -P -o JobID,JobName,State,ExitCode,Reason",  # 13 digits
    "sacct -j 1234567890123 -n -P -o JobID,JobName,State,ExitCode,Reason",
    "sacct -j 4242 -n -P -o JobID,JobName,State,ExitCode,Reason,MaxRSS",
    "sacct -j " + ",".join(["1"] * 1001) + " -X -n -P -o JobID,JobName,State,ExitCode,Reason",
]


def _posix(path):
    text = path.as_posix()
    return "/" + text[0].lower() + text[2:] if text[1:2] == ":" else text


@pytest.fixture
def guard(tmp_path):
    script = tmp_path / "qcw-remote-guard"
    script.write_text(guard_script(), encoding="utf-8", newline="\n")
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name in STUBS:
        stub = stubs / name
        stub.write_text('#!/bin/sh\necho "QCW-RAN ${0##*/} $*"\n', encoding="utf-8",
                        newline="\n")
        stub.chmod(0o755)

    def run(command):
        env = {"PATH": _posix(stubs), "SSH_ORIGINAL_COMMAND": command}
        proc = subprocess.run([SH, str(script), ROOT, "clg_test"], env=env,
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr
    return run


@pytest.mark.parametrize("argv", ALLOWED)
def test_the_guard_runs_each_command_the_executor_sends_unchanged(guard, argv):
    code, out, _ = guard(" ".join(argv))
    assert code == 0
    assert out.strip() == "QCW-RAN " + " ".join(argv)


@pytest.mark.parametrize("argv", REFUSED)
def test_the_guard_refuses_every_command_the_grammar_refuses(guard, argv):
    code, out, err = guard(" ".join(argv))
    assert (code, out) == (126, "")
    assert err.startswith("qcw-remote-guard: refused:")


@pytest.mark.parametrize("command", INJECTIONS)
def test_the_guard_refuses_shell_syntax_globs_and_empty_commands(guard, command):
    code, out, _ = guard(command)
    assert (code, out) == (126, "")
    assert allowed_on_automation(command.split(" "), ROOT, "clg_test") is False


def test_the_guard_refuses_a_job_folder_of_another_root(guard):
    code, _, _ = guard(f"mkdir -p /home/other/qcw/jobs/{JOB_DIR.rsplit('/', 1)[1]}")
    assert code == 126
