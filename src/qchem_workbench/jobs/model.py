"""Job records (spec section 4, data model).

A job is one calculation on one molecule, sent to one compute target. Its JobSpec is written
once to job.json and never changes. Everything that happens to the job afterwards is a JobEvent,
appended to events.jsonl, and the job's JobStatus is folded from those events
(jobs/statemachine.py).
"""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.bundle import check_job_contents
from ..core.calculation import ResolvedCalculation
from ..core.edit_history import EditHistory
from ..core.molecule import Molecule
from ..core.periodic import PeriodicJob
from ..core.prepare import PrepareJob
from ..core.qmmm_job import QmmmJob
from ..core.script import ScriptJob
from ..core.validation_status import (
    UnvalidatedCapability,
    custom_script_capabilities,
    periodic_capabilities,
    preparation_capabilities,
    qmmm_capabilities,
    unvalidated_capabilities,
)

# Who asked for a job or an edit: the credential the request carried decides (Plan 2b).
Route = Literal["cli", "interface"]
# Events also record the workbench's own transitions, such as a job starting or finishing.
EventRoute = Literal["cli", "interface", "service"]
Outcome = Literal["completed", "failed"]
Approval = Literal["not_required", "pending", "approved", "rejected"]


class JobState(StrEnum):
    QUEUED = "queued"  # in the workbench's queue for its target
    SUBMITTED = "submitted"  # handed to the target (container created; Slurm pending in Plan 3)
    RUNNING = "running"
    FINISHED = "finished"  # the runner finished and wrote a readable result; see outcome
    FAILED = "failed"  # the job produced no usable result
    CANCELLED = "cancelled"


TERMINAL_STATES = frozenset({JobState.FINISHED, JobState.FAILED, JobState.CANCELLED})
ACTIVE_STATES = frozenset({JobState.SUBMITTED, JobState.RUNNING})

JobFailureReason = Literal[
    "submission_failed", "engine_crashed", "container_vanished", "result_unreadable",
    "dependency_failed", "disk_full",
    # Plan 3: remote targets. The scheduler's reasons are read from sacct or scontrol.
    "scheduler_time_limit", "scheduler_out_of_memory", "scheduler_node_failure",
    "scheduler_preempted", "scheduler_deadline", "scheduler_failed",
    "remote_record_missing", "remote_process_vanished",
    # A target that runs the cluster's own software (remote/jobscript.py, ENV_EXIT_CODES).
    "environment_module_missing", "environment_missing", "runner_files_damaged",
    "environment_packages_missing", "environment_too_old"]


