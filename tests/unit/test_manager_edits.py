import dataclasses
from datetime import timedelta

import pytest

from qchem_workbench.jobs.manager import InvalidOperation
from qchem_workbench.jobs.model import JobState
from qchem_workbench.storage.eventlog import read_events


def _events(env, job_id):
    return read_events(env.storage.job_path(job_id) / "events.jsonl")


def test_submitting_two_molecules_creates_a_named_set_of_two_queued_jobs(manager_env):
    views = manager_env.manager().submit(manager_env.request(2, actor="agent-1", set_name="pair"))
    assert [v.status.state for v in views] == [JobState.QUEUED, JobState.QUEUED]
    set_id = views[0].spec.set_id
    assert set_id is not None and views[1].spec.set_id == set_id
    assert manager_env.storage.job_set(set_id).name == "pair"
    assert [(v.spec.route, v.spec.actor) for v in views] == [("cli", "agent-1")] * 2


def test_submitting_one_molecule_without_a_set_name_creates_no_set(manager_env):
    [view] = manager_env.manager().submit(manager_env.request(1))
    assert view.spec.set_id is None


def test_a_dependency_on_a_set_becomes_a_dependency_on_each_of_its_jobs(manager_env):
    manager = manager_env.manager()
    first = manager.submit(manager_env.request(2))
    [second] = manager.submit(manager_env.request(1, after=(first[0].spec.set_id,)))
    assert second.spec.depends_on == (first[0].spec.job_id, first[1].spec.job_id)


def test_a_dependency_on_a_job_in_another_project_is_rejected(manager_env, tmp_path):
    manager = manager_env.manager()
    [other_job] = manager.submit(manager_env.request(1))
    other = manager_env.storage.create_project("Other", tmp_path / "other", route="cli")
    request = dataclasses.replace(manager_env.request(1, after=(other_job.spec.job_id,)),
                                  project_id=other.record.project_id)
    with pytest.raises(InvalidOperation, match="another project"):
        manager.submit(request)


def test_an_unknown_dependency_is_rejected(manager_env):
    with pytest.raises(InvalidOperation, match="neither a job nor a job set"):
        manager_env.manager().submit(manager_env.request(1, after=("nope",)))


def test_cancelling_a_queued_job_cancels_it_at_once_and_records_the_route_and_actor(
    manager_env,
):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    after = manager.cancel(view.spec.job_id, route="interface", actor="Ada")
    assert after.status.state == JobState.CANCELLED
    assert [(e.kind, e.route, e.actor) for e in _events(manager_env, view.spec.job_id)] == [
        ("created", "cli", None), ("cancel_requested", "interface", "Ada"),
        ("state", "service", None)]
    assert manager_env.executor.cancelled == []


