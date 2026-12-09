from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal, Protocol

from ..core.bundle import OUTPUT_DIR, EngineImage
from ..core.gpu_memory import GPU_MEMORY_VAR, GpuMemoryRequest
from ..core.progress import PROGRESS_FILE, ProgressRecord, read_progress_file

# A script job runs the researcher's own code, so on every runtime its container has no
# network, the bundle mounted read-only with only output/ writable, no shared kernel cache (a
# script could otherwise leave files that a later job loads), and HOME and CuPy's kernel cache in
# the container's private /tmp. Docker also makes the image read-only and gives the container a
# private /tmp (docs/evidence/2026-12-03-script-jobs-probe), and hardens the container: at most
# 4096 processes, no Linux capabilities and no privilege gain through setuid files
# (docs/decisions.md, "Script jobs").
KIND_LABEL = "qcw.kind"
SCRIPT_TMPFS = "/tmp:rw,exec,size=8g"
SCRIPT_HARDENING = ("--pids-limit", "4096", "--cap-drop", "ALL",
                    "--security-opt", "no-new-privileges")
SCRIPT_ENV = ("HOME=/tmp", "CUPY_CACHE_DIR=/tmp/qcw-cupy")


def gpu_memory_env(request: GpuMemoryRequest | None) -> list[str]:
    """The NAME=value for a GPU job's share of the GPU's memory, or none for the default."""
    return [] if request is None else [f"{GPU_MEMORY_VAR}={request.encode()}"]


def script_docker_isolation(bundle: str, output: str, cpus: int) -> list[str]:
    """The docker run arguments of a script job's isolation and its CPU limit, given the bundle
    folder and its output folder; the caller adds the image's own variables after them."""
    args = ["--read-only", "--tmpfs", SCRIPT_TMPFS, *SCRIPT_HARDENING,
            "-v", f"{bundle}:/bundle:ro", "-v", f"{output}:/bundle/{OUTPUT_DIR}",
            "--cpus", str(cpus), "-e", f"OMP_NUM_THREADS={cpus}"]
    for item in SCRIPT_ENV:
        args += ["-e", item]
    return args


class ExecutionState(StrEnum):
    """What a target reports about one submission.

    COMPLETED means the runner finished and wrote its result, whether the calculation completed
    or failed; the job manager takes the outcome from result.json. GONE means the target has no
    record of the submission, for example a container that was removed. UNKNOWN means the target
    could not be asked, for example while Docker Desktop is stopped; Executor.last_error says why.
    """

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    GONE = "gone"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Allocation:
    """One job's share of a target: CPU threads, a GPU ("all", a device index, or None), and
    what a GPU job asks of the GPU's memory (None: the runner's default)."""

    cpus: int
    gpu_device: str | None = None
    gpu_memory: GpuMemoryRequest | None = None


@dataclass(frozen=True)
class Submission:
    job_id: str
    handle: str
    # The allocation the job runs with, when the target can say (find_submission() reads it
    # back from the container's labels). None means it is not known.
    allocation: Allocation | None = None
    # The begin time the target holds for the job (Slurm's StartTime for a job handed over
    # with --begin), when find_submission() can read it back. None means none or not known.
    begin_at: datetime | None = None
    # The job's folder on a remote host, <remote_root>/jobs/<job id>, as recorded when the job
    # was handed over. The job manager records it with the submitted event and passes it back,
    # so a remote executor reaches the job where it was put. None for a local target, and for
    # a job recorded before the folder was.
    remote_folder: str | None = None


@dataclass(frozen=True)
class Capacity:
    cpus: int
    gpu_devices: tuple[str, ...]
    # True when the target is set up to give jobs a GPU (the local executor found nvidia-smi).
    # A GPU job on such a target waits while gpu_devices is empty, which means the GPUs could
    # not be listed, and does not start on the CPU.
    gpu_runtime: bool = False


@dataclass(frozen=True)
class ProgressRead:
    """The progress records a job added since a read, and the byte offset for the next read
    (core/progress.py). The job manager keeps the offset; the executor keeps nothing."""

    records: tuple[ProgressRecord, ...]
    offset: int


def read_bundle_progress(bundle_dir: Path, offset: int) -> ProgressRead:
    """Read output/progress.jsonl in a job bundle on this machine from `offset`."""
    records, end = read_progress_file(Path(bundle_dir) / OUTPUT_DIR / PROGRESS_FILE, offset)
    return ProgressRead(tuple(records), end)


class EngineUnavailable(Exception):
    """The engine cannot be started on this target (no Docker, or no engine image)."""


class SubmissionFailed(Exception):
    """The target refused to start this job (for example a name conflict or a GPU runtime error)."""


@dataclass(frozen=True)
class TargetFailure:
    """Why the target says a job stopped without a result, for example a Slurm time limit.
    reason is a JobFailureReason (jobs/model.py)."""

    reason: str
    message: str


