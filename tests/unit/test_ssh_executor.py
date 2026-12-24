import time

import pytest
from conftest import JOB_A, JOB_B, login, make_bundle, make_script_bundle, ssh_target
from remote_fakes import PASSWORD

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    Submission,
    SubmissionFailed,
)
from qchem_workbench.executors.ssh import SshWorkstationExecutor

ROOT = "/home/clg_test/qcw"
FOLDER_A = f"{ROOT}/jobs/{JOB_A}"
DIGEST = "sha256:" + "d" * 64
WS_A = Submission(job_id=JOB_A, handle=f"ws:{JOB_A}", remote_folder=FOLDER_A)


@pytest.fixture
def ws(hub, workstation, tmp_path, remote_clock):
    hub.set_config(ssh_target(workstation, engine="stub"))
    login(hub, "ws", {"Password: ": PASSWORD})
    bundles = tmp_path / "bundles"
    return SshWorkstationExecutor("ws", hub, lambda j: bundles / j, clock=remote_clock), bundles


def _submit(executor, bundles, job_id=JOB_A, gpu=None):
    make_bundle(bundles / job_id, job_id=job_id, target="ws")
    return executor.submit(bundles / job_id, allocation=Allocation(cpus=16, gpu_device=gpu))


def test_submit_sends_the_job_and_starts_it_with_the_helper(ws, workstation):
    executor, bundles = ws
    assert _submit(executor, bundles) == WS_A
    folder = workstation.job_folder(JOB_A)
    assert {p.name for p in folder.iterdir()} >= {"bundle.json", "job.sh", "qcw-ws.sh"}
    assert workstation.commands()[-1] == f"sh {ROOT}/jobs/{JOB_A}/qcw-ws.sh start"


def test_the_workstation_reports_its_cpus_and_gpus_from_the_probe(ws):
    executor, _ = ws
    assert executor.capacity() == Capacity(cpus=32, gpu_devices=("0", "1"))


def test_a_running_job_then_a_finished_job_is_reported_and_its_output_copied(
        ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.RUNNING
    workstation.ws_finish(JOB_A)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.COMPLETED
    executor.stage_out(submission, bundles / JOB_A)
    assert read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE).job_id == JOB_A


