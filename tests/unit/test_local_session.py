"""A workbench on the cluster itself runs Slurm's commands without SSH (remote/local_session.py).
The commands here are real ones on this computer, with a small stand-in for Slurm's."""

import io
import sys
import time

import pytest
from conftest import JOB_A, make_bundle
from pydantic import ValidationError

from qchem_workbench.executors.base import Allocation
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.jobs.targets import (
    AutomationConfig,
    RemoteConfig,
    SlurmConfig,
    TargetConfig,
)
from qchem_workbench.remote.session import CommandTimedOut, OutputTooLarge, TransferStalled

posix = pytest.mark.skipif(sys.platform == "win32", reason="clusters run Linux")

SBATCH = """#!/bin/sh
env | grep -E '^(SLURM|SBATCH)_' > "$HOME/inherited"
cp "$2" "$HOME/submitted.sh"
echo 4242
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder whose login files add a stand-in sbatch to PATH and print a greeting, for a
    workbench that itself runs in Slurm job 77."""
    home = tmp_path / "login-home"
    (home / "slurm").mkdir(parents=True)
    (home / "slurm" / "sbatch").write_text(SBATCH)
    (home / "slurm" / "sbatch").chmod(0o755)
    (home / ".bash_profile").write_text(
        'echo "Welcome to the cluster"\nexport PATH="$HOME/slurm:$PATH" SITE=here\n')
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SLURM_JOB_ID", "77")
    monkeypatch.setenv("SLURM_MEM_PER_NODE", "2048")
    monkeypatch.setenv("SBATCH_PARTITION", "portal")
    monkeypatch.setenv("VIRTUAL_ENV", "/opt/workbench")
    return home


def _target(home, **fields):
    remote = RemoteConfig(connection="local", host="hpc.example.org", username="alex",
                          remote_root=(home / "quachem").as_posix(),
                          slurm=SlurmConfig(partition="compute"), **fields)
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, engine="stub", remote=remote)


@pytest.fixture
def local(hub, home):
    hub.set_config(_target(home))
    assert hub.wait_until_settled("hpc", 30).interactive == "open"
    return hub


def _run(hub, command, **fields):
    return hub.run("hpc", command, agent=False, **fields)


@posix
def test_the_connection_opens_by_itself_and_asks_nothing(local):
    snap = local.snapshot("hpc")
    assert snap.summary == "connected" and snap.waiting_prompts == 0
    assert "sbatch" in snap.facts.tools
    assert snap.message == (
        "The workbench runs on hpc.example.org and uses its Slurm directly. The workbench checks "
        "this target's jobs no more often than every 2 minutes.")


@posix
def test_a_submitted_job_inherits_nothing_from_the_workbenchs_own_slurm_job(
        local, home, tmp_path, remote_clock):
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", local, lambda job_id: bundles / job_id, clock=remote_clock)
    make_bundle(bundles / JOB_A, job_id=JOB_A)
    submission = executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8), begin_at=None)
    assert submission.handle == "slurm:4242"
    assert (home / "inherited").read_text() == ""
    assert "#SBATCH --partition=compute" in (home / "submitted.sh").read_text()
    assert (home / "quachem" / "jobs" / JOB_A / "bundle.json").is_file()


@posix
def test_commands_get_the_login_environment_and_not_the_workbenchs(local):
    result = _run(local, 'echo "$SITE ${VIRTUAL_ENV:-none} ${SLURM_JOB_ID:-none}"')
    assert result.text == "here none none\n"


@posix
def test_a_command_reports_its_exit_status_and_error_text(local):
    result = _run(local, "echo out; echo wrong >&2; exit 3")
    assert (result.exit_status, result.text, result.stderr) == (3, "out\n", "wrong\n")


@posix
def test_a_command_that_takes_too_long_is_stopped_with_everything_it_started(local, home):
    with pytest.raises(CommandTimedOut):
        _run(local, "(sleep 2; touch $HOME/still-running) & wait", timeout=0.5)
    time.sleep(2.5)
    assert not (home / "still-running").exists()
    assert _run(local, "echo still open").text == "still open\n"


@posix
def test_an_upload_and_a_copy_back_keep_every_byte(local, home):
    data = bytes(range(256)) * 8192  # 2 MiB, more than a pipe holds
    path = (home / "copy").as_posix()
    done = local.stream_in("hpc", f"cat > {path}", iter([data[:1000], data[1000:]]),
                           idle_seconds=20)
    assert done.exit_status == 0 and (home / "copy").read_bytes() == data
    sink = io.BytesIO()
    result = local.stream("hpc", f"cat {path}", sink, agent=False, idle_seconds=20,
                          max_bytes=len(data))
    assert result.exit_status == 0 and sink.getvalue() == data


@posix
def test_a_copy_larger_than_its_limit_is_stopped(local):
    with pytest.raises(OutputTooLarge):
        local.stream("hpc", "head -c 5000 /dev/zero", io.BytesIO(), agent=False,
                     idle_seconds=20, max_bytes=4000)


@posix
def test_an_upload_that_the_command_stops_reading_is_reported_as_stalled(local):
    with pytest.raises(TransferStalled):
        local.stream_in("hpc", "sleep 30", iter([b"x" * 4_000_000]), idle_seconds=0.5)


@pytest.mark.skipif(sys.platform != "win32", reason="the message for Windows")
def test_a_local_connection_on_windows_says_that_it_needs_the_cluster(hub, tmp_path):
    hub.set_config(TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        connection="local", host="hpc.example.org", username="alex", remote_root="/home/alex/qcw",
        slurm=SlurmConfig(partition="compute"))))
    snap = hub.wait_until_settled("hpc", 10)
    assert (snap.interactive, snap.last_error) == (
        "closed", "The workbench can use Slurm without SSH only when it runs on the cluster "
                  "itself.")


def test_only_a_slurm_target_without_an_automation_host_can_be_local():
    remote = {"connection": "local", "host": "hpc.example.org", "username": "alex",
              "remote_root": "/home/alex/qcw"}
    with pytest.raises(ValidationError, match="only a slurm target can use a local connection"):
        TargetConfig(name="ws", kind="ssh", remote=RemoteConfig(**remote))
    automation = AutomationConfig(host="robot.example.org", identity_file="/k",
                                  source_addresses=("203.0.113.7",))
    with pytest.raises(ValidationError, match="needs no automation host"):
        TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
            **remote, slurm=SlurmConfig(partition="compute"), automation=automation))
