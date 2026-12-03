"""Reading Slurm's output (sbatch, squeue, sacct and scontrol), and what each state means.

Formats are those of the Slurm 26.11 man pages (sbatch, squeue, sacct), read on 2026-11-25:
sbatch --parsable prints "jobid[;cluster]"; squeue -o "%i:%j:%T:%r" prints the ID, name,
extended state and reason; sacct -n -P prints pipe-separated fields with no trailing
delimiter, one line for the job and one for each of its steps ("<id>.batch", "<id>.extern",
"<id>.0"), and a state may carry a trailing "+" or "by <uid>"; scontrol -o prints one line of
Key=Value pairs.
"""

import re
from dataclasses import dataclass, replace

from ..executors.base import ExecutionState, TargetFailure
from .commands import SLURM_ID


@dataclass(frozen=True)
class SlurmRecord:
    slurm_id: str
    name: str
    state: str
    reason: str
    exit_code: str | None
    source: str  # "squeue", "sacct", "scontrol" or "folder"
    # The states of the job's steps, from sacct without -X; () from the other sources.
    step_states: tuple[str, ...] = ()


def parse_sbatch(stdout: str) -> str:
    text = stdout.strip()
    slurm_id = text.splitlines()[0].split(";", 1)[0] if text else ""
    if not SLURM_ID.fullmatch(slurm_id):
        raise ValueError(f"sbatch printed {text!r}, not a job ID")
    return slurm_id


def _state(text: str) -> str:
    return text.split(" ", 1)[0].rstrip("+")


def parse_squeue(stdout: str) -> dict[str, SlurmRecord]:
    records = {}
    for line in stdout.splitlines():
        parts = line.strip().split(":", 3)
        if len(parts) == 4 and SLURM_ID.fullmatch(parts[0]):
            records[parts[0]] = SlurmRecord(parts[0], parts[1], _state(parts[2]), parts[3],
                                            None, "squeue")
    return records


def parse_sacct(stdout: str) -> dict[str, SlurmRecord]:
    """The job lines, each with the states of its step lines. sacct -X prints no step lines."""
    records = {}
    steps: dict[str, list[str]] = {}
    for line in stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 5:
            continue
        job, dot, step = parts[0].partition(".")
        if not SLURM_ID.fullmatch(job):
            continue
        if not dot:
            records[job] = SlurmRecord(job, parts[1], _state(parts[2]), parts[4], parts[3],
                                       "sacct")
        elif step:
            steps.setdefault(job, []).append(_state(parts[2]))
    return {i: replace(r, step_states=tuple(steps.get(i, ()))) for i, r in records.items()}


_PAIR = re.compile(r"(\w+)=(\S*)")


def parse_scontrol(stdout: str) -> SlurmRecord | None:
    fields = dict(_PAIR.findall(stdout))
    if not SLURM_ID.fullmatch(fields.get("JobId", "")):
        return None
    return SlurmRecord(fields["JobId"], fields.get("JobName", ""),
                       _state(fields.get("JobState", "")), fields.get("Reason", ""),
                       fields.get("ExitCode"), "scontrol")


def accounting_disabled(stderr: str) -> bool:
    return "accounting storage is disabled" in stderr


def unknown_job(stderr: str) -> bool:
    return "Invalid job id specified" in stderr


_QUEUED = {"PENDING", "CONFIGURING", "REQUEUED", "REQUEUE_HOLD", "REQUEUE_FED",
           "RESV_DEL_HOLD", "SPECIAL_EXIT"}
_RUNNING = {"RUNNING", "COMPLETING", "SUSPENDED", "STOPPED", "RESIZING", "SIGNALING",
            "STAGE_OUT"}
_FAILED = {"FAILED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL", "BOOT_FAIL", "PREEMPTED",
           "DEADLINE", "REVOKED"}


def execution_state(record: SlurmRecord) -> ExecutionState:
    if record.state in _QUEUED:
        return ExecutionState.QUEUED
    if record.state in _RUNNING:
        return ExecutionState.RUNNING
    if record.state == "COMPLETED":
        return ExecutionState.COMPLETED
    if record.state == "CANCELLED":
        return ExecutionState.CANCELLED
    if record.state in _FAILED:
        return ExecutionState.FAILED
    return ExecutionState.UNKNOWN


def failure_for(record: SlurmRecord, time_limit: str) -> TargetFailure | None:
    """The scheduler's reason for a job that stopped without a result (spec section 4, error
    handling: "the job fails with the scheduler's reason, read from sacct")."""
    i = record.slurm_id
    if record.state == "TIMEOUT":
        return TargetFailure("scheduler_time_limit",
                             f"Slurm stopped job {i} at its time limit ({time_limit}) before "
                             "the engine wrote a result. Re-run it with a longer time_limit "
                             "for this target.")
    # A step killed for its memory use can leave the job FAILED, with only the step's own line
    # showing OUT_OF_MEMORY (recorded on a Slurm 26.05.6 cluster with Pyxis, 2026-12-03:
    # "<id>|FAILED|1:0" and "<id>.0|OUT_OF_MEMORY|0:125").
    if record.state == "OUT_OF_MEMORY" or "OUT_OF_MEMORY" in record.step_states:
        return TargetFailure("scheduler_out_of_memory",
                             f"Slurm stopped job {i} because it ran out of memory. Re-run it "
                             "with a larger mem_per_job for this target, or a smaller basis "
                             "set.")
    if record.state in ("NODE_FAIL", "BOOT_FAIL"):
        return TargetFailure("scheduler_node_failure",
                             f"Slurm reports that a node of job {i} failed ({record.state}). "
                             "Re-run the job.")
    if record.state == "PREEMPTED":
        return TargetFailure("scheduler_preempted",
                             f"Slurm preempted job {i} for other work. Re-run the job.")
    if record.state == "DEADLINE":
        return TargetFailure("scheduler_deadline",
                             f"Slurm stopped job {i} at its deadline. Re-run the job.")
    if record.state in ("FAILED", "REVOKED"):
        reason = f" ({record.reason})" if record.reason not in ("", "None") else ""
        return TargetFailure("scheduler_failed",
                             f"Slurm reports job {i} as {record.state} with exit code "
                             f"{record.exit_code}{reason}. The job script's output is in "
                             f"qcw-state/slurm-{i}.out in the job folder.")
    return None
