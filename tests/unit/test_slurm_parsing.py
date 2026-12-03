import pytest

from qchem_workbench.executors.base import ExecutionState, TargetFailure
from qchem_workbench.remote.slurm import (
    SlurmRecord,
    accounting_disabled,
    execution_state,
    failure_for,
    parse_sacct,
    parse_sbatch,
    parse_scontrol,
    parse_squeue,
    unknown_job,
)

# Fixture outputs below are written from the formats in the Slurm 26.11 man pages (sbatch
# --parsable, squeue -o, sacct -P, scontrol -o), read 2026-11-25, except the REAL_* fixtures at
# the end, which are recorded from Slurm 23.11 and 26.05. The user, numeric user ID and cluster
# name are placeholders (USER_ID, 1000, cluster1), as in scripts/record-slurm-output.sh, so no
# fixture names a real account or site.
NAME = "qcw-0f8fad5b-d9cb-469f-a165-70867728950e"


# Source: sbatch man page, --parsable: "jobid[;cluster]".
def test_sbatch_parsable_output_gives_the_job_id_with_or_without_a_cluster_name():
    assert parse_sbatch("4242\n") == "4242"
    assert parse_sbatch("4242;cluster1\n") == "4242"


def test_sbatch_output_that_is_not_a_job_id_is_an_error():
    with pytest.raises(ValueError, match="sbatch printed"):
        parse_sbatch("Submitted batch job 4242\n")


# Source: squeue man page, -o with %i %j %T %r.
def test_squeue_lines_give_each_job_with_its_state_and_reason():
    out = (f"4242:{NAME}:PENDING:BeginTime\n"
           "4243:other-job:RUNNING:None\n"
           f"4244:{NAME}:COMPLETING:launch failed requeued held\n")
    records = parse_squeue(out)
    assert records["4242"] == SlurmRecord("4242", NAME, "PENDING", "BeginTime", None, "squeue")
    assert records["4244"].reason == "launch failed requeued held"
    assert set(records) == {"4242", "4243", "4244"}


# Source: sacct man page, -P -n -X; state "CANCELLED by <uid>" and trailing "+".
def test_sacct_lines_give_state_exit_code_and_reason_and_drop_the_plus_and_canceller():
    out = (f"4242|{NAME}|TIMEOUT|0:15|None\n"
           f"4243|{NAME}|CANCELLED by 1000|0:15|None\n"
           f"4244|{NAME}|OUT_OF_MEMORY+|0:125|None\n")
    records = parse_sacct(out)
    assert records["4242"] == SlurmRecord("4242", NAME, "TIMEOUT", "None", "0:15", "sacct")
    assert records["4243"].state == "CANCELLED"
    assert records["4244"].state == "OUT_OF_MEMORY"


# Source: sacct man page: step rows such as 4242.batch appear without -X.
def test_sacct_lines_for_job_steps_give_the_step_states_of_their_job():
    out = (f"4242|{NAME}|COMPLETED|0:0|None\n4242.batch|batch|COMPLETED|0:0|\n"
           "4242.extern|extern|COMPLETED|0:0|\n4242.0|python|OUT_OF_MEMORY+|0:125|\n")
    records = parse_sacct(out)
    assert set(records) == {"4242"}
    assert records["4242"].step_states == ("COMPLETED", "COMPLETED", "OUT_OF_MEMORY")


# The states and exit codes recorded on a Slurm 26.05.6 cluster with Pyxis and enroot on
# 2026-12-03, for a water job given the site's default of 500 MB (sacct -o JobID,State,ExitCode);
# the job name, step names and reasons are placeholders in the workbench's sacct format.
REAL_OOM_SACCT = (f"3659|{NAME}|FAILED|1:0|NonZeroExitCode\n"
                  "3659.batch|batch|FAILED|1:0|\n"
                  "3659.extern|extern|COMPLETED|0:0|\n"
                  "3659.0|bash|OUT_OF_MEMORY|0:125|\n")


def test_a_failed_job_whose_step_ran_out_of_memory_suggests_more_memory():
    record = parse_sacct(REAL_OOM_SACCT)["3659"]
    assert execution_state(record) == ExecutionState.FAILED
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_out_of_memory",
        "Slurm stopped job 3659 because it ran out of memory. Re-run it with a larger "
        "mem_per_job for this target, or a smaller basis set.")


