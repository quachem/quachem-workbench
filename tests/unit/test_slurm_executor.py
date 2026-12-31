import time
from datetime import timedelta

import pytest
from conftest import JOB_A, JOB_B, login, make_bundle, make_script_bundle, slurm_target

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import is_stub, read_result
from qchem_workbench.executors.base import (
    Allocation,
    EditUnsupported,
    EngineUnavailable,
    ExecutionState,
    NeedsInteractiveLogin,
    Submission,
    SubmissionFailed,
    TargetFailure,
)
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.remote.hub import NotConnected

ROOT = "/home/clg_test/qcw"
FOLDER_A = f"{ROOT}/jobs/{JOB_A}"


@pytest.fixture
def slurm(hub, cluster, tmp_path, remote_clock):
    """A connected stub-engine Slurm target and its executor; bundles live in tmp/bundles."""
    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    return executor, bundles


def _submit(executor, bundles, job_id=JOB_A, **fields):
    allocation = fields.pop("allocation", Allocation(cpus=8))
    begin_at = fields.pop("begin_at", None)
    make_bundle(bundles / job_id, job_id=job_id, **fields)
    return executor.submit(bundles / job_id, allocation=allocation, begin_at=begin_at)


def _later(clock, seconds=120):
    clock.advance(seconds=seconds)


