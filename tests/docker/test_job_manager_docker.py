import os
import subprocess
import time

import pytest

from qchem_workbench import __version__
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.local import LocalDockerExecutor
from qchem_workbench.jobs.manager import JobManager, NewJob, SubmissionRequest
from qchem_workbench.jobs.model import TERMINAL_STATES, JobState
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.storage.folders import FolderStorage

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]
IMAGE = f"qcw-engine:{__version__}"
# r2SCAN-3c opt-freq on water takes about 73 s on the CPU (spec section 4, defaults table),
# long enough to restart the manager or remove the container while it runs.
LONG = CalculationRequest(task=Task.OPT_FREQ)
SHORT = CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp", device="cpu")


@pytest.fixture
def env(tmp_path):
    storage = FolderStorage(tmp_path / "home" / "index.sqlite3",
                            tmp_path / "home" / "projects.json")
    project = storage.create_project("Docker test", tmp_path / "project", route="cli")
    yield storage, project.record.project_id
    storage.close()


def _manager(storage):
    manager = JobManager(storage, {"local": LocalDockerExecutor(IMAGE)},
                         {"local": TargetConfig(name="local")}, tick_seconds=1.0)
    manager.reconcile_at_startup()
    return manager


def _submit(manager, project_id, water, request):
    [view] = manager.submit(SubmissionRequest(
        project_id=project_id, calculation=resolve(request),
        molecules=(NewJob(name="water", molecule=water),), route="cli", actor="docker-test"))
    return view.spec.job_id


def _tick_until(manager, job_id, states, timeout=600):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        manager.tick()
        view = manager.view(job_id)
        if view.status.state in states:
            return view
        time.sleep(1)
    raise AssertionError(f"job {job_id} did not reach {states}: {manager.view(job_id)}")


def _containers(job_id):
    out = subprocess.run(["docker", "ps", "-a", "--filter", f"label=qcw.job_id={job_id}",
                          "--format", "{{.Names}}"], capture_output=True, text=True, check=True)
    return out.stdout.split()


def test_a_job_runs_in_a_labelled_container_and_finishes_from_its_result(env, water):
    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, SHORT)
    _tick_until(manager, job_id, {JobState.SUBMITTED, JobState.RUNNING})
    assert _containers(job_id) == [f"qcw-{job_id}"]
    view = _tick_until(manager, job_id, TERMINAL_STATES)
    assert (view.status.state, view.status.outcome) == (JobState.FINISHED, "completed")
    assert _containers(job_id) == []
    result = read_result(storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE)
    assert (result.provenance.route, result.provenance.actor) == ("cli", "docker-test")


def test_a_new_manager_after_a_restart_adopts_the_running_job_and_finishes_it(env, water):
    storage, project_id = env
    first = _manager(storage)
    job_id = _submit(first, project_id, water, LONG)
    _tick_until(first, job_id, {JobState.RUNNING})
    del first  # the service stops without a clean shutdown while the container runs
    second = JobManager(storage, {"local": LocalDockerExecutor(IMAGE)},
                        {"local": TargetConfig(name="local")}, tick_seconds=1.0)
    assert second.view(job_id).confirmed_current is False
    second.reconcile_at_startup()
    assert second.view(job_id).status.state == JobState.RUNNING
    assert second.view(job_id).confirmed_current is True
    view = _tick_until(second, job_id, TERMINAL_STATES)
    assert (view.status.state, view.status.outcome) == (JobState.FINISHED, "completed")
    assert [e.state for e in view.status.history] == [
        JobState.QUEUED, JobState.SUBMITTED, JobState.RUNNING, JobState.FINISHED]


def test_a_container_removed_outside_the_workbench_fails_the_job_as_container_vanished(env, water):
    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, LONG)
    _tick_until(manager, job_id, {JobState.RUNNING})
    subprocess.run(["docker", "rm", "-f", f"qcw-{job_id}"], check=True, capture_output=True)
    view = _tick_until(manager, job_id, TERMINAL_STATES)
    assert view.status.state == JobState.FAILED
    assert view.status.failure.reason == "container_vanished"


def test_a_cancelled_job_stays_cancelled_and_leaves_no_container_after_a_restart(env, water):
    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, LONG)
    _tick_until(manager, job_id, {JobState.RUNNING})
    assert manager.cancel(job_id, route="cli").status.state == JobState.CANCELLED
    assert _containers(job_id) == []
    restarted = _manager(storage)
    restarted.tick()
    assert restarted.view(job_id).status.state == JobState.CANCELLED
    assert _containers(job_id) == []


def test_a_containers_labels_give_back_its_allocation_to_a_new_executor(env, water):
    from qchem_workbench.executors.base import Allocation

    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, LONG)
    status = _tick_until(manager, job_id, {JobState.RUNNING}).status
    try:
        found = LocalDockerExecutor(IMAGE).find_submission(job_id)
        assert found.handle == f"qcw-{job_id}"
        # r2SCAN-3c runs on the CPU only, so the container started without --gpus.
        assert found.allocation == Allocation(cpus=status.cpus, gpu_device=None)
    finally:
        manager.cancel(job_id, route="cli")
    assert _containers(job_id) == []
