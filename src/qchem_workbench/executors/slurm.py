"""The Slurm-over-SSH executor (spec section 3).

submit() copies the bundle and a batch script into the job's folder on the cluster and runs
sbatch. When the target's delayed_handover is "early", a delayed start goes to Slurm as --begin,
so the cluster starts the job while the researcher's computer is off; with "at_start" the
scheduler keeps the job and submits it at its start time. status() answers from the target's
last poll. A poll is one squeue -u for every tracked job, then one sacct -j for the jobs that
left the queue; when accounting is disabled, scontrol -o show job; when Slurm does not know a
job, its folder's qcw-state/. Accounting can lag behind the queue, so a job that neither knows is
checked again until MISSING_GRACE has passed. Polls run no more often than PollGate allows, and a
job whose state is final is not polled again. A dropped connection gives UNKNOWN, never FAILED,
and the next poll after reconnecting reconciles every job.

reschedule() and set_priority() change a pending job that was handed over early with
scontrol update: StartTime=now+<seconds> (relative, as --begin is) and Nice=<n>.

Jobs with an actor label use only the interactive login (spec section 3): they are never
submitted, polled, copied, edited or cancelled through the automation host, and while only the
automation host is connected their status is UNKNOWN for that job alone.
"""

import logging
import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .. import __version__
from ..core.bundle import BUNDLE_FILE, EngineEnvironment, EngineImage, JobBundle
from ..core.gpu import job_wants_gpu
from ..remote import commands as rc
from ..remote.environment import environment_reference, remote_home
from ..remote.hub import ConnectionHub, NotConnected
from ..remote.images import check_layers, engine_image
from ..remote.jobscript import NOT_IN_IMAGE_EXIT, RunSpec, environment_failure, slurm_script
from ..remote.runner_files import ensure_runner
from ..remote.slurm import (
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
from ..remote.transfer import pack_stage_in
from ..storage.folders import utc_now
from .arch import job_kind, required_layers
from .base import (
    Allocation,
    Capacity,
    EditUnsupported,
    EngineUnavailable,
    ExecutionState,
    ExecutorDefaults,
    NeedsInteractiveLogin,
    Submission,
    SubmissionFailed,
    TargetFailure,
    agent_labelled,
)
from .local import can_fall_back_to_cpu
from .remote_common import NO_EXIT_STATUS, RemoteJobFolders, script_stage_in

log = logging.getLogger("qchem_workbench.executors.slurm")

MISSING = "MISSING"  # neither Slurm nor the job folder says how the job ended
# How long polls go on for a job that is MISSING before it is final. slurmdbd can record the end of
# a job after the job has left the queue. A workbench choice, provisional.
MISSING_GRACE = timedelta(minutes=5)
BEGIN_FILE = "begin_at"  # qcw-state/begin_at: the begin time given to Slurm, in UTC
_FINAL = {ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.CANCELLED}
# scancel's answers for a job that has already ended or that Slurm no longer knows.
_ALREADY_ENDED = ("Invalid job id", "already completing or completed")
# scontrol update's answers for a job that has started or that Slurm no longer knows.
_NOT_EDITABLE = ("Invalid job id", "no longer pending")


# sbatch's answers when the controller could not be reached; the job may or may not have been
# accepted, so the next pass looks for it by its name before it submits again.
_TRANSIENT_SBATCH = ("Socket timed out", "Unable to contact slurm controller",
                     "temporarily unable", "Connection timed out", "Zero Bytes were transmitted",
                     "Transport endpoint is not connected")


def _submit_error(what: str, result) -> Exception:
    """The error for a submission command that did not succeed. A lost channel (no exit
    status) or a controller that could not be reached is a transport failure: the command may
    have taken effect, so it is EngineUnavailable, and the manager looks for the job by its
    name on its next pass (find_submission) before it submits again. Anything else is the
    target refusing the job."""
    stderr = result.stderr.strip()
    if result.exit_status == NO_EXIT_STATUS or any(t in stderr for t in _TRANSIENT_SBATCH):
        return EngineUnavailable(f"{what} (exit {result.exit_status}): the connection or the "
                                 f"Slurm controller did not answer ({stderr or 'no message'}); "
                                 "the workbench checks at its next pass whether the job was "
                                 "accepted")
    return SubmissionFailed(f"{what} (exit {result.exit_status}): {stderr}")


@dataclass(frozen=True)
class _Tracked:
    slurm_id: str
    agent: bool


def nice_for(priority: int) -> int:
    """The Nice value for a workbench priority (higher first). Any positive Nice lowers a job
    against every other user's jobs, and a user without operator rights may not set a negative
    one, so priority 0 and above keep Slurm's normal priority and a negative priority p waits
    behind the researcher's other jobs with Nice=-p, up to NICE_LIMIT (provisional)."""
    return min(rc.NICE_LIMIT, max(0, -int(priority)))


class SlurmExecutor(RemoteJobFolders, ExecutorDefaults):
    def __init__(self, name: str, hub: ConnectionHub, bundle_dir_of: Callable[[str], Path], *,
                 clock: Callable[[], datetime] = utc_now,
                 missing_grace: timedelta = MISSING_GRACE):
        self.name = name
        self._missing_grace = missing_grace
        # job ID -> the first poll that found no record and no exit code
        self._missing_since: dict[str, datetime] = {}
        self.hub = hub
        self._bundle_dir_of = bundle_dir_of
        self._clock = clock
        self.last_error: str | None = None
        self.last_error_scope = "target"
        self._lock = threading.RLock()
        self._tracked: dict[str, _Tracked] = {}
        self._records: dict[str, SlurmRecord] = {}
        self._confirmed: dict[str, datetime] = {}
        self._queue_names: dict[str, str] = {}  # job name -> Slurm ID, from the last squeue
        # Ordering of squeue snapshots and submission attempts in this process: a snapshot
        # answers find_submission() only when it was taken after the job's last attempt here.
        self._seq = 0
        self._queue_seq = 0  # 0: no snapshot yet
        self._queue_via = "interactive"
        self._attempt_seq: dict[str, int] = {}
        self._poll_error: str | None = None  # why the last poll failed, or None
        self._polled: set[str] = set()  # job IDs the last successful poll covered
        # The target's gate, which the image-build watcher shares (ConnectionHub.poll_gate).
        self.gate = hub.poll_gate(name)

    # Settings ------------------------------------------------------------------------------

    @property
    def config(self):
        return self.hub.config(self.name)

    @property
    def owns_delayed_start(self) -> bool:
        """True for delayed_handover "early": Slurm gets the job at once with --begin. For
        "at_start" the scheduler keeps the job and submits it at its start time."""
        return self.config.remote.slurm.delayed_handover == "early"

    @property
    def min_poll_seconds(self) -> float:
        return self.config.remote.poll_seconds

    @property
    def max_poll_seconds(self) -> float:
        return self.config.remote.max_poll_seconds

    def _user(self) -> str:
        return self.config.remote.username

    def _dir(self, job_id: str) -> str:
        return rc.job_dir(self._root_of(job_id), job_id)

    # Protocol: target ---------------------------------------------------------------------

    def image_reference(self) -> EngineImage | EngineEnvironment:
        """The engine image the target's jobs run, or for runtime "cluster" the cluster's own
        environment (remote/environment.py)."""
        self.hub.require_reachable(self.name)
        if self.config.engine == "real" and self.config.remote.runtime == "cluster":
            return environment_reference(self.hub, self.name)
        return engine_image(self.hub, self.name)

    def login_wait(self) -> str | None:
        return self.hub.login_wait(self.name)

    def capacity(self) -> Capacity:
        # The scheduler learns from this whether the target can take jobs now; the cluster
        # allocates GPUs itself, so no GPU devices are listed (docs/decisions.md).
        self.hub.require_reachable(self.name)
        config = self.config
        return Capacity(cpus=config.cpus_per_job * config.max_concurrent, gpu_devices=())

    def start_hold(self, actor: str | None) -> str | None:
        remote = self.config.remote
        if (agent_labelled(actor) and remote.automation is not None
                and not self.hub.interactive_open(self.name)):
            return (f"This job carries the actor label {actor!r}, so it starts only over your "
                    f"interactive login to {remote.host}, which is closed. Connect from the "
                    "workbench window to start it.")
        return None

    def stage_in(self, bundle_dir: Path) -> None:
        return None  # submit() sends the bundle with the batch script

    # Protocol: jobs -----------------------------------------------------------------------

    def _begin_seconds(self, begin_at: datetime | None, now: datetime) -> int | None:
        if begin_at is None or begin_at <= now:
            return None
        return math.ceil((begin_at - now).total_seconds())

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        bundle_dir = Path(bundle_dir)
        bundle = JobBundle.read(bundle_dir)
        config = self.config
        remote, slurm = config.remote, config.remote.slurm
        agent = agent_labelled(bundle.actor)
        cluster = config.engine == "real" and remote.runtime == "cluster"
        # The cluster's own GPU4PySCF has none of the engine image's patches.
        wants = job_wants_gpu(bundle.calculation, bundle.script,
                              frozenset() if cluster else None, periodic=bundle.periodic)
        if wants and slurm.gpus_per_job == 0 and not can_fall_back_to_cpu(bundle):
            raise SubmissionFailed(
                f"This job needs a GPU, but target {self.name} asks Slurm for no GPUs. Set "
                "gpus_per_job in the target's Slurm settings, or choose a device and method "
                "that run on the CPU.")
        gpus = slurm.gpus_per_job if wants else 0
        cpus = allocation.cpus if allocation is not None else config.cpus_per_job
        image, environment, runner = None, None, None
        if cluster:
            environment = bundle.environment or self.image_reference()
            runner = ensure_runner(self.hub, self.name, remote_home(self.hub, self.name))
        elif config.engine == "real":
            image = self.image_reference()
            check_layers(self.hub, self.name, image, required_layers(job_kind(bundle)))
        spec = RunSpec(job_id=bundle.job_id, root=remote.remote_root, cpus=cpus, image=image,
                       engine=config.engine, runtime=remote.runtime, modules=remote.modules,
                       isolate_network=remote.isolate_network, gpu="all" if gpus else None,
                       image_check="exists" if remote.image is not None else "digest",
                       script=bundle.script is not None,
                       gpu_memory=allocation.gpu_memory if allocation is not None else None,
                       environment=environment, runner_dir=runner)
        # With "at_start" the scheduler submits the job at its start time, so it never asks
        # Slurm to hold it.
        if not self.owns_delayed_start:
            begin_at = None
        script = slurm_script(spec, slurm, begin_seconds=None, gpus=gpus, version=__version__)
        # Kept beside the bundle, so the job page can show the script that ran.
        (bundle_dir / rc.JOB_SCRIPT).write_bytes(script.encode("utf-8"))
        files = {BUNDLE_FILE: ((bundle_dir / BUNDLE_FILE).read_bytes(), 0o644),
                 **script_stage_in(bundle, bundle_dir),
                 rc.JOB_SCRIPT: (script.encode(), 0o755)}
        if begin_at is not None:
            files[f"{rc.STATE_DIR}/{BEGIN_FILE}"] = (self._begin_text(begin_at), 0o644)
        archive = pack_stage_in(files)
        directory = self._dir(bundle.job_id)
        with self._lock:
            self._seq += 1
            self._attempt_seq[bundle.job_id] = self._seq
        for command, data in ((rc.mkdir(directory), None), (rc.untar_into(directory), archive)):
            result = self._run(command, agent=agent, input=data)
            if result.exit_status != 0:
                raise _submit_error(f"{command[0]} failed on {remote.host}", result)
        # The begin time is computed after the upload, so the upload's time does not delay it.
        now = self._clock()
        begin = self._begin_seconds(begin_at, now)
        result = self._run(rc.sbatch(remote.remote_root, bundle.job_id, begin), agent=agent)
        if result.exit_status != 0:
            raise _submit_error("sbatch refused the job", result)
        try:
            slurm_id = parse_sbatch(result.text)
        except ValueError as exc:
            # Slurm may have accepted the job: the next pass looks for it by its name.
            raise EngineUnavailable(f"{exc}; the workbench looks for the job on {remote.host} "
                                    "at its next check") from None
        with self._lock:
            self._tracked[bundle.job_id] = _Tracked(slurm_id, agent)
            self._records[bundle.job_id] = SlurmRecord(slurm_id, rc.job_name(bundle.job_id),
                                                       "PENDING", "Submitted", None, "sbatch")
            self._confirmed[bundle.job_id] = now
        self.gate.nudge()
        return Submission(job_id=bundle.job_id, handle=f"slurm:{slurm_id}",
                          remote_folder=directory)

    @staticmethod
    def _begin_text(moment: datetime | None) -> bytes:
        if moment is None:
            return b""
        return (moment.astimezone(UTC).isoformat() + "\n").encode()

    def _track(self, submission: Submission) -> _Tracked:
        self._remember(submission)
        with self._lock:
            tracked = self._tracked.get(submission.job_id)
            if tracked is not None:
                return tracked
        slurm_id = submission.handle.removeprefix("slurm:")
        tracked = _Tracked(slurm_id, self._actor_is_agent(submission.job_id))
        with self._lock:
            self._tracked[submission.job_id] = tracked
        return tracked

    def _final(self, job_id: str) -> bool:
        record = self._records.get(job_id)
        if record is None:
            return False
        if record.state == MISSING:
            return (self._confirmed[job_id] - self._missing_since[job_id]
                    >= self._missing_grace)
        return execution_state(record) in _FINAL

    def status(self, submission: Submission) -> ExecutionState:
        tracked = self._track(submission)
        self._refresh()
        job_id = submission.job_id
        with self._lock:
            record = self._records.get(job_id)
            final = self._final(job_id)
            covered = job_id in self._polled or final
            error = self._poll_error
        host = self.config.remote.host
        if tracked.agent and not self.hub.interactive_open(self.name):
            # Never answered from the automation host, even from a cached record.
            self.last_error = (f"This job carries an actor label, so the workbench checks it "
                               f"only over your interactive login to {host}, which is closed. "
                               "Connect to update it.")
            self.last_error_scope = "job"
            return ExecutionState.UNKNOWN
        if error is not None and not final:
            self.last_error, self.last_error_scope = error, "target"
            return ExecutionState.UNKNOWN
        if record is None or (not covered and record.source != "sbatch"):
            self.last_error = f"The workbench has not checked this job on {host} yet."
            self.last_error_scope = "job"
            return ExecutionState.UNKNOWN
        if record.state == MISSING and not final:
            self.last_error = (f"Slurm has no record yet of how job {record.slurm_id} ended, and "
                               "the job wrote no exit code. Slurm's accounting can be late, so "
                               "the workbench checks again.")
            self.last_error_scope = "job"
            return ExecutionState.UNKNOWN
        self.last_error, self.last_error_scope = None, "target"
        if record.state == MISSING:
            return ExecutionState.GONE
        state = execution_state(record)
        if state == ExecutionState.UNKNOWN:
            self.last_error = (f"Slurm reports job {record.slurm_id} in the state "
                               f"{record.state!r}, which the workbench does not know; the job "
                               "shows its last known state, and the workbench checks again.")
            self.last_error_scope = "job"
        return state

    def _refresh(self) -> None:
        remote = self.config.remote
        self.gate.set_limits(remote.poll_seconds, remote.max_poll_seconds)
        with self._lock:
            # A job whose state is final never changes again, so it is not polled again.
            tracked = {j: t for j, t in self._tracked.items()
                       if not self._final(j)}
        if not tracked:
            return
        interactive = self.hub.interactive_open(self.name)
        pollable = {j: t for j, t in tracked.items() if interactive or not t.agent}
        now = self._clock()
        fresh_for = timedelta(seconds=self.gate.min_seconds)

        def needs_poll(job_id: str) -> bool:
            # sbatch's answer confirms a new job as pending until the minimum interval passes.
            record = self._records.get(job_id)
            if record is None or record.source != "sbatch":
                return True
            return now - self._confirmed.get(job_id, now) >= fresh_for

        with self._lock:
            stale = [j for j in pollable if needs_poll(j)]
        if not stale:
            return  # only new jobs, or only agent jobs while only the automation host is open
        if not self.gate.begin_if_due():
            # Not due, another thread started this poll, or it is the image-build watcher's
            # turn (remote/polling.py). The gate is asked only once there are jobs to poll: an
            # executor with nothing to poll never holds off the watcher, and one with jobs to
            # poll is owed its turn when it asks while the watcher's check holds the gate.
            return
        try:
            found, covered = self._poll(pollable)
        except (NotConnected, NeedsInteractiveLogin, EngineUnavailable) as exc:
            with self._lock:
                self._poll_error = str(exc)
                self._polled = set()
            # A failed poll learned nothing, so the next one is due after the minimum interval
            # (it still counts as a poll); a target that is not connected costs no command.
            self.gate.finished(changed=True)
            self.hub.record_check(self.name, now, self.gate.next_at_for())
            return
        with self._lock:
            changed = any(self._records.get(j) is None or self._records[j].state != r.state
                          for j, r in found.items())
            for job_id in covered:
                if job_id in found:
                    self._records[job_id] = found[job_id]
                    self._confirmed[job_id] = now
                    if found[job_id].state == MISSING:
                        self._missing_since.setdefault(job_id, now)
                    else:
                        self._missing_since.pop(job_id, None)
            self._polled = set(covered)
            self._poll_error = None
        self.gate.finished(changed)
        self.hub.record_check(self.name, now, self.gate.next_at_for())

    def _poll(self, pollable: dict[str, _Tracked]
              ) -> tuple[dict[str, SlurmRecord], set[str]]:
        """One squeue for every job, then sacct (or scontrol, or the job folder) for the jobs
        that left the queue. The follow-up commands for jobs with an actor label are sent as an
        agent job's, separately from the others, so they never reach the automation host even
        when the interactive login drops between squeue and sacct; when that happens those jobs
        are left out of this poll. Returns the records found and the job IDs the poll covered."""
        queue = self._run(rc.squeue(self._user()), agent=False)
        if queue.exit_status != 0:
            raise EngineUnavailable(f"squeue failed on {self.config.remote.host}: "
                                    f"{queue.stderr.strip()}")
        via = queue.via
        covered = {j: t for j, t in pollable.items() if via == "interactive" or not t.agent}
        listed = parse_squeue(queue.text)
        self._remember_queue(listed, via)
        found: dict[str, SlurmRecord] = {}
        by_id = {t.slurm_id: j for j, t in covered.items()}
        for slurm_id, record in listed.items():
            if slurm_id in by_id:
                found[by_id[slurm_id]] = record
        missing = [j for j in covered if j not in found]
        for agent in (False, True):
            group = [j for j in missing if covered[j].agent is agent]
            if not group:
                continue
            try:
                records = self._accounting([covered[j].slurm_id for j in group], agent=agent)
                for job_id in group:
                    record = records.get(covered[job_id].slurm_id)
                    found[job_id] = record or self._from_folder(job_id, covered[job_id])
            except (NeedsInteractiveLogin, NotConnected):
                if not agent:
                    raise
                # The interactive login closed during the poll: these jobs wait for the next.
                for job_id in group:
                    covered.pop(job_id)
                    found.pop(job_id, None)
        return found, set(covered)

    def _accounting(self, ids: list[str], *, agent: bool) -> dict[str, SlurmRecord]:
        result = None
        if not self._guard_refuses(rc.SACCT_STEPS_GUARD):
            result = self._run(rc.sacct(ids), agent=agent)
            if self._refused_by_guard(result, rc.SACCT_STEPS_GUARD):
                result = None
        if result is None:
            # An automation host whose guard predates version 3 allows only the job lines, so
            # a job whose step ran out of memory shows the job's own state there.
            result = self._run(rc.sacct(ids, steps=False), agent=agent)
        if result.exit_status == 0:
            return parse_sacct(result.text)
        if not accounting_disabled(result.stderr):
            raise EngineUnavailable(f"sacct failed on {self.config.remote.host}: "
                                    f"{result.stderr.strip()}")
        records = {}
        for slurm_id in ids:
            shown = self._run(rc.scontrol_show(slurm_id), agent=agent)
            if shown.exit_status == 0 and (record := parse_scontrol(shown.text)):
                records[slurm_id] = record
            elif shown.exit_status != 0 and not unknown_job(shown.stderr):
                raise EngineUnavailable(f"scontrol failed on {self.config.remote.host}: "
                                        f"{shown.stderr.strip()}")
        return records

    def _from_folder(self, job_id: str, tracked: _Tracked) -> SlurmRecord:
        state = self._remote_state(job_id, tracked.agent) or {}
        code = state.get("exit_code")
        name = rc.job_name(job_id)
        if code is None or not code.lstrip("-").isdigit():
            return SlurmRecord(tracked.slurm_id, name, MISSING, "", None, "folder")
        finished = int(code) in (0, 2)
        return SlurmRecord(tracked.slurm_id, name, "COMPLETED" if finished else "FAILED",
                           "", f"{code}:0", "folder")

    def find_submission(self, job_id: str) -> Submission | None:
        """Find a job that a crash left unrecorded: by its name in the last squeue, or by the
        Slurm ID its script wrote when it started. The begin time comes from the job folder's
        qcw-state/begin_at, which submit() and reschedule() write in UTC; squeue's %S is in the
        cluster's time zone, which the workbench does not know. Until a poll is allowed, it
        raises EngineUnavailable rather than guess, because a wrong None would submit the job
        twice."""
        agent = self._actor_is_agent(job_id)
        host = self.config.remote.host
        if agent and not self.hub.interactive_open(self.name):
            raise NeedsInteractiveLogin(
                f"This job carries an actor label, so the workbench looks for it only over "
                f"your interactive login to {host}, which is closed. Connect to update it.")
        name = rc.job_name(job_id)
        with self._lock:
            slurm_id = self._queue_names.get(name)
            # A snapshot taken after the job's last submission attempt in this process (or any
            # snapshot, when this process made no attempt) shows every job Slurm still queues.
            fresh = (self._queue_seq > self._attempt_seq.get(job_id, 0)
                     and (not agent or self._queue_via == "interactive"))
        if slurm_id is None and not fresh and self.gate.begin_if_due():
            queue = self._run(rc.squeue(self._user()), agent=agent)
            self.gate.finished(changed=True)
            if queue.exit_status != 0:
                raise EngineUnavailable(f"squeue failed on {host}: {queue.stderr.strip()}")
            listed = parse_squeue(queue.text)
            self._remember_queue(listed, queue.via)
            with self._lock:
                slurm_id = self._queue_names.get(name)
        elif slurm_id is None and not fresh:
            raise EngineUnavailable(
                f"The workbench checks {host} no more often than every "
                f"{self.min_poll_seconds:g} s; job {job_id} is looked up at the next check.")
        state = self._remote_state(job_id, agent=agent) or {}
        recorded = state.get("slurm_job_id", "")
        if recorded and not rc.SLURM_ID.fullmatch(recorded):
            log.warning("job %s's folder names %r as its Slurm job ID, which is not one; it is "
                        "ignored", job_id, recorded[:40])
            recorded = ""
        slurm_id = slurm_id or recorded or None
        if slurm_id is None:
            return None
        begin_at = None
        if state.get(BEGIN_FILE):
            try:
                begin_at = datetime.fromisoformat(state[BEGIN_FILE])
            except ValueError:
                log.warning("job %s has an unreadable begin time %r", job_id, state[BEGIN_FILE])
        with self._lock:
            self._tracked.setdefault(job_id, _Tracked(slurm_id, agent))
        return Submission(job_id=job_id, handle=f"slurm:{slurm_id}", begin_at=begin_at,
                          remote_folder=self._dir(job_id))

    def _remember_queue(self, listed: dict[str, SlurmRecord], via: str) -> None:
        with self._lock:
            self._seq += 1
            self._queue_seq = self._seq
            self._queue_via = via
            self._queue_names = {r.name: r.slurm_id for r in listed.values()}

    def cancel(self, submission: Submission, actor: str | None = None) -> None:
        """scancel the job. A job that has already ended, or that Slurm no longer knows, is
        cancelled already, so that succeeds. A job with an actor label, or a request with
        one, goes only over the interactive login."""
        tracked = self._track(submission)
        result = self._run(rc.scancel(tracked.slurm_id),
                           agent=tracked.agent or agent_labelled(actor))
        if result.exit_status != 0 and not any(t in result.stderr for t in _ALREADY_ENDED):
            raise EngineUnavailable(f"scancel failed on {self.config.remote.host}: "
                                    f"{result.stderr.strip()}")
        self.gate.nudge()

    def _edit(self, submission: Submission, command: list[str], what: str,
              actor: str | None) -> _Tracked:
        tracked = self._track(submission)
        result = self._run(command, agent=tracked.agent or agent_labelled(actor))
        if result.exit_status != 0:
            error = result.stderr.strip()
            if any(t in error for t in _NOT_EDITABLE):
                raise EditUnsupported(f"Slurm has already started job {tracked.slurm_id} or no "
                                      f"longer knows it, so its {what} cannot be changed "
                                      f"({error})")
            raise EngineUnavailable(f"scontrol update failed on {self.config.remote.host}: "
                                    f"{error}")
        return tracked

    def reschedule(self, submission: Submission, begin_at: datetime | None,
                   actor: str | None = None) -> None:
        now = self._clock()
        seconds = self._begin_seconds(begin_at, now)
        tracked = self._track(submission)
        agent = tracked.agent or agent_labelled(actor)
        self._edit(submission, rc.scontrol_start_time(tracked.slurm_id, seconds), "begin time",
                   actor)
        # Keep the folder's record of the begin time current for find_submission().
        moment = now + timedelta(seconds=seconds) if seconds is not None else None
        archive = pack_stage_in({f"{rc.STATE_DIR}/{BEGIN_FILE}":
                                 (self._begin_text(moment), 0o644)})
        try:
            result = self._run(rc.untar_into(self._dir(submission.job_id)), agent=agent,
                               input=archive)
            if result.exit_status != 0:
                log.warning("the new begin time of job %s was not written to its folder: %s",
                            submission.job_id, result.stderr.strip())
        except EngineUnavailable as exc:
            log.warning("the new begin time of job %s was not written to its folder: %s",
                        submission.job_id, exc)
        self.gate.nudge()

    def set_priority(self, submission: Submission, priority: int,
                     actor: str | None = None) -> None:
        """Slurm can only lower a user's job: a job at priority 0 or above keeps Slurm's normal
        priority, so raising a job above 0 cannot move it ahead on the cluster (a documented
        limit; the job's view still shows the workbench's priority)."""
        tracked = self._track(submission)
        self._edit(submission, rc.scontrol_nice(tracked.slurm_id, nice_for(priority)),
                   "priority", actor)

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        """Copy output/ and qcw-state/ back. A transport failure (no connection, a connection
        that breaks during the copy, an archive cut off) raises EngineUnavailable; a folder
        that is missing or holds something the workbench does not copy raises
        SubmissionFailed."""
        tracked = self._track(submission)
        bundle_dir = Path(bundle_dir)
        if not self._read_folder(submission.job_id, tracked.agent, bundle_dir):
            raise SubmissionFailed(f"the job folder {self._dir(submission.job_id)} on "
                                   f"{self.config.remote.host} could not be read")
        self._write_stub_result(bundle_dir)

    def failure(self, submission: Submission) -> TargetFailure | None:
        with self._lock:
            record = self._records.get(submission.job_id)
        if record is None:
            return None
        host = self.config.remote.host
        if record.state == MISSING:
            return TargetFailure(
                "remote_record_missing",
                f"Slurm has no record of how job {record.slurm_id} ended, and its folder on "
                f"{host} holds no exit code, so the workbench cannot tell how it ended. "
                "Re-run the job.")
        code = (record.exit_code or "").split(":")[0]
        if (self.config.remote.runtime == "enroot" and record.state == "FAILED"
                and code == str(NOT_IN_IMAGE_EXIT)):
            return TargetFailure(
                "scheduler_failed",
                "The container did not start, so the job ran outside the engine image. The "
                "Slurm output names the reason.")
        if record.state == "FAILED":
            found = environment_failure(code, self._bundle_dir_of(submission.job_id))
            if found is not None:
                return TargetFailure(*found)
        if record.source == "folder" and record.state == "FAILED":
            return TargetFailure(
                "scheduler_failed",
                f"The job script of Slurm job {record.slurm_id} recorded exit code "
                f"{record.exit_code.split(':')[0]}. Its output is in qcw-state/ in the job "
                "folder.")
        return failure_for(record, self.config.remote.slurm.time_limit)

    def confirmed_at(self, submission: Submission) -> datetime | None:
        """The time of the poll (or the submission) that produced the current answer."""
        with self._lock:
            return self._confirmed.get(submission.job_id)

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 120.0
                          ) -> ExecutionState:
        submission = self.submit(bundle_dir)
        while (state := self.status(submission)) in (ExecutionState.QUEUED,
                                                      ExecutionState.RUNNING,
                                                      ExecutionState.UNKNOWN):
            time.sleep(max(poll_seconds, self.min_poll_seconds))
        if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
            self.stage_out(submission, bundle_dir)
        return state
