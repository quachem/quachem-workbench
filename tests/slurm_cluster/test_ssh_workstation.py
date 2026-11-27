"""The SSH workstation executor against a real sshd: the test cluster's login node stands in
for a Linux workstation (spec section 7, integration tests). The executor starts each job
detached with qcw-ws.sh and setsid, checks it through the helper's status, and copies its
folder back; jobs with the real engine run the cluster's apptainer shim. Skipped unless the
cluster is up (tests/slurm_cluster/conftest.py).
"""

import time
import uuid

import pytest
from conftest import make_bundle

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import is_stub, read_result
from qchem_workbench.executors.base import ExecutionState

from .conftest import TARGET, cluster_available, connect

pytestmark = [
    pytest.mark.slurm_cluster,
    pytest.mark.skipif(not cluster_available(),
                       reason="no Slurm test cluster (scripts/slurm-test-cluster.sh up)"),
]

FINAL = {ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.CANCELLED,
         ExecutionState.GONE}


def submit(world):
    job_id = str(uuid.uuid4())
    make_bundle(world.bundles / job_id, job_id=job_id, target=TARGET)
    return world.executor.submit(world.bundles / job_id)


def folder(world, submission) -> str:
    return f"{world.root}/jobs/{submission.job_id}"


def state_file(world, submission, name):
    return (world.bundles / submission.job_id / "qcw-state" / name).read_text().strip()


def test_connecting_to_a_workstation_probes_its_tools_and_cpus(ws_world):
    facts = ws_world.hub.facts(TARGET)
    assert facts.user == ws_world.info.username
    assert {"setsid", "tar", "apptainer"} <= facts.tools
    cpus = int(ws_world.shell("nproc").strip())
    assert ws_world.executor.capacity().cpus == cpus


def test_a_stub_job_on_a_workstation_completes_and_its_folder_and_result_come_back(ws_world):
    submission = submit(ws_world)
    assert submission.handle == f"ws:{submission.job_id}"
    assert ws_world.shell(f"ls {folder(ws_world, submission)}").split() == [
        "bundle.json", "job.sh", "output", "qcw-state", "qcw-ws.sh"]
    assert ws_world.poll_until(submission, FINAL, timeout=60) == ExecutionState.COMPLETED
    ws_world.executor.stage_out(submission, ws_world.bundles / submission.job_id)
    assert state_file(ws_world, submission, "exit_code") == "0"
    result = read_result(ws_world.bundles / submission.job_id / OUTPUT_DIR / RESULT_FILE)
    assert is_stub(result) and result.status == "completed"


@pytest.mark.parametrize("ws_world", [{}], indirect=True)
def test_a_workstation_job_runs_apptainer_with_the_bundle_bound_and_no_network(ws_world):
    submission = submit(ws_world)
    assert ws_world.poll_until(submission, FINAL, timeout=60) == ExecutionState.COMPLETED
    ws_world.executor.stage_out(submission, ws_world.bundles / submission.job_id)
    argv = (ws_world.bundles / submission.job_id / OUTPUT_DIR /
            "apptainer-argv.txt").read_text().split("\n")
    assert argv[:6] == ["--containall", "--cleanenv", "--net", "--network", "none", "--bind"]
    assert f"{folder(ws_world, submission)}:/bundle" in argv
    assert argv[-3:] == [f"{ws_world.root}/images/engine.sif", "/bundle", ""]


@pytest.mark.parametrize("ws_world", [{"exit": 3}], indirect=True)
def test_a_workstation_engine_exit_status_of_3_fails_the_job_as_an_engine_crash(ws_world):
    submission = submit(ws_world)
    assert ws_world.poll_until(submission, FINAL, timeout=60) == ExecutionState.FAILED
    failure = ws_world.executor.failure(submission)
    assert failure.reason == "engine_crashed"
    assert "exited with code 3" in failure.message


@pytest.mark.parametrize("ws_world", [{"sleep": 300}], indirect=True)
def test_cancelling_a_running_workstation_job_stops_its_process_group(ws_world):
    submission = submit(ws_world)
    assert ws_world.poll_until(submission, ExecutionState.RUNNING, timeout=10) == \
        ExecutionState.RUNNING
    pid = ws_world.shell(f"cat {folder(ws_world, submission)}/qcw-state/pid").strip()
    ws_world.executor.cancel(submission)
    assert ws_world.poll_until(submission, FINAL, timeout=10) == ExecutionState.CANCELLED
    deadline = time.monotonic() + 10
    while ws_world.shell(f"kill -0 {pid} 2>/dev/null && echo alive || echo gone").strip() \
            == "alive":
        assert time.monotonic() < deadline, f"the job's process {pid} is still running"
        time.sleep(0.5)


@pytest.mark.parametrize("ws_world", [{"sleep": 45}], indirect=True)
def test_a_workstation_job_keeps_running_through_a_dropped_connection_and_is_reconciled(
        ws_world):
    w = ws_world
    submission = submit(w)
    assert w.poll_until(submission, ExecutionState.RUNNING, timeout=10) == ExecutionState.RUNNING
    w.relay.cut()
    deadline = time.monotonic() + 30
    while w.hub.interactive_open(TARGET) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not w.hub.interactive_open(TARGET)
    w.clock.advance()
    assert w.executor.status(submission) == ExecutionState.UNKNOWN
    # The job was started with setsid nohup, so it finishes while the workbench is away.
    deadline = time.monotonic() + 90
    while w.shell(f"cat {folder(w, submission)}/qcw-state/exit_code 2>/dev/null; true").strip() \
            != "0":
        assert time.monotonic() < deadline, "the job did not finish on the workstation"
        time.sleep(2)
    assert connect(w.hub, w.info) == "open"
    assert w.poll_until(submission, FINAL, timeout=10) == ExecutionState.COMPLETED
    w.executor.stage_out(submission, w.bundles / submission.job_id)
    assert state_file(w, submission, "exit_code") == "0"


def test_a_new_workstation_executor_finds_a_started_job_from_its_folder(ws_world):
    submission = submit(ws_world)
    restarted = ws_world.new_executor()
    found = restarted.find_submission(submission.job_id)
    assert (found.handle, found.begin_at) == (submission.handle, None)
    assert ws_world.poll_until(found, FINAL, executor=restarted, timeout=60) == \
        ExecutionState.COMPLETED