def test_cancelling_a_running_job_removes_its_container_then_records_cancelled(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    job_id = view.spec.job_id
    assert manager.view(job_id).status.state == JobState.SUBMITTED
    assert manager.cancel(job_id, route="cli").status.state == JobState.CANCELLED
    assert manager_env.executor.cancelled == [job_id]


def test_a_cancel_the_target_cannot_carry_out_is_kept_and_retried_by_the_next_tick(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    job_id = view.spec.job_id
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    after = manager.cancel(job_id, route="cli")
    assert after.status.state == JobState.SUBMITTED and after.status.cancel_requested is True
    manager_env.executor.reachable = True
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.CANCELLED
    assert manager_env.executor.cancelled == [job_id]


def test_cancelling_a_finished_job_raises_and_changes_nothing(manager_env, completed_result):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    manager_env.executor.finish(view.spec.job_id, completed_result)
    manager_env.tick(manager)
    with pytest.raises(InvalidOperation, match="already ended"):
        manager.cancel(view.spec.job_id, route="cli")
    assert manager.view(view.spec.job_id).status.state == JobState.FINISHED


def test_moving_a_job_to_the_top_gives_it_the_highest_priority_and_the_first_position(
    manager_env,
):
    manager = manager_env.manager()
    _, b, c = manager.submit(manager_env.request(3))
    manager.set_priority(b.spec.job_id, 2, route="cli")
    moved = manager.move(c.spec.job_id, to="top", route="cli")
    assert moved.status.priority == 2
    assert moved.status.position < manager.view(b.spec.job_id).status.position


def test_moving_a_job_before_another_places_it_directly_ahead(manager_env):
    manager = manager_env.manager()
    _, b, c = manager.submit(manager_env.request(3))
    manager.move(c.spec.job_id, before=b.spec.job_id, route="cli")
    order = sorted(manager.views(states=[JobState.QUEUED]),
                   key=lambda v: (-v.status.priority, v.status.position))
    assert [v.spec.name for v in order] == ["water-1", "water-3", "water-2"]


def test_rescheduling_changes_the_start_time_of_a_queued_job(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    later = manager_env.clock.now + timedelta(hours=10)
    assert manager.reschedule(view.spec.job_id, later, route="cli").status.not_before == later


def test_rejecting_a_job_that_awaits_approval_cancels_it(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    after = manager.reject(view.spec.job_id, route="interface", actor="Ada")
    assert after.status.state == JobState.CANCELLED and after.status.approval == "rejected"


def test_approving_a_job_lets_the_next_tick_start_it(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    manager_env.tick(manager)
    assert [h.code for h in manager.view(view.spec.job_id).holds] == ["awaiting_approval"]
    manager.approve(view.spec.job_id, route="interface")
    manager_env.tick(manager)
    assert manager.view(view.spec.job_id).status.state == JobState.SUBMITTED


def test_a_submission_that_needs_approval_sends_one_approval_notice(manager_env):
    manager = manager_env.manager()
    notices = []
    manager.notice_listeners.append(notices.append)
    manager.submit(manager_env.request(3, approval_reasons=("3 jobs is above the limit of 2",)))
    assert [n.kind for n in notices] == ["approval_needed"]
    assert notices[0].message == ("3 job(s) submitted from the command line in project Test "
                                  "wait for your approval: 3 jobs is above the limit of 2.")


def _small_and_large(env):
    """A command-line request of two water molecules where only the second has a reason of its
    own, as a molecule above the atom limit would."""
    from qchem_workbench.jobs.manager import NewJob

    request = env.request(2)
    first, second = request.molecules
    return dataclasses.replace(request, molecules=(
        first, NewJob(name="big", molecule=second.molecule,
                      approval_reasons=("a molecule with 3 atoms is above the limit of 2 atoms",))))


def test_a_submission_where_one_job_waits_holds_only_that_job(manager_env):
    manager = manager_env.manager()
    small, big = manager.submit(_small_and_large(manager_env))
    assert (small.status.approval, big.status.approval) == ("not_required", "pending")
    manager_env.tick(manager)
    assert manager.view(small.spec.job_id).status.state == JobState.SUBMITTED
    assert manager.view(big.spec.job_id).status.state == JobState.QUEUED


def test_a_submission_reason_holds_every_job_of_the_submission(manager_env):
    manager = manager_env.manager()
    views = manager.submit(manager_env.request(
        2, submission_reasons=("2 jobs in one submission is above the limit of 1",)))
    assert [v.status.approval for v in views] == ["pending", "pending"]


def test_the_approval_notice_counts_only_the_jobs_that_wait(manager_env):
    manager = manager_env.manager()
    notices = []
    manager.notice_listeners.append(notices.append)
    small, big = manager.submit(_small_and_large(manager_env))
    assert notices[0].message == (
        "1 of the 2 jobs submitted from the command line in project Test waits for your "
        "approval: a molecule with 3 atoms is above the limit of 2 atoms. The other jobs of the "
        "submission need no approval and start as usual.")
    assert notices[0].job_ids == (big.spec.job_id,)


def test_approving_a_submission_skips_a_job_with_a_cancel_request_and_records_nothing_for_it(
        manager_env):
    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2, approval_reasons=("over the limit",)))
    # A cancel that was recorded while the event that settles it could not be written.
    manager._record(a.spec.job_id, "cancel_requested", route="cli")
    approved = manager.approve_submission(a.spec.submission_id, route="interface")
    assert [v.spec.job_id for v in approved] == [b.spec.job_id]
    assert manager.view(a.spec.job_id).status.approval == "pending"
    assert [e.kind for e in _events(manager_env, a.spec.job_id)][-1] == "cancel_requested"


def test_approving_a_submission_whose_only_waiting_job_has_a_cancel_request_is_not_found(
        manager_env):
    from qchem_workbench.storage.base import NotFound

    manager = manager_env.manager()
    [a] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    manager._record(a.spec.job_id, "cancel_requested", route="cli")
    with pytest.raises(NotFound):
        manager.approve_submission(a.spec.submission_id, route="interface")


def test_cancelling_the_waiting_jobs_never_cancels_a_job_approved_first(manager_env):
    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2, approval_reasons=("over the limit",)))
    manager.approve(a.spec.job_id, route="interface")
    cancelled = manager.cancel_waiting(a.spec.submission_id, route="cli")
    assert [v.spec.job_id for v in cancelled] == [b.spec.job_id]
    assert manager.view(a.spec.job_id).status.state == JobState.QUEUED
    assert manager.view(b.spec.job_id).status.state == JobState.CANCELLED


def test_rescheduling_a_set_leaves_a_member_that_is_being_cancelled_unchanged(manager_env):
    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2))
    manager_env.tick(manager)  # a starts; b waits for the one slot
    manager_env.executor.reachable = False
    manager.cancel(a.spec.job_id, route="cli")
    manager_env.executor.reachable = True
    later = manager_env.clock.now + timedelta(hours=2)
    views = manager.reschedule_set(a.spec.set_id, later, route="cli")
    assert [v.status.not_before for v in views] == [None, later]


