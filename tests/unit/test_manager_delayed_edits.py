"""Edits of a job that a target holds for a delayed start (delayed_handover "early")."""

from datetime import datetime, timedelta, timezone

import pytest

from qchem_workbench.jobs.manager import InvalidOperation
from qchem_workbench.jobs.model import JobState

MST = timezone(timedelta(hours=-7))  # the manager tests' local time (tests/conftest.py)
NIGHT = ("daily 20:00-07:00",)
MONDAY_20 = datetime(2026, 11, 23, 20, 0, tzinfo=MST)
TUESDAY_9 = datetime(2026, 11, 24, 9, 0, tzinfo=MST)
TUESDAY_20 = datetime(2026, 11, 24, 20, 0, tzinfo=MST)


def _held(env, manager, editable=True):
    """A job handed over at 05:00:05 for a start at 08:00, which the window 20:00-07:00 moves
    to 20:00."""
    env.executor.owns_delayed_start = True
    env.executor.edits_supported = editable
    view = manager.submit(env.request(not_before=env.clock.now + timedelta(hours=3)))[0]
    env.tick(manager)
    status = manager.view(view.spec.job_id).status
    assert (status.state, status.begin_at) == (JobState.SUBMITTED, MONDAY_20)
    return view.spec.job_id


def test_a_held_job_is_rescheduled_on_its_target_with_the_begin_inside_the_window(manager_env):
    manager = manager_env.manager(run_windows=NIGHT)
    job_id = _held(manager_env, manager)
    manager.reschedule(job_id, TUESDAY_9, route="cli")
    status = manager.view(job_id).status
    assert manager_env.executor.edits == [("reschedule", job_id, TUESDAY_20)]
    assert (status.not_before, status.begin_at) == (TUESDAY_9, TUESDAY_20)


def test_a_held_job_takes_a_new_priority_on_its_target(manager_env):
    manager = manager_env.manager(run_windows=NIGHT)
    job_id = _held(manager_env, manager)
    manager.set_priority(job_id, 5, route="cli")
    assert manager_env.executor.edits == [("priority", job_id, 5)]
    assert manager.view(job_id).status.priority == 5


def test_moving_a_held_job_to_the_top_sends_the_new_priority_to_its_target(manager_env):
    manager = manager_env.manager(run_windows=NIGHT)
    job_id = _held(manager_env, manager)
    manager.submit(manager_env.request(priority=3))  # waits: the target runs one job at once
    manager.move(job_id, to="top", route="cli")
    assert manager_env.executor.edits == [("priority", job_id, 3)]
    assert manager.view(job_id).status.priority == 3


def test_a_held_job_on_a_target_that_cannot_edit_it_is_refused_with_the_reason(manager_env):
    manager = manager_env.manager(run_windows=NIGHT)
    job_id = _held(manager_env, manager, editable=False)
    with pytest.raises(InvalidOperation) as caught:
        manager.reschedule(job_id, None, route="cli")
    assert str(caught.value) == (
        f"job {job_id} has already been handed to target local, and this target starts each "
        "job as soon as it receives it, so a job it has received cannot be rescheduled")
    assert manager.view(job_id).status.begin_at == MONDAY_20


def test_a_held_job_whose_begin_time_has_passed_cannot_be_rescheduled(manager_env):
    manager = manager_env.manager(run_windows=NIGHT)
    job_id = _held(manager_env, manager)
    manager_env.clock.advance(hours=16)
    with pytest.raises(InvalidOperation) as caught:
        manager.reschedule(job_id, None, route="cli")
    assert str(caught.value) == (
        "only a queued job, or one that its target holds for a delayed start that has not "
        f"begun, can be rescheduled; job {job_id} is submitted")
    assert manager_env.executor.edits == []
