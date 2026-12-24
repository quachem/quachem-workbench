from datetime import timedelta

from qchem_workbench.core.bundle import JobBundle
from qchem_workbench.core.gpu_memory import GpuMemoryRequest
from qchem_workbench.core.result import Failure
from qchem_workbench.executors.base import Allocation, ExecutionState
from qchem_workbench.jobs.model import JobState
from qchem_workbench.storage.eventlog import read_events

# What a job on the local target asks of its GPU's memory: the default, with room for the
# desktop.
LOCAL_GPU_MEMORY = GpuMemoryRequest(desktop=True)


def _one(env, manager, **fields):
    [view] = manager.submit(env.request(1, **fields))
    return view.spec.job_id


def test_a_tick_starts_a_queued_job_with_every_cpu_of_the_target_and_writes_its_bundle(
    manager_env,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager, actor="agent-1")
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.SUBMITTED and status.handle == f"qcw-{job_id}"
    assert manager_env.executor.submitted == [(job_id, Allocation(8, None, LOCAL_GPU_MEMORY))]
    bundle = JobBundle.read(manager_env.storage.bundle_dir(job_id))
    assert bundle.image.digest == "sha256:" + "f" * 64
    assert (bundle.route, bundle.actor) == ("cli", "agent-1")


def test_a_finished_container_with_a_completed_result_finishes_the_job_with_that_outcome(
    manager_env, completed_result,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.RUNNING
    manager_env.executor.finish(job_id, completed_result)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert (status.state, status.outcome, status.result_id) == (
        JobState.FINISHED, "completed", completed_result.result_id)


def test_a_runner_that_finished_with_a_failed_result_is_finished_with_outcome_failed(
    manager_env, completed_result,
):
    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged",
                           message="SCF did not converge in 100 cycles.")})
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, failed)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert (status.state, status.outcome, status.succeeded) == (JobState.FINISHED, "failed",
                                                                False)