def test_an_approval_notice_names_the_interface_when_the_submission_came_from_it(manager_env):
    manager = manager_env.manager()
    notices = []
    manager.notice_listeners.append(notices.append)
    manager.submit(manager_env.request(1, route="interface", approval_reasons=("a GPU job",)))
    assert notices[0].message == ("1 job(s) submitted from the interface in project Test wait "
                                  "for your approval: a GPU job.")


def _failed_awaiting_approval(env, manager):
    """A job that awaits approval and has failed because its dependency was cancelled."""
    [dep] = manager.submit(env.request(1))
    [view] = manager.submit(env.request(1, after=(dep.spec.job_id,),
                                        approval_reasons=("over the limit",)))
    manager.cancel(dep.spec.job_id, route="cli")
    env.tick(manager)
    assert manager.view(view.spec.job_id).status.state == JobState.FAILED
    return view.spec.job_id


def test_approving_a_job_that_has_failed_raises_and_records_nothing(manager_env):
    manager = manager_env.manager()
    job_id = _failed_awaiting_approval(manager_env, manager)
    before = _events(manager_env, job_id)
    with pytest.raises(InvalidOperation, match="only a queued job can be approved"):
        manager.approve(job_id, route="interface")
    assert _events(manager_env, job_id) == before


def test_rejecting_a_job_that_has_failed_raises_and_records_nothing(manager_env):
    manager = manager_env.manager()
    job_id = _failed_awaiting_approval(manager_env, manager)
    before = _events(manager_env, job_id)
    with pytest.raises(InvalidOperation, match="only a queued job can be rejected"):
        manager.reject(job_id, route="interface")
    assert _events(manager_env, job_id) == before


def test_cancelling_a_set_goes_on_when_a_member_ends_just_before_its_cancel(manager_env):
    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2))
    original = manager.cancel

    def racing_cancel(job_id, **kwargs):
        if job_id == a.spec.job_id:  # the job fails between cancel_set's check and its cancel
            manager_env.storage.append(job_id, "state", route="service", data={
                "state": "failed", "failure": {"reason": "engine_crashed", "message": "x"}})
        return original(job_id, **kwargs)

    manager.cancel = racing_cancel
    views = manager.cancel_set(a.spec.set_id, route="cli")
    assert [v.status.state for v in views] == [JobState.FAILED, JobState.CANCELLED]


def test_a_listener_that_hands_off_to_a_thread_which_reads_the_manager_does_not_deadlock(
    manager_env,
):
    import threading

    manager = manager_env.manager()
    finished = []

    def listener(view):
        reader = threading.Thread(target=lambda: manager.view(view.spec.job_id))
        reader.start()
        reader.join(timeout=5)
        finished.append(not reader.is_alive())

    manager.job_listeners.append(listener)
    manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    assert finished and all(finished)


