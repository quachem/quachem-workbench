"""Which queued jobs may start now (spec section 3, Scheduling).

plan() is a pure function of the clock, the queued jobs, the targets and the state of each
dependency, so every rule is tested with literal inputs. Each target's queue is ordered by
priority (higher first), then queue position, then creation time. A job held for its own reason
(its start time, a dependency, an approval) does not block a later job that can start.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from typing import Literal, Protocol

from .targets import TargetConfig
from .windows import RunWindow, next_opening, to_local, window_open

HoldCode = Literal["awaiting_approval", "rejected", "dependency", "start_time", "run_window",
                   "target_unavailable", "disk_low", "target_full", "gpu_busy",
                   "gpu_unavailable", "interactive_login", "script_jobs_off"]
DepState = Literal["pending", "succeeded", "failed"]


@dataclass(frozen=True)
class Hold:
    code: HoldCode
    message: str


@dataclass(frozen=True)
class Candidate:
    job_id: str
    target: str
    priority: int
    position: float
    created_at: datetime
    not_before: datetime | None = None
    depends_on: tuple[str, ...] = ()
    approval: str = "not_required"
    wants_gpu: bool = False
    disk_ok: bool = True
    # Why the target cannot take this job now (Executor.start_hold), for example an agent job
    # while only the automation host is connected.
    target_hold: str | None = None
    # Why a script job may not start: script jobs are switched off in Settings or by the
    # policy file. None for a calculation, and for a script while script jobs are on.
    script_off: str | None = None


@dataclass(frozen=True)
class TargetView:
    config: TargetConfig
    available: bool = True
    unavailable_reason: str | None = None
    running: int = 0  # jobs submitted or running on the target
    # GPUs that can take no further job: a job holds every GPU it was started with ("all"),
    # and a device that runs config.jobs_per_gpu jobs is full.
    gpus_in_use: frozenset[str] = field(default_factory=frozenset)
    # The GPU jobs running on each device, for a target whose jobs_per_gpu is above 1.
    gpu_jobs: Mapping[str, int] = field(default_factory=dict)
    gpu_devices: tuple[str, ...] = ()
    # True when the target is set up to give jobs a GPU. A GPU job then waits while
    # gpu_devices is empty (the GPUs could not be listed) and never starts on the CPU.
    gpu_runtime: bool = False
    owns_delayed_start: bool = False


@dataclass(frozen=True)
class Start:
    job_id: str
    target: str
    gpu_device: str | None
    begin_at: datetime | None  # set only for a target that owns delayed starts


@dataclass(frozen=True)
class Plan:
    starts: tuple[Start, ...]
    holds: Mapping[str, tuple[Hold, ...]]
    dependency_failures: Mapping[str, str]  # job id -> the dependency that failed


class Queued(Protocol):
    priority: int
    position: float
    created_at: datetime
    job_id: str


def queue_key(job: Queued) -> tuple:
    """The order in which the scheduler takes a target's queued jobs: higher priority first,
    then lower position, then earlier creation, then job ID. Listings in queue order sort by
    this same key."""
    return (-job.priority, job.position, job.created_at, job.job_id)


def format_local(moment: datetime, tz: tzinfo | None = None) -> str:
    return to_local(moment, tz).strftime("%Y-%m-%d %H:%M") + " local time"


def delayed_begin(not_before: datetime | None, windows: Sequence[RunWindow], now: datetime,
                  tz: tzinfo | None = None) -> datetime | None:
    """The begin time to give a target that owns delayed starts: the first instant at or after
    both now and not_before at which a run window is open. None means the job may begin now.
    Slurm can still start a job later than this when the cluster is busy, so run windows gate
    the earliest start only (docs/decisions.md, "Delayed starts on Slurm")."""
    moment = max(now, not_before) if not_before is not None else now
    if not window_open(windows, moment, tz):
        moment = next_opening(windows, moment, tz) or moment
    return moment if moment > now else None


def _own_holds(c: Candidate, view: TargetView, now: datetime, is_open: bool,
               dependencies: Mapping[str, DepState], tz: tzinfo | None
               ) -> tuple[list[Hold], datetime | None]:
    config = view.config
    holds: list[Hold] = []
    if c.approval == "pending":
        holds.append(Hold("awaiting_approval",
                          "waiting for the researcher's approval in the workbench window"))
    elif c.approval not in ("approved", "not_required"):
        holds.append(Hold("rejected", "the researcher rejected this job; it is being "
                                      "cancelled"))
    pending = [d for d in c.depends_on if dependencies.get(d) != "succeeded"]
    if pending:
        holds.append(Hold("dependency", f"waiting for {len(pending)} job(s) it depends on to "
                                        f"finish: {', '.join(pending)}"))
    begin_at = None
    if view.owns_delayed_start:
        begin_at = delayed_begin(c.not_before, config.windows(), now, tz)
    else:
        if c.not_before is not None and now < c.not_before:
            holds.append(Hold("start_time",
                              f"scheduled to start at {format_local(c.not_before, tz)}"))
        if not is_open:
            opening = next_opening(config.windows(), now, tz)
            when = f"; the next window opens at {format_local(opening, tz)}" if opening else ""
            holds.append(Hold("run_window", f"outside the run windows of target {config.name} "
                                            f"({', '.join(config.run_windows)}){when}"))
    if c.script_off:
        holds.append(Hold("script_jobs_off", c.script_off))
    if c.target_hold:
        holds.append(Hold("interactive_login", c.target_hold))
    if not view.available:
        holds.append(Hold("target_unavailable",
                          view.unavailable_reason or f"target {config.name} cannot be reached"))
    if not c.disk_ok:
        holds.append(Hold("disk_low", "the disk that holds the project has less than "
                                      f"{config.min_free_disk_mb} MB free"))
    return holds, begin_at


def gpu_slots(view: TargetView) -> list[str]:
    """The free places for GPU jobs on the target, one entry per job that can still start,
    ordered so that new jobs go to the least-loaded GPU first."""
    per_gpu = view.config.jobs_per_gpu
    load = {d: view.gpu_jobs.get(d, 0) for d in view.gpu_devices if d not in view.gpus_in_use}
    slots = []
    while open_ := [d for d in load if load[d] < per_gpu]:
        device = min(open_, key=lambda d: load[d])  # ties go to the first listed GPU
        slots.append(device)
        load[device] += 1
    return slots


def plan(now: datetime, candidates: Sequence[Candidate], targets: Mapping[str, TargetView],
         dependencies: Mapping[str, DepState], tz: tzinfo | None = None) -> Plan:
    starts: list[Start] = []
    holds: dict[str, tuple[Hold, ...]] = {}
    failed: dict[str, str] = {}
    by_target: dict[str, list[Candidate]] = {}
    for c in candidates:
        bad = next((d for d in c.depends_on if dependencies.get(d) == "failed"), None)
        if bad is not None:
            failed[c.job_id] = bad
        else:
            by_target.setdefault(c.target, []).append(c)
    for name, queue in by_target.items():
        queue.sort(key=queue_key)
        view = targets.get(name)
        if view is None:
            for c in queue:
                holds[c.job_id] = (Hold("target_unavailable",
                                        f"no compute target named {name!r} is configured"),)
            continue
        config = view.config
        is_open = window_open(config.windows(), now, tz)
        free = config.max_concurrent - view.running
        free_gpus = gpu_slots(view)
        for c in queue:
            own, begin_at = _own_holds(c, view, now, is_open, dependencies, tz)
            if own:
                holds[c.job_id] = tuple(own)
                continue
            if free <= 0:
                holds[c.job_id] = (Hold("target_full", f"target {name} runs at most "
                                                       f"{config.max_concurrent} job(s) at once, "
                                                       "and that many are running or starting"),)
                continue
            gpu = None
            if c.wants_gpu and not view.gpu_devices and view.gpu_runtime:
                holds[c.job_id] = (Hold("gpu_unavailable", f"target {name} is set up for GPUs, "
                                                           "but it lists no usable GPU now; the "
                                                           "job waits for one and does not run "
                                                           "on the CPU"),)
                continue
            if c.wants_gpu and view.gpu_devices:
                if not free_gpus:
                    holds[c.job_id] = (Hold("gpu_busy", f"every GPU of target {name} is in use "
                                                        f"({', '.join(view.gpu_devices)})"),)
                    continue
                gpu = free_gpus.pop(0)
            starts.append(Start(job_id=c.job_id, target=name, gpu_device=gpu, begin_at=begin_at))
            free -= 1
    return Plan(starts=tuple(starts), holds=holds, dependency_failures=failed)