def test_submit_sends_the_bundle_and_script_then_runs_sbatch(slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    assert submission == Submission(job_id=JOB_A, handle="slurm:4242",
                                    remote_folder=FOLDER_A)
    folder = cluster.job_folder(JOB_A)
    assert (folder / "bundle.json").is_file() and (folder / "job.sh").is_file()
    assert cluster.commands()[1:] == [
        f"mkdir -p {ROOT}/jobs/{JOB_A}",
        f"tar -xf - -C {ROOT}/jobs/{JOB_A}",
        f"sbatch --parsable {ROOT}/jobs/{JOB_A}/job.sh"]
    assert cluster.jobs["4242"].directives["--cpus-per-task"] == "8"
    assert cluster.jobs["4242"].directives["--partition"] == "compute"


def test_a_delayed_start_goes_to_slurm_as_a_relative_begin_time(slurm, cluster, remote_clock):
    executor, bundles = slurm
    _submit(executor, bundles, begin_at=remote_clock.now + timedelta(hours=1))
    assert cluster.jobs["4242"].directives["--begin"] == "now+3600"


def test_a_submitted_job_reports_queued_until_the_next_poll(slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    assert executor.status(submission) == ExecutionState.QUEUED
    assert not any(c.startswith("squeue") for c in cluster.commands())


def test_one_squeue_answers_for_every_job_of_the_target(slurm, cluster, remote_clock):
    executor, bundles = slurm
    a, b = _submit(executor, bundles, JOB_A), _submit(executor, bundles, JOB_B)
    cluster.start_job("4242")
    _later(remote_clock)
    assert executor.status(a) == ExecutionState.RUNNING
    assert executor.status(b) == ExecutionState.QUEUED
    assert [c for c in cluster.commands() if c.startswith(("squeue", "sacct"))] == [
        "squeue -u clg_test -h -o %i:%j:%T:%r"]


def test_a_status_within_the_interval_answers_from_the_last_poll_with_its_time(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    _later(remote_clock)
    executor.status(submission)
    polled_at = remote_clock.now
    _later(remote_clock, 60)
    cluster.start_job("4242")
    assert executor.status(submission) == ExecutionState.QUEUED
    assert executor.confirmed_at(submission) == polled_at
    assert sum(c.startswith("squeue") for c in cluster.commands()) == 1


def test_a_finished_job_is_read_from_sacct_and_its_output_is_copied_back(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED
    assert ("sacct -j 4242 -n -P -o JobID,JobName,State,ExitCode,Reason"
            in cluster.commands())
    executor.stage_out(submission, bundles / JOB_A)
    result = read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE)
    assert result.job_id == JOB_A


def test_a_stub_target_writes_the_stub_result_when_it_copies_the_output(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242", write_result=False)  # the stub job script only sleeps
    _later(remote_clock)
    executor.status(submission)
    executor.stage_out(submission, bundles / JOB_A)
    result = read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE)
    assert is_stub(result) and result.provenance.target == "hpc"


def test_a_time_limit_kill_fails_with_the_reason_from_sacct(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242", "TIMEOUT", runner_rc=None)
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.FAILED
    assert executor.failure(submission) == TargetFailure(
        "scheduler_time_limit",
        "Slurm stopped job 4242 at its time limit (24:00:00) before the engine wrote a result. "
        "Re-run it with a longer time_limit for this target.")


def test_an_enroot_job_that_ran_outside_the_engine_image_fails_with_its_own_message(
        hub, cluster, tmp_path, remote_clock):
    hub.set_config(slurm_target(cluster, engine="stub", remote_fields={"runtime": "enroot"}))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    submission = _submit(executor, bundles)
    cluster.finish("4242", "FAILED", runner_rc=97, exit_code="97:0")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.FAILED
    assert executor.failure(submission) == TargetFailure(
        "scheduler_failed",
        "The container did not start, so the job ran outside the engine image. The Slurm "
        "output names the reason.")


def test_a_failed_job_whose_step_ran_out_of_memory_fails_as_out_of_memory(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242", "FAILED", runner_rc=None, exit_code="1:0",
                   steps=(("batch", "FAILED", "1:0"), ("extern", "COMPLETED", "0:0"),
                          ("0", "OUT_OF_MEMORY", "0:125")))
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.FAILED
    assert executor.failure(submission) == TargetFailure(
        "scheduler_out_of_memory",
        "Slurm stopped job 4242 because it ran out of memory. Re-run it with a larger "
        "mem_per_job for this target, or a smaller basis set.")


def test_an_automation_guard_older_than_version_3_gets_the_sacct_without_steps(
        hub, cluster, tmp_path, remote_clock, monkeypatch):
    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    submission = _submit(executor, bundles)
    hub.set_config(slurm_target(cluster, engine="stub", remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    hub.disconnect("hpc")  # only the automation host is open
    allows = cluster.guard_allows  # a version 2 guard: the sacct without -X is refused
    monkeypatch.setattr(cluster, "guard_allows", lambda command: allows(command) and not (
        command.startswith("sacct ") and " -X " not in command))
    cluster.finish("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED
    sacct = [c for c in cluster.commands("automation") if "sacct" in c]
    assert sacct == ["REFUSED sacct -j 4242 -n -P -o JobID,JobName,State,ExitCode,Reason",
                     "sacct -j 4242 -X -n -P -o JobID,JobName,State,ExitCode,Reason"]
    assert hub.guard_installed_version("hpc") == 2


def test_without_accounting_the_state_comes_from_scontrol(slurm, cluster, remote_clock):
    executor, bundles = slurm
    cluster.accounting = False
    submission = _submit(executor, bundles)
    cluster.finish("4242", "OUT_OF_MEMORY", runner_rc=None)
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.FAILED
    assert "scontrol -o show job 4242" in cluster.commands()
    assert executor.failure(submission).reason == "scheduler_out_of_memory"


def test_a_job_that_slurm_no_longer_knows_is_read_from_its_folder(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    cluster.purge("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED


def test_a_job_with_no_record_and_no_exit_code_is_gone_only_after_five_minutes_of_checks(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.start_job("4242")
    cluster.purge("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    assert executor.last_error_scope == "job"
    assert "no record yet of how job 4242 ended" in executor.last_error
    _later(remote_clock, 120)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    _later(remote_clock, 240)
    assert executor.status(submission) == ExecutionState.GONE
    assert executor.failure(submission).reason == "remote_record_missing"


def test_a_cancelled_job_whose_accounting_record_comes_late_is_reported_as_cancelled(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.start_job("4242")
    cluster.finish("4242", "CANCELLED", runner_rc=None)
    cluster.purge("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    cluster.jobs["4242"].in_accounting = True
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.CANCELLED


def test_after_a_drop_the_target_is_unknown_and_after_reconnecting_the_job_is_reconciled(
        slurm, hub, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.drop_connections()
    _later(remote_clock)
    for _ in range(300):
        if not hub.interactive_open("hpc"):
            break
        time.sleep(0.01)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    assert (executor.last_error_scope, executor.last_error.startswith("Not connected")) == (
        "target", True)
    cluster.finish("4242")
    login(hub, "hpc")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED


def test_cancel_runs_scancel_and_the_next_poll_reports_cancelled(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    executor.cancel(submission)
    assert "scancel 4242" in cluster.commands()
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.CANCELLED


def test_after_a_restart_find_submission_finds_the_job_by_its_name_in_the_queue(
        slurm, hub, cluster, remote_clock, tmp_path):
    executor, bundles = slurm
    _submit(executor, bundles)
    _later(remote_clock)
    fresh = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    assert fresh.find_submission(JOB_A) == Submission(job_id=JOB_A, handle="slurm:4242",
                                                      remote_folder=FOLDER_A)


def test_sbatch_refusing_the_job_fails_the_submission_with_its_message(slurm, cluster):
    executor, bundles = slurm
    cluster.sbatch_error = "sbatch: error: invalid partition specified: compute\n"
    with pytest.raises(SubmissionFailed, match="invalid partition specified: compute"):
        _submit(executor, bundles)


def test_submitting_with_no_connection_raises_not_connected(slurm, hub, cluster):
    executor, bundles = slurm
    hub.disconnect("hpc")
    with pytest.raises(NotConnected):
        _submit(executor, bundles)


def test_a_slurm_target_reports_its_cpus_and_no_gpu_devices(slurm):
    executor, _ = slurm
    capacity = executor.capacity()
    assert (capacity.cpus, capacity.gpu_devices) == (32, ())


# Requirements from the Task 2 review --------------------------------------------------------

def _automation(hub, cluster, tmp_path):
    import asyncssh

    from qchem_workbench.jobs.targets import AutomationConfig

    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    return AutomationConfig(host="127.0.0.1", port=cluster.port,
                            identity_file=str(tmp_path / "automation_key"),
                            source_addresses=("127.0.0.1",))


def test_cancelling_a_job_that_has_already_ended_succeeds(slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    executor.cancel(submission)
    assert cluster.jobs["4242"].state == "COMPLETED"


def test_cancelling_a_job_that_slurm_no_longer_knows_succeeds(slurm, cluster):
    executor, bundles = slurm
    make_bundle(bundles / JOB_A)
    executor.cancel(Submission(job_id=JOB_A, handle="slurm:9999"))
    assert "scancel 9999" in cluster.commands()


def test_a_copy_cut_off_by_a_dropped_connection_raises_engine_unavailable(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED
    cluster.drop_during = "tar -cf"
    with pytest.raises(EngineUnavailable):
        executor.stage_out(submission, bundles / JOB_A)
    assert not (bundles / JOB_A / OUTPUT_DIR / RESULT_FILE).exists()


def test_copying_from_a_job_folder_that_is_not_there_raises_submission_failed(slurm, cluster):
    import shutil

    executor, bundles = slurm
    submission = _submit(executor, bundles)
    shutil.rmtree(cluster.job_folder(JOB_A))
    with pytest.raises(SubmissionFailed, match="could not be read"):
        executor.stage_out(submission, bundles / JOB_A)


def test_reschedule_moves_the_begin_time_relatively_and_an_adopted_job_keeps_it(
        slurm, hub, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles, begin_at=remote_clock.now + timedelta(hours=1))
    executor.reschedule(submission, remote_clock.now + timedelta(hours=2))
    assert cluster.jobs["4242"].updates == ["StartTime=now+7200"]
    fresh = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    assert fresh.find_submission(JOB_A) == Submission(
        job_id=JOB_A, handle="slurm:4242", begin_at=remote_clock.now + timedelta(hours=2),
        remote_folder=FOLDER_A)


def test_an_adopted_job_handed_over_early_keeps_its_begin_time(slurm, hub, remote_clock):
    executor, bundles = slurm
    begin = remote_clock.now + timedelta(hours=1)
    _submit(executor, bundles, begin_at=begin)
    fresh = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    assert fresh.find_submission(JOB_A).begin_at == begin


def test_rescheduling_to_no_begin_time_starts_the_job_now(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles, begin_at=remote_clock.now + timedelta(hours=1))
    executor.reschedule(submission, None)
    assert cluster.jobs["4242"].updates == ["StartTime=now"]


def test_rescheduling_a_job_that_slurm_has_started_raises_edit_unsupported(slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.start_job("4242")
    with pytest.raises(EditUnsupported, match="already started job 4242"):
        executor.reschedule(submission, None)
    with pytest.raises(EditUnsupported, match="its priority cannot be changed"):
        executor.set_priority(submission, -3)


def test_a_negative_priority_becomes_nice_and_any_other_keeps_slurms_normal_priority(
        slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    for priority in (-5, 3, 0, -20000):
        executor.set_priority(submission, priority)
    assert cluster.jobs["4242"].updates == ["Nice=5", "Nice=0", "Nice=0", "Nice=10000"]


def test_a_job_whose_state_is_final_is_not_polled_again(slurm, cluster, remote_clock):
    executor, bundles = slurm
    a = _submit(executor, bundles, JOB_A)
    cluster.finish("4242")
    _later(remote_clock)
    assert executor.status(a) == ExecutionState.COMPLETED
    b = _submit(executor, bundles, JOB_B)
    cluster.finish("4243")
    _later(remote_clock)
    assert executor.status(b) == ExecutionState.COMPLETED
    assert executor.status(a) == ExecutionState.COMPLETED
    assert [c for c in cluster.commands() if c.startswith("sacct")] == [
        "sacct -j 4242 -n -P -o JobID,JobName,State,ExitCode,Reason",
        "sacct -j 4243 -n -P -o JobID,JobName,State,ExitCode,Reason"]


def test_confirmed_at_is_the_time_of_the_poll_that_gave_the_answer(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    submitted_at = remote_clock.now
    assert executor.confirmed_at(submission) == submitted_at
    _later(remote_clock)
    executor.status(submission)
    assert executor.confirmed_at(submission) == submitted_at + timedelta(seconds=120)


def test_while_only_the_automation_host_is_open_an_agent_job_is_unknown_for_itself_alone(
        hub, cluster, tmp_path, remote_clock):
    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    agent = _submit(executor, bundles, JOB_A, actor="agent-1")
    mine = _submit(executor, bundles, JOB_B)
    hub.set_config(slurm_target(cluster, engine="stub", remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    hub.disconnect("hpc")  # a new automation host keeps the login; the researcher logs out
    _later(remote_clock)
    assert executor.status(mine) == ExecutionState.QUEUED
    assert executor.status(agent) == ExecutionState.UNKNOWN
    assert executor.last_error_scope == "job"
    with pytest.raises(NeedsInteractiveLogin):
        executor.find_submission(JOB_A)
    with pytest.raises(NeedsInteractiveLogin):
        executor.cancel(agent)
    automation = cluster.commands("automation")
    assert automation == ["squeue -u clg_test -h -o %i:%j:%T:%r"]


# Review fix round: a drop during a submission command ----------------------------------------

@pytest.mark.parametrize("command", ["mkdir -p", "tar -xf", "sbatch"])
def test_a_drop_during_a_submission_command_is_a_transport_failure_not_a_failed_job(
        slurm, cluster, command):
    executor, bundles = slurm
    cluster.drop_during = command
    with pytest.raises(EngineUnavailable):
        _submit(executor, bundles)


def test_a_job_that_sbatch_accepted_before_the_channel_was_lost_is_found_by_its_name(
        slurm, hub, cluster, remote_clock):
    executor, bundles = slurm
    cluster.drop_during = "sbatch"
    with pytest.raises(EngineUnavailable):
        _submit(executor, bundles)
    assert list(cluster.jobs) == ["4242"]
    login(hub, "hpc")
    _later(remote_clock)
    assert executor.find_submission(JOB_A) == Submission(job_id=JOB_A, handle="slurm:4242",
                                                      remote_folder=FOLDER_A)


def test_a_controller_that_does_not_answer_is_a_transport_failure(slurm, cluster):
    executor, bundles = slurm
    cluster.sbatch_error = ("sbatch: error: Batch job submission failed: Socket timed out on "
                            "send/recv operation\n")
    with pytest.raises(EngineUnavailable, match="Socket timed out"):
        _submit(executor, bundles)


def test_the_begin_time_is_computed_after_the_upload(slurm, cluster, remote_clock, monkeypatch):
    executor, bundles = slurm
    real_upload = executor.hub.upload

    def slow_upload(name, command, data, **kwargs):
        remote_clock.advance(seconds=30)  # the upload takes 30 s
        return real_upload(name, command, data, **kwargs)
    monkeypatch.setattr(executor.hub, "upload", slow_upload)
    _submit(executor, bundles, begin_at=remote_clock.now + timedelta(hours=1))
    assert cluster.jobs["4242"].directives["--begin"] == "now+3570"
    assert cluster.commands()[-1] == (
        f"sbatch --parsable --begin=now+3570 {ROOT}/jobs/{JOB_A}/job.sh")


def test_an_agent_jobs_ids_never_reach_the_automation_host_when_the_login_drops_mid_poll(
        hub, cluster, tmp_path, remote_clock, monkeypatch):
    hub.set_config(slurm_target(cluster, engine="stub", remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    agent = _submit(executor, bundles, JOB_A, actor="agent-1")  # Slurm job 4242
    mine = _submit(executor, bundles, JOB_B)  # Slurm job 4243
    cluster.finish("4242")
    cluster.finish("4243")
    real_run = hub.run

    def drop_after_squeue(name, command, **kwargs):
        result = real_run(name, command, **kwargs)
        if command[0] == "squeue":
            cluster.drop_connections()
            for _ in range(300):
                if not hub.interactive_open("hpc"):
                    break
                time.sleep(0.01)
        return result
    monkeypatch.setattr(hub, "run", drop_after_squeue)
    _later(remote_clock)
    assert executor.status(mine) == ExecutionState.COMPLETED
    assert executor.status(agent) == ExecutionState.UNKNOWN
    assert executor.last_error_scope == "job"
    assert cluster.commands("automation") == [
        "sacct -j 4243 -n -P -o JobID,JobName,State,ExitCode,Reason"]


# Review fix round: large and slow copies -----------------------------------------------------

def test_a_slow_but_steady_copy_longer_than_ten_minutes_completes(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    started = remote_clock.now
    cluster.slow_output = (12, 60.0, None)  # twelve pieces a minute apart: 720 s in all
    executor.stage_out(submission, bundles / JOB_A)
    assert (remote_clock.now - started).total_seconds() == 720.0
    assert read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE).job_id == JOB_A
    assert not list((bundles / JOB_A).glob(".qcw-copy-*"))


def test_a_copy_that_stalls_raises_engine_unavailable_and_keeps_the_login(slurm, hub, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    cluster.slow_output = (12, 60.0, 3)  # three pieces, then nothing for 300 s
    with pytest.raises(EngineUnavailable, match="No data arrived from 127.0.0.1 for 120 s"):
        executor.stage_out(submission, bundles / JOB_A)
    assert hub.interactive_open("hpc")
    assert not (bundles / JOB_A / OUTPUT_DIR / RESULT_FILE).exists()


def test_an_output_over_the_size_setting_is_refused_plainly_and_not_copied_again_at_once(
        hub, cluster, tmp_path, remote_clock):
    hub.set_config(slurm_target(cluster, engine="stub", remote_fields={"max_output_mb": 1}))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    big = cluster.job_folder(JOB_A) / "output" / "big.bin"
    big.parent.mkdir(parents=True, exist_ok=True)
    big.write_bytes(b"x" * (2 * 2**20))
    with pytest.raises(SubmissionFailed, match="larger than 1 MB, the limit that max_output_mb "
                                               "sets in the settings of target hpc"):
        executor.stage_out(submission, bundles / JOB_A)
    copies = sum(c.startswith("tar -cf") for c in cluster.commands())
    with pytest.raises(SubmissionFailed, match="tries again after"):
        executor.stage_out(submission, bundles / JOB_A)
    assert sum(c.startswith("tar -cf") for c in cluster.commands()) == copies
    _later(remote_clock, 240)
    with pytest.raises(SubmissionFailed, match="larger than 1 MB"):
        executor.stage_out(submission, bundles / JOB_A)
    assert sum(c.startswith("tar -cf") for c in cluster.commands()) == copies + 1


# Review fix round: minor items ---------------------------------------------------------------

def test_a_slurm_job_id_in_the_job_folder_that_is_not_one_is_ignored(slurm, hub, cluster,
                                                                   remote_clock):
    executor, bundles = slurm
    make_bundle(bundles / JOB_A)
    state = cluster.job_folder(JOB_A) / "qcw-state"
    state.mkdir(parents=True)
    (state / "slurm_job_id").write_text("4242;rm\n", encoding="utf-8")
    assert executor.find_submission(JOB_A) is None


def test_a_state_slurm_names_that_the_workbench_does_not_know_concerns_only_that_job(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242", "SPECIAL_STATE")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    assert executor.last_error_scope == "job"
    assert "'SPECIAL_STATE', which the workbench does not know" in executor.last_error


def test_a_sha256sum_that_prints_no_digest_gives_a_clear_error(hub, cluster, monkeypatch):
    from qchem_workbench.executors.base import EngineUnavailable as Unavailable
    from qchem_workbench.remote.images import engine_image
    from qchem_workbench.remote.session import CommandResult

    image = f"{ROOT}/images/engine.sif"
    cluster.path(image).parent.mkdir(parents=True)
    cluster.path(image).write_bytes(b"not really an image")
    hub.set_config(slurm_target(cluster, remote_fields={"image": image}))
    login(hub, "hpc")
    monkeypatch.setattr(hub, "run", lambda *a, **k: CommandResult(0, b"", "", "interactive"))
    with pytest.raises(Unavailable, match="did not print a SHA-256 digest"):
        engine_image(hub, "hpc")


def test_the_engine_image_digest_is_the_sha256_of_the_file(hub, cluster):
    import hashlib

    from qchem_workbench.remote.images import engine_image

    image = f"{ROOT}/images/engine.sif"
    cluster.path(image).parent.mkdir(parents=True)
    cluster.path(image).write_bytes(b"not really an image")
    hub.set_config(slurm_target(cluster, remote_fields={"image": image}))
    login(hub, "hpc")
    assert engine_image(hub, "hpc").digest == (
        "sha256:" + hashlib.sha256(b"not really an image").hexdigest())


def test_an_executor_with_nothing_to_poll_never_holds_off_the_image_build_watcher(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    start = remote_clock.now
    assert executor.gate.begin_if_due("image-build") is True  # the watcher checks at 0 s
    executor.gate.finished(changed=True)
    remote_clock.advance(seconds=60)
    submission = _submit(executor, bundles)  # sbatch confirms it as pending until 180 s
    remote_clock.advance(seconds=30)
    assert executor.status(submission) == ExecutionState.QUEUED  # 90 s: not due
    remote_clock.advance(seconds=30)
    assert executor.status(submission) == ExecutionState.QUEUED  # 120 s: due, nothing to poll
    assert executor.gate.begin_if_due("image-build") is True
    assert executor.gate.last - start == timedelta(seconds=120)
    assert not any(c.startswith("squeue") for c in cluster.commands())


def test_a_job_is_copied_back_from_the_folder_recorded_for_it_not_the_targets_root(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    recorded = Submission(job_id=JOB_A, handle="slurm:4242",
                          remote_folder=f"/home/clg_test/before/jobs/{JOB_A}")
    make_bundle(bundles / JOB_A, job_id=JOB_A)
    with pytest.raises(SubmissionFailed):  # nothing is at the old root on the fake cluster
        executor.stage_out(recorded, bundles / JOB_A)
    assert f"tar -cf - -C /home/clg_test/before/jobs/{JOB_A} output qcw-state" in (
        cluster.commands())


SCRIPT_FILES = {"bundle.json", "job.sh", "script/run.py", "inputs/a.csv",
                "structure/structure.xyz", "structure/structure.json"}


def _uploaded(folder):
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_a_slurm_script_job_uploads_its_script_inputs_and_structure(slurm, cluster):
    executor, bundles = slurm
    make_script_bundle(bundles / JOB_A)
    executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    folder = cluster.job_folder(JOB_A)
    assert (_uploaded(folder), (folder / "inputs" / "a.csv").read_bytes(),
            (folder / "output").is_dir()) == (SCRIPT_FILES, b"x,y\n1,2\n", True)


def test_a_slurm_script_job_whose_input_changed_is_not_uploaded(slurm, cluster):
    executor, bundles = slurm
    make_script_bundle(bundles / JOB_A)
    (bundles / JOB_A / "inputs" / "a.csv").write_bytes(b"changed")
    with pytest.raises(SubmissionFailed, match="a.csv"):
        executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    assert not any(c.startswith("sbatch") for c in cluster.commands())


def test_a_real_slurm_script_job_runs_without_network_on_a_target_that_allows_it(
        hub, cluster, tmp_path, remote_clock):
    image = f"{ROOT}/images/engine.sif"
    cluster.path(image).parent.mkdir(parents=True)
    cluster.path(image).write_bytes(b"not really an image")
    hub.set_config(slurm_target(cluster, remote_fields={"isolate_network": False,
                                                        "image": image}))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    make_script_bundle(bundles / JOB_A)
    executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    job_sh = (cluster.job_folder(JOB_A) / "job.sh").read_text()
    assert ("--net --network none" in job_sh, f"{FOLDER_A}:/bundle:ro" in job_sh,
            f"{ROOT}/cache" in job_sh) == (True, True, False)