def test_listeners_receive_events_in_the_order_they_were_recorded_when_a_listener_cancels(
    manager_env,
):
    manager = manager_env.manager()
    seen = []

    def listener(view):
        seen.append((view.spec.name, view.status.state, view.status.cancel_requested))
        if view.spec.name == "water-1" and view.status.state == JobState.QUEUED:
            manager.cancel(view.spec.job_id, route="cli")

    manager.job_listeners.append(listener)
    manager.submit(manager_env.request(1))
    assert seen == [("water-1", JobState.QUEUED, False), ("water-1", JobState.QUEUED, True),
                    ("water-1", JobState.CANCELLED, True)]


def test_a_listing_in_queue_order_takes_jobs_in_the_schedulers_order(manager_env, job_spec):
    from datetime import timedelta

    from qchem_workbench.jobs.scheduler import Candidate, queue_key

    pid, early = manager_env.project_id, job_spec().created_at
    late = early + timedelta(minutes=1)
    manager_env.storage.create_jobs([
        job_spec(job_id="j-old", project_id=pid, created_at=early, position=1.0),
        job_spec(job_id="j-urgent", project_id=pid, created_at=late, position=2.0),
        job_spec(job_id="j-moved", project_id=pid, created_at=late, position=3.0),
        job_spec(job_id="j-tie-b", project_id=pid, created_at=late, position=4.0),
        job_spec(job_id="j-tie-a", project_id=pid, created_at=late, position=4.0)])
    manager_env.storage.append("j-urgent", "priority", route="cli", data={"priority": 5})
    manager_env.storage.append("j-moved", "position", route="cli", data={"position": 0.5})
    manager = manager_env.manager()
    listed = [v.spec.job_id for v in manager.queue_views()]
    assert listed == ["j-urgent", "j-moved", "j-old", "j-tie-a", "j-tie-b"]
    assert [v.spec.job_id for v in manager.queue_views(limit=2, offset=1)] == ["j-moved",
                                                                              "j-old"]
    # The scheduler sorts its candidates with the same key, so the two orders agree.
    candidates = [Candidate(job_id=v.spec.job_id, target="local", priority=v.status.priority,
                            position=v.status.position, created_at=v.spec.created_at)
                  for v in manager.views()]
    assert [c.job_id for c in sorted(candidates, key=queue_key)] == listed

def test_a_job_whose_rejection_alone_was_recorded_never_starts_and_ends_cancelled(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    job_id = view.spec.job_id
    # reject() stopped after its first event, for example on a full disk.
    manager_env.storage.append(job_id, "rejected", route="interface")
    assert manager.active() is False
    manager_env.tick(manager)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert (status.state, status.approval) == (JobState.CANCELLED, "rejected")
    assert manager_env.executor.submitted == []


def test_rejecting_a_job_records_the_rejection_and_then_the_cancel(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    manager.reject(view.spec.job_id, route="interface", actor="Ada")
    assert [(e.kind, e.data.get("state")) for e in _events(manager_env, view.spec.job_id)] == [
        ("created", None), ("rejected", None), ("state", "cancelled")]


def test_a_submission_that_fills_the_disk_leaves_no_job_and_no_set(manager_env, monkeypatch):
    from qchem_workbench.storage import folders
    from qchem_workbench.storage.base import StorageFull

    real = folders.write_new_text

    def full_for_sets(path, text):
        if path.parent.name == "sets":
            raise StorageFull("the disk is full")
        return real(path, text)

    monkeypatch.setattr(folders, "write_new_text", full_for_sets)
    manager = manager_env.manager()
    with pytest.raises(StorageFull):
        manager.submit(manager_env.request(2))
    assert manager.views() == []


def test_cancelling_the_last_job_of_a_set_whose_set_file_is_missing_succeeds_with_one_notice(
    manager_env,
):
    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2))
    set_id = a.spec.set_id
    (manager_env.storage.project_path(manager_env.project_id) / "sets" / f"{set_id}.json").unlink()
    manager_env.storage.rebuild_index()
    notices = []
    manager.notice_listeners.append(notices.append)
    assert manager.cancel(a.spec.job_id, route="cli").status.state == JobState.CANCELLED
    assert manager.cancel(b.spec.job_id, route="cli").status.state == JobState.CANCELLED
    assert [(n.kind, n.message) for n in notices] == [
        ("set_ended", f"Job set {set_id} in project Test ended: 0 completed, 0 failed, "
                      "2 cancelled.")]
