"""The target-check thread (service/host.py, Prober) calls a remote executor's checks,
image_reference() and capacity(), while a scheduler pass uses the same executor and the same
SSH connection. These tests run the two at once against the fake cluster."""

import hashlib
import threading
import time

import pytest
from conftest import JOB_A, answer_prompts, login, make_bundle, slurm_target

from qchem_workbench.executors.base import Allocation, ExecutionState
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.remote.hub import NotConnected

ROOT = "/home/clg_test/qcw"
SIF = f"{ROOT}/images/engine.sif"


def _in_thread(fn):
    """Run fn on its own thread; the returned list holds its result or its exception."""
    out: list = []

    def run():
        try:
            out.append(fn())
        except Exception as exc:  # noqa: BLE001 - handed back to the test
            out.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, out


def _until(predicate, seconds=10.0):
    deadline = time.monotonic() + seconds
    while not predicate():
        assert time.monotonic() < deadline, "the condition did not hold in time"
        time.sleep(0.01)


def test_a_target_check_answers_while_a_scheduler_poll_waits_on_the_same_connection(
        hub, cluster, tmp_path, remote_clock):
    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    make_bundle(bundles / JOB_A, job_id=JOB_A)
    submission = executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    remote_clock.advance(seconds=120)
    cluster.command_delays["squeue"] = 2.0
    poll, polled = _in_thread(lambda: executor.status(submission))
    _until(lambda: any(c.startswith("squeue") for c in cluster.commands()))
    started = time.monotonic()
    capacity, image = executor.capacity(), executor.image_reference()
    checked_in = time.monotonic() - started
    poll.join(10)
    assert (capacity.cpus, image.reference, polled) == (32, "qcw-stub-engine",
                                                       [ExecutionState.QUEUED])
    assert checked_in < 1.0  # the check did not wait for the 2 s squeue


def test_two_threads_that_check_the_engine_image_at_once_hash_the_sif_file_once(
        hub, cluster, tmp_path, remote_clock):
    cluster.path(SIF).parent.mkdir(parents=True)
    cluster.path(SIF).write_bytes(b"not really an image")
    hub.set_config(slurm_target(cluster, remote_fields={"image": SIF}))
    login(hub, "hpc")
    executor = SlurmExecutor("hpc", hub, lambda job_id: tmp_path / job_id, clock=remote_clock)
    cluster.command_delays["sha256sum"] = 0.5
    threads = [_in_thread(executor.image_reference) for _ in range(2)]
    for thread, _ in threads:
        thread.join(10)
    digest = "sha256:" + hashlib.sha256(b"not really an image").hexdigest()
    assert [out[0].digest for _, out in threads] == [digest, digest]
    assert sum(c.startswith("sha256sum") for c in cluster.commands()) == 1


@pytest.fixture
def pod_wait(hub, cluster, tmp_path, remote_clock):
    """A cluster's sign-in through the device code, signed in and waiting for login pod capacity."""
    cluster.login_flow, cluster.pod_capacity = "cilogon", None
    hub.set_config(slurm_target(cluster, engine="stub"))
    stop = threading.Event()
    answering = threading.Thread(target=answer_prompts, args=(hub.broker, {}, stop), daemon=True)
    answering.start()
    hub.connect("hpc", requested_by="interface")
    _until(lambda: hub.snapshot("hpc").summary == "waiting_for_capacity")
    executor = SlurmExecutor("hpc", hub, lambda job_id: tmp_path / job_id, clock=remote_clock)
    yield executor
    stop.set()
    cluster.pod_capacity = False


WAITING = ("Signed in. 127.0.0.1 is waiting for login pod capacity in Slurm partition 'login' "
           "(Slurm reason: Resources). The login goes on by itself once Slurm starts the pod, "
           "which can take minutes; jobs already on the cluster keep running.")


def test_a_target_check_during_the_login_pod_wait_names_the_wait_without_waiting_for_it(
        pod_wait):
    started = time.monotonic()
    with pytest.raises(NotConnected) as raised:
        pod_wait.capacity()
    assert (str(raised.value), pod_wait.login_wait()) == (WAITING, WAITING)
    assert time.monotonic() - started < 1.0


def test_target_checks_on_two_threads_during_the_login_pod_wait_start_no_second_login(
        pod_wait, cluster):
    threads = [_in_thread(pod_wait.capacity) for _ in range(4)]
    for thread, _ in threads:
        thread.join(10)
    assert [str(out[0]) for _, out in threads] == [WAITING] * 4
    assert cluster.logins == []  # the one login still waits; no check opened another