def test_a_failed_job_whose_steps_did_not_run_out_of_memory_keeps_the_generic_failure():
    out = (f"3660|{NAME}|FAILED|1:0|NonZeroExitCode\n3660.batch|batch|FAILED|1:0|\n"
           "3660.0|bash|FAILED|1:0|\n")
    assert failure_for(parse_sacct(out)["3660"], "24:00:00").reason == "scheduler_failed"


# Source: scontrol man page, -o: one line of Key=Value pairs.
def test_scontrol_one_line_output_gives_the_record():
    out = (f"JobId=4242 JobName={NAME} UserId=USER_ID(1000) JobState=TIMEOUT "
           "Reason=TimeLimit Dependency=(null) ExitCode=0:15 RunTime=1-00:00:12\n")
    assert parse_scontrol(out) == SlurmRecord("4242", NAME, "TIMEOUT", "TimeLimit", "0:15",
                                              "scontrol")


# Source: message texts as sacct and squeue print them (man pages name the condition).
def test_disabled_accounting_and_an_unknown_job_are_recognised_from_stderr():
    assert accounting_disabled("sacct: error: Slurm accounting storage is disabled\n")
    assert unknown_job("slurm_load_jobs error: Invalid job id specified\n")


@pytest.mark.parametrize("state, expected", [
    ("PENDING", ExecutionState.QUEUED), ("CONFIGURING", ExecutionState.QUEUED),
    ("REQUEUED", ExecutionState.QUEUED), ("REQUEUE_HOLD", ExecutionState.QUEUED),
    ("RUNNING", ExecutionState.RUNNING), ("COMPLETING", ExecutionState.RUNNING),
    ("SUSPENDED", ExecutionState.RUNNING), ("STAGE_OUT", ExecutionState.RUNNING),
    ("COMPLETED", ExecutionState.COMPLETED), ("CANCELLED", ExecutionState.CANCELLED),
    ("FAILED", ExecutionState.FAILED), ("TIMEOUT", ExecutionState.FAILED),
    ("OUT_OF_MEMORY", ExecutionState.FAILED), ("NODE_FAIL", ExecutionState.FAILED),
    ("BOOT_FAIL", ExecutionState.FAILED), ("PREEMPTED", ExecutionState.FAILED),
    ("DEADLINE", ExecutionState.FAILED), ("REVOKED", ExecutionState.FAILED),
    ("SOMETHING_NEW", ExecutionState.UNKNOWN),
])
def test_each_slurm_state_maps_to_one_execution_state(state, expected):
    assert execution_state(SlurmRecord("1", NAME, state, "None", None, "sacct")) == expected


def test_a_time_limit_kill_names_the_limit():
    record = SlurmRecord("4242", NAME, "TIMEOUT", "None", "0:15", "sacct")
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_time_limit",
        "Slurm stopped job 4242 at its time limit (24:00:00) before the engine wrote a result. "
        "Re-run it with a longer time_limit for this target.")


def test_an_out_of_memory_kill_suggests_more_memory():
    record = SlurmRecord("4242", NAME, "OUT_OF_MEMORY", "None", "0:125", "sacct")
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_out_of_memory",
        "Slurm stopped job 4242 because it ran out of memory. Re-run it with a larger "
        "mem_per_job for this target, or a smaller basis set.")


def test_a_failed_job_script_names_the_exit_code_and_the_log():
    record = SlurmRecord("4242", NAME, "FAILED", "NonZeroExitCode", "127:0", "sacct")
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_failed",
        "Slurm reports job 4242 as FAILED with exit code 127:0 (NonZeroExitCode). The job "
        "script's output is in qcw-state/slurm-4242.out in the job folder.")


def test_a_completed_or_cancelled_job_has_no_scheduler_failure():
    for state in ("COMPLETED", "CANCELLED", "RUNNING"):
        assert failure_for(SlurmRecord("1", NAME, state, "None", "0:0", "sacct"), "1:00") is None


# Recorded output of Slurm 23.11.4 (Ubuntu 24.04's slurm-wlm), from the containerised test
# cluster on 2026-11-27 (container/slurm-test; docs/decisions.md, "The containerised Slurm test
# cluster"). The jobs were submitted with sbatch --parsable -J <NAME>: one held with --begin,
# two running, one that exited 0, one that exited 3, one cancelled by its owner with scancel and
# one stopped at --time=1. The test user and its numeric ID are replaced with USER_ID and 1000.
REAL_SQUEUE = (f"16:{NAME}:PENDING:BeginTime\n"
               f"21:{NAME}:RUNNING:None\n"
               f"17:{NAME}:RUNNING:None\n"
               f"20:{NAME}:RUNNING:None\n")
