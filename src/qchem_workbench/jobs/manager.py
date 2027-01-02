"""The job manager (spec section 4, component `jobs`).

It creates jobs, starts them through the executors when the scheduler allows, polls the jobs
that are running, settles each stopped job from its result file, and reconciles every job after
a restart. All state is recorded as storage events, so a new JobManager on the same storage
continues where an old one stopped; the manager itself keeps only caches (holds, confirmation
times, unreachable targets). One lock serialises every change. Executor calls that can take
seconds, such as starting a container, run outside it, and so do the job and notice listeners:
events are queued while the lock is held and delivered, in order, once it is released.
"""

import dataclasses
import logging
import os
import shutil
import threading
from collections import Counter, deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from pathlib import Path
from typing import Literal

from ..core.bundle import (
    BUNDLE_FILE,
    OUTPUT_DIR,
    RESULT_FILE,
    JobBundle,
    runs_in,
    write_bundle_files,
)
from ..core.calculation import ResolvedCalculation
from ..core.edit_history import EditHistory
from ..core.gpu import job_wants_gpu
from ..core.ids import new_id
from ..core.minimum import is_expected_saddle
from ..core.molecule import Molecule
from ..core.periodic import PeriodicJob
from ..core.prepare import PrepareJob
from ..core.progress import ProgressRecord, ProgressTrail
from ..core.qmmm_job import QmmmJob
from ..core.result import Result
from ..core.script import ScriptJob
from ..core.script_result import read_job_result
from ..core.validation_status import (
    custom_script_capabilities,
    periodic_capabilities,
    preparation_capabilities,
    qmmm_capabilities,
    unvalidated_capabilities,
)
from ..executors.base import (
    Allocation,
    EditUnsupported,
    EngineUnavailable,
    ExecutionState,
    Executor,
    NeedsInteractiveLogin,
    Submission,
    SubmissionFailed,
    TargetFailure,
    agent_labelled,
)
from ..storage.base import NotFound, StorageFull
from ..storage.files import replace_text
from ..storage.folders import FolderStorage, utc_now
from ..storage.records import (
    ElasticConstantsInfo,
    EquationOfStateInfo,
    JobSetRecord,
    NmrSetInfo,
    ReactionSetInfo,
)
from .approval import ScriptRules, held_reasons, script_reasons
from .model import ACTIVE_STATES, EventRoute, JobSpec, JobState, JobStatus, Route
from .notices import NoticeKind
from .scheduler import (
    Candidate,
    DepState,
    Hold,
    Start,
    TargetView,
    delayed_begin,
    format_local,
    plan,
    queue_key,
)
from .statemachine import RANK
from .targets import TargetConfig

log = logging.getLogger("qchem_workbench.jobs")

LATE_GRACE = timedelta(minutes=2)
# How long a target's successful probe (its engine and its GPUs, which take docker info and
# nvidia-smi) is reused before the target is asked again. Any failed call to the target drops it.
PROBE_SECONDS = 30.0
OPEN_STATES = (JobState.QUEUED, JobState.SUBMITTED, JobState.RUNNING)
# After this many failed copies of a finished job's output, the job's view says plainly that
# the copy keeps failing and that the result stays on the target (provisional: the project's
# own choice, about 20 minutes at a Slurm target's 120-second polling interval).
COPY_ATTEMPTS_REPORTED = 10
LOCAL_KINDS = ("local-docker", "stub")
ROUTE_WORDS = {"cli": "the command line", "interface": "the interface"}


class InvalidOperation(ValueError):
    """The request does not apply to this job or job set in its current state."""


class StateConflict(InvalidOperation):
    """An InvalidOperation with a reason a client can tell apart without reading the message
    (the API's ErrorOut.reason), such as script_jobs_off."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


def _compares_orders(specs: Sequence[JobSpec]) -> bool:
    """True for the jobs of a comparison of magnetic orders, each of which names its order."""
    return len(specs) > 1 and all(
        s.periodic is not None and s.periodic.resolved.magnetism is not None
        and s.periodic.resolved.magnetism.order is not None for s in specs)


@dataclass(frozen=True)
class NewJob:
    name: str
    molecule: Molecule | None  # None for a QM/MM job and the one job of a script without one
    approval_reasons: tuple[str, ...] = ()  # why this job waits: its molecule's size
    edit: EditHistory | None = None  # the molecule's history in the 3D editor, if any
    qmmm: QmmmJob | None = None  # a QM/MM job's setup, settings and files
    prepare: PrepareJob | None = None  # a protein preparation's request and structure file
    periodic: PeriodicJob | None = None  # a periodic job's crystal and settings
    # This job's own calculation, in place of the request's: a reaction set runs its reactants
    # and products as opt-freq and its transition-state guess as ts.
    calculation: ResolvedCalculation | None = None


@dataclass(frozen=True)
class SubmissionRequest:
    project_id: str
    calculation: ResolvedCalculation | None  # None for a script job
    molecules: tuple[NewJob, ...]
    route: Route
    target: str = "local"
    actor: str | None = None
    set_name: str | None = None
    not_before: datetime | None = None
    priority: int = 0
    after: tuple[str, ...] = ()  # job or job-set IDs in the same project
    approval_reasons: tuple[str, ...] = ()  # reasons that apply to every job, such as its target
    submission_reasons: tuple[str, ...] = ()  # reasons of the submission as a whole
    rerun_of: str | None = None
    # A script job's script, and its input files by name, which the job folder keeps.
    script: ScriptJob | None = None
    script_inputs: Mapping[str, bytes] = field(default_factory=dict)
    # For an NMR set: its candidates and conformers, one member per molecule in order; the
    # manager fills in each member's job ID (storage/records.py, NmrSetInfo).
    nmr_set: NmrSetInfo | None = None
    # For a reaction set: each job's role, one member per molecule in order; the manager fills in
    # each member's job ID (storage/records.py, ReactionSetInfo).
    reaction_set: ReactionSetInfo | None = None
    # For an equation of state: each job's volume, one member per job in order; the manager fills
    # in each member's job ID (storage/records.py, EquationOfStateInfo).
    equation_of_state: EquationOfStateInfo | None = None
    # For a set of elastic constants: each job's strain, in the same way (ElasticConstantsInfo).
    elastic_constants: ElasticConstantsInfo | None = None


# Whether a job's state is confirmed: "current"; "checking" while the manager has not yet
# confirmed it (before the start-up reconciliation, while the job is being started, or while its
# poll is overdue) and its target is not known to be unreachable; "target_unreachable" while a
# call to its target has failed. A state that has not been checked is never reported as an
# unreachable target (spec section 3).
Confirmation = Literal["current", "checking", "target_unreachable"]


@dataclass(frozen=True)
class JobView:
    spec: JobSpec
    status: JobStatus
    holds: tuple[Hold, ...]
    confirmation: Confirmation
    # When the state was last confirmed; the last known time while it is not current.
    last_confirmed_at: datetime
    # Why the state is not current: the target's or this job's last error.
    unconfirmed_reason: str | None = None
    # The latest progress record of a running job (core/progress.py), kept in memory only: None
    # once the job has ended, and until the first status check after a service start reads it.
    progress: ProgressRecord | None = None
    # What the service keeps of the job's progress records (when each stage began and the
    # recent optimisation energies); None whenever progress is None.
    trail: ProgressTrail | None = None
    # When the manager built this view, on the service's clock; set with trail.
    viewed_at: datetime | None = None

    @property
    def confirmed_current(self) -> bool:
        return self.confirmation == "current"


@dataclass(frozen=True)
class TargetStatus:
    """What the manager last learned about a target, without asking it now."""

    # None until the target has been asked, unless a call to it has already failed.
    available: bool | None
    unavailable_reason: str | None
    checked_at: datetime | None  # when the target was last asked; None: not yet
    # True when the last answer is older than PROBE_SECONDS, or there is none yet. A check
    # requested with request_probe() runs on the scheduler thread's next pass.
    checking: bool


@dataclass(frozen=True)
class Notice:
    kind: NoticeKind
    title: str
    message: str
    project_id: str
    job_ids: tuple[str, ...]
    set_id: str | None = None
    # The names the notice is about (the job's, the set's, or the waiting jobs'), so a digest
    # of many notices can list the first few.
    names: tuple[str, ...] = ()


@dataclass(frozen=True)
class _QueueEntry:
    """A stored job as the scheduler's queue key reads it: its current priority and position."""

    spec: JobSpec
    status: JobStatus

    @property
    def priority(self) -> int:
        return self.status.priority

    @property
    def position(self) -> float:
        return self.status.position

    @property
    def created_at(self) -> datetime:
        return self.spec.created_at

    @property
    def job_id(self) -> str:
        return self.spec.job_id


def _adopted(found: Submission, begin_at: datetime | None = None) -> dict:
    """The submitted event for a container found by its label. Its allocation comes from the
    container's labels; when they are missing, the CPUs and GPU are recorded as unknown, and
    the scheduler counts a GPU job with an unknown GPU as using every GPU of its target. The
    begin time is the one the target reports, or else begin_at, the one this pass would give."""
    allocation = found.allocation
    begin = found.begin_at or begin_at
    return {"state": "submitted", "handle": found.handle, "adopted": True,
            "cpus": allocation.cpus if allocation else None,
            "gpu_device": allocation.gpu_device if allocation else None,
            "begin_at": begin.isoformat() if begin else None,
            "remote_folder": found.remote_folder}


def _request_hold(executor, actor: str | None) -> str | None:
    """Why a request with this actor label cannot reach the target now (its interactive
    login is closed and only an automation host could carry it), or None. A request without
    a label is never held here."""
    if executor is None or not agent_labelled(actor) or executor.start_hold(actor) is None:
        return None
    return (f"the request carries the actor label {actor!r}, so it goes only over the "
            "researcher's interactive login, which is closed; the researcher connects from "
            "the workbench window first")


def _job_of(item: object) -> str:
    """The job ID in an item of a scheduler pass, for log messages."""
    if isinstance(item, tuple):
        item = item[0]
    return getattr(item, "job_id", None) or str(item)


def _free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


def _marked_not_minimum(spec: JobSpec, status: JobStatus) -> bool:
    """Whether a finished job's structure is not a minimum and its job did not look for that: a
    transition-state search ends with one imaginary frequency."""
    task = spec.calculation.task.value if spec.calculation is not None else None
    return status.is_minimum is False and not is_expected_saddle(task, status.imaginary_count)


