from datetime import timedelta

from qchem_workbench.executors.base import (
    ExecutionState,
    NeedsInteractiveLogin,
    TargetFailure,
    agent_labelled,
)
from qchem_workbench.jobs.model import JobState


def _running(env, manager, **request):
    view = manager.submit(env.request(**request))[0]
    env.tick(manager)
    return view.spec.job_id


def test_a_job_scoped_unknown_leaves_the_target_available_and_names_the_reason(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager, actor="claude-code")
    manager_env.executor.job_unknown.add(job_id)
    manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert view.status.state == JobState.SUBMITTED
    assert view.confirmed_current is False
    assert view.unconfirmed_reason == ("this job may use only the interactive login, which is "
                                       "closed")
    assert manager.unavailable_targets() == {}


def test_the_confirmation_time_comes_from_the_target_when_it_reports_one(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)  # handed over at 05:00:05
    # The target answers the next poll, at 05:02:05, from its check at 05:00:35.
    checked = manager_env.clock.now + timedelta(seconds=30)
    manager_env.executor.confirmed[job_id] = checked
    manager_env.tick(manager, seconds=120)
    assert manager.view(job_id).last_confirmed_at == checked


def test_a_scheduler_kill_fails_the_job_with_the_reason_the_target_gives(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    manager_env.executor.failures[job_id] = TargetFailure(
        "scheduler_time_limit", "Slurm stopped job 4242 at its time limit of 24:00:00.")
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager, seconds=10)
    failure = manager.view(job_id).status.failure
    assert (failure.reason, failure.message) == (
        "scheduler_time_limit", "Slurm stopped job 4242 at its time limit of 24:00:00.")


def test_a_connection_drop_while_copying_the_output_leaves_the_job_unsettled(manager_env,
                                                                            completed_result):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    manager_env.executor.finish(job_id, None, ExecutionState.COMPLETED)
    manager_env.executor.stage_out_unavailable = True
    manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert view.status.state != JobState.FAILED and not view.status.terminal
    manager_env.executor.stage_out_unavailable = False
    manager_env.executor.finish(job_id, completed_result, ExecutionState.COMPLETED)
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).status.state == JobState.FINISHED


def test_a_target_start_hold_keeps_the_job_queued_with_an_interactive_login_hold(manager_env):
    manager = manager_env.manager()
    manager_env.executor.holds["claude-code"] = "reconnect to start jobs from claude-code"
    view = manager.submit(manager_env.request(actor="claude-code"))[0]
    manager_env.tick(manager)
    after = manager.view(view.spec.job_id)
    assert after.status.state == JobState.QUEUED
    assert [(h.code, h.message) for h in after.holds] == [
        ("interactive_login", "reconnect to start jobs from claude-code")]
    assert manager_env.executor.submitted == []


def test_a_delayed_start_is_recorded_with_the_begin_time_the_target_received(manager_env):
    manager_env.executor.owns_delayed_start = True
    manager = manager_env.manager()
    begin = manager_env.clock.now + timedelta(hours=3)
    view = manager.submit(manager_env.request(not_before=begin))[0]
    manager_env.tick(manager)
    status = manager.view(view.spec.job_id).status
    assert (status.state, status.begin_at) == (JobState.SUBMITTED, begin)


def _needs_login(*args, **kwargs):
    raise NeedsInteractiveLogin("job carries the actor label claude-code; log in to reach it")


def test_a_start_refused_for_want_of_an_interactive_login_holds_only_that_job(manager_env):
    manager = manager_env.manager()
    manager_env.executor.submit = _needs_login
    view = manager.submit(manager_env.request(actor="claude-code"))[0]
    manager_env.tick(manager)
    after = manager.view(view.spec.job_id)
    assert after.status.state == JobState.QUEUED
    assert [h.code for h in after.holds] == ["interactive_login"]
    assert manager.unavailable_targets() == {}


def test_an_output_copy_that_needs_an_interactive_login_leaves_the_target_available(
        manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager, actor="claude-code")
    manager_env.executor.finish(job_id, None, ExecutionState.COMPLETED)
    manager_env.executor.stage_out = _needs_login
    manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert not view.status.terminal and manager.unavailable_targets() == {}
    assert view.unconfirmed_reason == (
        "the output of this job could not be copied yet (job carries the actor label "
        "claude-code; log in to reach it); the workbench tries again on its next check")


def test_a_cancel_that_needs_an_interactive_login_stays_pending_and_the_target_available(
        manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager, actor="claude-code")
    manager_env.executor.cancel = _needs_login
    view = manager.cancel(job_id, route="cli")
    assert (view.status.cancel_requested, view.status.terminal) == (True, False)
    assert manager.unavailable_targets() == {}


def test_a_job_scoped_unknown_announces_the_job_so_its_reason_is_shown(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager, actor="claude-code")
    seen = []
    manager.job_listeners.append(seen.append)
    manager_env.executor.job_unknown.add(job_id)
    manager_env.tick(manager, seconds=10)
    assert [v.unconfirmed_reason for v in seen if v.spec.job_id == job_id] == [
        "this job may use only the interactive login, which is closed"]


def test_a_job_is_agent_labelled_exactly_when_its_actor_label_is_set():
    assert (agent_labelled("claude-code"), agent_labelled(None)) == (True, False)


# Requests with an actor label (Plan 3 review, round 2) ----------------------------------------

def test_a_cancel_records_who_asked_and_hands_that_label_to_the_executor(manager_env):
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager()
    job_id = manager.submit(manager_env.request())[0].spec.job_id
    manager_env.tick(manager)
    assert manager.view(job_id).status.state in (JobState.SUBMITTED, JobState.RUNNING)
    manager.cancel(job_id, route="cli", actor="agent-1")
    status = manager.view(job_id).status
    assert (status.state, status.cancel_requested_by) == (JobState.CANCELLED, "agent-1")
    assert manager_env.executor.cancel_actors == ["agent-1"]


def test_a_cancel_without_a_label_hands_none_to_the_executor(manager_env):
    manager = manager_env.manager()
    job_id = manager.submit(manager_env.request())[0].spec.job_id
    manager_env.tick(manager)
    manager.cancel(job_id, route="interface")
    assert manager.view(job_id).status.cancel_requested_by is None
    assert manager_env.executor.cancel_actors == [None]