class JobFailure(BaseModel):
    """Why a job produced no usable result. A calculation that ran and failed is a FINISHED job
    whose outcome is "failed"; its reason is in the result's own failure field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: JobFailureReason
    message: str
    dependency_id: str | None = None


class JobSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    job_id: str
    project_id: str
    set_id: str | None = None
    name: str
    created_at: datetime
    # A calculation job has a molecule and a calculation. A script job has a script and may have
    # a molecule, which its bundle carries as structure files (core/bundle.py).
    molecule: Molecule | None
    calculation: ResolvedCalculation | None
    # Left out of job.json when None, so a calculation job's record keeps its earlier form.
    script: ScriptJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # A QM/MM job's setup, settings and the SHA-256 of its files; its calculation is the
    # quantum region's, and it has no molecule. Left out of job.json when None.
    qmmm: QmmmJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # A protein preparation's request and structure file; such a job has no calculation,
    # script or molecule. Left out of job.json when None.
    prepare: PrepareJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # A periodic job's crystal or slab and its settings; such a job has no calculation, script
    # or molecule. Left out of job.json when None.
    periodic: PeriodicJob | None = Field(default=None, exclude_if=lambda v: v is None)
    target: str
    route: Route
    actor: str | None = None
    depends_on: tuple[str, ...] = ()
    not_before: datetime | None = None
    priority: int = 0
    position: float
    approval_reasons: tuple[str, ...] = ()  # why this job waits: its own molecule and target
    # The submission the job came in with, and why that submission waits as a whole (how many
    # jobs it holds), recorded once per submission on each of its jobs. None and () for jobs
    # recorded before submissions had an ID.
    submission_id: str | None = None
    submission_reasons: tuple[str, ...] = ()
    rerun_of: str | None = None
    # The molecule's history in the 3D editor, when the researcher edited it there. The service
    # adds it to the result's provenance when it serves or exports the result; the job bundle does
    # not carry it (core/edit_history.py).
    edit: EditHistory | None = None
    # Why a script job from an agent did not wait for approval: the researcher turned the
    # approval of agent scripts off (Settings.agent_script_approval). Left out of job.json when
    # None.
    approval_skipped: Literal["agent_script_approval_off"] | None = Field(
        default=None, exclude_if=lambda v: v is None)
    # The capabilities the job uses that validation had not shown correct when it was submitted,
    # each with its note (core/validation_status.py). None for a job recorded before the field
    # existed; unvalidated_notes() works its list out then.
    unvalidated: tuple[UnvalidatedCapability, ...] | None = None

    def unvalidated_notes(self) -> tuple[UnvalidatedCapability, ...]:
        if self.unvalidated is not None:
            return self.unvalidated
        if self.script is not None:
            return custom_script_capabilities()
        if self.qmmm is not None:
            return qmmm_capabilities(self.calculation, self.qmmm)
        if self.prepare is not None:
            return preparation_capabilities()
        if self.periodic is not None:
            return periodic_capabilities(self.periodic)
        return unvalidated_capabilities(self.calculation, self.molecule.elements,
                                        (self.molecule.charge,), (len(self.molecule.elements),))

    @model_validator(mode="after")
    def _aware_times(self) -> "JobSpec":
        for name in ("created_at", "not_before"):
            value = getattr(self, name)
            if value is not None and value.utcoffset() is None:
                raise ValueError(f"{name} must carry a time zone")
        check_job_contents(self.molecule, self.calculation, self.script, self.qmmm,
                           self.prepare, self.periodic)
        return self

    @property
    def kind(self) -> Literal["calculation", "script", "qmmm", "prepare-protein", "periodic"]:
        if self.periodic is not None:
            return "periodic"
        if self.prepare is not None:
            return "prepare-protein"
        if self.qmmm is not None:
            return "qmmm"
        return "script" if self.script is not None else "calculation"


EventKind = Literal["created", "state", "submit_started", "cancel_requested", "priority",
                    "position", "rescheduled", "approved", "rejected", "late_start"]


class JobEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    seq: int = Field(ge=0)
    at: datetime
    kind: EventKind
    route: EventRoute
    actor: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class StateEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: JobState
    at: datetime


class LateStart(BaseModel):
    model_config = ConfigDict(frozen=True)

    scheduled_for: datetime
    reason: str


class JobStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: str
    state: JobState
    history: tuple[StateEntry, ...]
    outcome: Outcome | None = None
    result_id: str | None = None
    # The result's minimum marking, recorded when the job finished: False when the structure is
    # not a minimum (an imaginary frequency or a residual gradient above the thresholds), None
    # when the result has no frequencies. minimum_recorded is False for a job that finished
    # before the marking was recorded with the event; its marking is read from the result.
    is_minimum: bool | None = None
    imaginary_count: int | None = None
    minimum_recorded: bool = False
    failure: JobFailure | None = None
    handle: str | None = None
    cpus: int | None = None
    gpu_device: str | None = None
    # The begin time a target that owns delayed starts received (sbatch --begin).
    begin_at: datetime | None = None
    # The job's folder on a remote host, recorded when the job was handed over; None for a
    # local target and for a job handed over before the folder was recorded.
    remote_folder: str | None = None
    priority: int
    position: float
    not_before: datetime | None
    approval: Approval
    cancel_requested: bool = False
    # When the cancel was asked for (the cancel_requested or rejected event).
    cancel_requested_at: datetime | None = None
    # The actor label of the request that cancelled the job, if it carried one: such a
    # cancel, like any request with an actor label, goes only over the researcher's
    # interactive login, never an automation host.
    cancel_requested_by: str | None = None
    submit_started: bool = False
    late_start: LateStart | None = None
    updated_at: datetime
    last_seq: int

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL_STATES

    @property
    def succeeded(self) -> bool:
        return self.state == JobState.FINISHED and self.outcome == "completed"
