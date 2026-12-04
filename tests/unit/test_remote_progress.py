"""Live progress from remote targets: the SSH workstation and Slurm executors read a running
job's output/progress.jsonl over the open connection, from the manager's byte offset, and only
after one of their own status polls, so progress adds no polling of its own."""

from datetime import UTC, datetime

import pytest
from conftest import JOB_A, login, make_bundle, slurm_target, ssh_target
from remote_fakes import PASSWORD

from qchem_workbench.core.progress import PROGRESS_FILE, ProgressRecord
from qchem_workbench.executors.base import Allocation, ExecutionState
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.executors.ssh import SshWorkstationExecutor

ROOT = "/home/clg_test/qcw"
TAIL = f"tail -c +1 {ROOT}/jobs/{JOB_A}/output/progress.jsonl"


def line(stage, step=None):
    record = ProgressRecord(at=datetime(2026, 11, 26, 12, tzinfo=UTC), stage=stage, step=step)
    return (record.model_dump_json() + "\n").encode()


def write(host, *lines):
    out = host.job_folder(JOB_A) / "output"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / PROGRESS_FILE, "ab") as fh:
        for data in lines:
            fh.write(data)


@pytest.fixture
def ws(hub, workstation, tmp_path, remote_clock):
    hub.set_config(ssh_target(workstation, engine="stub"))
    login(hub, "ws", {"Password: ": PASSWORD})
    bundles = tmp_path / "bundles"
    executor = SshWorkstationExecutor("ws", hub, lambda j: bundles / j, clock=remote_clock)
    make_bundle(bundles / JOB_A, job_id=JOB_A, target="ws")
    submission = executor.submit(bundles / JOB_A, allocation=Allocation(cpus=16))
    return executor, bundles, workstation, submission


@pytest.fixture
def slurm(hub, cluster, tmp_path, remote_clock):
    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda j: bundles / j, clock=remote_clock)
    make_bundle(bundles / JOB_A, job_id=JOB_A)
    submission = executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    cluster.start_job("4242")
    return executor, bundles, cluster, submission


@pytest.mark.parametrize("target", ["ws", "slurm"])
def test_a_remote_executor_reads_the_records_after_the_offset_once_per_status_poll(
        target, request, remote_clock):
    executor, bundles, host, submission = request.getfixturevalue(target)
    first, second = line("optimisation"), line("optimisation", 1)
    write(host, first, second)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.RUNNING
    read = executor.read_progress(submission, bundles / JOB_A, 0)
    assert ([(r.stage, r.step) for r in read.records], read.offset) == (
        [("optimisation", None), ("optimisation", 1)], len(first) + len(second))
    assert TAIL in host.commands()
    # No poll since that read: nothing is sent, and the offset stays.
    before = len(host.commands())
    write(host, line("final_scf"))
    assert executor.read_progress(submission, bundles / JOB_A, read.offset).records == ()
    assert len(host.commands()) == before
    remote_clock.advance(seconds=120)
    executor.status(submission)
    later = executor.read_progress(submission, bundles / JOB_A, read.offset)
    assert [r.stage for r in later.records] == ["final_scf"]
    assert host.commands()[-1] == (f"tail -c +{read.offset + 1} "
                                   f"{ROOT}/jobs/{JOB_A}/output/progress.jsonl")


@pytest.mark.parametrize("target", ["ws", "slurm"])
def test_a_remote_job_without_a_progress_file_yet_reports_no_records(target, request,
                                                                     remote_clock):
    executor, bundles, _, submission = request.getfixturevalue(target)
    remote_clock.advance(seconds=120)
    executor.status(submission)
    read = executor.read_progress(submission, bundles / JOB_A, 0)
    assert (read.records, read.offset) == ((), 0)


# An automation host whose qcw-remote-guard predates the progress read ------------------------

def _old_guard(cluster, monkeypatch):
    """The guard of version 1, which predates `tail -c` and refuses it."""
    allows = cluster.guard_allows
    monkeypatch.setattr(cluster, "guard_allows",
                        lambda command: not command.startswith("tail ") and allows(command))


@pytest.fixture
def automation_only(hub, cluster, tmp_path, remote_clock, monkeypatch):
    from test_slurm_executor import _automation

    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda j: bundles / j, clock=remote_clock)
    make_bundle(bundles / JOB_A, job_id=JOB_A)
    submission = executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    cluster.start_job("4242")
    hub.set_config(slurm_target(cluster, engine="stub", remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    hub.disconnect("hpc")  # only the automation host is open
    _old_guard(cluster, monkeypatch)
    write(cluster, line("optimisation"))
    return executor, bundles, cluster, submission


def test_an_outdated_guard_is_named_once_with_its_host_and_the_reinstall_command(
        automation_only, remote_clock, caplog):
    executor, bundles, cluster, submission = automation_only
    for _ in range(3):
        remote_clock.advance(seconds=120)
        assert executor.status(submission) == ExecutionState.RUNNING
        assert executor.read_progress(submission, bundles / JOB_A, 0).records == ()
    warnings = [r.getMessage() for r in caplog.records if "qcw-remote-guard" in r.getMessage()]
    assert warnings == [
        "The automation host 127.0.0.1 of target hpc refused a command of this workbench: "
        "its qcw-remote-guard is older than version 3, which this workbench needs. Jobs are not "
        "affected, but their progress is shown, and a job that ran out of memory is reported "
        "as such, only while you are logged in. Reinstall the guard while you are logged in, "
        "with: qcw targets automation guard hpc "
        "(docs/guides/alliance-automation-node.md). If the cluster's support reviewed the "
        "script, send them the new copy."]
    # After one refusal the read is not sent to the automation host again within the hour.
    assert sum(c.startswith("REFUSED tail") for c in cluster.commands("automation")) == 1


def test_the_guard_script_declares_the_version_the_workbench_expects():
    from qchem_workbench.remote.automation import guard_script
    from qchem_workbench.remote.commands import GUARD_VERSION

    assert GUARD_VERSION == 3
    assert f"\nGUARD_VERSION={GUARD_VERSION}\n" in guard_script()


def test_a_refusal_marks_the_targets_guard_outdated_and_an_allowed_read_clears_it(
        automation_only, hub, remote_clock, monkeypatch):
    executor, bundles, cluster, submission = automation_only
    remote_clock.advance(seconds=120)
    executor.status(submission)
    executor.read_progress(submission, bundles / JOB_A, 0)
    assert hub.guard_outdated("hpc") is True
    monkeypatch.undo()  # the guard is reinstalled on the host
    remote_clock.advance(hours=1, seconds=1)  # past GUARD_RETRY: the read is sent again
    executor.status(submission)
    read = executor.read_progress(submission, bundles / JOB_A, 0)
    assert [r.stage for r in read.records] == ["optimisation"]
    assert hub.guard_outdated("hpc") is False