REAL_SACCT = (f"16|{NAME}|PENDING|0:0|BeginTime\n"
              f"17|{NAME}|RUNNING|0:0|None\n"
              f"18|{NAME}|COMPLETED|0:0|None\n"
              f"19|{NAME}|FAILED|3:0|None\n"
              f"20|{NAME}|CANCELLED by 1000|0:0|None\n"
              f"21|{NAME}|TIMEOUT|0:0|None\n")
REAL_SACCT_WITH_STEPS = f"18|{NAME}|COMPLETED|0:0|None\n18.batch|batch|COMPLETED|0:0|\n"
REAL_SCONTROL = (
    f"JobId=16 JobName={NAME} UserId=USER_ID(1000) GroupId=USER_ID(1000) MCS_label=N/A "
    "Priority=1 Nice=0 Account=qcw QOS=normal JobState=PENDING Reason=BeginTime "
    "Dependency=(null) Requeue=1 Restarts=0 BatchFlag=1 Reboot=0 ExitCode=0:0 "
    "RunTime=00:00:00 TimeLimit=UNLIMITED TimeMin=N/A SubmitTime=2026-11-27T07:01:24 "
    "EligibleTime=2026-11-27T08:01:24 AccrueTime=2026-11-27T08:01:24 "
    "StartTime=2026-11-27T08:01:24 EndTime=Unknown Deadline=N/A SuspendTime=None "
    "SecsPreSuspend=0 LastSchedEval=2026-11-27T07:01:24 Scheduler=Main Partition=compute "
    "AllocNode:Sid=ctl:5299 ReqNodeList=(null) ExcNodeList=(null) NodeList= NumNodes=1 "
    "NumCPUs=1 NumTasks=1 CPUs/Task=1 ReqB:S:C:T=0:0:*:* "
    "ReqTRES=cpu=1,mem=2000M,node=1,billing=1 AllocTRES=(null) Socks/Node=* "
    "NtasksPerN:B:S:C=0:0:*:* CoreSpec=* MinCPUsNode=1 MinMemoryNode=0 MinTmpDiskNode=0 "
    "Features=(null) DelayBoot=00:00:00 OverSubscribe=OK Contiguous=0 Licenses=(null) "
    "Network=(null) Command=(null) WorkDir=/home/USER_ID StdErr=/dev/null StdIn=/dev/null "
    "StdOut=/dev/null Power= \n")
REAL_SCONTROL_UNKNOWN = "slurm_load_jobs error: Invalid job id specified\n"


def test_real_slurm_23_11_sbatch_parsable_output_gives_the_job_id():
    assert parse_sbatch("16\n") == "16"


def test_real_slurm_23_11_squeue_lines_give_each_queued_and_running_job():
    records = parse_squeue(REAL_SQUEUE)
    assert records["16"] == SlurmRecord("16", NAME, "PENDING", "BeginTime", None, "squeue")
    assert {i: execution_state(r) for i, r in records.items()} == {
        "16": ExecutionState.QUEUED, "17": ExecutionState.RUNNING,
        "20": ExecutionState.RUNNING, "21": ExecutionState.RUNNING}


def test_real_slurm_23_11_sacct_lines_give_each_jobs_final_state_and_exit_code():
    records = parse_sacct(REAL_SACCT)
    assert {i: (r.state, r.exit_code, execution_state(r)) for i, r in records.items()} == {
        "16": ("PENDING", "0:0", ExecutionState.QUEUED),
        "17": ("RUNNING", "0:0", ExecutionState.RUNNING),
        "18": ("COMPLETED", "0:0", ExecutionState.COMPLETED),
        "19": ("FAILED", "3:0", ExecutionState.FAILED),
        "20": ("CANCELLED", "0:0", ExecutionState.CANCELLED),
        "21": ("TIMEOUT", "0:0", ExecutionState.FAILED)}
    assert records["16"].reason == "BeginTime"
    assert failure_for(records["21"], "00:01:00").reason == "scheduler_time_limit"
    assert failure_for(records["19"], "00:01:00").reason == "scheduler_failed"


def test_real_slurm_23_11_sacct_step_rows_are_ignored():
    assert set(parse_sacct(REAL_SACCT_WITH_STEPS)) == {"18"}


def test_real_slurm_23_11_sacct_output_for_an_unknown_job_is_empty():
    assert parse_sacct("") == {}


