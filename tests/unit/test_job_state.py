from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.jobs.model import JobEvent, JobState
from qchem_workbench.jobs.statemachine import (
    CorruptJobHistory,
    IllegalTransition,
    apply_event,
    fold,
    initial_status,
)

FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)  # the conftest fixture time


def _event(seq, kind, minutes=0, route="service", **data):
    return JobEvent(seq=seq, at=FIXED_TIME + timedelta(minutes=minutes), kind=kind,
                    route=route, data=data)


CREATED = _event(0, "created", route="cli")


def test_a_new_job_starts_queued_with_one_history_entry(job_spec):
    status = initial_status(job_spec(), CREATED)
    assert status.state == JobState.QUEUED
    assert [(e.state, e.at) for e in status.history] == [(JobState.QUEUED, FIXED_TIME)]
    assert status.approval == "not_required"


def test_a_job_with_approval_reasons_starts_pending_approval(job_spec):
    status = initial_status(job_spec(approval_reasons=("20 jobs is above the limit of 10",)),
                            CREATED)
    assert status.approval == "pending"


def test_a_job_moves_through_submitted_and_running_to_finished_with_the_results_outcome(job_spec):
    status = fold(job_spec(), [
        CREATED,
        _event(1, "state", 1, state="submitted", handle="qcw-x", cpus=8, gpu_device=None),
        _event(2, "state", 2, state="running"),
        _event(3, "state", 9, state="finished", outcome="failed", result_id="r1"),
    ])
    assert [e.state for e in status.history] == [JobState.QUEUED, JobState.SUBMITTED,
                                                 JobState.RUNNING, JobState.FINISHED]
    assert status.outcome == "failed" and status.result_id == "r1"
    assert status.handle == "qcw-x" and status.cpus == 8
    assert status.succeeded is False


def test_a_running_job_cannot_return_to_queued(job_spec):
    running = fold(job_spec(), [CREATED, _event(1, "state", state="running")])
    with pytest.raises(IllegalTransition, match="only moves forward"):
        apply_event(running, _event(2, "state", state="queued"))


def test_a_finished_job_cannot_become_cancelled(job_spec):
    finished = fold(job_spec(), [
        CREATED, _event(1, "state", state="finished", outcome="completed", result_id="r1")])
    with pytest.raises(IllegalTransition, match="already finished"):
        apply_event(finished, _event(2, "state", state="cancelled"))


def test_a_queued_job_can_be_cancelled_directly(job_spec):
    status = fold(job_spec(), [CREATED, _event(1, "cancel_requested", route="cli"),
                               _event(2, "state", state="cancelled")])
    assert status.state == JobState.CANCELLED and status.cancel_requested is True


def test_a_failed_job_records_its_failure_reason_and_message(job_spec):
    status = fold(job_spec(), [CREATED, _event(1, "state", state="failed", failure={
        "reason": "container_vanished", "message": "The container was removed."})])
    assert status.failure.reason == "container_vanished"
    assert status.failure.message == "The container was removed."


def test_an_event_with_a_skipped_sequence_number_is_a_corrupt_history(job_spec):
    with pytest.raises(CorruptJobHistory, match="sequence"):
        fold(job_spec(), [CREATED, _event(2, "state", state="running")])


def test_a_finished_event_without_a_result_id_is_a_corrupt_history(job_spec):
    with pytest.raises(CorruptJobHistory, match="outcome and a result id"):
        fold(job_spec(), [CREATED, _event(1, "state", state="finished", outcome="completed")])


def test_the_priority_changes_only_while_the_job_is_queued(job_spec):
    queued = fold(job_spec(), [CREATED, _event(1, "priority", route="cli", priority=5)])
    assert queued.priority == 5
    running = apply_event(queued, _event(2, "state", state="running"))
    with pytest.raises(IllegalTransition, match="only a queued job"):
        apply_event(running, _event(3, "priority", priority=9))


def test_rescheduling_sets_and_clears_the_start_time(job_spec):
    later = FIXED_TIME + timedelta(hours=8)
    status = fold(job_spec(), [CREATED, _event(1, "rescheduled", not_before=later.isoformat())])
    assert status.not_before == later
    assert apply_event(status, _event(2, "rescheduled", not_before=None)).not_before is None


def test_approval_moves_from_pending_to_approved_once(job_spec):
    status = fold(job_spec(approval_reasons=("over the limit",)),
                  [CREATED, _event(1, "approved", route="interface")])
    assert status.approval == "approved"
    with pytest.raises(IllegalTransition, match="not waiting for approval"):
        apply_event(status, _event(2, "approved", route="interface"))


def test_a_rejection_alone_marks_the_job_for_cancelling(job_spec):
    status = fold(job_spec(approval_reasons=("over the limit",)),
                  [CREATED, _event(1, "rejected", route="interface")])
    assert (status.state, status.approval, status.cancel_requested) == (
        JobState.QUEUED, "rejected", True)


@pytest.mark.parametrize("kind, data, error", [
    ("state", {}, "KeyError"),
    ("state", {"state": "exploded"}, "ValueError"),
    ("state", {"state": "submitted"}, "KeyError"),
    ("state", {"state": "failed", "failure": {"reason": "no_such_reason", "message": "x"}},
     "ValidationError"),
    ("priority", {"priority": None}, "TypeError"),
    ("priority", {"priority": "high"}, "ValueError"),
    ("rescheduled", {"not_before": 5}, "TypeError"),
])
def test_an_event_with_malformed_data_is_a_corrupt_history(job_spec, kind, data, error):
    with pytest.raises(CorruptJobHistory, match=rf"event 1 \({kind}\) has malformed data: "
                                                f"{error}"):
        fold(job_spec(), [CREATED, _event(1, kind, **data)])


def test_a_finished_event_keeps_the_results_minimum_marking(job_spec):
    finished = fold(job_spec(), [CREATED, _event(1, "state", state="finished",
                                                 outcome="completed", result_id="r-1",
                                                 is_minimum=False, imaginary_count=1)])
    assert (finished.is_minimum, finished.imaginary_count, finished.minimum_recorded) == (
        False, 1, True)
    older = fold(job_spec(), [CREATED, _event(1, "state", state="finished",
                                              outcome="completed", result_id="r-1")])
    assert (older.is_minimum, older.imaginary_count, older.minimum_recorded) == (
        None, None, False)


def test_a_finished_event_with_a_malformed_minimum_marking_is_a_corrupt_history(job_spec):
    for marking in ({"is_minimum": "no"}, {"is_minimum": False, "imaginary_count": -1},
                    {"is_minimum": False, "imaginary_count": True}):
        with pytest.raises(CorruptJobHistory, match="minimum marking is malformed"):
            fold(job_spec(), [CREATED, _event(1, "state", state="finished", outcome="completed",
                                              result_id="r-1", **marking)])