def test_a_container_that_stopped_without_a_result_fails_the_job_as_engine_crashed(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.FAILED and status.failure.reason == "engine_crashed"
    assert status.failure.message.endswith("container.log.")


def test_a_vanished_container_with_a_result_finishes_the_job_from_that_result(
    manager_env, completed_result,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, completed_result)
    manager_env.executor.vanish(job_id)
    manager_env.tick(manager)
    assert manager.view(job_id).status.outcome == "completed"


def test_a_vanished_container_without_a_result_fails_the_job_as_container_vanished(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.vanish(job_id)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.FAILED and status.failure.reason == "container_vanished"


def test_an_unreachable_engine_leaves_a_running_job_running_and_unconfirmed(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager.reconcile_at_startup()
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    for _ in range(20):
        manager_env.tick(manager)
    view = manager.view(job_id)
    assert view.status.state == JobState.RUNNING and view.confirmed_current is False
    # Nothing waits to start, so no pass probes the target: the reason is the poll's own.
    assert manager.unavailable_targets() == {
        "local": "docker inspect failed: Cannot connect to the Docker daemon"}
    manager_env.executor.reachable = True
    manager_env.tick(manager)
    assert manager.view(job_id).confirmed_current is True


def test_a_job_whose_dependency_failed_is_failed_naming_that_dependency(manager_env):
    manager = manager_env.manager()
    first = _one(manager_env, manager)
    second = _one(manager_env, manager, after=(first,))
    manager_env.tick(manager)
    manager_env.executor.finish(first, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    status = manager.view(second).status
    assert status.state == JobState.FAILED
    assert status.failure.reason == "dependency_failed"
    assert status.failure.dependency_id == first
    assert status.failure.message == (f"Job water-1 ({first}), which this job depends on, failed "
                                      "(engine_crashed), so this job did not start.")


def test_a_job_that_waits_for_a_finished_job_starts_without_waiting(manager_env, completed_result):
    manager = manager_env.manager()
    first = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.finish(first, completed_result)
    manager_env.tick(manager)
    assert manager.view(first).status.state == JobState.FINISHED
    second = _one(manager_env, manager, after=(first,))
    manager_env.tick(manager)
    view = manager.view(second)
    assert (view.status.state, view.holds) == (JobState.SUBMITTED, ())


def test_a_refused_submission_fails_the_job_with_the_reason(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.executor.refuse.add(job_id)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.FAILED and status.failure.reason == "submission_failed"
    assert status.failure.message == ("The engine could not be started: docker run failed: OCI "
                                      "runtime create failed")


def test_a_job_with_a_start_time_starts_only_once_that_time_has_passed(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager, not_before=manager_env.clock.now + timedelta(hours=1))
    manager_env.tick(manager)
    assert [h.code for h in manager.view(job_id).holds] == ["start_time"]
    manager_env.tick(manager, seconds=3600)
    status = manager.view(job_id).status
    assert status.state == JobState.SUBMITTED and status.late_start is None


def test_a_job_that_starts_after_the_service_was_down_records_why_it_started_late(manager_env):
    due = manager_env.clock.now + timedelta(hours=1)  # 06:00 at UTC-7
    job_id = _one(manager_env, manager_env.manager(), not_before=due)
    manager_env.clock.advance(hours=3)
    restarted = manager_env.manager()  # started at 08:00
    restarted.reconcile_at_startup()
    manager_env.tick(restarted)
    late = restarted.view(job_id).status.late_start
    assert late.scheduled_for == due
    assert late.reason == ("The workbench service was not running at the scheduled time "
                           "(2026-11-23 06:00 local time); it started at 2026-11-23 08:00 local "
                           "time.")


def test_a_job_that_starts_after_a_gap_in_scheduler_passes_records_that_the_computer_slept(
    manager_env,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager, not_before=manager_env.clock.now + timedelta(hours=1))
    manager_env.tick(manager)  # 05:00
    manager_env.tick(manager, seconds=3 * 3600)  # 08:00, after no pass for three hours
    assert manager.view(job_id).status.late_start.reason == (
        "The computer was asleep, or the workbench service was paused, from 2026-11-23 05:00 "
        "local time to 2026-11-23 08:00 local time, which covers the scheduled time "
        "(2026-11-23 06:00 local time).")


def test_startup_reconciliation_adopts_a_container_started_before_a_crash(manager_env):
    job_id = _one(manager_env, manager_env.manager())
    # A crash between docker run and recording the submission leaves only this event.
    manager_env.storage.append(job_id, "submit_started", route="service")
    manager_env.executor.containers[f"qcw-{job_id}"] = ExecutionState.RUNNING
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    status = restarted.view(job_id).status
    assert status.state == JobState.RUNNING and status.handle == f"qcw-{job_id}"
    assert manager_env.executor.submitted == []


def test_a_running_job_is_not_current_until_startup_reconciliation_has_polled_it(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    running_at = manager.view(job_id).status.updated_at
    restarted = manager_env.manager()
    view = restarted.view(job_id)
    assert view.confirmed_current is False and view.last_confirmed_at == running_at
    restarted.reconcile_at_startup()
    assert restarted.view(job_id).confirmed_current is True


def test_a_cancel_requested_before_a_restart_is_carried_out_after_it(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    manager.cancel(job_id, route="cli")
    manager_env.executor.reachable = True
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    assert restarted.view(job_id).status.state == JobState.CANCELLED
    assert manager_env.executor.cancelled == [job_id]


def test_a_job_is_held_while_the_project_disk_has_less_than_the_minimum_free_space(manager_env):
    manager = manager_env.manager()
    manager_env.free_bytes = 100 * 2**20
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    assert [h.code for h in manager.view(job_id).holds] == ["disk_low"]
    manager_env.free_bytes = 5 * 2**30
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.SUBMITTED


def test_a_container_that_stopped_without_a_result_on_a_nearly_full_disk_fails_as_disk_full(
    manager_env,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.free_bytes = 10 * 2**20
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    assert manager.view(job_id).status.failure.reason == "disk_full"


def test_a_set_sends_one_notice_when_its_last_job_ends(manager_env, completed_result):
    manager = manager_env.manager(max_concurrent=2)
    notices = []
    manager.notice_listeners.append(notices.append)
    a, b = (v.spec.job_id for v in manager.submit(manager_env.request(2)))
    manager_env.tick(manager)
    manager_env.executor.finish(a, completed_result)
    manager_env.tick(manager)
    assert notices == []
    manager_env.executor.finish(b, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    assert [(n.kind, n.message) for n in notices] == [
        ("set_ended", "Job set water-1 in project Test ended: 1 completed, 1 failed, "
                      "0 cancelled.")]


def test_the_manager_is_active_while_a_job_is_queued_or_running_but_not_while_it_awaits_approval(
    manager_env,
):
    manager = manager_env.manager()
    assert manager.active() is False
    _one(manager_env, manager, approval_reasons=("over the limit",))
    assert manager.active() is False
    _one(manager_env, manager)
    assert manager.active() is True


def test_every_recorded_event_is_announced_to_the_job_listeners(manager_env):
    manager = manager_env.manager()
    seen = []
    manager.job_listeners.append(lambda view: seen.append(view.status.state))
    _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    # created, submit_started (still queued), submitted, running
    assert seen == [JobState.QUEUED, JobState.QUEUED, JobState.SUBMITTED, JobState.RUNNING]


def test_a_job_on_the_stub_engine_runs_through_the_manager_to_a_completed_stub_result(
    manager_env,
):
    import time

    from qchem_workbench.core.result import is_stub, read_result
    from qchem_workbench.executors.stub import StubExecutor
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.targets import TargetConfig

    manager = JobManager(manager_env.storage, {"stub": StubExecutor(run_seconds=0)},
                         {"stub": TargetConfig(name="stub")}, clock=manager_env.clock,
                         free_bytes=lambda path: manager_env.free_bytes)
    manager.reconcile_at_startup()
    job_id = _one(manager_env, manager, target="stub")
    deadline = time.monotonic() + 10
    while not manager.view(job_id).status.terminal and time.monotonic() < deadline:
        manager_env.tick(manager)
        time.sleep(0.05)
    status = manager.view(job_id).status
    assert (status.state, status.outcome) == (JobState.FINISHED, "completed")
    result = read_result(manager_env.storage.bundle_dir(job_id) / "output" / "result.json")
    assert result.result_id == status.result_id and result.job_id == job_id
    assert is_stub(result)


def test_the_target_check_before_starting_jobs_runs_without_holding_the_manager_lock(
    manager_env,
):
    import threading

    manager = manager_env.manager()
    held = []
    original = manager_env.executor.capacity

    def capacity():
        # Another thread, such as a request for the job list, must be able to take the lock.
        result = []

        def try_lock():
            result.append(manager._lock.acquire(blocking=False))
            if result[0]:
                manager._lock.release()

        probe = threading.Thread(target=try_lock)
        probe.start()
        probe.join()
        held.append(not result[0])
        return original()

    manager_env.executor.capacity = capacity
    _one(manager_env, manager)
    manager_env.tick(manager)
    assert held and not any(held)


def test_a_refused_submission_of_a_job_cancelled_meanwhile_records_cancelled(manager_env):
    from qchem_workbench.executors.base import SubmissionFailed

    manager = manager_env.manager()
    job_id = _one(manager_env, manager)

    def refuse_after_a_cancel(bundle_dir, allocation=None, begin_at=None):
        manager_env.storage.append(job_id, "cancel_requested", route="cli")
        raise SubmissionFailed("docker run failed: OCI runtime create failed")

    manager_env.executor.submit = refuse_after_a_cancel
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.CANCELLED and status.failure is None


def test_an_error_while_starting_one_job_does_not_stop_the_pass_for_the_others(manager_env):
    manager = manager_env.manager(max_concurrent=2)
    first = _one(manager_env, manager)
    second = _one(manager_env, manager)
    original = manager_env.executor.submit

    def submit(bundle_dir, allocation=None, begin_at=None):
        if JobBundle.read(bundle_dir).job_id == first:
            raise RuntimeError("unexpected executor error")
        return original(bundle_dir, allocation, begin_at)

    manager_env.executor.submit = submit
    manager_env.tick(manager)
    assert manager.view(first).status.state == JobState.QUEUED
    assert manager.view(second).status.state == JobState.SUBMITTED


def test_startup_reconciliation_does_not_adopt_a_job_cancelled_while_the_target_was_asked(
    manager_env,
):
    job_id = _one(manager_env, manager_env.manager())
    manager_env.storage.append(job_id, "submit_started", route="service")
    manager_env.executor.containers[f"qcw-{job_id}"] = ExecutionState.RUNNING
    original = manager_env.executor.find_submission
    calls = []

    def find_submission(found_id):
        if not calls:  # a cancel arrives while the target is being asked
            manager_env.storage.append(found_id, "cancel_requested", route="cli")
        calls.append(found_id)
        return original(found_id)

    manager_env.executor.find_submission = find_submission
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    events = read_events(manager_env.storage.job_path(job_id) / "events.jsonl")
    assert [e.data.get("state") for e in events if e.kind == "state"] == ["cancelled"]
    assert manager_env.executor.cancelled == [job_id]


def test_an_orphan_container_that_could_not_be_removed_is_retried_and_counts_as_running(
    manager_env,
):
    from qchem_workbench.executors.base import EngineUnavailable

    manager = manager_env.manager()
    first = _one(manager_env, manager)
    manager_env.clock.advance(seconds=1)  # so that the first job is first in the queue
    second = _one(manager_env, manager)
    executor = manager_env.executor
    original_submit, original_cancel = executor.submit, executor.cancel
    removal_fails = [True]

    def submit(bundle_dir, allocation=None, begin_at=None):
        submission = original_submit(bundle_dir, allocation, begin_at)
        # The job is cancelled while its container is being created.
        manager_env.storage.append(first, "cancel_requested", route="cli")
        manager_env.storage.append(first, "state", route="service",
                                   data={"state": "cancelled"})
        return submission

    def cancel(submission):
        if removal_fails[0]:
            raise EngineUnavailable("docker rm failed: Docker is not running")
        original_cancel(submission)

    executor.submit, executor.cancel = submit, cancel
    manager_env.tick(manager)
    executor.submit = original_submit
    assert f"qcw-{first}" in executor.containers
    manager_env.tick(manager)
    assert [h.code for h in manager.view(second).holds] == ["target_full"]
    removal_fails[0] = False
    manager_env.tick(manager)
    assert f"qcw-{first}" not in executor.containers and executor.cancelled == [first]
    assert manager.view(second).status.state == JobState.SUBMITTED


def _gpu_request(env, **fields):
    import dataclasses

    from qchem_workbench.core.calculation import CalculationRequest, Task, resolve

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp",
                                      device="gpu"))
    return dataclasses.replace(env.request(1, **fields), calculation=calc)


def test_a_gpu_job_waits_when_the_configured_gpus_cannot_be_listed(manager_env):
    manager = manager_env.manager(gpu_devices=("0",))
    [view] = manager.submit(_gpu_request(manager_env))
    manager_env.tick(manager)
    assert [h.code for h in manager.view(view.spec.job_id).holds] == ["gpu_unavailable"]
    assert manager_env.executor.submitted == []
    manager_env.executor.gpu_devices = ("0",)
    manager_env.tick(manager)
    assert manager_env.executor.submitted == [(view.spec.job_id,
                                               Allocation(8, "0", LOCAL_GPU_MEMORY))]


def test_a_job_running_with_every_gpu_keeps_another_gpu_job_waiting(manager_env):
    manager_env.executor.gpu_devices = ("0", "1")
    manager = manager_env.manager(max_concurrent=2)
    [running] = manager.submit(_gpu_request(manager_env))
    [waiting] = manager.submit(_gpu_request(manager_env))
    job_id = running.spec.job_id
    manager_env.storage.append(job_id, "submit_started", route="service")
    manager_env.storage.append(job_id, "state", route="service", data={
        "state": "submitted", "handle": f"qcw-{job_id}", "gpu_device": "all"})
    manager_env.executor.containers[f"qcw-{job_id}"] = ExecutionState.RUNNING
    manager_env.tick(manager)
    assert [h.code for h in manager.view(waiting.spec.job_id).holds] == ["gpu_busy"]


def test_a_late_start_after_the_service_was_down_also_names_the_holds_it_waited_on(
    manager_env,
):
    due = manager_env.clock.now + timedelta(hours=1)  # 06:00 at UTC-7
    job_id = _one(manager_env, manager_env.manager(), not_before=due)
    manager_env.clock.advance(hours=3)
    restarted = manager_env.manager()  # started at 08:00
    manager_env.executor.reachable = False
    manager_env.tick(restarted)
    manager_env.executor.reachable = True
    manager_env.tick(restarted)
    assert restarted.view(job_id).status.late_start.reason == (
        "The workbench service was not running at the scheduled time (2026-11-23 06:00 local "
        "time); it started at 2026-11-23 08:00 local time. After that, it waited: Docker "
        "Desktop is not running.")


def test_a_tick_called_while_another_tick_runs_returns_at_once(manager_env):
    import threading

    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    original = manager_env.executor.capacity
    inner = []

    def capacity():
        if not inner:
            other = threading.Thread(target=manager.tick)
            other.start()
            other.join(timeout=5)
            inner.append(not other.is_alive())
        return original()

    manager_env.executor.capacity = capacity
    manager_env.tick(manager)
    assert inner == [True]
    assert manager_env.executor.submitted == [(job_id, Allocation(8, None, LOCAL_GPU_MEMORY))]


def test_the_first_tick_reconciles_when_startup_reconciliation_has_not_run(manager_env):
    job_id = _one(manager_env, manager_env.manager())
    manager_env.storage.append(job_id, "submit_started", route="service")
    manager_env.executor.containers[f"qcw-{job_id}"] = ExecutionState.RUNNING
    restarted = manager_env.manager()
    manager_env.tick(restarted)
    assert restarted.reconciled is True
    assert restarted.view(job_id).status.handle == f"qcw-{job_id}"
    assert manager_env.executor.submitted == []


def _counting_capacity(executor):
    calls = []
    original = executor.capacity

    def capacity():
        calls.append(1)
        return original()

    executor.capacity = capacity
    return calls


def test_a_pass_with_nothing_to_start_does_not_ask_the_target_about_its_engine(manager_env):
    manager = manager_env.manager()
    calls = _counting_capacity(manager_env.executor)
    for _ in range(3):
        manager_env.tick(manager)
    assert calls == []
    manager.probe_targets()  # the interface's target view asks
    assert calls == [1]


def test_a_targets_answer_is_reused_for_30_seconds_and_dropped_when_a_call_fails(manager_env):
    # A set CPU count, so starting a job does not ask the executor for its CPUs.
    manager = manager_env.manager(max_concurrent=1, cpus_per_job=2)
    calls = _counting_capacity(manager_env.executor)
    _one(manager_env, manager)
    manager.submit(manager_env.request(1))  # waits behind the first job: target_full
    for _ in range(4):  # 20 seconds of passes with a job waiting to start
        manager_env.tick(manager)
    assert len(calls) == 1
    manager_env.tick(manager, seconds=30)
    assert len(calls) == 2
    manager_env.executor.reachable = False
    manager_env.tick(manager)  # the poll fails, which drops the cached answer
    manager_env.executor.reachable = True
    manager_env.tick(manager)
    assert len(calls) == 3  # asked again at once, not 30 seconds after the last answer

def test_startup_reconciliation_called_while_it_runs_waits_and_does_not_run_twice(manager_env):
    import threading

    manager = manager_env.manager()
    _one(manager_env, manager)
    manager_env.tick(manager)  # reconciles and submits through the first pass
    restarted = manager_env.manager()
    original = manager_env.executor.status
    calls = []
    inner = []

    def status(handle):
        calls.append(handle)
        if not inner:
            other = threading.Thread(target=restarted.reconcile_at_startup)
            other.start()
            other.join(timeout=0.3)
            inner.append(other.is_alive())  # still waiting for the first run
            status.other = other
        return original(handle)

    manager_env.executor.status = status
    restarted.reconcile_at_startup()
    status.other.join(timeout=5)
    assert inner == [True]
    assert len(calls) == 1
    assert restarted.reconciled is True


def _spy_on_gpus_in_use(monkeypatch):
    """Record the GPUs in use that the manager hands the scheduler on each pass."""
    from qchem_workbench.jobs import manager as manager_module

    seen = []
    real = manager_module.plan

    def spy(now, candidates, targets, dependencies, tz=None):
        seen.append(set(targets["local"].gpus_in_use))
        return real(now, candidates, targets, dependencies, tz=tz)

    monkeypatch.setattr(manager_module, "plan", spy)
    return seen


def _crashed_while_starting(env, job_id, allocation):
    """A container that a crash, or a docker run that timed out, left unrecorded."""
    env.storage.append(job_id, "submit_started", route="service")
    env.executor.containers[f"qcw-{job_id}"] = ExecutionState.RUNNING
    env.executor.allocations[f"qcw-{job_id}"] = allocation


def test_an_adopted_container_keeps_the_gpu_its_labels_name_and_the_scheduler_counts_it(
    manager_env, monkeypatch,
):
    seen = _spy_on_gpus_in_use(monkeypatch)
    manager_env.executor.gpu_devices = ("0", "1")
    [adopted] = manager_env.manager(max_concurrent=2).submit(_gpu_request(manager_env))
    _crashed_while_starting(manager_env, adopted.spec.job_id, Allocation(cpus=4, gpu_device="1"))
    restarted = manager_env.manager(max_concurrent=2)
    restarted.reconcile_at_startup()
    status = restarted.view(adopted.spec.job_id).status
    assert (status.state, status.cpus, status.gpu_device) == (JobState.RUNNING, 4, "1")
    [waiting] = restarted.submit(_gpu_request(manager_env))
    manager_env.tick(restarted)
    assert seen == [{"1"}]
    assert manager_env.executor.submitted == [(waiting.spec.job_id,
                                               Allocation(4, "0", LOCAL_GPU_MEMORY))]


def test_with_two_jobs_per_gpu_two_gpu_jobs_start_on_one_gpu_and_a_third_waits(manager_env):
    from qchem_workbench.executors.base import Allocation

    manager_env.executor.gpu_devices = ("0",)
    manager = manager_env.manager(max_concurrent=4, jobs_per_gpu=2)
    jobs = [manager.submit(_gpu_request(manager_env))[0] for _ in range(3)]
    manager_env.tick(manager)
    assert [a for _, a in manager_env.executor.submitted] == [
        Allocation(cpus=manager_env.executor.capacity().cpus // 4, gpu_device="0",
                   gpu_memory=GpuMemoryRequest(jobs_per_gpu=2, desktop=True))] * 2
    waiting = [j for j in jobs if manager.view(j.spec.job_id).status.state == JobState.QUEUED]
    assert [[h.code for h in manager.view(j.spec.job_id).holds] for j in waiting] == [
        ["gpu_busy"]]


def test_an_adopted_gpu_job_whose_device_is_unknown_counts_as_using_every_gpu(
    manager_env, monkeypatch,
):
    seen = _spy_on_gpus_in_use(monkeypatch)
    manager_env.executor.gpu_devices = ("0", "1")
    [adopted] = manager_env.manager(max_concurrent=2).submit(_gpu_request(manager_env))
    _crashed_while_starting(manager_env, adopted.spec.job_id, None)  # a container without labels
    restarted = manager_env.manager(max_concurrent=2)
    restarted.reconcile_at_startup()
    assert restarted.view(adopted.spec.job_id).status.gpu_device is None
    [waiting] = restarted.submit(_gpu_request(manager_env))
    manager_env.tick(restarted)
    assert seen == [{"0", "1"}]
    assert [h.code for h in restarted.view(waiting.spec.job_id).holds] == ["gpu_busy"]


def test_a_docker_run_that_timed_out_but_created_its_container_is_adopted_with_its_gpu(
    manager_env, monkeypatch,
):
    from qchem_workbench.executors.base import EngineUnavailable

    seen = _spy_on_gpus_in_use(monkeypatch)
    executor = manager_env.executor
    executor.gpu_devices = ("0", "1")
    manager = manager_env.manager(max_concurrent=2)
    [first] = manager.submit(_gpu_request(manager_env))
    original = executor.submit

    def slow_submit(bundle_dir, allocation=None, begin_at=None):
        original(bundle_dir, allocation, begin_at)  # the daemon creates the container...
        raise EngineUnavailable("Docker did not answer: docker run did not finish within 60 s")

    executor.submit = slow_submit
    manager_env.tick(manager)
    executor.submit = original
    assert manager.view(first.spec.job_id).status.state == JobState.QUEUED
    manager_env.clock.advance(seconds=1)
    [second] = manager.submit(_gpu_request(manager_env))
    # The next pass adopts the first job's container before it plans, so the scheduler is
    # told that GPU 0 is in use and gives the second job GPU 1.
    manager_env.tick(manager)
    status = manager.view(first.spec.job_id).status
    assert (status.state, status.gpu_device) == (JobState.RUNNING, "0")
    assert seen == [set(), {"0"}]
    assert [(j, a.gpu_device) for j, a in executor.submitted] == [
        (first.spec.job_id, "0"), (second.spec.job_id, "1")]


def test_adopting_an_unrecorded_container_on_a_pass_does_not_probe_the_target(manager_env):
    manager = manager_env.manager()
    manager.reconcile_at_startup()  # nothing to adopt yet
    [view] = manager.submit(manager_env.request(1))
    job_id = view.spec.job_id
    calls = _counting_capacity(manager_env.executor)
    _crashed_while_starting(manager_env, job_id, Allocation(cpus=8, gpu_device=None))
    for _ in range(3):
        manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.RUNNING
    assert calls == []  # nothing waits to start, so no pass asked docker info


def _not_minimum(result):
    from qchem_workbench.core.result import Vibrations

    return result.model_copy(update={"thermochemistry": None, "vibrations": Vibrations(
        frequencies_cm1=(-844.91, 3869.16, 3990.46), ir_intensities_km_mol=(79.2, 4.8, 42.5),
        residual_gradient=result.vibrations.residual_gradient)})


def test_the_notice_of_a_finished_job_that_is_not_a_minimum_says_so(manager_env,
                                                                     completed_result):
    manager = manager_env.manager()
    notices = []
    manager.notice_listeners.append(notices.append)
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, _not_minimum(completed_result))
    manager_env.tick(manager)
    assert [(n.kind, n.title, n.message) for n in notices] == [
        ("job_finished", "Job finished, NOT A MINIMUM: water-1",
         "water-1 in project Test finished, but its structure is not a minimum: it has 1 "
         "imaginary frequency. It must not be reported as an optimised structure.")]


def test_the_notice_of_a_set_counts_the_completed_jobs_that_are_not_minima(manager_env,
                                                                           completed_result):
    manager = manager_env.manager(max_concurrent=2)
    notices = []
    manager.notice_listeners.append(notices.append)
    a, b = (v.spec.job_id for v in manager.submit(manager_env.request(2)))
    manager_env.tick(manager)
    manager_env.executor.finish(a, completed_result)
    manager_env.executor.finish(b, _not_minimum(completed_result))
    manager_env.tick(manager)
    assert [(n.kind, n.message) for n in notices] == [
        ("set_ended", "Job set water-1 in project Test ended: 2 completed (1 NOT A MINIMUM), "
                      "0 failed, 0 cancelled.")]


def test_a_job_that_starts_to_wait_for_a_run_window_is_announced_with_that_hold(manager_env):
    # The clock starts at 05:00 MST; the window 22:00-23:00 is closed then.
    manager = manager_env.manager(run_windows=("daily 22:00-23:00",))
    job_id = _one(manager_env, manager)
    announced = []
    manager.job_listeners.append(announced.append)
    manager_env.tick(manager)
    assert [[h.code for h in v.holds] for v in announced if v.spec.job_id == job_id] == [
        ["run_window"]]


def test_a_job_whose_holds_stay_the_same_is_not_announced_again(manager_env):
    manager = manager_env.manager(run_windows=("daily 22:00-23:00",))
    _one(manager_env, manager)
    manager_env.tick(manager)
    announced = []
    manager.job_listeners.append(announced.append)
    manager_env.tick(manager)
    assert announced == []


def test_a_job_that_stops_waiting_and_starts_in_one_pass_is_announced_only_for_its_events(
        manager_env):
    # The clock starts at 05:00 MST: outside 22:00-23:00, inside 04:00-23:00.
    manager = manager_env.manager(run_windows=("daily 22:00-23:00",))
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)  # held by the run window
    manager.targets["local"] = manager.targets["local"].model_copy(
        update={"run_windows": ("daily 04:00-23:00",)})
    announced = []
    manager.job_listeners.append(announced.append)
    manager_env.tick(manager)
    # Its submit_started and submitted events, and no announcement of its cleared hold.
    assert [(v.status.state, v.status.submit_started) for v in announced
            if v.spec.job_id == job_id] == [(JobState.QUEUED, True), (JobState.SUBMITTED, True)]