def test_real_slurm_23_11_scontrol_line_gives_the_jobs_state_reason_and_exit_code():
    assert parse_scontrol(REAL_SCONTROL) == SlurmRecord("16", NAME, "PENDING", "BeginTime",
                                                        "0:0", "scontrol")


def test_real_slurm_23_11_scontrol_answer_for_an_unknown_job_is_recognised():
    assert unknown_job(REAL_SCONTROL_UNKNOWN)


# Recorded output of Slurm 26.05.6 on a university cluster, 2026-11-27
# (docs/evidence/2026-11-27-university-cluster-slurm-output).
# The job is the SSH login's own pod job in the partition login. The user name and numeric ID are
# replaced with clg_user and 1000, the submitting node's address with 192.0.2.1, and the pod's
# container paths with placeholders. The recorder cut the scontrol line inside SubmitLine.
HPC_NAME = "login-clg_user"
HPC_SQUEUE = f"3473:{HPC_NAME}:RUNNING:None\n"
HPC_SACCT = f"3473|{HPC_NAME}|RUNNING|0:0|None\n"
HPC_SCONTROL = (
    f"JobId=3473 JobName={HPC_NAME} UserId=clg_user(1000) GroupId=clg_user(1000) "
    "MCS_label=N/A Priority=364404 Nice=0 Account=<account> QOS=normal WCKey=* JobState=RUNNING "
    "Reason=None Dependency=(null) Requeue=1 Restarts=0 BatchFlag=0 Reboot=0 ExitCode=0:0 "
    "RunTime=00:00:05 TimeLimit=7-00:00:00 TimeMin=N/A SubmitTime=2026-11-27T16:13:34 "
    "EligibleTime=2026-11-27T16:13:34 AccrueTime=Unknown StartTime=2026-11-27T16:13:34 "
    "EndTime=2026-12-04T16:13:34 Deadline=N/A PreemptEligibleTime=2026-11-27T16:13:34 "
    "PreemptTime=None SuspendTime=None SecsPreSuspend=0 LastSchedEval=2026-11-27T16:13:34 "
    "Scheduler=Main Partition=login AllocNode:Sid=192.0.2.1:1201379 ReqNodeList=(null) "
    "ExcNodeList=service-node,login-node[1-2] NodeList=node2 BatchHost=node2 "
    "NumNodes=1 NumCPUs=4 NumTasks=1 CPUs/Task=4 ReqB:S:C:T=0:0:*:* "
    "ReqTRES=cpu=4,mem=8G,node=1,billing=4 AllocTRES=cpu=4,mem=8G,node=1,billing=4 "
    "Socks/Node=* NtasksPerN:B:S:C=0:0:*:* CoreSpec=* MinCPUsNode=4 MinMemoryNode=8G "
    "MinTmpDiskNode=0 Features=(null) DelayBoot=00:00:00 OverSubscribe=OK Exclusive=NO "
    "Contiguous=0 Licenses=(null) LicensesAlloc=(null) Network=(null) Command=/usr/bin/srun "
    "SubmitLine=/usr/bin/salloc -p login -J login-clg_user --cpus-per-task=4 --mem=8G "
    "-t 7-00:00:00 -x login-node1,login-node2,service-node /usr/bin/srun --overlap "
    "--export=ALL --container-image=<site image>.sqsh --container-mounts=<site mounts> "
    "--container-unshare=uts --container-env=<site variables> /usr/local/bin/container-ss\n")


def test_real_slurm_26_05_squeue_line_gives_a_running_job_with_reason_none():
    records = parse_squeue(HPC_SQUEUE)
    assert records == {"3473": SlurmRecord("3473", HPC_NAME, "RUNNING", "None", None,
                                           "squeue")}
    assert execution_state(records["3473"]) == ExecutionState.RUNNING


def test_real_slurm_26_05_sacct_line_gives_a_running_job_with_exit_code_zero():
    records = parse_sacct(HPC_SACCT)
    assert records == {"3473": SlurmRecord("3473", HPC_NAME, "RUNNING", "None", "0:0",
                                           "sacct")}
    assert execution_state(records["3473"]) == ExecutionState.RUNNING


def test_real_slurm_26_05_scontrol_line_gives_the_jobs_name_state_reason_and_exit_code():
    record = parse_scontrol(HPC_SCONTROL)
    assert record == SlurmRecord("3473", HPC_NAME, "RUNNING", "None", "0:0", "scontrol")
    assert execution_state(record) == ExecutionState.RUNNING