class NeedsInteractiveLogin(EngineUnavailable):
    """This job may use only the researcher's interactive login, which is closed."""


class EditUnsupported(Exception):
    """The target cannot change a job it has already accepted (its begin time or priority)."""


class Executor(Protocol):
    name: str
    # True when submit() accepts begin_at and the target itself starts the job at that time
    # (Slurm's sbatch --begin in Plan 3). The scheduler then hands the job over early.
    owns_delayed_start: bool
    min_poll_seconds: float
    # Longest gap between two confirmations while the target backs off; the manager allows
    # three of these before it shows a job's state as not current.
    max_poll_seconds: float
    last_error: str | None
    # "job" when UNKNOWN concerns only the job asked about (an agent job while only the
    # automation host is connected); "target" when the target itself could not be asked.
    last_error_scope: Literal["target", "job"]

    def image_reference(self) -> EngineImage: ...
    def capacity(self) -> Capacity: ...
    def stage_in(self, bundle_dir: Path) -> None: ...
    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission: ...
    def status(self, submission: Submission) -> ExecutionState: ...
    def find_submission(self, job_id: str) -> Submission | None: ...
    def cancel(self, submission: Submission, actor: str | None = None) -> None:
        """Stop and remove the submission. Cancelling a submission that has already ended, or
        that the target no longer knows, succeeds without error. A failure to reach the target
        raises EngineUnavailable (NeedsInteractiveLogin when only this job's route is closed).
        actor is the actor label of the request: a labelled request, like a labelled job,
        never goes through an automation host."""
        ...

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        """Copy the stopped job's output into bundle_dir/output. A transport failure (a dropped
        connection, a cut-off archive) must raise EngineUnavailable, so the manager retries on
        a later pass and never fails the job for it."""
        ...

    def reschedule(self, submission: Submission, begin_at: datetime | None,
                   actor: str | None = None) -> None:
        """Change the begin time of a job the target holds for a delayed start (None: begin
        now). Raises EditUnsupported when the target cannot do this."""
        ...

    def set_priority(self, submission: Submission, priority: int,
                     actor: str | None = None) -> None:
        """Change the priority of a job the target holds for a delayed start, on the
        workbench's scale (higher first). Raises EditUnsupported when the target cannot."""
        ...
    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 2.0
                          ) -> ExecutionState: ...
    def confirmed_at(self, submission: Submission) -> datetime | None: ...
    def failure(self, submission: Submission) -> TargetFailure | None: ...
    def start_hold(self, actor: str | None) -> str | None: ...
    def login_wait(self) -> str | None:
        """While the researcher's login has signed in and waits for the cluster to start a
        login pod, the message that says so; otherwise None. The target is then not known to be
        unreachable, and its jobs show as being checked."""
        ...

    def read_progress(self, submission: Submission, bundle_dir: Path,
                      offset: int) -> ProgressRead:
        """The progress records the running job has written to output/progress.jsonl after
        byte `offset`. The job manager calls it after each status check that finds the job
        running, from offset 0 after a restart. The local executors read the bind-mounted
        bundle folder. The SSH and Slurm executors read the same file in the remote job
        folder over their open connection, from the same offset, and parse the bytes with
        core/progress.parse_progress (docs/decisions.md, "Live progress of running jobs"). A
        failure raises; the manager logs it and keeps the last progress it has."""
        ...


def agent_labelled(actor: str | None) -> bool:
    """A job carries an agent actor label when its actor label is set (docs/decisions.md,
    "Agent-labelled jobs and automation hosts"). The agent guide tells agents to set QCW_ACTOR;
    an agent that does not label itself cannot be detected, which is a documented limit."""
    return actor is not None


class ExecutorDefaults:
    """Defaults for executors whose target answers for every job at once (local, stub)."""

    last_error_scope: Literal["target", "job"] = "target"

    @property
    def max_poll_seconds(self) -> float:
        return self.min_poll_seconds  # type: ignore[attr-defined]

    def confirmed_at(self, submission: Submission) -> datetime | None:
        return None  # the manager uses the time of the status call

    def failure(self, submission: Submission) -> TargetFailure | None:
        return None

    def start_hold(self, actor: str | None) -> str | None:
        return None

    def login_wait(self) -> str | None:
        return None  # a target with no login of its own never waits for one

    def reschedule(self, submission: Submission, begin_at: datetime | None,
                   actor: str | None = None) -> None:
        raise EditUnsupported("this target starts each job as soon as it receives it, so a job "
                              "it has received cannot be rescheduled")

    def set_priority(self, submission: Submission, priority: int,
                     actor: str | None = None) -> None:
        raise EditUnsupported("this target starts each job as soon as it receives it, so a job "
                              "it has received cannot be reprioritised")
