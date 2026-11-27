"""How the job manager reports whether a job's state is confirmed: current, still being checked,
or unconfirmable because the target cannot be reached (spec section 3, connection state). A
state that has not been checked yet is never reported as an unreachable target."""

import threading

from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.jobs.model import JobState


def _one(env, manager):
    [view] = manager.submit(env.request(1))
    return view.spec.job_id


def _blocked_start(env, manager):
    """Run a scheduler pass on a thread and hold it inside the executor's submit, where a slow
    `docker run` holds it. Returns the job, the thread and the event that lets it go on."""
    job_id = _one(env, manager)
    inside, release = threading.Event(), threading.Event()

    def hold(_job_id):
        inside.set()
        release.wait(10)
    env.executor.on_submit = hold
    env.clock.advance(seconds=5)
    tick = threading.Thread(target=manager.tick)
    tick.start()
    assert inside.wait(5)
    return job_id, tick, release


def test_a_queued_job_reads_checking_until_the_manager_has_reconciled(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    view = manager.view(job_id)
    assert (view.confirmation, view.confirmed_current) == ("checking", False)
    manager.reconcile_at_startup()
    view = manager.view(job_id)
    assert (view.confirmation, view.confirmed_current) == ("current", True)


def test_a_job_whose_start_is_under_way_reads_checking_not_target_unreachable(manager_env):
    manager = manager_env.manager()
    manager.reconcile_at_startup()
    job_id, tick, release = _blocked_start(manager_env, manager)
    try:
        view = manager.view(job_id)
        assert (view.status.state, view.status.submit_started) == (JobState.QUEUED, True)
        assert (view.confirmation, view.confirmed_current) == ("checking", False)
    finally:
        release.set()
        tick.join(10)
    view = manager.view(job_id)
    assert (view.status.state, view.confirmation) == (JobState.SUBMITTED, "current")


def test_a_running_job_on_a_target_that_cannot_be_reached_reads_target_unreachable(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    assert manager.view(job_id).confirmation == "current"
    manager_env.executor.reachable = False
    manager_env.tick(manager)
    view = manager.view(job_id)
    assert (view.status.state, view.confirmation, view.confirmed_current) == (
        JobState.RUNNING, "target_unreachable", False)


def test_a_running_job_whose_poll_is_overdue_reads_checking(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.clock.advance(seconds=60)  # no pass has polled it for longer than 3 passes
    assert manager.view(job_id).confirmation == "checking"


def test_a_requested_target_check_runs_while_a_scheduler_pass_is_starting_a_job(manager_env):
    manager = manager_env.manager()
    manager.reconcile_at_startup()
    job_id, tick, release = _blocked_start(manager_env, manager)
    stop = threading.Event()
    prober = threading.Thread(target=manager.serve_probe_requests, args=(stop,),
                              kwargs={"wait_seconds": 0.01})
    prober.start()
    try:
        manager_env.clock.advance(seconds=31)  # the pass's own check is now older than 30 s
        assert manager.target_status("local").checking is True
        manager.request_probe()
        for _ in range(500):
            if not manager.target_status("local").checking:
                break
            threading.Event().wait(0.01)
        status = manager.target_status("local")
        assert (status.checking, status.available, status.checked_at) == (
            False, True, manager_env.clock.now)
        assert tick.is_alive()  # the pass is still inside the job's start
    finally:
        release.set()
        stop.set()
        tick.join(10)
        prober.join(10)
    assert not prober.is_alive()


def test_a_scheduler_pass_still_runs_a_requested_check_when_no_check_thread_serves_it(
        manager_env):
    manager = manager_env.manager()
    manager.request_probe()
    assert manager.target_status("local").checking is True
    manager_env.tick(manager)
    assert manager.target_status("local").checking is False


def test_a_finished_container_leaves_the_job_confirmed_current(manager_env, completed_result):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, completed_result, ExecutionState.COMPLETED)
    manager_env.tick(manager)
    assert manager.view(job_id).confirmation == "current"


POD_WAIT = ("Signed in. hpc.example.org is waiting for login pod capacity in Slurm partition "
            "'login' (Slurm reason: Resources). The login goes on by itself once Slurm starts "
            "the pod, which can take minutes; jobs already on the cluster keep running.")


def test_a_running_job_on_a_target_waiting_for_a_login_pod_reads_checking_with_the_wait(
        manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    manager_env.executor.login_wait = lambda: POD_WAIT
    manager_env.tick(manager)
    view = manager.view(job_id)
    assert (view.status.state, view.confirmation, view.unconfirmed_reason) == (
        JobState.RUNNING, "checking", POD_WAIT)
    manager_env.executor.login_wait = lambda: None  # the pod could not start
    view = manager.view(job_id)
    assert (view.confirmation, view.unconfirmed_reason) == (
        "target_unreachable", "docker inspect failed: Cannot connect to the Docker daemon")