class JobManager:
    def __init__(self, storage: FolderStorage, executors: Mapping[str, Executor],
                 targets: Mapping[str, TargetConfig], *,
                 clock: Callable[[], datetime] = utc_now, tz: tzinfo | None = None,
                 free_bytes: Callable[[Path], int] = _free_bytes, tick_seconds: float = 5.0,
                 script_rules: Callable[[], ScriptRules] = ScriptRules,
                 reference_folder: Callable[[], Path] | None = None):
        self.storage = storage
        # The folder the "NMR references" project is created in when a job first needs a TMS
        # reference (jobs/references.py); None: the default projects folder.
        self.reference_folder = reference_folder
        # The rules for script jobs now (service/policy.py, script_rules): whether they are
        # switched off, and which script submissions wait for approval. The manager applies
        # them to every script submission and every pass, whatever route a job came by.
        self.script_rules = script_rules
        self.executors = dict(executors)
        self.targets = dict(targets)
        self._clock = clock
        self._tz = tz
        self._free_bytes = free_bytes
        self.tick_seconds = tick_seconds
        self._lock = threading.RLock()
        self._local = threading.local()  # per thread: how deeply it holds the lock
        self._outbox: deque[tuple[str, object]] = deque()
        self._delivery = threading.Lock()  # one thread delivers queued events at a time
        self._tick_running = threading.Lock()
        self._reconciling = threading.Lock()  # reconciliation runs at most once
        self.started_at = clock()
        self.reconciled = False
        self.storage_problem: str | None = None
        self._last_tick: datetime | None = None
        self._gaps: list[tuple[datetime, datetime]] = []
        self._holds: dict[str, tuple[Hold, ...]] = {}
        self._confirmed: dict[str, datetime] = {}
        self._last_poll: dict[str, datetime] = {}
        self._unavailable: dict[str, str] = {}
        # Jobs that their target cannot be asked about now, while the target itself answers for
        # other jobs (an agent job while only the automation host is connected): id -> reason.
        self._job_unknown: dict[str, str] = {}
        # Finished jobs whose output could not be copied yet: id -> (attempts, first failure).
        self._copy_failures: dict[str, tuple[int, datetime]] = {}
        # Cancels that wait for their target: id -> the reason last logged, so each wait is
        # logged once rather than on every pass.
        self._cancel_waits: dict[str, str] = {}
        # When each target was last asked about its engine and GPUs, whatever the answer.
        self._checked: dict[str, datetime] = {}
        # Set by request_probe(); a check thread (serve_probe_requests) or the next scheduler
        # pass runs the check and clears it.
        self._probe_wanted = threading.Event()
        # Successful target probes: name -> (when, (gpu devices, gpu runtime, None)).
        self._probes: dict[str, tuple[datetime, tuple[tuple[str, ...], bool, str | None]]] = {}
        # Per job with a start time: the holds seen after that time, in order (code -> message).
        self._waited: dict[str, dict[str, str]] = {}
        # Containers of jobs that were cancelled while they were being created, which could not
        # be removed yet: job id -> (target, submission, allocation). They count as running.
        self._orphans: dict[str, tuple[str, Submission, Allocation]] = {}
        # Per running job: the byte offset reached in its progress file and the latest record.
        # Progress is never written to the job's event log (docs/decisions.md, "Live progress of
        # running jobs"); after a restart the first status check reads the file from the start.
        self._progress: dict[str, tuple[int, ProgressTrail | None]] = {}
        self.job_listeners: list[Callable[[JobView], None]] = []
        self.notice_listeners: list[Callable[[Notice], None]] = []
        # Called with a target's name when its availability changes or a requested check of it
        # ends.
        self.target_listeners: list[Callable[[str], None]] = []
        # Called with a job's ID and its latest progress record when a status check finds new
        # records; at most once per job per check.
        self.progress_listeners: list[Callable[[JobView], None]] = []

    # Locking and announcing -------------------------------------------------------------------

    @contextmanager
    def _locked(self) -> Iterator[None]:
        """Hold the manager lock. When the outermost hold in this thread ends, deliver the
        events queued under it, so listeners never run while the lock is held."""
        depth = getattr(self._local, "depth", 0)
        try:
            with self._lock:
                self._local.depth = depth + 1
                try:
                    yield
                finally:
                    self._local.depth = depth
        finally:
            if depth == 0:
                self._deliver()

    def _deliver(self) -> None:
        """Deliver queued events in order. One thread delivers at a time; a thread that finds
        another delivering returns at once, and the delivering thread checks the queue again
        after it lets go, so no event is left behind. A listener that changes a job therefore
        never waits for itself, and a slow listener never holds up another thread's request."""
        while self._outbox:
            if not self._delivery.acquire(blocking=False):
                return
            try:
                while True:
                    try:
                        kind, item = self._outbox.popleft()
                    except IndexError:
                        break
                    listeners = {"job": self.job_listeners, "notice": self.notice_listeners,
                                 "target": self.target_listeners,
                                 "progress": self.progress_listeners}[kind]
                    for listener in list(listeners):
                        try:
                            listener(item)
                        except Exception:
                            log.exception("a %s listener failed", kind)
            finally:
                self._delivery.release()

    # Recording -------------------------------------------------------------------------------

    def _record(self, job_id: str, kind: str, *, route: EventRoute = "service",
                actor: str | None = None, data: dict | None = None) -> JobStatus:
        status = self.storage.append(job_id, kind, route=route, actor=actor, data=data,
                                     at=self._clock())
        spec = self.storage.spec(job_id)
        if kind == "state" and status.terminal:
            self._holds.pop(job_id, None)
            self._waited.pop(job_id, None)
            self._job_unknown.pop(job_id, None)
            self._copy_failures.pop(job_id, None)
            self._cancel_waits.pop(job_id, None)
            self._progress.pop(job_id, None)  # the result now says how the job ended
            try:
                self._notify_ended(spec, status)
            except Exception:  # the event is recorded; a notice must never undo the call
                log.exception("the end notice for job %s could not be built", job_id)
        self._emit(spec, status)
        return status

    def _fail(self, job_id: str, reason: str, message: str,
              dependency_id: str | None = None) -> JobStatus:
        failure = {"reason": reason, "message": message, "dependency_id": dependency_id}
        return self._record(job_id, "state", data={"state": "failed", "failure": failure})

    def _emit(self, spec: JobSpec, status: JobStatus) -> None:
        self._outbox.append(("job", self._view(spec, status)))

    def _notice(self, notice: Notice) -> None:
        self._outbox.append(("notice", notice))

    def _notify_ended(self, spec: JobSpec, status: JobStatus) -> None:
        project = self.storage.project(spec.project_id).record.name
        if spec.set_id is None:
            if status.state == JobState.CANCELLED:
                kind, title = "job_cancelled", f"Job cancelled: {spec.name}"
                message = f"{spec.name} in project {project} was cancelled."
            elif status.succeeded and _marked_not_minimum(spec, status):
                # The same marking as the job list and qcw run: never a plain "finished".
                count = status.imaginary_count or 0
                cause = (f"it has {count} imaginary frequenc{'y' if count == 1 else 'ies'}"
                         if count else "its residual gradient is above the optimiser's "
                         "thresholds")
                kind, title = "job_finished", f"Job finished, NOT A MINIMUM: {spec.name}"
                message = (f"{spec.name} in project {project} finished, but its structure is "
                           f"not a minimum: {cause}. It must not be reported as an optimised "
                           "structure.")
            elif status.succeeded:
                kind, title = "job_finished", f"Job finished: {spec.name}"
                message = f"{spec.name} in project {project} finished."
            elif status.state == JobState.FINISHED and spec.script is not None:
                kind, title = "job_failed", f"Script failed: {spec.name}"
                message = (f"The script {spec.script.name} for {spec.name} in project {project} "
                           "failed; its result states the reason.")
            elif status.state == JobState.FINISHED:
                kind, title = "job_failed", f"Calculation failed: {spec.name}"
                message = (f"The calculation for {spec.name} in project {project} failed; its "
                           "result states the reason.")
            else:
                kind, title = "job_failed", f"Job failed: {spec.name}"
                message = f"{spec.name} in project {project} failed: {status.failure.message}"
            self._notice(Notice(kind, title, message, spec.project_id, (spec.job_id,),
                                names=(spec.name,)))
            return
        # A count of the set's open jobs comes from the index alone, so a job ending in a large
        # set does not read every member's records; they are read once, when the set ends.
        if self.storage.job_count(set_id=spec.set_id, states=list(OPEN_STATES)):
            return
        members = self.storage.jobs(set_id=spec.set_id)
        try:
            set_name = self.storage.job_set(spec.set_id).name
        except NotFound:  # a crash during the submission left the jobs without their set file
            set_name = spec.set_id
        ok = sum(1 for _, st in members if st.succeeded)
        not_minima = sum(1 for s, st in members if st.succeeded
                         and _marked_not_minimum(s, st))
        cancelled = sum(1 for _, st in members if st.state == JobState.CANCELLED)
        failed = len(members) - ok - cancelled
        completed = f"{ok} completed" + (f" ({not_minima} NOT A MINIMUM)" if not_minima else "")
        self._notice(Notice(
            "set_ended", f"Job set ended: {set_name}",
            f"Job set {set_name} in project {project} ended: {completed}, {failed} "
            f"failed, {cancelled} cancelled.",
            spec.project_id, tuple(s.job_id for s, _ in members), spec.set_id,
            names=(set_name,)))

    # Views ------------------------------------------------------------------------------------

    def _poll_seconds(self, target: str) -> float:
        executor = self.executors.get(target)
        return max(self.tick_seconds, executor.min_poll_seconds if executor else 0.0)

    def _max_poll_seconds(self, target: str) -> float:
        executor = self.executors.get(target)
        return max(self.tick_seconds, executor.max_poll_seconds if executor else 0.0)

    def _view(self, spec: JobSpec, status: JobStatus) -> JobView:
        view = self._state_view(spec, status)
        extra = {}
        if view.progress is not None:
            extra["trail"] = self._progress[spec.job_id][1]
            extra["viewed_at"] = self._clock()
        return dataclasses.replace(view, **extra) if extra else view

    def _state_view(self, spec: JobSpec, status: JobStatus) -> JobView:
        now = self._clock()
        if status.terminal:
            return JobView(spec, status, (), "current", status.history[-1].at)
        holds = self._holds.get(spec.job_id, ())
        if status.state == JobState.QUEUED and not status.submit_started:
            # The queue is the workbench's own record, current once the manager has reconciled.
            if self.reconciled:
                return JobView(spec, status, holds, "current", now)
            return JobView(spec, status, holds, "checking", status.updated_at)
        # The job has been handed to its target, or its start is under way: the target confirms
        # its state.
        trail = self._progress.get(spec.job_id, (0, None))[1]
        progress = trail.latest if trail is not None else None
        last = self._confirmed.get(spec.job_id)
        known = last or status.updated_at
        reason = self._job_unknown.get(spec.job_id) or self._unavailable.get(spec.target)
        if spec.target in self._unavailable:
            # A target whose login has signed in and waits for the cluster to start a login pod
            # is not unreachable: the service is still confirming its jobs (a cluster, 2026-11-26).
            executor = self.executors.get(spec.target)
            wait = executor.login_wait() if executor is not None else None
            if wait is not None:
                return JobView(spec, status, holds, "checking", known, wait, progress)
            return JobView(spec, status, holds, "target_unreachable", known, reason, progress)
        # An executor that backs off confirms a job's state at most every max_poll_seconds.
        window = timedelta(seconds=3 * self._max_poll_seconds(spec.target))
        if self.reconciled and last is not None and reason is None and now - last <= window:
            return JobView(spec, status, holds, "current", last, progress=progress)
        return JobView(spec, status, holds, "checking", known, reason, progress)

    def view(self, job_id: str) -> JobView:
        with self._locked():
            return self._view(self.storage.spec(job_id), self.storage.status(job_id))

    def views(self, **filters) -> list[JobView]:
        with self._locked():
            return [self._view(s, st) for s, st in self.storage.jobs(**filters)]

    def queue_views(self, *, limit: int | None = None, offset: int = 0,
                    **filters) -> list[JobView]:
        """The matching jobs in the order the scheduler takes them (scheduler.queue_key), one
        page of them. The jobs are sorted with the scheduler's own key, which reads each job's
        current priority and position, so every matching job is read before the page is cut."""
        with self._locked():
            rows = sorted(self.storage.jobs(**filters),
                          key=lambda row: queue_key(_QueueEntry(row[0], row[1])))
            end = None if limit is None else offset + limit
            return [self._view(s, st) for s, st in rows[offset:end]]

    def unavailable_targets(self) -> dict[str, str]:
        with self._locked():
            return dict(self._unavailable)

    def active(self) -> bool:
        """True while a job runs, or waits in a queue for anything except the researcher's
        approval. A rejected job does not count. The service keeps the computer awake while
        this is True."""
        with self._locked():
            return any(st.state in ACTIVE_STATES or st.approval in ("not_required", "approved")
                       for _, st in self.storage.jobs(states=OPEN_STATES))

    def _set_problem(self, target: str, problem: str | None) -> None:
        """Record whether the target can be reached, and announce a change."""
        before = self._unavailable.get(target)
        if problem is None:
            self._unavailable.pop(target, None)
        else:
            self._unavailable[target] = problem
        if before != problem:
            self._outbox.append(("target", target))

    def _mark_unavailable(self, target: str, reason: str) -> None:
        """Record that a call to the target failed. Its cached probe is dropped, so the next
        pass that needs the target asks it again."""
        self._set_problem(target, reason)
        self._probes.pop(target, None)

    def _set_job_unknown(self, spec: JobSpec, reason: str | None) -> None:
        """Record whether this one job can be asked about while its target answers for others,
        and announce the job when that changes, since its view names the reason."""
        before = self._job_unknown.get(spec.job_id)
        if reason is None:
            self._job_unknown.pop(spec.job_id, None)
        else:
            self._job_unknown[spec.job_id] = reason
        if before != reason:
            self._emit(spec, self.storage.status(spec.job_id))

    def target_status(self, name: str) -> TargetStatus:
        with self._locked():
            checked = self._checked.get(name)
            stale = (checked is None
                     or (self._clock() - checked).total_seconds() >= PROBE_SECONDS)
            problem = self._unavailable.get(name)
            available = False if problem is not None else (None if checked is None else True)
            return TargetStatus(available=available, unavailable_reason=problem,
                                checked_at=checked, checking=stale)

    def request_probe(self) -> None:
        """Ask for every target whose last answer is older than PROBE_SECONDS to be checked on
        the scheduler thread's next pass. Returns at once; a target event follows."""
        with self._locked():
            now = self._clock()
            if any(name not in self._checked
                   or (now - self._checked[name]).total_seconds() >= PROBE_SECONDS
                   for name in self.targets):
                self._probe_wanted.set()

    def request_target_check(self, name: str) -> None:
        """Ask for one target to be checked again at once, whatever its last answer was, for
        example because a login to it has just opened. Returns at once."""
        with self._locked():
            self._probes.pop(name, None)
            self._probe_wanted.set()

    def serve_probe_requests(self, stop: threading.Event, *, wait_seconds: float = 0.5) -> None:
        """Run each requested target check as soon as it is asked for, until stop is set. The
        service runs this on its own thread, so a check never waits behind a scheduler pass
        that is busy starting a job (a first `docker run` of the engine image can take
        minutes) or reconciling at start-up."""
        while not stop.is_set():
            if not self._probe_wanted.wait(wait_seconds):
                continue
            self._probe_wanted.clear()
            try:
                self.probe_targets()
            except Exception:
                log.exception("a requested target check failed; the next request retries")

    def set_target(self, config: TargetConfig, *, moving: Sequence[str] = ()) -> None:
        """Use config as the target's settings. moving names the changed settings that decide
        where the target's jobs and their files are; while the target has queued, submitted or
        running jobs such a change is refused, because the workbench would lose track of them.
        The check and the change hold the manager lock together, so no job is submitted to
        the target in between."""
        with self._locked():
            if moving:
                open_jobs = self.storage.job_count(target=config.name,
                                                   states=list(OPEN_STATES))
                orphans = sum(1 for target, _, _ in self._orphans.values()
                              if target == config.name)
                if open_jobs or orphans:
                    raise InvalidOperation(
                        f"target {config.name} has {open_jobs + orphans} queued or running "
                        f"job(s), and a change of {', '.join(moving)} would lose track of "
                        "where their files and results are; let them finish or cancel them, "
                        "then change it")
            self.targets[config.name] = config

    def add_target(self, config: TargetConfig, executor: Executor) -> None:
        """Add a target, with the executor that runs its jobs. Refused for a name in use."""
        with self._locked():
            if config.name in self.targets:
                raise InvalidOperation(f"a target named {config.name!r} already exists")
            self.targets[config.name] = config
            self.executors[config.name] = executor
            self._probe_wanted.set()  # the new target is checked at once

    def remove_target(self, name: str) -> None:
        """Remove a target that has no queued, running or orphaned jobs. The check and the
        removal hold the manager lock together, so no job is submitted to it in between."""
        with self._locked():
            if name not in self.targets:
                raise NotFound(f"there is no compute target named {name!r}")
            open_jobs = self.storage.job_count(target=name, states=list(OPEN_STATES))
            orphans = sum(1 for target, _, _ in self._orphans.values() if target == name)
            if open_jobs or orphans:
                raise InvalidOperation(
                    f"target {name} has {open_jobs + orphans} queued or running job(s); cancel "
                    "them or let them finish first")
            self.targets.pop(name, None)
            self.executors.pop(name, None)
            for table in (self._unavailable, self._checked, self._probes):
                table.pop(name, None)

    # Submissions and edits ------------------------------------------------------------------

    def submit(self, request: SubmissionRequest) -> list[JobView]:
        with self._locked():
            if request.target not in self.targets:
                raise InvalidOperation(f"there is no compute target named {request.target!r}; "
                                       f"the configured targets are "
                                       f"{', '.join(sorted(self.targets))}")
            if not request.molecules:
                raise InvalidOperation("a submission needs at least one molecule")
            preparing = [item.prepare is not None for item in request.molecules]
            if any(preparing) and (not all(preparing) or request.calculation is not None
                                   or request.script is not None):
                raise InvalidOperation("a preparation submission holds only preparation jobs")
            periodic = [item.periodic is not None for item in request.molecules]
            if any(periodic) and (not all(periodic) or request.calculation is not None
                                  or request.script is not None):
                raise InvalidOperation("a periodic submission holds only periodic jobs")
            if not any(preparing) and not any(periodic) and (
                    request.calculation is None) == (request.script is None):
                raise InvalidOperation("a submission holds either a calculation or a script")
            qmmm = [item.qmmm is not None for item in request.molecules]
            if any(qmmm) and (not all(qmmm) or request.calculation is None):
                raise InvalidOperation("a QM/MM submission holds only QM/MM jobs, each with "
                                       "the quantum region's calculation")
            if any(item.molecule is None and item.qmmm is None and item.prepare is None
                   and item.periodic is None for item in request.molecules) \
                    and (request.script is None or len(request.molecules) > 1):
                raise InvalidOperation("only a script submission of one job may have no "
                                       "molecule")
            if request.not_before is not None and request.not_before.utcoffset() is None:
                raise InvalidOperation("a start time must carry a time zone")
            project = self.storage.project(request.project_id)
            depends_on = self._expand_dependencies(request.project_id, request.after)
            submission_reasons, skipped = request.submission_reasons, None
            if request.script is not None:
                rules = self.script_rules()
                if rules.off_reason is not None:
                    raise StateConflict(rules.off_reason, "script_jobs_off")
                submission_reasons = tuple(dict.fromkeys((*submission_reasons, *script_reasons(
                    request.route, request.actor, rules.limits,
                    agent_approval=rules.agent_approval))))
                if request.actor is not None and not rules.agent_approval:
                    skipped = "agent_script_approval_off"
            now = self._clock()
            if request.nmr_set is not None and len(request.nmr_set.members) != len(
                    request.molecules):
                raise InvalidOperation("an NMR set names one candidate and conformer per job")
            if request.reaction_set is not None and len(request.reaction_set.members) != len(
                    request.molecules):
                raise InvalidOperation("a reaction set names one role per job")
            if request.equation_of_state is not None and len(
                    request.equation_of_state.members) != len(request.molecules):
                raise InvalidOperation("an equation of state names one volume per job")
            if request.elastic_constants is not None and len(
                    request.elastic_constants.members) != len(request.molecules):
                raise InvalidOperation("a set of elastic constants names one strain per job")
            grouped = (request.set_name is not None or len(request.molecules) > 1
                       or request.nmr_set is not None or request.reaction_set is not None)
            set_id = new_id() if grouped else None
            submission_id = new_id()
            specs = [JobSpec(job_id=new_id(), project_id=request.project_id, set_id=set_id,
                             name=item.name, created_at=now, molecule=item.molecule,
                             calculation=item.calculation or request.calculation,
                             script=request.script, qmmm=item.qmmm, prepare=item.prepare,
                             periodic=item.periodic, target=request.target,
                             route=request.route, actor=request.actor, depends_on=depends_on,
                             not_before=request.not_before, priority=request.priority,
                             position=now.timestamp() + index / 1000,
                             approval_reasons=request.approval_reasons + item.approval_reasons,
                             submission_id=submission_id,
                             submission_reasons=submission_reasons,
                             rerun_of=request.rerun_of, edit=item.edit,
                             # Recorded only for a job that starts without any approval.
                             approval_skipped=(skipped if not (
                                 submission_reasons or request.approval_reasons
                                 or item.approval_reasons) else None),
                             unvalidated=(custom_script_capabilities()
                                          if request.script is not None
                                          else qmmm_capabilities(request.calculation, item.qmmm)
                                          if item.qmmm is not None
                                          else preparation_capabilities()
                                          if item.prepare is not None
                                          else periodic_capabilities(item.periodic)
                                          if item.periodic is not None
                                          else unvalidated_capabilities(
                                              item.calculation or request.calculation,
                                              item.molecule.elements,
                                              (item.molecule.charge,),
                                              (len(item.molecule.elements),))))
                     for index, item in enumerate(request.molecules)]
            job_set = None
            if set_id is not None:
                nmr = None
                if request.nmr_set is not None:
                    nmr = request.nmr_set.model_copy(update={"members": tuple(
                        m.model_copy(update={"job_id": s.job_id})
                        for m, s in zip(request.nmr_set.members, specs, strict=True))})
                reaction = None
                if request.reaction_set is not None:
                    reaction = request.reaction_set.model_copy(update={"members": tuple(
                        m.model_copy(update={"job_id": s.job_id})
                        for m, s in zip(request.reaction_set.members, specs, strict=True))})
                eos = None
                if request.equation_of_state is not None:
                    eos = request.equation_of_state.model_copy(update={"members": tuple(
                        m.model_copy(update={"job_id": s.job_id})
                        for m, s in zip(request.equation_of_state.members, specs, strict=True))})
                elastic = None
                if request.elastic_constants is not None:
                    elastic = request.elastic_constants.model_copy(update={"members": tuple(
                        m.model_copy(update={"job_id": s.job_id})
                        for m, s in zip(request.elastic_constants.members, specs, strict=True))})
                kind = ("nmr" if nmr is not None else "reaction" if reaction
                        else "equation-of-state" if eos
                        else "elastic-constants" if elastic
                        else "magnetic-orders" if _compares_orders(specs) else "plain")
                job_set = JobSetRecord(set_id=set_id, project_id=request.project_id,
                                       name=request.set_name or specs[0].name, created_at=now,
                                       route=request.route, actor=request.actor,
                                       job_ids=tuple(s.job_id for s in specs),
                                       kind=kind, nmr=nmr, reaction=reaction,
                                       equation_of_state=eos, elastic_constants=elastic)
            statuses = self.storage.create_jobs(specs, job_set, request.script_inputs)
            for spec, status in zip(specs, statuses, strict=True):
                self._emit(spec, status)
            held = [s for s, st in zip(specs, statuses, strict=True) if st.approval == "pending"]
            if held:
                reasons = held_reasons(held)
                every = len(held) == len(specs)
                count = f"{len(held)} job(s)" if every else f"{len(held)} of the {len(specs)} jobs"
                verb = "waits" if not every and len(held) == 1 else "wait"
                others = ("" if every else " The other jobs of the submission need no approval "
                                           "and start as usual.")
                self._notice(Notice(
                    "approval_needed", "Jobs wait for your approval",
                    f"{count} submitted from {ROUTE_WORDS[request.route]} in project "
                    f"{project.record.name} {verb} for your approval: {'; '.join(reasons)}."
                    + others,
                    request.project_id, tuple(s.job_id for s in held), set_id,
                    names=tuple(s.name for s in held)))
            views = [self._view(s, st) for s, st in zip(specs, statuses, strict=True)]
            self._ensure_reference(request)
            return views

    def _ensure_reference(self, request: SubmissionRequest) -> None:
        """Submit the TMS reference job an NMR submission needs, unless one at its level is
        finished or pending. A failure here never refuses the researcher's own jobs; the shifts
        view says that the reference is missing and offers to submit it again."""
        if request.calculation is None or request.calculation.nmr is None:
            return
        try:
            self.ensure_reference(request)
        except Exception as exc:  # noqa: BLE001  (logged; the submission itself stands)
            log.warning("the TMS reference job for an NMR submission could not be submitted: "
                        "%s: %s", type(exc).__name__, exc)

    def ensure_reference(self, request: SubmissionRequest, *, force: bool = False) -> str | None:
        """The job ID of the TMS reference at the level of the request's calculation, submitted
        when none is finished or pending, or always with force (jobs/references.py)."""
        from .references import REFERENCE_FOLDER_NAME, ensure_tms_reference

        def folder() -> Path:
            if self.reference_folder is not None:
                return self.reference_folder()
            from ..service.home import default_projects_root

            return default_projects_root() / REFERENCE_FOLDER_NAME

        return ensure_tms_reference(self, request, folder, force=force)

    def _expand_dependencies(self, project_id: str, after: Sequence[str]) -> tuple[str, ...]:
        ids: list[str] = []
        for ref in after:
            try:
                spec = self.storage.spec(ref)
            except NotFound:
                spec = None
            if spec is None:
                try:
                    job_set = self.storage.job_set(ref)
                except NotFound:
                    raise InvalidOperation(f"{ref} is neither a job nor a job set") from None
                if job_set.project_id != project_id:
                    raise InvalidOperation(f"job set {ref} belongs to another project; "
                                           "dependencies must be in the same project")
                ids.extend(job_set.job_ids)
                continue
            if spec.project_id != project_id:
                raise InvalidOperation(f"job {ref} belongs to another project; dependencies "
                                       "must be in the same project")
            ids.append(ref)
        return tuple(dict.fromkeys(ids))

    def _require_queued(self, job_id: str, what: str) -> tuple[JobSpec, JobStatus]:
        spec, status = self.storage.spec(job_id), self.storage.status(job_id)
        if status.state != JobState.QUEUED or status.cancel_requested:
            raise InvalidOperation(f"only a queued job can {what}; job {job_id} is "
                                   f"{status.state}")
        return spec, status

    def _held_for_begin(self, status: JobStatus) -> bool:
        """True for a job handed to a target that owns delayed starts whose begin time is still
        ahead, so the target has not started it."""
        return (status.state == JobState.SUBMITTED and not status.cancel_requested
                and status.begin_at is not None and status.begin_at > self._clock())

    def _require_editable(self, job_id: str, what: str) -> tuple[JobSpec, JobStatus]:
        """A queued job, or one its target holds for a delayed start that has not begun."""
        spec, status = self.storage.spec(job_id), self.storage.status(job_id)
        if status.state == JobState.QUEUED and not status.cancel_requested:
            return spec, status
        if self._held_for_begin(status):
            return spec, status
        raise InvalidOperation(f"only a queued job, or one that its target holds for a delayed "
                               f"start that has not begun, can {what}; job {job_id} is "
                               f"{status.state}")

    def _recheck(self, job_id: str, what: str, before: JobStatus) -> tuple[JobSpec, JobStatus]:
        """Check, after a call to the target, that the job is still in the state the edit was
        planned for."""
        spec, status = self._require_editable(job_id, what)
        if status.state != before.state:
            raise InvalidOperation(f"job {job_id} was handed to its target while it was being "
                                   "changed; try the change again")
        return spec, status

    def _edit_on_target(self, spec: JobSpec, status: JobStatus, what: str, call,
                        actor: str | None = None) -> None:
        """Apply an edit to a job its target holds for a delayed start. Runs outside the lock,
        because the call can take seconds. A request with an actor label goes only over the
        researcher's interactive login: while that login is closed it is refused, never sent
        over an automation host."""
        executor = self.executors.get(spec.target)
        if executor is None:
            raise InvalidOperation(f"no executor is set up for target {spec.target}, so job "
                                   f"{spec.job_id} cannot {what}")
        hold = _request_hold(executor, actor)
        if hold is not None:
            raise InvalidOperation(f"job {spec.job_id} cannot {what} now: {hold}")
        try:
            call(executor, Submission(job_id=spec.job_id, handle=status.handle,
                                         remote_folder=status.remote_folder))
        except EditUnsupported as exc:
            raise InvalidOperation(f"job {spec.job_id} has already been handed to target "
                                   f"{spec.target}, and {exc}") from None
        except EngineUnavailable as exc:
            raise InvalidOperation(f"job {spec.job_id} cannot {what} now, because target "
                                   f"{spec.target} cannot be reached ({exc}); try again once it "
                                   "is connected") from None

    def cancel(self, job_id: str, *, route: Route, actor: str | None = None) -> JobView:
        with self._locked():
            status = self.storage.status(job_id)
            if status.state == JobState.CANCELLED:
                return self.view(job_id)
            if status.terminal:
                raise InvalidOperation(f"job {job_id} has already ended ({status.state}); "
                                       "there is nothing to cancel")
            if not status.cancel_requested:
                self._record(job_id, "cancel_requested", route=route, actor=actor)
        self._carry_out_cancel(job_id, copy_output=False)
        return self.view(job_id)

    def cancel_set(self, set_id: str, *, route: Route, actor: str | None = None
                   ) -> list[JobView]:
        for job_id in self.storage.job_set(set_id).job_ids:
            if not self.storage.status(job_id).terminal:
                try:
                    self.cancel(job_id, route=route, actor=actor)
                except InvalidOperation:
                    pass  # the job ended between the check and the cancel
        return [self.view(job_id) for job_id in self.storage.job_set(set_id).job_ids]

    def _carry_out_cancel(self, job_id: str, copy_output: bool = True) -> None:
        """Stop the job on its target, then record the cancel. A job that the target reports as
        ended or gone is settled: from its result when it finished before the cancel was asked
        for, and as cancelled otherwise. Copying an ended job's output can take minutes, so a
        request thread (copy_output=False) leaves that to the scheduler's next pass. When the
        target, or this job's route to it, cannot be reached, the recorded cancel request stays
        and a later pass tries again."""
        with self._locked():
            spec, status = self.storage.spec(job_id), self.storage.status(job_id)
            if status.terminal:
                return
            if status.state == JobState.QUEUED and not status.submit_started:
                self._record(job_id, "state", data={"state": "cancelled"})
                return
        executor = self.executors.get(spec.target)
        state = None
        hold = _request_hold(executor, status.cancel_requested_by)
        if hold is not None:
            # The cancel came with an actor label: it waits for the researcher's login and is
            # never sent over an automation host. A later pass tries again.
            self._log_cancel_wait(job_id, f"waits for an interactive login: {hold}")
            return
        try:
            if status.handle:
                submission = Submission(job_id=job_id, handle=status.handle,
                                        remote_folder=status.remote_folder)
            else:
                submission = executor.find_submission(job_id) if executor else None
            if submission is not None and executor is not None:
                state = executor.status(submission)
                if state == ExecutionState.UNKNOWN:
                    detail = executor.last_error or f"target {spec.target} cannot be reached"
                    if executor.last_error_scope == "job":
                        raise NeedsInteractiveLogin(detail)
                    raise EngineUnavailable(detail)
                if state in (ExecutionState.COMPLETED, ExecutionState.FAILED):
                    # The job ended before the cancel reached it; its output is copied first.
                    if not copy_output or not self._copy_output(spec, submission, executor,
                                                                state):
                        return
                # Cancelling a submission that has already ended succeeds (Executor.cancel).
                executor.cancel(submission, actor=status.cancel_requested_by)
        except NeedsInteractiveLogin as exc:
            # Only this job's route to the target is closed; the target stays available.
            with self._locked():
                self._set_job_unknown(spec, str(exc))
            self._log_cancel_wait(job_id, f"waits for an interactive login: {exc}")
            return
        except EngineUnavailable as exc:
            with self._locked():
                self._mark_unavailable(spec.target, str(exc))
            self._log_cancel_wait(job_id, f"waits for its target: {exc}")
            return
        with self._locked():
            if self.storage.status(job_id).terminal:
                return
            if state in (ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.GONE):
                self._settle(spec, state, executor.failure(submission))
            else:
                self._record(job_id, "state", data={"state": "cancelled"})

    def _log_cancel_wait(self, job_id: str, reason: str) -> None:
        with self._locked():
            if self._cancel_waits.get(job_id) == reason:
                return
            self._cancel_waits[job_id] = reason
        log.warning("the cancel of job %s %s", job_id, reason)

    def set_priority(self, job_id: str, priority: int, *, route: Route,
                     actor: str | None = None) -> JobView:
        what = "change its priority"
        with self._locked():
            spec, status = self._require_editable(job_id, what)
        if status.state == JobState.SUBMITTED:
            self._edit_on_target(spec, status, what,
                                 lambda executor, sub: executor.set_priority(sub, priority,
                                                                             actor=actor),
                                 actor)
        with self._locked():
            self._recheck(job_id, what, status)
            self._record(job_id, "priority", route=route, actor=actor,
                         data={"priority": priority})
            return self.view(job_id)

    def move(self, job_id: str, *, before: str | None = None, after: str | None = None,
             to: str | None = None, route: Route, actor: str | None = None) -> JobView:
        if sum(x is not None for x in (before, after, to)) != 1:
            raise InvalidOperation("give exactly one of before, after or to")
        what = "move in the queue"
        with self._locked():
            spec, status = self._require_editable(job_id, what)
            queue = [st for s, st in self.storage.jobs(states=[JobState.QUEUED],
                                                       target=spec.target)
                     if s.job_id != job_id and not st.cancel_requested]
            if to == "top":
                priority = max([st.priority for st in queue] + [status.priority])
                same = [st.position for st in queue if st.priority == priority]
                position = min(same, default=status.position + 1) - 1
            elif to == "bottom":
                priority = min([st.priority for st in queue] + [status.priority])
                same = [st.position for st in queue if st.priority == priority]
                position = max(same, default=status.position - 1) + 1
            elif to is not None:
                raise InvalidOperation(f"to must be 'top' or 'bottom', not {to!r}")
            else:
                ref_id = before if before is not None else after
                ref = next((st for st in queue if st.job_id == ref_id), None)
                if ref is None:
                    raise InvalidOperation(f"job {ref_id} is not queued on target {spec.target}")
                priority = ref.priority
                same = sorted(st.position for st in queue if st.priority == priority)
                i = same.index(ref.position)
                if before is not None:
                    neighbour = same[i - 1] if i > 0 else ref.position - 2
                else:
                    neighbour = same[i + 1] if i + 1 < len(same) else ref.position + 2
                position = (ref.position + neighbour) / 2
        if status.state == JobState.SUBMITTED and priority != status.priority:
            # The target orders the jobs it holds by priority only, so a move reaches it as a
            # priority change; the position orders the workbench's own listings.
            self._edit_on_target(spec, status, what,
                                 lambda executor, sub: executor.set_priority(sub, priority,
                                                                             actor=actor),
                                 actor)
        with self._locked():
            self._recheck(job_id, what, status)
            if priority != status.priority:
                self._record(job_id, "priority", route=route, actor=actor,
                             data={"priority": priority})
            self._record(job_id, "position", route=route, actor=actor,
                         data={"position": position})
            return self.view(job_id)

    def reschedule(self, job_id: str, not_before: datetime | None, *, route: Route,
                   actor: str | None = None) -> JobView:
        if not_before is not None and not_before.utcoffset() is None:
            raise InvalidOperation("a start time must carry a time zone")
        what = "be rescheduled"
        with self._locked():
            spec, status = self._require_editable(job_id, what)
        data = {"not_before": not_before.isoformat() if not_before else None}
        if status.state == JobState.SUBMITTED:
            # The target receives the first begin time inside its run windows, as at handover.
            config = self.targets[spec.target]
            begin = delayed_begin(not_before, config.windows(), self._clock(), self._tz)
            self._edit_on_target(spec, status, what,
                                 lambda executor, sub: executor.reschedule(sub, begin,
                                                                           actor=actor),
                                 actor)
            data["begin_at"] = begin.isoformat() if begin else None
        with self._locked():
            self._recheck(job_id, what, status)
            self._record(job_id, "rescheduled", route=route, actor=actor, data=data)
            return self.view(job_id)

    def reschedule_set(self, set_id: str, not_before: datetime | None, *, route: Route,
                       actor: str | None = None) -> list[JobView]:
        """Reschedule every member that is queued or held by its target for a delayed start.
        Members that have started, ended or are being cancelled keep their history. When a
        target cannot take the change for some members, the others are still rescheduled and
        the error names those members."""
        with self._locked():
            members = []
            for job_id in self.storage.job_set(set_id).job_ids:
                status = self.storage.status(job_id)
                if ((status.state == JobState.QUEUED and not status.cancel_requested)
                        or self._held_for_begin(status)):
                    members.append(job_id)
        refused = []
        for job_id in members:
            try:
                self.reschedule(job_id, not_before, route=route, actor=actor)
            except InvalidOperation as exc:
                refused.append(f"{job_id}: {exc}")
        if refused:
            raise InvalidOperation(f"{len(refused)} job(s) of set {set_id} were not "
                                   f"rescheduled: {'; '.join(refused)}")
        with self._locked():
            return [self.view(j) for j in self.storage.job_set(set_id).job_ids]

    def _require_pending_approval(self, job_id: str, what: str) -> None:
        _, status = self._require_queued(job_id, what)
        if status.approval != "pending":
            raise InvalidOperation(f"job {job_id} is not waiting for approval")

    def approve(self, job_id: str, *, route: Route, actor: str | None = None,
                before: Callable[[], None] | None = None) -> JobView:
        """Approve a job that waits for approval. before, when given, runs under the manager's
        lock after the job is found waiting and before the approval is recorded, so a change
        made with the approval (the API's stop_asking_for_agent_scripts) is made only when the
        job can be approved, and a failure of it approves nothing."""
        with self._locked():
            self._require_pending_approval(job_id, "be approved")
            if before is not None:
                before()
            self._record(job_id, "approved", route=route, actor=actor)
            return self.view(job_id)

    def approve_submission(self, submission_id: str, *, route: Route,
                           actor: str | None = None,
                           before: Callable[[], None] | None = None) -> list[JobView]:
        """Approve every job of the submission that still waits for approval, in submission
        order; NotFound when none does. before runs as in approve."""
        with self._locked():
            waiting = self._waiting_for_approval(submission_id)
            if not waiting:
                raise NotFound(f"no job of submission {submission_id} waits for approval")
            if before is not None:
                before()
            for view in waiting:
                self._record(view.spec.job_id, "approved", route=route, actor=actor)
            return [self.view(v.spec.job_id) for v in waiting]

    def _waiting_for_approval(self, submission_id: str) -> list[JobView]:
        """The submission's queued jobs that wait for approval and have no cancel request, in
        submission order: the jobs that approve() and reject() accept."""
        waiting = [v for v in self.views(states=[JobState.QUEUED])
                   if v.spec.submission_id == submission_id and v.status.approval == "pending"
                   and not v.status.cancel_requested]
        return sorted(waiting, key=lambda v: v.spec.position)

    def cancel_waiting(self, submission_id: str, *, route: Route,
                       actor: str | None = None) -> list[JobView]:
        """Cancel the jobs of the submission that still wait for approval, and return them in
        submission order. A job that was approved, is queued after its approval or runs is left
        alone; the check and the cancel hold the manager's lock together, so a job approved in
        the meantime is never cancelled. NotFound when no job carries the submission's ID."""
        with self._locked():
            waiting = self._waiting_for_approval(submission_id)
            if not waiting and not any(v.spec.submission_id == submission_id
                                       for v in self.views()):
                raise NotFound(f"there is no submission {submission_id}")
            for view in waiting:
                # A job that waits for approval has never been handed to its target, so the
                # cancel is recorded at once, as _carry_out_cancel does for a queued job.
                self._record(view.spec.job_id, "cancel_requested", route=route, actor=actor)
                self._record(view.spec.job_id, "state", data={"state": "cancelled"})
            return [self.view(v.spec.job_id) for v in waiting]

    def reject(self, job_id: str, *, route: Route, actor: str | None = None) -> JobView:
        with self._locked():
            self._require_pending_approval(job_id, "be rejected")
            # The rejection alone marks the job for cancelling, so if the next event cannot be
            # written the following pass cancels the job and it never starts.
            self._record(job_id, "rejected", route=route, actor=actor)
            self._record(job_id, "state", data={"state": "cancelled"})
            return self.view(job_id)

    # The scheduler pass -----------------------------------------------------------------------

    def tick(self) -> None:
        """One pass: carry out pending cancels, poll the jobs that are due, start what may start.
        The first pass reconciles every job first if reconcile_at_startup() has not run. A pass
        called while another pass runs returns at once. A full disk stops the pass and is
        reported in storage_problem; the next pass retries."""
        if not self._tick_running.acquire(blocking=False):
            return
        try:
            now = self._clock()
            with self._locked():
                gap = timedelta(seconds=3 * self.tick_seconds + 30)
                if self._last_tick is not None and now - self._last_tick > gap:
                    self._gaps = (self._gaps + [(self._last_tick, now)])[-50:]
                self._last_tick = now
            try:
                if not self.reconciled:
                    self.reconcile_at_startup()
                if self._probe_wanted.is_set():  # no check thread has taken it yet
                    self._probe_wanted.clear()
                    self.probe_targets()
                self._remove_orphans()
                self._cancel_pending()
                self._adopt_unrecorded()
                self._poll(only_due=True)
                self._start_eligible()
            except StorageFull as exc:
                log.error("%s", exc)
                self.storage_problem = str(exc)
            else:
                self.storage_problem = None
        finally:
            self._tick_running.release()

    @staticmethod
    def _each(what: str, items, action) -> None:
        """Apply `action` to each item, so that one job's error does not stop the pass for the
        others. A full disk stops the pass."""
        for item in items:
            try:
                action(item)
            except StorageFull:
                raise
            except Exception:
                log.exception("%s failed for job %s", what, _job_of(item))

    def reconcile_at_startup(self) -> None:
        """Bring every unfinished job up to date before its state is shown as current: adopt a
        container that a crash left unrecorded, carry out pending cancels and poll every job
        that was running. It runs once: a second caller waits for the first and then returns."""
        with self._reconciling:
            if self.reconciled:
                return
            self._reconcile()

    def _reconcile(self) -> None:
        self._adopt_unrecorded()
        self._cancel_pending()
        self._poll(only_due=False)
        with self._locked():
            self.reconciled = True

    def _adopt_unrecorded(self) -> None:
        """Adopt the container of each queued job whose start was begun but not recorded, with
        the allocation its labels name. Each pass does this before it plans, so the scheduler
        counts that container's CPUs and GPU; a crash, or a `docker run` that timed out while
        the daemon still created the container, leaves such a job."""
        with self._locked():
            rows = self.storage.jobs(states=[JobState.QUEUED])
        for spec, status in rows:
            executor = self.executors.get(spec.target)
            if (executor is None or status.state != JobState.QUEUED or not status.submit_started
                    or status.cancel_requested):
                continue
            try:
                found = executor.find_submission(spec.job_id)
            except NeedsInteractiveLogin:
                continue  # this job can be looked for only over the interactive login
            except EngineUnavailable as exc:
                with self._locked():
                    self._mark_unavailable(spec.target, str(exc))
                continue
            if found is not None:
                with self._locked():
                    # Another thread may have changed the job while the target was asked.
                    current = self.storage.status(spec.job_id)
                    if (current.state == JobState.QUEUED and current.submit_started
                            and not current.cancel_requested):
                        self._record(spec.job_id, "state", data=_adopted(found))

    def _cancel_pending(self) -> None:
        with self._locked():
            pending = [s.job_id for s, st in self.storage.jobs(states=OPEN_STATES)
                       if st.cancel_requested]
        self._each("the cancel", pending, self._carry_out_cancel)

    def _remove_orphans(self) -> None:
        """Retry removing the containers of jobs cancelled while they were being created."""
        with self._locked():
            orphans = list(self._orphans.items())
        for job_id, (target, submission, _) in orphans:
            executor = self.executors.get(target)
            try:
                if executor is not None:
                    executor.cancel(submission)
            except EngineUnavailable as exc:
                log.warning("the container of cancelled job %s still waits for removal: %s",
                            job_id, exc)
                continue
            with self._locked():
                self._orphans.pop(job_id, None)

    def _record_forward(self, job_id: str, new: JobState) -> None:
        status = self.storage.status(job_id)
        if not status.terminal and RANK[new] > RANK[status.state]:
            self._record(job_id, "state", data={"state": new.value})

    def _poll(self, *, only_due: bool) -> None:
        now = self._clock()
        due = []
        with self._locked():
            for spec, status in self.storage.jobs(states=list(ACTIVE_STATES)):
                executor = self.executors.get(spec.target)
                if executor is None or status.cancel_requested:
                    continue
                last = self._last_poll.get(spec.job_id)
                interval = self._poll_seconds(spec.target)
                if only_due and last is not None and (now - last).total_seconds() < interval:
                    continue
                self._last_poll[spec.job_id] = now
                due.append((spec, status, executor))
        self._each("polling", due, self._poll_one)

    def _poll_one(self, item: tuple[JobSpec, JobStatus, Executor]) -> None:
        spec, status, executor = item
        submission = Submission(job_id=spec.job_id, handle=status.handle,
                                remote_folder=status.remote_folder)
        try:
            state, detail = executor.status(submission), executor.last_error
            scope = executor.last_error_scope
        except NeedsInteractiveLogin as exc:
            state, detail, scope = ExecutionState.UNKNOWN, str(exc), "job"
        except EngineUnavailable as exc:
            state, detail, scope = ExecutionState.UNKNOWN, str(exc), "target"
        if state == ExecutionState.UNKNOWN:
            # The target, or this job's route to it, cannot be asked. The job keeps its last
            # known state; a dropped connection never fails a job.
            with self._locked():
                if scope == "job":
                    self._set_job_unknown(spec, detail or
                                          f"job {spec.job_id} cannot be checked now")
                else:
                    self._mark_unavailable(spec.target, detail or
                                           f"target {spec.target} cannot be reached")
            return
        confirmed = executor.confirmed_at(submission)
        submitted_at = next((e.at for e in status.history if e.state == JobState.SUBMITTED),
                            None)
        if (state == ExecutionState.GONE and confirmed is not None
                and submitted_at is not None and confirmed < submitted_at):
            # The target's answer predates the submission, so its missing record says nothing.
            return
        with self._locked():
            self._set_problem(spec.target, None)
            if state in (ExecutionState.QUEUED, ExecutionState.RUNNING):
                # A job that stopped keeps its reason until its output is copied and it is
                # settled, which drops the reason with the job's other caches.
                self._set_job_unknown(spec, None)
            moment = confirmed or self._clock()
            previous = self._confirmed.get(spec.job_id)
            # A confirmation time never moves backward.
            self._confirmed[spec.job_id] = max(previous, moment) if previous else moment
        if state == ExecutionState.QUEUED:
            return
        if state == ExecutionState.RUNNING:
            with self._locked():
                self._record_forward(spec.job_id, JobState.RUNNING)
            self._read_progress(spec, executor, submission)
            return
        if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
            if not self._copy_output(spec, submission, executor, state):
                return
        failure = executor.failure(submission)
        with self._locked():
            self._settle(spec, state, failure)

    def _copy_output(self, spec: JobSpec, submission: Submission, executor: Executor,
                     state: ExecutionState) -> bool:
        """Copy a stopped job's output. Returns False when the job must stay unsettled for a
        later pass: always after a transport failure (EngineUnavailable), and after any error
        for a job that completed, because its result is still on the target. A copy that keeps
        failing is reported in the job's view, and the job is never failed for it."""
        try:
            executor.stage_out(submission, self.storage.bundle_dir(spec.job_id))
        except StorageFull:
            raise
        except Exception as exc:
            transport = isinstance(exc, EngineUnavailable)
            if not transport and state != ExecutionState.COMPLETED:
                log.exception("the output of job %s could not be collected", spec.job_id)
                return True
            self._copy_failed(spec, exc)
            return False
        with self._locked():
            self._copy_failures.pop(spec.job_id, None)
        return True

    def _copy_failed(self, spec: JobSpec, exc: Exception) -> None:
        now = self._clock()
        with self._locked():
            attempts, first = self._copy_failures.get(spec.job_id, (0, now))
            attempts += 1
            self._copy_failures[spec.job_id] = (attempts, first)
            self._last_poll.pop(spec.job_id, None)  # the next pass tries again
            text = f"{type(exc).__name__}: {exc}" if not isinstance(
                exc, EngineUnavailable) else str(exc)
            if attempts >= COPY_ATTEMPTS_REPORTED:
                reason = (f"The output of this job has not been copied after {attempts} "
                          f"attempts since {format_local(first, self._tz)} ({text}). The "
                          f"result is kept on target {spec.target}, the workbench keeps "
                          "trying, and the job is not marked as failed for this.")
                self._set_job_unknown(spec, reason)
            elif isinstance(exc, EngineUnavailable) and not isinstance(
                    exc, NeedsInteractiveLogin):
                # The connection dropped; the target is shown as unavailable.
                self._mark_unavailable(spec.target, text)
            else:
                self._set_job_unknown(spec, f"the output of this job could not be copied yet "
                                            f"({text}); the workbench tries again on its next "
                                            "check")
        if attempts == COPY_ATTEMPTS_REPORTED:
            log.error("the output of job %s has not been copied after %d attempts: %s",
                      spec.job_id, attempts, text)
        elif attempts == 1:
            log.warning("the output of job %s could not be copied; retrying: %s",
                        spec.job_id, text)

    def _read_progress(self, spec: JobSpec, executor: Executor, submission: Submission) -> None:
        """Read the progress records the running job added since the last read, outside the
        lock, and announce the latest. A failed read keeps the last progress; it never changes
        the job's state."""
        with self._locked():
            offset = self._progress.get(spec.job_id, (0, None))[0]
        try:
            read = executor.read_progress(submission, self.storage.bundle_dir(spec.job_id),
                                          offset)
        except Exception:
            log.warning("the progress of job %s could not be read", spec.job_id, exc_info=True)
            return
        with self._locked():
            if self.storage.status(spec.job_id).terminal:
                return  # the job ended while its file was read
            trail = ProgressTrail.extend(self._progress.get(spec.job_id, (0, None))[1],
                                         read.records, self._clock())
            self._progress[spec.job_id] = (read.offset, trail)
            if read.records:
                view = self._view(spec, self.storage.status(spec.job_id))
                self._outbox.append(("progress", view))

    def _min_free_mb(self, target: str) -> int:
        config = self.targets.get(target)
        return config.min_free_disk_mb if config is not None else 1024

    def _disk_low(self, spec: JobSpec, paths: dict[str, Path] | None = None) -> bool:
        """Whether the disk of the job's project is below its target's free-space limit. Only
        a local target runs the engine on this disk; a remote job's engine writes on the remote
        host, so its jobs are never held for, or failed with, a full local disk. A scheduler
        pass passes paths (FolderStorage.project_paths()), so the project registry is read once
        per pass rather than once per queued job."""
        config = self.targets.get(spec.target)
        if config is not None and config.kind not in LOCAL_KINDS:
            return False
        try:
            path = (paths[spec.project_id] if paths is not None and spec.project_id in paths
                    else self.storage.project_path(spec.project_id))
            free = self._free_bytes(path)
        except OSError:
            return False
        return free < self._min_free_mb(spec.target) * 2**20

    def _settle(self, spec: JobSpec, state: ExecutionState,
                failure: TargetFailure | None = None) -> None:
        """Record how a stopped job ended. A readable result file means the runner finished,
        and the result's own status is the job's outcome. Without one, the reason the target
        gives (failure, for example a Slurm time limit) comes first."""
        status = self.storage.status(spec.job_id)
        if status.terminal:
            return
        output = self.storage.bundle_dir(spec.job_id) / OUTPUT_DIR
        result_path = output / RESULT_FILE
        if status.cancel_requested or state == ExecutionState.CANCELLED:
            self._settle_cancelled(spec, status, result_path, state)
            return
        if os.path.lexists(result_path) and not self._result_trusted(spec, state):
            message = (f"The script job's runner stopped without finishing (the target reports "
                       f"{state.value}), so the workbench did not accept the result file in "
                       f"{output}, which the script could have written.")
            if failure is not None:
                message += " " + failure.message
            self._fail(spec.job_id, failure.reason if failure else "engine_crashed", message)
            return
        if os.path.lexists(result_path):
            try:
                result = read_job_result(result_path)
                if result.job_id != spec.job_id:
                    raise ValueError("the result names another job")
            except Exception as exc:
                self._fail(spec.job_id, "result_unreadable",
                           f"The result file {result_path} could not be read "
                           f"({type(exc).__name__}: {exc}).")
                return
            # A script result makes no claim about a minimum (core/script_result.py).
            vib = result.vibrations if isinstance(result, Result) else None
            self._record(spec.job_id, "state", data={
                "state": "finished", "outcome": result.status, "result_id": result.result_id,
                "is_minimum": vib.is_minimum if vib else None,
                "imaginary_count": vib.imaginary_count if vib else None})
            return
        if failure is not None:
            self._fail(spec.job_id, failure.reason, failure.message)
            return
        if state == ExecutionState.GONE:
            self._fail(spec.job_id, "container_vanished",
                       "The engine container was removed before it wrote a result, for example "
                       "by docker system prune or a reset of Docker Desktop. Re-run the job.")
        elif self._disk_low(spec):
            self._fail(spec.job_id, "disk_full",
                       "The engine stopped without writing a result while the disk that holds "
                       f"the project had less than {self._min_free_mb(spec.target)} MB free. "
                       "Free some space and re-run the job.")
        else:
            self._fail(spec.job_id, "engine_crashed",
                       f"The engine stopped without writing a result; see "
                       f"{output / 'container.log'}.")

    @staticmethod
    def _result_trusted(spec: JobSpec, state: ExecutionState) -> bool:
        """Whether a result file may be read for a job the target reports in `state`. A
        script job's own code runs beside its runner and can write output/result.json and
        then kill the runner, so its result counts only when the target saw the runner exit 0
        or 2 (COMPLETED), or cannot say how it ended (GONE). A preset job runs only the
        workbench's code, and its result is read whatever the target reports."""
        return spec.script is None or state in (ExecutionState.COMPLETED, ExecutionState.GONE)

    def _settle_cancelled(self, spec: JobSpec, status: JobStatus, result_path: Path,
                          state: ExecutionState) -> None:
        """A job whose cancel was asked for settles from its result when the runner finished
        before the cancel was asked for (the cancel could not reach the target in time), and
        as cancelled otherwise."""
        asked = status.cancel_requested_at
        if (asked is not None and self._result_trusted(spec, state)
                and os.path.lexists(result_path)):
            try:
                result = read_job_result(result_path)
            except Exception:
                result = None
            if (result is not None and result.job_id == spec.job_id
                    and result.provenance.finished_at <= asked):
                self._record(spec.job_id, "state", data={
                    "state": "finished", "outcome": result.status,
                    "result_id": result.result_id})
                return
        self._record(spec.job_id, "state", data={"state": "cancelled"})

    def _probe_targets(self, names: Sequence[str] | None = None, *, fresh: bool = False
                       ) -> dict[str, tuple[tuple[str, ...], bool, str | None]]:
        """Ask the named targets' executors (every target when names is None) whether they can
        start jobs, and which GPUs they have. The calls can take seconds (docker info,
        nvidia-smi), so they run outside the lock. A successful answer is reused for
        PROBE_SECONDS unless fresh is set or a call to the target has failed since."""
        now = self._clock()
        with self._locked():
            targets = {n: c for n, c in self.targets.items() if names is None or n in names}
            unavailable = set(self._unavailable)
            cached = {n: probe for n, (at, probe) in self._probes.items()
                      if not fresh and n not in unavailable
                      and (now - at).total_seconds() < PROBE_SECONDS}
        probes: dict[str, tuple[tuple[str, ...], bool, str | None]] = {}
        for name, config in targets.items():
            if name in cached:
                probes[name] = cached[name]
                continue
            executor = self.executors.get(name)
            if executor is None:
                reason = ("remote executors are not built yet" if config.kind in ("ssh", "slurm")
                          else f"no executor is set up for target {name}")
                probes[name] = ((), False, reason)
                continue
            try:
                if name in unavailable:
                    executor.image_reference()  # whether the target is back
                capacity = executor.capacity()
            except EngineUnavailable as exc:
                probes[name] = ((), False, str(exc))
                with self._locked():
                    self._checked[name] = self._clock()
                continue
            with self._locked():
                self._checked[name] = self._clock()
            found = tuple(capacity.gpu_devices)
            if config.gpu_devices is None:
                devices = found
            else:  # the configured GPUs that the executor can list now
                devices = tuple(d for d in config.gpu_devices if d in found)
            # A target set up for GPUs whose GPUs cannot be listed holds its GPU jobs.
            gpu_runtime = capacity.gpu_runtime or bool(config.gpu_devices)
            probes[name] = (devices, gpu_runtime, None)
            if devices or not gpu_runtime:
                # A GPU target that lists no usable GPU holds its GPU jobs, so it is asked
                # again on the next pass rather than after PROBE_SECONDS.
                with self._locked():
                    self._probes[name] = (now, probes[name])
        return probes

    def probe_targets(self) -> dict[str, str]:
        """Check every target now (a cached answer younger than PROBE_SECONDS counts), record
        which ones cannot be reached, announce each target, and return the unreachable ones
        with the reason. The scheduler thread calls this when request_probe() asked for it;
        its own passes probe only the targets that have a job to start. It can wait seconds on
        an engine, so a request handler never calls it."""
        probes = self._probe_targets()
        with self._locked():
            for name, (_, _, problem) in probes.items():
                # A remote target without an executor shows why it is unavailable.
                if name not in self.executors and self.targets[name].kind not in (
                        "ssh", "slurm"):
                    continue
                if problem is None:
                    self._set_problem(name, None)
                else:
                    self._mark_unavailable(name, problem)
                self._outbox.append(("target", name))  # its check has ended
            return dict(self._unavailable)

    def _target_views(self, rows, probes) -> dict[str, TargetView]:
        views = {}
        for name, config in self.targets.items():
            executor = self.executors.get(name)
            if name in probes:
                devices, gpu_runtime, problem = probes[name]
            else:
                # Not asked in this pass: no job on it can start now. Its last known state
                # stands, so the holds of its waiting jobs name only what they wait for.
                last = self._probes.get(name)
                devices, gpu_runtime = last[1][:2] if last else ((), False)
                problem = self._unavailable.get(name)
            # A job handed to a target that owns delayed starts counts from handover, because
            # the target starts it at its begin time whether or not the workbench is running
            # (docs/decisions.md, "Delayed starts on Slurm").
            active = [(s, st) for s, st in rows
                      if s.target == name and st.state in ACTIVE_STATES]
            orphans = [alloc for target, _, alloc in self._orphans.values() if target == name]
            # A job started with gpu_device "all" (the executor's default) holds every GPU, and
            # so does a GPU job whose device is not known (adopted from an unlabelled container).
            used = [("all" if st.gpu_device is None and job_wants_gpu(
                        s.calculation, s.script, periodic=s.periodic)
                     else st.gpu_device) for s, st in active]
            used += [a.gpu_device for a in orphans]
            # A device takes config.jobs_per_gpu jobs (docs/decisions.md, "Several jobs on one
            # GPU"); with the default of 1 every GPU job holds its device.
            gpu_jobs = Counter(d for d in used if d and d != "all")
            in_use = set(devices if "all" in used else
                         (d for d, n in gpu_jobs.items() if n >= config.jobs_per_gpu))
            if executor is not None and name in probes:
                self._set_problem(name, problem)
            views[name] = TargetView(
                config=config, available=problem is None, unavailable_reason=problem,
                running=len(active) + len(orphans),
                gpus_in_use=frozenset(in_use), gpu_jobs=dict(gpu_jobs), gpu_devices=devices,
                gpu_runtime=gpu_runtime,
                owns_delayed_start=executor.owns_delayed_start if executor else False)
        return views

    def _fail_dependency(self, job_id: str, dep_id: str) -> None:
        try:
            dep_spec, dep = self.storage.spec(dep_id), self.storage.status(dep_id)
            name = f"{dep_spec.name} ({dep_id})"
            if dep.state == JobState.CANCELLED:
                what = "was cancelled"
            elif dep.state == JobState.FINISHED:
                what = "finished with a failed calculation"
            else:
                what = f"failed ({dep.failure.reason})"
        except NotFound:
            name, what = dep_id, "no longer exists"
        self._fail(job_id, "dependency_failed",
                   f"Job {name}, which this job depends on, {what}, so this job did not start.",
                   dependency_id=dep_id)

    def _scripts_off(self) -> str | None:
        """Why script jobs may not start now, or None while they are switched on. A job that
        has started keeps running. Rules that cannot be read hold script jobs, with the
        reason."""
        try:
            return self.script_rules().off_reason
        except Exception as exc:  # noqa: BLE001 - any failure holds scripts rather than start them
            log.exception("the rules for script jobs could not be read")
            return f"Script jobs wait because the workbench could not read their rules ({exc})."

    def _start_eligible(self) -> None:
        now = self._clock()
        with self._locked():
            rows = self.storage.jobs(states=OPEN_STATES)
            queued = [(s, st) for s, st in rows
                      if st.state == JobState.QUEUED and not st.cancel_requested]
        # Why each target cannot take a job now (an agent job while only the automation host is
        # connected). The executor answers from its own state, without a remote call.
        target_holds = {s.job_id: self._start_hold(s) for s, _ in queued}
        # Only a target with a job that could start now is asked about its engine and GPUs.
        # A job that waits for approval, for a later start time (unless its target holds
        # delayed starts itself) or for an interactive login cannot start on this pass, so it
        # does not cause a probe.
        scripts_off = self._scripts_off()
        wanted = sorted({s.target for s, st in queued
                         if st.approval != "pending" and target_holds[s.job_id] is None
                         and (s.script is None or scripts_off is None) and (
                             st.not_before is None or st.not_before <= now
                             or getattr(self.executors.get(s.target), "owns_delayed_start",
                                        False))})
        probes = self._probe_targets(wanted) if wanted else {}
        with self._locked():
            rows = self.storage.jobs(states=OPEN_STATES)
            queued = [(s, st) for s, st in rows
                      if st.state == JobState.QUEUED and not st.cancel_requested]
            dependencies: dict[str, DepState] = {}
            for dep in {d for s, _ in queued for d in s.depends_on}:
                try:
                    dep_status = self.storage.status(dep)
                except NotFound:
                    dependencies[dep] = "failed"
                    continue
                dependencies[dep] = ("succeeded" if dep_status.succeeded
                                     else "failed" if dep_status.terminal else "pending")
            paths = self.storage.project_paths() if queued else {}
            disk_ok: dict[tuple[str, str], bool] = {}  # one free-space check per project
            for s, _ in queued:                          # folder and target on this pass
                key = (s.project_id, s.target)
                if key not in disk_ok:
                    disk_ok[key] = not self._disk_low(s, paths)
            candidates = [Candidate(job_id=s.job_id, target=s.target, priority=st.priority,
                                    position=st.position, created_at=s.created_at,
                                    not_before=st.not_before, depends_on=s.depends_on,
                                    approval=st.approval,
                                    wants_gpu=job_wants_gpu(s.calculation, s.script,
                                                            periodic=s.periodic),
                                    disk_ok=disk_ok[(s.project_id, s.target)],
                                    target_hold=(target_holds[s.job_id] if s.job_id in
                                                 target_holds else self._start_hold(s)),
                                    script_off=scripts_off if s.script is not None else None)
                          for s, st in queued]
            result = plan(now, candidates, self._target_views(rows, probes),
                          dependencies, tz=self._tz)
            self._each("failing a dependant", result.dependency_failures.items(),
                       lambda item: self._fail_dependency(*item))
            before, self._holds = self._holds, dict(result.holds)
            # A job that starts on this pass is announced once, by its submitted event.
            starting = {start.job_id for start in result.starts}
            for s, _ in queued:
                if s.job_id not in starting and (
                        before.get(s.job_id, ()) != self._holds.get(s.job_id, ())):
                    self._announce_holds(s)
            due = {s.job_id: st.not_before for s, st in queued}
            for job_id, holds in result.holds.items():
                if due.get(job_id) is not None and due[job_id] <= now:
                    self._note_waits(job_id, holds)
        self._each("starting a job", result.starts, self._start)

    def _announce_holds(self, spec: JobSpec) -> None:
        """A job's holds are part of its view, so a queued job whose reasons to wait changed is
        announced: the job page then says why it waits, as the job list does."""
        status = self.storage.status(spec.job_id)
        if status.state == JobState.QUEUED:
            self._emit(spec, status)

    def _set_holds(self, spec: JobSpec, holds: tuple[Hold, ...]) -> None:
        changed = self._holds.get(spec.job_id, ()) != holds
        self._holds[spec.job_id] = holds
        if changed:
            self._announce_holds(spec)

    def _note_waits(self, job_id: str, holds) -> None:
        waited = self._waited.setdefault(job_id, {})
        for hold in holds:
            if hold.code != "start_time":
                waited[hold.code] = hold.message

    def _hold_unavailable(self, spec: JobSpec, reason: str) -> None:
        with self._locked():
            self._mark_unavailable(spec.target, reason)
            holds = (Hold("target_unavailable", reason),)
            self._set_holds(spec, holds)
            status = self.storage.status(spec.job_id)
            if status.not_before is not None and status.not_before <= self._clock():
                self._note_waits(spec.job_id, holds)

    def _start_hold(self, spec: JobSpec) -> str | None:
        executor = self.executors.get(spec.target)
        return executor.start_hold(spec.actor) if executor is not None else None

    def _hold_login(self, spec: JobSpec, reason: str) -> None:
        """Hold a job that may start only over the researcher's interactive login, which is
        closed. The target stays available for other jobs."""
        with self._locked():
            holds = (Hold("interactive_login", reason),)
            self._set_holds(spec, holds)
            status = self.storage.status(spec.job_id)
            if status.not_before is not None and status.not_before <= self._clock():
                self._note_waits(spec.job_id, holds)

    def _cpus(self, target: str, executor: Executor) -> int:
        config = self.targets[target]
        if config.cpus_per_job is not None:
            return config.cpus_per_job
        return max(1, executor.capacity().cpus // config.max_concurrent)

    def _late_reason(self, status: JobStatus) -> str | None:
        """Why a job starts more than LATE_GRACE after its start time. The reason names what
        happened at the scheduled time (the service was not running, or no pass ran because the
        computer slept), then the holds the job waited on while the service ran."""
        due = status.not_before
        if due is None or self._clock() - due <= LATE_GRACE:
            return None
        when = format_local(due, self._tz)
        waits = list(self._waited.get(status.job_id, {}).values())
        cause = None
        if self.started_at > due:
            cause = (f"The workbench service was not running at the scheduled time ({when}); "
                     f"it started at {format_local(self.started_at, self._tz)}.")
        else:
            for begin, end in self._gaps:
                if begin <= due <= end:
                    cause = (f"The computer was asleep, or the workbench service was paused, "
                             f"from {format_local(begin, self._tz)} to "
                             f"{format_local(end, self._tz)}, which covers the scheduled time "
                             f"({when}).")
                    break
        if cause is not None:
            return f"{cause} After that, it waited: {'; '.join(waits)}." if waits else cause
        if waits:
            return f"It was scheduled for {when} and then waited: {'; '.join(waits)}."
        return f"It was scheduled for {when} and started at the next scheduler pass."

    def _start(self, start: Start) -> None:
        spec = self.storage.spec(start.job_id)
        executor = self.executors[spec.target]
        try:
            image = executor.image_reference()
            found = (executor.find_submission(spec.job_id)
                     if self.storage.status(spec.job_id).submit_started else None)
            allocation = Allocation(cpus=self._cpus(spec.target, executor),
                                    gpu_device=start.gpu_device,
                                    gpu_memory=self.targets[spec.target].gpu_memory_request())
        except NeedsInteractiveLogin as exc:
            self._hold_login(spec, str(exc))
            return
        except EngineUnavailable as exc:
            self._hold_unavailable(spec, str(exc))
            return
        bundle_dir = self.storage.bundle_dir(spec.job_id)
        with self._locked():
            status = self.storage.status(spec.job_id)
            if status.state != JobState.QUEUED or status.cancel_requested:
                return
            if found is not None:
                self._record(spec.job_id, "state", data=_adopted(found, start.begin_at))
                return
            bundle = JobBundle(job_id=spec.job_id, created_at=self._clock(),
                               molecule=spec.molecule, calculation=spec.calculation,
                               script=spec.script, qmmm=spec.qmmm, prepare=spec.prepare,
                               periodic=spec.periodic, **runs_in(image),
                               target=spec.target,
                               route=spec.route, actor=spec.actor)
            try:
                # A script job's script, inputs and structure files, each input checked
                # against the SHA-256 its job record holds.
                files = bundle.files(self.storage.script_inputs(spec.job_id))
            except ValueError as exc:
                self._fail(spec.job_id, "submission_failed",
                           f"The job could not be started: {exc}")
                return
            bundle_dir.mkdir(parents=True, exist_ok=True)
            # The bundle is rewritten on each attempt so that it names the image or the
            # environment that runs it.
            replace_text(bundle_dir / BUNDLE_FILE, bundle.model_dump_json(indent=2))
            if files:
                write_bundle_files(bundle_dir, files)
                # The container mounts the bundle read-only and only output/ writable, so the
                # folder is made here.
                (bundle_dir / OUTPUT_DIR).mkdir(exist_ok=True)
            # A start that the target refused for a while records its late start only once.
            late = self._late_reason(status) if status.late_start is None else None
            if late is not None:
                self._record(spec.job_id, "late_start", data={
                    "scheduled_for": status.not_before.isoformat(), "reason": late})
            if not status.submit_started:
                self._record(spec.job_id, "submit_started")
        try:
            submission = executor.submit(bundle_dir, allocation=allocation,
                                         begin_at=start.begin_at)
        except SubmissionFailed as exc:
            with self._locked():
                status = self.storage.status(spec.job_id)
                if status.terminal:
                    return
                if status.cancel_requested:  # cancelled while the target refused it
                    self._record(spec.job_id, "state", data={"state": "cancelled"})
                else:
                    self._fail(spec.job_id, "submission_failed",
                               f"The engine could not be started: {exc}")
            return
        except NeedsInteractiveLogin as exc:
            self._hold_login(spec, str(exc))
            return
        except EngineUnavailable as exc:
            self._hold_unavailable(spec, str(exc))
            return
        with self._locked():
            status = self.storage.status(spec.job_id)
            orphan = status.terminal
            if not orphan:
                self._record(spec.job_id, "state", data={
                    "state": "submitted", "handle": submission.handle, "cpus": allocation.cpus,
                    "gpu_device": allocation.gpu_device,
                    "begin_at": start.begin_at.isoformat() if start.begin_at else None,
                    "remote_folder": submission.remote_folder})
                self._confirmed[spec.job_id] = self._clock()
                self._last_poll[spec.job_id] = self._clock()
                self._waited.pop(spec.job_id, None)
        if orphan:
            # The job was cancelled while its container was being created.
            try:
                executor.cancel(submission)
            except EngineUnavailable as exc:
                log.warning("the container of cancelled job %s could not be removed yet: %s",
                            spec.job_id, exc)
                with self._locked():
                    self._orphans[spec.job_id] = (spec.target, submission, allocation)
        elif status.cancel_requested:
            self._carry_out_cancel(spec.job_id)
