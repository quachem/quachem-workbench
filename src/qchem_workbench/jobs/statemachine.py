"""The job state machine (spec section 3).

A job's state only moves forward, following the state model of PSI/J (psij-python
src/psij/job_state.py): queued, then submitted and running, then one final state. States of
equal rank cannot follow one another, so a final state never changes. FINISHED means the runner
finished and wrote a readable result, and the result's own status is kept as the outcome, so the
runner finishing and the calculation succeeding stay separate.
"""

from collections.abc import Sequence
from datetime import datetime

from .model import (
    TERMINAL_STATES,
    JobEvent,
    JobFailure,
    JobSpec,
    JobState,
    JobStatus,
    LateStart,
    StateEntry,
)

RANK = {JobState.QUEUED: 0, JobState.SUBMITTED: 1, JobState.RUNNING: 2,
        JobState.FINISHED: 3, JobState.FAILED: 3, JobState.CANCELLED: 3}


class IllegalTransition(ValueError):
    """The event does not apply to the job in its current state."""


class CorruptJobHistory(ValueError):
    """A job's event log cannot be read as a valid history."""


def check_transition(current: JobState, new: JobState) -> None:
    if current in TERMINAL_STATES:
        raise IllegalTransition(f"the job is already {current}; its state cannot change to {new}")
    if RANK[new] <= RANK[current]:
        raise IllegalTransition(f"a job's state only moves forward; {current} cannot become {new}")


def initial_status(spec: JobSpec, event: JobEvent) -> JobStatus:
    if event.kind != "created" or event.seq != 0:
        raise CorruptJobHistory("the first event of a job must be 'created' with sequence 0")
    return JobStatus(
        job_id=spec.job_id, state=JobState.QUEUED,
        history=(StateEntry(state=JobState.QUEUED, at=event.at),),
        priority=spec.priority, position=spec.position, not_before=spec.not_before,
        approval="pending" if spec.approval_reasons or spec.submission_reasons else "not_required",
        updated_at=event.at, last_seq=0,
    )


def _require_queued(status: JobStatus, what: str) -> None:
    if status.state != JobState.QUEUED:
        raise IllegalTransition(f"only a queued job can {what}; this job is {status.state}")


def _require_waiting(status: JobStatus, what: str) -> None:
    """A queued job, or one handed to a target that owns delayed starts with a begin time (the
    manager checks that the begin time is still ahead before it records the edit)."""
    if status.state == JobState.QUEUED:
        return
    if status.state == JobState.SUBMITTED and status.begin_at is not None:
        return
    raise IllegalTransition(f"only a queued job, or one handed over for a delayed start, can "
                            f"{what}; this job is {status.state}")


def apply_event(status: JobStatus, event: JobEvent) -> JobStatus:
    """Apply one event. Malformed event data (a missing key, a value of the wrong type) raises
    CorruptJobHistory, like any other damage to the log, so one damaged log never stops an
    index rebuild."""
    try:
        return _apply(status, event)
    except (IllegalTransition, CorruptJobHistory):
        raise
    except (KeyError, ValueError, TypeError) as exc:
        raise CorruptJobHistory(f"event {event.seq} ({event.kind}) has malformed data: "
                                f"{type(exc).__name__}: {exc}") from exc


def _apply(status: JobStatus, event: JobEvent) -> JobStatus:
    if event.seq != status.last_seq + 1:
        raise CorruptJobHistory(f"event sequence {event.seq} follows {status.last_seq}; "
                                "the sequence must increase by one")
    data = event.data
    changes: dict = {"updated_at": event.at, "last_seq": event.seq}
    kind = event.kind
    if kind == "created":
        raise CorruptJobHistory("a job has exactly one 'created' event")
    if kind == "state":
        new = JobState(data["state"])
        check_transition(status.state, new)
        changes["state"] = new
        changes["history"] = status.history + (StateEntry(state=new, at=event.at),)
        if new == JobState.SUBMITTED:
            changes.update(handle=data["handle"], cpus=data.get("cpus"),
                           gpu_device=data.get("gpu_device"),
                           remote_folder=data.get("remote_folder"))
            begin = data.get("begin_at")
            changes["begin_at"] = datetime.fromisoformat(begin) if begin else None
        elif new == JobState.FINISHED:
            if data.get("outcome") not in ("completed", "failed") or not data.get("result_id"):
                raise CorruptJobHistory("a finished job needs an outcome and a result id")
            changes.update(outcome=data["outcome"], result_id=data["result_id"])
            if "is_minimum" in data:
                minimum, count = data["is_minimum"], data.get("imaginary_count")
                if minimum not in (True, False, None) or not (count is None or (
                        isinstance(count, int) and not isinstance(count, bool) and count >= 0)):
                    raise CorruptJobHistory("a finished job's minimum marking is malformed")
                changes.update(is_minimum=minimum, imaginary_count=count, minimum_recorded=True)
        elif new == JobState.FAILED:
            changes["failure"] = JobFailure.model_validate(data["failure"])
    elif kind == "submit_started":
        _require_queued(status, "be handed to its target")
        changes["submit_started"] = True
    elif kind == "cancel_requested":
        if status.terminal:
            raise IllegalTransition(f"the job is already {status.state}; it cannot be cancelled")
        changes["cancel_requested"] = True
        changes["cancel_requested_at"] = status.cancel_requested_at or event.at
        if not status.cancel_requested:
            changes["cancel_requested_by"] = event.actor
    elif kind == "priority":
        _require_waiting(status, "change its priority")
        changes["priority"] = int(data["priority"])
    elif kind == "position":
        _require_waiting(status, "move in the queue")
        changes["position"] = float(data["position"])
    elif kind == "rescheduled":
        _require_waiting(status, "be rescheduled")
        value = data.get("not_before")
        changes["not_before"] = datetime.fromisoformat(value) if value else None
        if status.state == JobState.SUBMITTED:
            # The begin time the target now holds, recomputed from the new start time.
            begin = data.get("begin_at")
            changes["begin_at"] = datetime.fromisoformat(begin) if begin else None
    elif kind in ("approved", "rejected"):
        if status.approval != "pending":
            raise IllegalTransition("the job is not waiting for approval")
        changes["approval"] = kind
        if kind == "rejected" and not status.terminal:
            # A rejection is a cancel on its own, so a job whose later cancel events were never
            # written still never starts.
            changes["cancel_requested"] = True
            changes["cancel_requested_at"] = status.cancel_requested_at or event.at
            if not status.cancel_requested:
                changes["cancel_requested_by"] = event.actor
    elif kind == "late_start":
        changes["late_start"] = LateStart.model_validate(data)
    return status.model_copy(update=changes)


def fold(spec: JobSpec, events: Sequence[JobEvent]) -> JobStatus:
    if not events:
        raise CorruptJobHistory("the job has no events")
    status = initial_status(spec, events[0])
    for event in events[1:]:
        status = apply_event(status, event)
    return status
