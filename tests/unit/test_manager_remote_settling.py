"""How the manager settles remote jobs whose output copy fails, whose cancel waits for the
target, or whose target answers from an old poll."""

from datetime import datetime, timedelta, timezone

from qchem_workbench.executors.base import EngineUnavailable, ExecutionState
from qchem_workbench.jobs.model import JobState
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig

MST = timezone(timedelta(hours=-7))  # the manager tests' local time (tests/conftest.py)
SLURM_SETTINGS = dict(kind="slurm", cpus_per_job=4, remote=RemoteConfig(
    host="cluster.example.org", username="ada", remote_root="/home/ada/qcw",
    slurm=SlurmConfig()))


def _running(env, manager, **request):
    view = manager.submit(env.request(**request))[0]
    env.tick(manager)
    return view.spec.job_id


def _failing_copy(message, kind=RuntimeError):
    def stage_out(submission, bundle_dir):
        raise kind(message)
    return stage_out


def _finished_at(result, moment):
    return result.model_copy(update={
        "provenance": result.provenance.model_copy(update={"finished_at": moment})})


# Output copies that fail ---------------------------------------------------------------------

def test_an_unexpected_copy_error_on_a_completed_job_leaves_it_unsettled_until_a_copy_works(
        manager_env, completed_result):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    executor = manager_env.executor
    executor.finish(job_id, None, ExecutionState.COMPLETED)
    working_copy = executor.stage_out
    executor.stage_out = _failing_copy("tar: Unexpected EOF in archive")
    manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert not view.status.terminal
    assert view.unconfirmed_reason == (
        "the output of this job could not be copied yet (RuntimeError: tar: Unexpected EOF in "
        "archive); the workbench tries again on its next check")
    executor.stage_out = working_copy
    executor.finish(job_id, completed_result, ExecutionState.COMPLETED)
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).status.state == JobState.FINISHED


def test_a_copy_that_keeps_failing_is_reported_plainly_and_never_fails_the_job(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    manager_env.executor.finish(job_id, None, ExecutionState.COMPLETED)
    manager_env.executor.stage_out = _failing_copy("the connection dropped", EngineUnavailable)
    for _ in range(12):
        manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert not view.status.terminal
    assert view.unconfirmed_reason == (
        "The output of this job has not been copied after 12 attempts since 2026-11-23 05:00 "
        "local time (the connection dropped). The result is kept on target local, the "
        "workbench keeps trying, and the job is not marked as failed for this.")


# Cancels that wait for the target ------------------------------------------------------------

def _cancel_while_login_closed(env, manager):
    job_id = _running(env, manager, actor="claude-code")
    env.executor.job_unknown.add(job_id)
    view = manager.cancel(job_id, route="cli")
    assert (view.status.cancel_requested, view.status.terminal) == (True, False)
    return job_id


def test_a_cancel_waiting_for_the_login_settles_as_cancelled_when_the_job_ends_afterwards(
        manager_env, completed_result):
    manager = manager_env.manager()
    job_id = _cancel_while_login_closed(manager_env, manager)
    manager_env.tick(manager, seconds=60)
    ended = _finished_at(completed_result, manager_env.clock.now)
    manager_env.executor.finish(job_id, ended, ExecutionState.COMPLETED)  # on the cluster
    manager_env.executor.job_unknown.discard(job_id)  # the login returns
    manager_env.tick(manager, seconds=60)
    assert manager.view(job_id).status.state == JobState.CANCELLED
    assert manager_env.executor.containers == {}


def test_a_cancel_asked_for_after_the_job_finished_settles_from_its_result(manager_env,
                                                                           completed_result):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager, actor="claude-code")
    ended = _finished_at(completed_result, manager_env.clock.now)
    manager_env.executor.finish(job_id, ended, ExecutionState.COMPLETED)
    manager_env.executor.job_unknown.add(job_id)  # the workbench cannot see that it ended
    manager_env.clock.advance(seconds=30)
    manager.cancel(job_id, route="cli")
    manager_env.executor.job_unknown.discard(job_id)
    manager_env.tick(manager, seconds=60)
    status = manager.view(job_id).status
    assert (status.state, status.outcome) == (JobState.FINISHED, "completed")


def test_a_cancel_waiting_for_the_login_settles_after_a_restart(manager_env, completed_result):
    manager = manager_env.manager()
    job_id = _cancel_while_login_closed(manager_env, manager)
    manager_env.tick(manager, seconds=60)
    ended = _finished_at(completed_result, manager_env.clock.now)
    manager_env.executor.finish(job_id, ended, ExecutionState.COMPLETED)
    manager_env.executor.job_unknown.discard(job_id)
    restarted = manager_env.manager()
    manager_env.tick(restarted, seconds=60)
    assert restarted.view(job_id).status.state == JobState.CANCELLED


def test_a_cancel_that_waits_for_the_login_is_logged_once(manager_env, caplog):
    manager = manager_env.manager()
    job_id = _cancel_while_login_closed(manager_env, manager)
    for _ in range(3):
        manager_env.tick(manager, seconds=10)
    waits = [r.getMessage() for r in caplog.records if "the cancel of job" in r.getMessage()]
    assert waits == [f"the cancel of job {job_id} waits for an interactive login: this job may "
                     "use only the interactive login, which is closed"]


# Adoption, remote disks and stale answers ----------------------------------------------------

def test_an_adopted_submission_keeps_the_begin_time_its_target_holds(manager_env):
    manager_env.executor.owns_delayed_start = True
    manager = manager_env.manager()
    job_id = manager.submit(manager_env.request())[0].spec.job_id
    begin = datetime(2026, 11, 23, 20, 0, tzinfo=MST)
    # A crash between sbatch and recording the submission leaves only this event.
    manager_env.storage.append(job_id, "submit_started", route="service")
    manager_env.executor.containers[f"qcw-{job_id}"] = ExecutionState.QUEUED
    manager_env.executor.begin_times[f"qcw-{job_id}"] = begin
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    assert restarted.view(job_id).status.begin_at == begin


def test_a_remote_job_is_neither_held_nor_failed_for_a_full_local_disk(manager_env):
    manager_env.free_bytes = 0
    manager = manager_env.manager(**SLURM_SETTINGS)
    job_id = _running(manager_env, manager)
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).status.failure.reason == "engine_crashed"


def test_a_missing_record_from_before_the_submission_does_not_settle_the_job(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)  # handed over at 05:00:05
    manager_env.executor.vanish(job_id)
    manager_env.executor.confirmed[job_id] = datetime(2026, 11, 23, 5, 0, tzinfo=MST)
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).status.state == JobState.SUBMITTED


def test_the_confirmation_time_never_moves_backward(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    manager_env.tick(manager, seconds=10)  # confirmed at 05:00:15
    manager_env.executor.confirmed[job_id] = datetime(2026, 11, 23, 5, 0, 10, tzinfo=MST)
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).last_confirmed_at == datetime(2026, 11, 23, 5, 0, 15,
                                                              tzinfo=MST)