def test_a_runner_crash_is_failed_with_the_exit_code(ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.ws_finish(JOB_A, runner_rc=139, write_result=False)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.FAILED
    failure = executor.failure(submission)
    assert (failure.reason, failure.message) == (
        "engine_crashed",
        "The engine on 127.0.0.1 exited with code 139 without a result. Its output is in "
        "qcw-state/job.log in the job folder.")


def test_a_job_whose_process_vanished_is_failed_with_that_reason(ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.ws_vanish(JOB_A)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.FAILED
    assert executor.failure(submission).reason == "remote_process_vanished"


def test_a_removed_job_folder_is_gone(ws, workstation, remote_clock):
    import shutil

    executor, bundles = ws
    submission = _submit(executor, bundles)
    shutil.rmtree(workstation.job_folder(JOB_A))
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.GONE


def test_cancel_runs_the_helper_and_the_job_reports_cancelled(ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    executor.cancel(submission)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.CANCELLED


def test_two_jobs_are_checked_in_one_poll_no_more_often_than_every_two_minutes(
        ws, workstation, remote_clock):
    executor, bundles = ws
    a, b = _submit(executor, bundles, JOB_A), _submit(executor, bundles, JOB_B, gpu="1")
    remote_clock.advance(seconds=120)
    executor.status(a)
    executor.status(b)
    remote_clock.advance(seconds=60)
    executor.status(a)
    statuses = [c for c in workstation.commands() if c.endswith("qcw-ws.sh status")]
    assert len(statuses) == 2


def test_without_a_connection_the_status_is_unknown_and_nothing_fails(ws, hub, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    hub.disconnect("ws")
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    assert executor.last_error_scope == "target"


# The rules shared with the Slurm executor ----------------------------------------------------

def test_cancelling_a_job_that_has_already_finished_succeeds_and_leaves_it_finished(
        ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.ws_finish(JOB_A)
    executor.cancel(submission)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.COMPLETED


def test_cancelling_a_job_whose_folder_is_gone_succeeds(ws, workstation):
    import shutil

    executor, bundles = ws
    submission = _submit(executor, bundles)
    shutil.rmtree(workstation.job_folder(JOB_A))
    executor.cancel(submission)


def test_a_copy_cut_off_by_a_dropped_connection_raises_engine_unavailable(
        ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.ws_finish(JOB_A)
    workstation.drop_during = "tar -cf"
    with pytest.raises(EngineUnavailable):
        executor.stage_out(submission, bundles / JOB_A)
    assert not (bundles / JOB_A / OUTPUT_DIR / RESULT_FILE).exists()


def test_copying_from_a_job_folder_that_is_not_there_raises_submission_failed(ws, workstation):
    import shutil

    executor, bundles = ws
    submission = _submit(executor, bundles)
    shutil.rmtree(workstation.job_folder(JOB_A))
    with pytest.raises(SubmissionFailed, match="could not be read"):
        executor.stage_out(submission, bundles / JOB_A)


def test_a_running_job_is_still_running_after_the_connection_drops_and_returns(
        ws, hub, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.drop_connections()
    for _ in range(300):
        if not hub.interactive_open("ws"):
            break
        time.sleep(0.01)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    login(hub, "ws", {"Password: ": PASSWORD})
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.RUNNING


def test_after_a_restart_find_submission_finds_a_started_job_with_no_begin_time(
        ws, hub, remote_clock):
    executor, bundles = ws
    _submit(executor, bundles)
    fresh = SshWorkstationExecutor("ws", hub, lambda j: bundles / j, clock=remote_clock)
    assert fresh.find_submission(JOB_A) == Submission(job_id=JOB_A, handle=f"ws:{JOB_A}",
                                                      begin_at=None, remote_folder=FOLDER_A)
    assert fresh.find_submission(JOB_B) is None


def test_a_job_that_was_started_before_is_not_started_twice(ws, workstation):
    executor, bundles = ws
    _submit(executor, bundles)
    with pytest.raises(EngineUnavailable, match="started before"):
        executor.submit(bundles / JOB_A, allocation=Allocation(cpus=16))
    assert sum(c.endswith("qcw-ws.sh start") for c in workstation.commands()) == 2


def test_confirmed_at_is_the_time_of_the_poll_that_gave_the_answer(ws, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    assert executor.confirmed_at(submission) == remote_clock.now
    remote_clock.advance(seconds=120)
    executor.status(submission)
    assert executor.confirmed_at(submission) == remote_clock.now


def test_a_job_whose_state_is_final_is_not_checked_again(ws, workstation, remote_clock):
    executor, bundles = ws
    a = _submit(executor, bundles, JOB_A)
    workstation.ws_finish(JOB_A)
    remote_clock.advance(seconds=120)
    assert executor.status(a) == ExecutionState.COMPLETED
    b = _submit(executor, bundles, JOB_B)
    remote_clock.advance(seconds=240)
    executor.status(b)
    assert executor.status(a) == ExecutionState.COMPLETED
    checked = [c for c in workstation.commands() if c.endswith("qcw-ws.sh status")]
    assert checked == [f"sh {ROOT}/jobs/{JOB_A}/qcw-ws.sh status",
                       f"sh {ROOT}/jobs/{JOB_B}/qcw-ws.sh status"]


def test_every_command_of_a_labelled_job_is_sent_as_an_agent_jobs(ws, workstation, monkeypatch,
                                                                    remote_clock):
    executor, bundles = ws
    flags = []
    real_run = executor.hub.run

    def run(name, command, **kwargs):
        flags.append(kwargs["agent"])
        return real_run(name, command, **kwargs)
    monkeypatch.setattr(executor.hub, "run", run)
    make_bundle(bundles / JOB_A, job_id=JOB_A, target="ws", actor="agent-1")
    submission = executor.submit(bundles / JOB_A, allocation=Allocation(cpus=16))
    remote_clock.advance(seconds=120)
    executor.status(submission)
    executor.cancel(submission)
    executor.stage_out(submission, bundles / JOB_A)
    assert flags and all(flags)


# Review fix round: a drop during a submission command ----------------------------------------

@pytest.mark.parametrize("command", ["mkdir -p", "tar -xf", "sh "])
def test_a_drop_during_a_submission_command_is_a_transport_failure_not_a_failed_job(
        ws, workstation, command):
    executor, bundles = ws
    workstation.drop_during = command
    with pytest.raises(EngineUnavailable):
        _submit(executor, bundles)


def test_a_job_started_by_a_submission_that_lost_its_channel_is_adopted(ws, hub, workstation,
                                                                       remote_clock):
    executor, bundles = ws
    workstation.drop_during = "sh "
    with pytest.raises(EngineUnavailable):
        _submit(executor, bundles)
    login(hub, "ws", {"Password: ": PASSWORD})
    assert executor.find_submission(JOB_A) == WS_A


def test_a_job_that_records_itself_late_is_not_a_failed_submission_and_is_adopted(
        ws, workstation):
    executor, bundles = ws
    workstation.ws_slow_start = True
    with pytest.raises(EngineUnavailable, match="did not start within 10 s"):
        _submit(executor, bundles)
    assert executor.find_submission(JOB_A) == WS_A


def _script_job_sh(hub, workstation, tmp_path, remote_clock, runtime):
    """Submit a script job to a real-engine workstation target that allows the network, and
    return the uploaded files and the launch script."""
    if runtime == "docker":
        workstation.docker_images["qcw-engine:0.1.0"] = DIGEST
        remote_fields = {"isolate_network": False}
    else:
        image = f"{ROOT}/images/engine.sif"
        workstation.path(image).parent.mkdir(parents=True)
        workstation.path(image).write_bytes(b"not really an image")
        remote_fields = {"runtime": "apptainer", "image": image, "isolate_network": False}
    hub.set_config(ssh_target(workstation, remote_fields=remote_fields))
    login(hub, "ws", {"Password: ": PASSWORD})
    bundles = tmp_path / "bundles"
    executor = SshWorkstationExecutor("ws", hub, lambda j: bundles / j, clock=remote_clock)
    make_script_bundle(bundles / JOB_A, target="ws")
    executor.submit(bundles / JOB_A, allocation=Allocation(cpus=4))
    folder = workstation.job_folder(JOB_A)
    return ({p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()},
            (folder / "job.sh").read_text())


def test_a_workstation_script_job_uploads_its_script_inputs_and_structure(
        hub, workstation, tmp_path, remote_clock):
    uploaded, _ = _script_job_sh(hub, workstation, tmp_path, remote_clock, "docker")
    assert {"bundle.json", "job.sh", "qcw-ws.sh", "script/run.py", "inputs/a.csv",
            "structure/structure.xyz", "structure/structure.json"} <= uploaded


def test_a_workstation_docker_script_job_has_a_read_only_bundle_and_no_cache(
        hub, workstation, tmp_path, remote_clock):
    _, job_sh = _script_job_sh(hub, workstation, tmp_path, remote_clock, "docker")
    assert ("--network none --user" in job_sh, "--read-only --tmpfs /tmp:rw,exec,size=8g"
            in job_sh, f"{FOLDER_A}:/bundle:ro" in job_sh, "qcw-cupy-cache" in job_sh) == (
        True, True, True, False)


def test_a_workstation_apptainer_script_job_has_no_network_even_when_the_target_allows_it(
        hub, workstation, tmp_path, remote_clock):
    _, job_sh = _script_job_sh(hub, workstation, tmp_path, remote_clock, "apptainer")
    assert ("--net --network none" in job_sh, f"{FOLDER_A}:/bundle:ro" in job_sh,
            f"{ROOT}/cache" in job_sh) == (True, True, False)
