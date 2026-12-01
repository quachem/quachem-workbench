"""The job manager's handling of live progress: it reads a running job's new progress records
after each status check, keeps the latest on the job, announces it, and never records it in the
job's event log."""

from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR
from qchem_workbench.core.progress import PROGRESS_FILE, ProgressRecord
from qchem_workbench.jobs.model import JobState
from qchem_workbench.storage.eventlog import read_events

AT = datetime(2026, 11, 23, 12, 0, 5, tzinfo=UTC)


def _running(env, manager):
    [view] = manager.submit(env.request(1))
    job_id = view.spec.job_id
    env.tick(manager)
    env.tick(manager)
    assert manager.view(job_id).status.state == JobState.RUNNING
    return job_id


def _append(env, job_id, *records):
    out = env.storage.bundle_dir(job_id) / OUTPUT_DIR
    out.mkdir(exist_ok=True)
    with open(out / PROGRESS_FILE, "ab") as fh:
        for record in records:
            fh.write((record.model_dump_json() + "\n").encode())


def step(n, energy):
    return ProgressRecord(at=AT, stage="optimisation", step=n, energy_hartree=energy)


def _listen(manager):
    heard = []
    manager.progress_listeners.append(
        lambda view: heard.append((view.spec.job_id, view.progress.step)))
    return heard


def test_a_running_jobs_latest_progress_record_is_on_its_view_after_a_status_check(
        manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, step(1, -76.0), step(2, -76.1))
    manager_env.tick(manager)
    progress = manager.view(job_id).progress
    assert (progress.stage, progress.step, progress.energy_hartree) == ("optimisation", 2, -76.1)


def test_each_status_check_that_finds_new_records_announces_only_the_latest_once(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    heard = _listen(manager)
    _append(manager_env, job_id, step(1, -76.0), step(2, -76.1))
    manager_env.tick(manager)
    manager_env.tick(manager)  # nothing new
    _append(manager_env, job_id, step(3, -76.2))
    manager_env.tick(manager)
    assert heard == [(job_id, 2), (job_id, 3)]


def test_progress_is_never_written_to_the_jobs_event_log(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    folder = manager_env.storage.job_path(job_id) / "events.jsonl"
    before = len(read_events(folder))
    _append(manager_env, job_id, step(1, -76.0), step(2, -76.1))
    manager_env.tick(manager)
    assert len(read_events(folder)) == before


def test_a_job_that_has_finished_shows_no_progress(manager_env, completed_result):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, step(1, -76.0))
    manager_env.tick(manager)
    ended = []
    manager.job_listeners.append(ended.append)
    manager_env.executor.finish(job_id, completed_result)
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.FINISHED
    assert manager.view(job_id).progress is None
    assert ended[-1].status.state == JobState.FINISHED and ended[-1].progress is None


def test_after_a_restart_the_latest_progress_is_read_again_from_the_start_of_the_file(
        manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, step(1, -76.0), step(2, -76.1))
    manager_env.tick(manager)
    restarted = manager_env.manager()
    assert restarted.view(job_id).progress is None
    manager_env.tick(restarted)
    assert restarted.view(job_id).progress.step == 2


def test_a_failed_progress_read_keeps_the_last_progress_and_never_fails_the_job(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, step(1, -76.0))
    manager_env.tick(manager)
    manager_env.executor.progress_error = OSError("the bind mount is not ready")
    _append(manager_env, job_id, step(2, -76.1))
    manager_env.tick(manager)
    view = manager.view(job_id)
    assert (view.status.state, view.progress.step) == (JobState.RUNNING, 1)
    manager_env.executor.progress_error = None
    manager_env.tick(manager)
    assert manager.view(job_id).progress.step == 2


def test_a_job_whose_target_cannot_be_reached_keeps_its_last_known_progress(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, step(1, -76.0))
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    manager_env.tick(manager)
    view = manager.view(job_id)
    assert (view.status.state, view.confirmation, view.progress.step) == (
        JobState.RUNNING, "target_unreachable", 1)


def test_the_progress_keeps_the_energy_of_each_step_up_to_200(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, *(step(i + 1, -1.0 - i * 1e-4) for i in range(250)))
    manager_env.tick(manager)
    p = manager.view(job_id).trail
    assert (len(p.energies_hartree), p.energies_hartree[0]) == (
        200, pytest.approx(-1.0 - 50 * 1e-4))


def test_a_single_point_in_its_scf_reads_stage_1_of_1_since_the_job_started_running(
        manager_env):
    from qchem_workbench.api.models import view_progress

    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    _append(manager_env, job_id, ProgressRecord(at=AT, stage="scf"))
    manager_env.tick(manager)  # the service reads the record now, on its clock
    read_at = manager_env.clock.now
    view = manager.view(job_id)
    [running_at] = [h.at for h in view.status.history if h.state == JobState.RUNNING]
    p = view_progress(view)
    assert (p.stage_index, p.stage_count, p.stage_started_at, p.job_started_at,
            p.measured_at) == (1, 1, read_at, running_at, read_at)


def test_a_job_with_a_uv_vis_step_in_its_excited_states_stage_reads_stage_2_of_2(manager_env):
    from dataclasses import replace

    from qchem_workbench.api.models import view_progress
    from qchem_workbench.core.calculation import CalculationRequest, resolve

    manager = manager_env.manager()
    calc = resolve(CalculationRequest(task="single-point", method="hf", basis="def2-svp",
                                      device="cpu", uv_vis={}))
    [view] = manager.submit(replace(manager_env.request(1), calculation=calc))
    job_id = view.spec.job_id
    manager_env.tick(manager)
    manager_env.tick(manager)
    _append(manager_env, job_id, ProgressRecord(at=AT, stage="scf"),
            ProgressRecord(at=AT, stage="excited_states"))
    manager_env.tick(manager)
    p = view_progress(manager.view(job_id))
    assert (p.stage, p.stage_index, p.stage_count) == ("excited_states", 2, 2)
