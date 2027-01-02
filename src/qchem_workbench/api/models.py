"""Request and response models of the HTTP API. TypeScript types for the interface are
generated from the OpenAPI document built from these (spec section 4, component api), which is
published as docs/api/openapi.json.

The settings models are defined in service/settings.py, and the job, scheduler and target types
in jobs/; this module imports them, so the contract always describes the types the service uses.
"""

import base64
import binascii
import functools
import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    RootModel,
    SecretStr,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.calculation import Device, Task
from ..core.citations import Citation
from ..core.crystal import LatticeParameters
from ..core.gpu_memory import MAX_LIMIT_GB, MIN_LIMIT_GB
from ..core.gth import BASIS_DISPLAY
from ..core.ids import ID_PATTERN
from ..core.isomers import IsomerGroup
from ..core.methods import method_display
from ..core.periodic import PeriodicJob, PeriodicTask
from ..core.periodic_cost import PeriodicCost, periodic_cost
from ..core.periodic_gpu import gpu_mesh, periodic_wants_gpu
from ..core.periodic_result import PeriodicResult, SpaceGroup
from ..core.periodic_sets import PeriodicComparison
from ..core.prepare_result import PreparationResult
from ..core.progress import (
    TRAIL_ENERGIES,
    OptimisationThresholds,
    ProgressRecord,
    ProgressTrail,
    Stage,
    periodic_stages,
    planned_stages,
    summary,
)
from ..core.protein import ProteinSystem
from ..core.qmmm import QmmmSetup
from ..core.qmmm_compare import QmmmComparison
from ..core.qmmm_result import QmmmResult
from ..core.result import Failure, FailureReason, Result, Thermochemistry
from ..core.script import FILE_NAME, INPUTS_MAX_BYTES, INPUTS_MAX_FILES, ScriptInput, ScriptJob
from ..core.script_result import TRUST_LABEL, ScriptFailureReason, ScriptResult, read_job_result
from ..core.setting import ResolvedSetting
from ..core.spectrum import DEFAULT_FWHM_EV
from ..core.spectrum_files import uv_vis_description
from ..core.validation_status import UnvalidatedCapability
from ..jobs.approval import ApprovalLimits as ApprovalLimits  # re-exported for the contract tests
from ..jobs.manager import Confirmation, JobView
from ..jobs.model import Approval, JobFailure, JobState, LateStart, Outcome, Route, StateEntry
from ..jobs.scheduler import HoldCode
from ..jobs.targets import (
    HOST_PATTERN,
    LOCAL_IMAGE_PATTERN,
    TARGET_NAME_PATTERN,
    USERNAME_PATTERN,
    RemoteConfig,
    TargetConfig,
)
from ..remote.portals import origin_of
from ..remote.proposal import ClusterSettings
from ..service.policy import AgentApprovalState, ScriptJobsState
from ..service.settings import NotificationSettings
from ..service.settings import Settings as Settings  # re-exported for the contract tests
from ..storage.annotations import (
    AXIS_DESCRIPTION,
    FWHM_EV_DESCRIPTION,
    FWHM_EV_LIMITS,
    SHIFT_EV_DESCRIPTION,
    SHIFT_EV_LIMITS,
    check_fwhm_ev,
    check_shift_ev,
)
from ..storage.annotations import Band as UvVisBand
from ..storage.annotations import Peak as IrPeak
from ..storage.base import NotFound
from ..storage.folders import FolderStorage
from ..storage.layout import BUNDLE_DIR, job_dir
from ..storage.records import ProjectInfo

# Request size limits (docs/decisions.md, "The HTTP API contract and its request size limits").
# The service refuses a request body above MAX_BODY_BYTES with 413 before it reads the fields;
# the field limits below then bound each part of a body that fits.
MAX_BODY_BYTES = 16 * 1024 * 1024
MAX_INPUT_CHARS = 1_000_000
MAX_FILES = 1000
MAX_FILE_CHARS = 1_000_000
MAX_FILE_PATH_CHARS = 1024
MAX_ID_CHARS = 64
MAX_JOB_ID_FILTER = 100  # job IDs in one GET /jobs?job_id=...
MAX_DEPENDENCIES = 1000
MAX_NAME_CHARS = 200
MAX_PATH_CHARS = 4096
MAX_TARGET_NAME_CHARS = 64
MAX_IMAGE_CHARS = 512
MAX_TARGET_LIST_ITEMS = 64
MAX_WINDOW_CHARS = 100
MAX_ACTOR_CHARS = 100
MAX_PRIORITY = 1_000_000
MAX_PASSWORD_CHARS = 1024

# ---------------------------------------------------------------------------------------------
# Shared field types
# ---------------------------------------------------------------------------------------------

# A relative file path: plain names of 1 to 255 characters joined by "/". A plain name has no
# "/", "\" or ":" (so no drive letter or absolute path) and no control characters, and is
# neither "." nor "..". The first two alternatives of a name exclude "." and ".."; the third
# allows names such as "..x".
_NAME_CHAR = r"[^/\\:\x00-\x1f\x7f]"
_NAME_START = r"[^./\\:\x00-\x1f\x7f]"
_PLAIN_NAME = (rf"(?:{_NAME_START}{_NAME_CHAR}{{0,254}}|\.{_NAME_START}{_NAME_CHAR}{{0,253}}"
               rf"|\.\.{_NAME_CHAR}{{1,253}})")
RELATIVE_PATH_PATTERN = rf"^{_PLAIN_NAME}(?:/{_PLAIN_NAME})*$"


def _relative_path(path: str) -> str:
    if len(path) > MAX_FILE_PATH_CHARS or re.fullmatch(RELATIVE_PATH_PATTERN, path) is None:
        raise ValueError(f"{path!r} is not a relative file path; name each XYZ file as the job "
                         "input's xyz_file does, as names joined by '/', without '.' or '..', "
                         "an empty part, a leading '/', a drive letter, a ':' or a backslash")
    return path


RelativeFilePath = Annotated[str, AfterValidator(_relative_path)]
FileText = Annotated[str, Field(max_length=MAX_FILE_CHARS)]
# The schema is written out so that propertyNames carries the path pattern; pydantic would put a
# key pattern under patternProperties, which does not refuse other names.
XyzFiles = Annotated[dict[RelativeFilePath, FileText], WithJsonSchema({
    "type": "object", "maxProperties": MAX_FILES,
    "propertyNames": {"type": "string", "minLength": 1, "maxLength": MAX_FILE_PATH_CHARS,
                      "pattern": RELATIVE_PATH_PATTERN},
    "additionalProperties": {"type": "string", "maxLength": MAX_FILE_CHARS},
    "description": "The XYZ files the job input names, each keyed by the relative path its "
                   "xyz_file gives, such as geoms/water.xyz: names of at most 255 characters "
                   "joined by '/', without '.' or '..', an empty part, a leading '/', a drive "
                   "letter, a ':' or a backslash."})]
# A script job's script and input files in a request body: at most 21 (the script and 20
# inputs), each keyed by its plain file name and sent as base64 text, which the service decodes
# once when it reads the body. The longest value is the base64 text of the 10 MiB of inputs.
MAX_SCRIPT_FILES = INPUTS_MAX_FILES + 1
MAX_BASE64_CHARS = 4 * math.ceil(INPUTS_MAX_BYTES / 3)


def _decode_base64(value: Any) -> Any:
    """A base64 text decoded to its bytes. Anything that is not base64 is refused, whitespace
    and missing padding included, so each value has exactly one reading."""
    if not isinstance(value, str):
        return value  # pydantic's bytes check then refuses it
    if len(value) > MAX_BASE64_CHARS:
        raise ValueError(f"a script file is at most {MAX_BASE64_CHARS} characters of base64 "
                         "text")
    try:
        return base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error) as exc:
        raise ValueError(f"a script file must be sent as base64 text ({exc})") from None


def _script_file_name(name: str) -> str:
    if FILE_NAME.fullmatch(name) is None:
        raise ValueError(f"{name!r} is not a script or input file name; a name is 1 to 100 "
                         "letters, digits, '.', '_' or '-', starting with a letter or digit, "
                         "without a folder")
    return name


Base64File = Annotated[bytes, BeforeValidator(_decode_base64),
                       PlainSerializer(lambda data: base64.b64encode(data).decode("ascii"),
                                       return_type=str, when_used="json")]
ScriptFileName = Annotated[str, AfterValidator(_script_file_name)]
ScriptFiles = Annotated[dict[ScriptFileName, Base64File], WithJsonSchema({
    "type": "object", "maxProperties": MAX_SCRIPT_FILES,
    "propertyNames": {"type": "string", "pattern": FILE_NAME.pattern},
    "additionalProperties": {"type": "string", "contentEncoding": "base64",
                             "maxLength": MAX_BASE64_CHARS},
    "description": "A script job's script and input files, each keyed by the file name the "
                   "[script] table gives (file and inputs) and sent as base64 text: at most "
                   "21 files, the script up to 256 KiB and the inputs up to 10 MiB together. "
                   "Names are 1 to 100 letters, digits, '.', '_' or '-', starting with a "
                   "letter or digit."})]
# Job and job-set IDs in a request body follow the same rule as IDs in a path (core/ids.py).
Id = Annotated[str, Field(min_length=1, max_length=MAX_ID_CHARS, pattern=ID_PATTERN)]
Priority = Annotated[int, Field(ge=-MAX_PRIORITY, le=MAX_PRIORITY)]


ErrorReason = Literal["not_ready", "settings_unusable", "keyring_unavailable",
                      "engine_unavailable", "storage_full", "editor_sessions_full",
                      "agent_script_approval_forced_by_policy", "script_jobs_off",
                      "script_jobs_off_by_policy"]


class ErrorOut(BaseModel):
    """Every error response: 400 bad request headers, 401 no credential, 403 refused, 404 not
    found, 409 not possible in the current state, 413 body too large, 422 invalid input or
    setting, 500 the service failed (the message names a stored file at fault), 503 service not
    ready, settings unusable or engine unavailable, 507 storage full. A 503 or 507 also carries
    reason, so a client can tell its causes apart without reading the message, and so does a
    409 that a setting or the administrator's policy file causes."""

    detail: str
    reason: ErrorReason | None = Field(default=None, description=(
        "Why a 503 or 507 happened: not_ready (the service is starting), settings_unusable "
        "(settings.json cannot be used), keyring_unavailable (the system keyring cannot store "
        "or read the SMTP password), engine_unavailable (a target's engine cannot be reached), "
        "storage_full (a disk is full), editor_sessions_full (every editor session slot holds a "
        "session used in the last 30 minutes). Why a 409 happened: "
        "agent_script_approval_forced_by_policy (the administrator's policy file requires the "
        "approval of scripts that agents submit), script_jobs_off (a script job was submitted "
        "while script jobs are switched off in Settings or by the policy file), "
        "script_jobs_off_by_policy (the policy file switches script jobs off, so they cannot be "
        "switched on). Absent on other errors."))


# ---------------------------------------------------------------------------------------------
# Jobs, projects and sets
# ---------------------------------------------------------------------------------------------

class HoldOut(BaseModel):
    code: HoldCode
    message: str


class ProgressOut(BaseModel):
    """The latest progress a running job reported (core/progress.py): the stage it is in and,
    during a geometry optimisation, the step it reached and how that step went."""

    stage: Stage = Field(description=(
        "scf: the SCF on the starting structure. optimisation: the geometry optimisation; "
        "without a step, its first SCF and gradient are under way. final_scf: the SCF on the "
        "optimised structure. hessian: the Hessian of a frequency calculation. ir_intensities: "
        "the dipole derivatives that give the IR intensities. excited_states: the UV-Vis "
        "step's SCF and excited states. script: a script job's script is running. ts_hessian: "
        "the Hessian at a transition-state guess. ts_search: the transition-state search, with "
        "steps like an optimisation. irc: the reaction path from the saddle point in both "
        "directions. irc_ends: the optimisations of the path's two ends. scan: a relaxed "
        "scan. relaxation: the relaxation of a crystal or slab, with steps like an "
        "optimisation. bands: its band structure. band_gap_step: its hybrid single point."))
    step: int | None = Field(description=(
        "The optimisation step reached, counting each energy and gradient evaluation from 1 for "
        "the starting structure; null outside the optimisation."))
    energy_hartree: float | None = Field(description="The SCF energy at this step's structure.")
    energy_change_hartree: float | None = Field(description=(
        "This step's energy minus the previous step's; negative when it went down. Null for "
        "the first step."))
    max_gradient_hartree_per_bohr: float | None = Field(description=(
        "The largest per-atom gradient norm, as the optimiser's convergence test takes it."))
    rms_gradient_hartree_per_bohr: float | None = Field(description=(
        "The root mean square of the per-atom gradient norms."))
    thresholds: OptimisationThresholds | None = Field(description=(
        "The optimiser's convergence thresholds; null outside the optimisation."))
    message: str | None = Field(default=None, description=(
        "The latest message a script job's script sent through qcw_script.progress (at most "
        "one every five seconds, cut to 200 characters); null for a preset job."))
    at: datetime = Field(description="When the engine reported this progress (UTC).")
    summary: str = Field(description=(
        "The progress as one plain line, for example 'optimisation step 12: energy "
        "-154.0731 hartree, down 2.1e-5; max gradient 3.4e-4'."))
    stage_index: int | None = Field(description=(
        "Which of the job's stages this is, counting from 1, in the order the engine runs "
        "them; null for a stage the job does not plan. The engine reports no fraction of a "
        "stage, so the stage, the step and the elapsed times are the whole of the progress."))
    stage_count: int = Field(description=(
        "How many stages the job runs: 1 for a single point, 2 for an optimisation, 3 for a "
        "frequency calculation and 4 for an optimisation then frequencies, and 1 more when "
        "the job has a UV-Vis step, whose excited_states stage runs last. A script job has "
        "1 stage, script."))
    stage_started_at: datetime = Field(description=(
        "When the engine reported the start of this stage, on the service's clock (UTC). The "
        "engine's own record times are moved onto that clock when the service reads them, so "
        "this time is late by at most one status check."))
    job_started_at: datetime = Field(description=(
        "When the job started running on its target, on the service's clock; the time of its "
        "first progress record when the service has not recorded that (UTC)."))
    measured_at: datetime = Field(description=(
        "When the service gave this reading, on its own clock (UTC). The elapsed times are "
        "measured_at minus job_started_at and minus stage_started_at, plus the time since the "
        "reading arrived, so a difference between the service's clock and the reader's never "
        "enters them."))
    energies_hartree: list[float] = Field(description=(
        f"The SCF energy at each optimisation step, oldest first: the last {TRAIL_ENERGIES} "
        "steps the service has read. Empty before the optimisation and for a task without "
        "one."))


def progress_out(record: ProgressRecord, trail: ProgressTrail, task: str,
                 history: Sequence[StateEntry], measured_at: datetime,
                 uv_vis: bool = False, nmr: bool = False,
                 periodic: PeriodicJob | None = None) -> ProgressOut:
    """The latest progress of a running job, with its place among the job's stages, from the
    trail the job manager keeps; uv_vis and nmr: the job has a UV-Vis or an NMR step; periodic:
    a periodic job, whose stages follow from its own settings."""
    stages = (planned_stages(task, uv_vis, nmr) if periodic is None else periodic_stages(
        periodic.resolved.task, periodic.resolved.bands,
        periodic.resolved.band_gap is not None))
    started = [h.at for h in history if h.state == JobState.RUNNING]
    return ProgressOut(**record.model_dump(exclude={"schema_version"}), summary=summary(record),
                       stage_index=(stages.index(record.stage) + 1 if record.stage in stages
                                    else None),
                       stage_count=len(stages), stage_started_at=trail.stage_started_at,
                       job_started_at=started[-1] if started else trail.first_at,
                       measured_at=measured_at,
                       energies_hartree=list(trail.energies_hartree))


def view_progress(view: JobView) -> ProgressOut | None:
    if view.progress is None or view.trail is None or view.viewed_at is None:
        return None
    calc = view.spec.calculation
    if view.spec.periodic is not None:
        return progress_out(view.progress, view.trail, "", view.status.history, view.viewed_at,
                            periodic=view.spec.periodic)
    if calc is None:  # a script job
        return progress_out(view.progress, view.trail, "script", view.status.history,
                            view.viewed_at)
    return progress_out(view.progress, view.trail, calc.task, view.status.history,
                        view.viewed_at, uv_vis=calc.uv_vis is not None,
                        nmr=calc.nmr is not None)


JobKind = Literal["calculation", "script", "qmmm", "prepare-protein", "periodic"]


class PeriodicSizeOut(BaseModel):
    """The size of a periodic job, which the workbench knows before the job runs."""

    pw_mesh: tuple[int, int, int] = Field(description=(
        "The plane-wave mesh of the starting cell on the CPU."))
    gpu_pw_mesh: tuple[int, int, int] | None = Field(description=(
        "The mesh when the job runs on the GPU, which uses the mesh of the forces for everything. "
        "Null when it is the CPU's, or when the job cannot run on the GPU."))
    set_by: str = Field(description=(
        "The element whose basis functions need the densest mesh, so it sets the cell's."))
    memory_gb: float = Field(description=(
        "The memory the job needs on the CPU, by the workbench's estimate."))
    single_point_hours: float = Field(description=(
        "A rough time for one SCF with its forces and stress on 8 CPU threads, from a few measured "
        "crystals, which took from half to 1.6 times their estimates. A relaxation takes about "
        "this long for each step."))
    warning: str | None = Field(description=(
        "What to consider before the job runs on the CPU: too little memory on the target, or "
        "many hours. For a job that may get a GPU it says so first, because the numbers are for "
        "the CPU. Null for a job that fits, and for one that its target gives a GPU."))


class StartingMagnetismOut(BaseModel):
    """What a magnetic crystal starts from."""

    order: str | None = Field(description=(
        "The job's order in a comparison of magnetic orders; null outside one."))
    elements: list[str] = Field(description="The element of each atom.")
    atom_moments: list[float] = Field(description=(
        "The starting moment of each atom in Bohr magnetons."))
    total_moment: float
    total_moment_rule: Literal["fixed", "free"] = Field(description=(
        "fixed: without smearing the cell keeps the sum of the starting moments. free: with "
        "smearing the total follows from the calculation."))


class PeriodicSummaryOut(BaseModel):
    """What a periodic job computes: its crystal or slab and its resolved settings."""

    task: PeriodicTask
    name: str | None
    formula: str = Field(description="The formula of the whole cell, in Hill order.")
    reduced_formula: str
    atoms: int
    slab: bool
    fixed_atoms: int
    role: Literal["combined", "slab", "adsorbate"] | None = Field(description=(
        "The job's part in an adsorption energy; null outside one."))
    lattice: LatticeParameters
    method_display: str
    kmesh: tuple[int, int, int]
    kmesh_capped: bool = Field(description=(
        "True when the k-point density asked for more than 12 points along a direction and the "
        "mesh was limited to 12."))
    bands: bool
    band_gap_display: str | None = Field(description=(
        "The band-gap step's method and mesh, such as \"HSE06, 4 × 4 × 4 k-mesh\"; null without "
        "the step."))
    magnetism: StartingMagnetismOut | None = Field(default=None, description=(
        "The starting moments of a magnetic crystal; null for other jobs."))
    size: PeriodicSizeOut
    settings: dict[str, ResolvedSetting]
    settings_band_gap: dict[str, ResolvedSetting] | None


def _size_warning(job: PeriodicJob, cost: PeriodicCost, target: TargetConfig | None) -> str | None:
    """The warning about the size of a job that runs on the CPU. The workbench has no estimate
    for the GPU. It knows whether only a Slurm target gives a job a GPU, so for any other target
    the warning of a job that may use one starts with when it applies."""
    text = cost.warning(target.job_memory_gb() if target is not None else None)
    if text is None or not periodic_wants_gpu(job):
        return text
    slurm = target.remote.slurm if target is not None and target.remote is not None else None
    if job.resolved.value("device") == "gpu" or (slurm is not None and slurm.gpus_per_job > 0):
        return None
    if slurm is not None:
        return text
    return f"If the target has no usable GPU, this job runs on the CPU. {text}"


def periodic_summary(job: PeriodicJob, target: TargetConfig | None = None) -> PeriodicSummaryOut:
    """target: the job's target, for the size's warning; None when the caller does not know
    it."""
    s, r = job.structure, job.resolved
    step = r.band_gap_method
    cost = periodic_cost(s, r.value("basis"), r.value("kmesh"), r.value("pw_cutoff_hartree"),
                         r.value("force_cutoff_hartree"), magnetic=r.magnetism is not None)
    on_gpu = gpu_mesh(job)
    return PeriodicSummaryOut(
        task=r.task, name=s.name, formula=s.formula, reduced_formula=s.reduced_formula,
        atoms=len(s.elements), slab=s.is_slab, fixed_atoms=len(s.fixed_atoms), role=job.role,
        lattice=s.lattice_parameters(),
        method_display=f"{r.method.display}/{BASIS_DISPLAY[r.value('basis')]}",
        kmesh=r.value("kmesh"), kmesh_capped=r.kmesh_capped, bands=r.bands,
        band_gap_display=None if step is None else (
            f"{step.display}, {' × '.join(str(n) for n in r.band_gap['kmesh'].value)} k-mesh"),
        magnetism=None if r.magnetism is None else StartingMagnetismOut(
            order=r.magnetism.order, elements=list(s.elements),
            atom_moments=list(r.magnetism.atom_moments),
            total_moment=r.magnetism.total,
            total_moment_rule="fixed" if r.value("smearing") is None else "free"),
        size=PeriodicSizeOut(
            pw_mesh=cost.size.pw_mesh, set_by=cost.size.hardest_element,
            memory_gb=round(cost.memory_gb, 1),
            gpu_pw_mesh=None if on_gpu == cost.size.pw_mesh else on_gpu,
            single_point_hours=round(cost.single_point_hours, 2),
            warning=_size_warning(job, cost, target)),
        settings=r.settings, settings_band_gap=r.band_gap)


class ScriptSummaryOut(BaseModel):
    """The script of a script job: its name, hash, device, input files and time limit."""

    name: str = Field(description="The script's file name, ending in .py.")
    sha256: str = Field(description="The SHA-256 of the script's text as UTF-8.")
    device: Literal["cpu", "gpu"]
    inputs: list[str] = Field(description="The names of the script's input files, in order.")
    time_limit_minutes: int = Field(description=(
        "The time after which the workbench stops the script."))


class JobOut(BaseModel):
    job_id: str
    project_id: str
    project_name: str = Field(description="The name of the job's project.")
    set_id: str | None
    set_name: str | None = Field(description=(
        "The name of the job's set; null for a job outside a set."))
    name: str
    kind: JobKind = Field(description=(
        "calculation: a calculation the workbench sets up (task, method and basis). script: "
        "the researcher's own PySCF script (script), whose task, method, basis and "
        "method_display are null. qmmm: a QM/MM calculation on a protein system, whose task, "
        "method and basis are its quantum region's and which has no molecule. prepare-protein: a "
        "protein preparation, whose task, method and basis are null. periodic: a calculation on a "
        "crystal or slab (periodic), whose task is null."))
    periodic: PeriodicSummaryOut | None = Field(default=None, description=(
        "The crystal and settings of a periodic job; null for other jobs."))
    script: ScriptSummaryOut | None = Field(description=(
        "The script of a script job; null for a calculation."))
    target: str
    task: Task | None
    method: str | None
    basis: str | None
    route: Route
    actor: str | None
    created_at: datetime
    state: JobState
    outcome: Outcome | None
    failure: JobFailure | None
    priority: int
    position: float
    not_before: datetime | None
    method_display: str | None = Field(description=(
        "The method and basis set as researchers write them: r2SCAN-3c for a composite method, "
        "B3LYP-D3(BJ)/def2-TZVP otherwise. Null for a script job."))
    uv_vis_display: str | None = Field(description=(
        "A short description of the job's UV-Vis step, such as \"UV-Vis, 10 singlet states, "
        "CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)\": the number and spin of the states, the "
        "step's own method and basis set, and the solvent model when the step is solvated. Null "
        "for a job without a UV-Vis step."))
    approval: Approval
    approval_reasons: list[str] = Field(description=(
        "Why this job waits for approval: its own molecule and target. The submission's reason "
        "is in submission_reasons."))
    submission_id: str | None = Field(description=(
        "The submission the job came in with; null for a job recorded before submissions had an "
        "ID. POST /approvals/submissions/{submission_id}/approve approves the whole submission."))
    submission_reasons: list[str] = Field(description=(
        "Why the job's submission waits as a whole, such as how many jobs it holds; the same on "
        "every job of the submission."))
    approval_skipped: Literal["agent_script_approval_off"] | None = Field(
        default=None, description=(
            "agent_script_approval_off: the job is a script that a request with an actor label "
            "submitted, and it started without approval because the researcher had turned the "
            "approval of agent scripts off. Null otherwise."))
    cancel_requested: bool
    depends_on: list[str]
    depends_on_names: list[str] = Field(description=(
        "The name of each job in depends_on, in the same order. A job that is no longer "
        "readable shows its ID."))
    rerun_of: str | None
    holds: list[HoldOut]
    late_start: LateStart | None
    history: list[StateEntry]
    confirmed_current: bool = Field(description="True when confirmation is current.")
    confirmation: Confirmation = Field(description=(
        "Whether the job's state is confirmed. current: it is. checking: the service has not "
        "confirmed it yet, because the service has just started, the job is being started on "
        "its target, or its next status check is due; the target is not known to be "
        "unreachable. target_unreachable: the last call to the job's target failed. In both "
        "of the last two the job keeps its last known state, confirmed at last_confirmed_at, "
        "and is never marked failed because of it."))
    last_confirmed_at: datetime
    # Why the state shown is not current (a target or this job's route to it cannot be asked).
    unconfirmed_reason: str | None
    # The begin time a target that owns delayed starts received (Slurm's --begin).
    begin_at: datetime | None
    provisional_defaults: list[str]
    bundle_dir: str
    remote_folder: str | None = Field(description=(
        "The job's folder on the host of a remote target (SSH or Slurm), "
        "<remote_root>/jobs/<job_id>, as recorded when the job was handed to the target; a "
        "later change of the target's root or the target's removal leaves it as it was. Null "
        "for a job on a local target, a job not yet handed over, and a job handed over before "
        "the workbench recorded the folder."))
    result_available: bool
    is_minimum: bool | None = Field(description=(
        "For a finished job whose result has frequencies: false when the structure is not a "
        "minimum (an imaginary frequency, or a residual gradient above the optimiser's "
        "thresholds), true when it is. Null when the job has not finished, its calculation "
        "failed, or its result has no frequencies. A job with false is never shown as a "
        "normal optimised structure."))
    imaginary_count: int | None = Field(description=(
        "How many imaginary frequencies the result has; null when is_minimum is null."))
    outcome_reason: FailureReason | ScriptFailureReason | None = Field(default=None, description=(
        "For a finished job whose outcome is \"failed\": the reason in the result's own "
        "failure, for example gpu_unavailable when CUDA refused the GPU before the calculation "
        "started, or script_exited_with_error for a script job. Null otherwise, and when the "
        "result cannot be read."))
    progress: ProgressOut | None = Field(description=(
        "The latest progress of a submitted or running job, as the service last read it. Null "
        "before the job reports any, after it has ended (its result says how it ended), and "
        "after a service start until the first status check reads it. While the job's target "
        "cannot be reached the last known progress stays, with the job's last_confirmed_at. "
        "Each new reading is also sent as a \"progress\" event on GET /events."))
    unvalidated: list[UnvalidatedCapability] = Field(description=(
        "The capabilities the job uses that the validation suite has not yet shown correct, "
        "each with the note the job carries, such as \"NMR shifts are unvalidated. Please "
        "check your work.\" The list is recorded when the job is submitted; "
        "docs/validation-status.md lists every capability. The result's summary repeats the "
        "notes among its warnings."))


@functools.lru_cache(maxsize=4096)
def _minimum_from_file(path: str, result_id: str) -> tuple[bool | None, int | None]:
    """The minimum marking of a job that finished before the marking was recorded with its
    finished event, read from its result once. A result is never changed after it is written,
    so the result ID is a safe cache key."""
    try:
        result = read_job_result(Path(path))
    except Exception:  # an unreadable result: the job's result route reports the problem
        return None, None
    vib = result.vibrations if isinstance(result, Result) else None  # a script makes no claim
    return (vib.is_minimum, vib.imaginary_count) if vib else (None, None)


@functools.lru_cache(maxsize=4096)
def _failure_reason_from_file(path: str, result_id: str) -> str | None:
    """The failure reason of a failed result, read once; result_id is the cache key, as in
    _minimum_from_file."""
    try:
        failure = read_job_result(Path(path)).failure
    except Exception:  # an unreadable result: the job's result route reports the problem
        return None
    return failure.reason if failure else None


def _outcome_reason(status, result_file: Path) -> str | None:
    if status.state != JobState.FINISHED or status.outcome != "failed":
        return None
    if not result_file.is_file():
        return None
    return _failure_reason_from_file(str(result_file), status.result_id or "")


def _minimum(status, result_file: Path) -> tuple[bool | None, int | None]:
    if status.state != JobState.FINISHED or status.outcome != "completed":
        return None, None
    if status.minimum_recorded:
        return status.is_minimum, status.imaginary_count
    if not result_file.is_file():
        return None, None
    return _minimum_from_file(str(result_file), status.result_id or "")


def script_summary(script: ScriptJob) -> ScriptSummaryOut:
    return ScriptSummaryOut(name=script.name, sha256=script.sha256, device=script.device,
                            inputs=[i.name for i in script.inputs],
                            time_limit_minutes=script.time_limit_minutes.value)


def job_out(view: JobView, storage: FolderStorage,
            project_paths: Mapping[str, Path] | None = None,
            project_names: Mapping[str, str] | None = None,
            set_names: Mapping[str, str] | None = None,
            job_names: dict[str, str] | None = None) -> JobOut:
    """A job as the API shows it. Pass project_paths (FolderStorage.project_paths()),
    project_names (FolderStorage.project_names()) and set_names (FolderStorage.set_names())
    when building many, so each is looked up once rather than once per job; job_names is a
    dictionary that collects the names of dependencies across calls."""
    spec, status = view.spec, view.status
    job_names = job_names if job_names is not None else {}
    for dep in spec.depends_on:
        if dep not in job_names:
            try:
                job_names[dep] = storage.spec(dep).name
            except NotFound:
                job_names[dep] = dep
    project_path = (project_paths[spec.project_id] if project_paths is not None
                    and spec.project_id in project_paths
                    else storage.project_path(spec.project_id))
    bundle = job_dir(project_path, spec.job_id) / BUNDLE_DIR
    project_name = (project_names[spec.project_id] if project_names is not None
                    and spec.project_id in project_names
                    else storage.project(spec.project_id).record.name)
    set_name = None
    if spec.set_id is not None:
        set_name = (set_names[spec.set_id] if set_names is not None and spec.set_id in set_names
                    else storage.job_set(spec.set_id).name)
    calc, script = spec.calculation, spec.script
    result_file = bundle / OUTPUT_DIR / RESULT_FILE
    is_minimum, imaginary_count = _minimum(status, result_file)
    if calc is not None:
        method, basis = calc.value("method"), calc.value("basis")
        calculation = {"task": calc.task, "method": method, "basis": basis,
                       "method_display": method_display(method, basis),
                       "uv_vis_display": (uv_vis_description(calc.uv_vis)
                                          if calc.uv_vis is not None else None)}
        provisional = (spec.qmmm.resolved(calc).provisional_defaults()
                       if spec.qmmm is not None else calc.provisional_defaults())
    elif spec.periodic is not None:
        r = spec.periodic.resolved
        calculation = {"task": None, "method": r.value("method"), "basis": r.value("basis"),
                       "method_display": periodic_summary(spec.periodic).method_display,
                       "uv_vis_display": None}
        provisional = r.provisional_defaults()
    else:
        calculation = {"task": None, "method": None, "basis": None, "method_display": None,
                       "uv_vis_display": None}
        provisional = (["time_limit_minutes"] if script is not None
                       and script.time_limit_minutes.provisional else [])
    return JobOut(
        job_id=spec.job_id, project_id=spec.project_id, project_name=project_name,
        set_id=spec.set_id, set_name=set_name, name=spec.name, kind=spec.kind,
        script=script_summary(script) if script is not None else None,
        periodic=periodic_summary(spec.periodic) if spec.periodic is not None else None,
        target=spec.target, **calculation,
        route=spec.route, actor=spec.actor,
        created_at=spec.created_at, state=status.state, outcome=status.outcome,
        failure=status.failure, priority=status.priority, position=status.position,
        not_before=status.not_before, approval=status.approval,
        approval_reasons=list(spec.approval_reasons), submission_id=spec.submission_id,
        submission_reasons=list(spec.submission_reasons),
        approval_skipped=spec.approval_skipped, cancel_requested=status.cancel_requested,
        depends_on=list(spec.depends_on), depends_on_names=[job_names[d] for d in spec.depends_on],
        rerun_of=spec.rerun_of,
        holds=[HoldOut(code=h.code, message=h.message) for h in view.holds],
        late_start=status.late_start, history=list(status.history),
        confirmed_current=view.confirmed_current, confirmation=view.confirmation,
        last_confirmed_at=view.last_confirmed_at,
        unconfirmed_reason=view.unconfirmed_reason, begin_at=status.begin_at,
        provisional_defaults=provisional, bundle_dir=str(bundle),
        remote_folder=status.remote_folder,
        result_available=result_file.is_file(), is_minimum=is_minimum,
        imaginary_count=imaginary_count,
        outcome_reason=_outcome_reason(status, result_file),
        progress=view_progress(view),
        unvalidated=list(spec.unvalidated_notes()),
    )


def job_outs(views: Sequence[JobView], storage: FolderStorage) -> list[JobOut]:
    if not views:
        return []
    projects = storage.projects()
    paths = {p.record.project_id: p.path for p in projects}
    names = {p.record.project_id: p.record.name for p in projects}
    sets = storage.set_names({v.spec.set_id for v in views if v.spec.set_id is not None})
    job_names: dict[str, str] = {}
    return [job_out(v, storage, paths, names, sets, job_names) for v in views]


class JobPage(BaseModel):
    """One page of a job listing. By default jobs come newest first: by created_at, latest
    first; jobs submitted together (the same created_at) in the order the submission listed
    them; then by job_id. GET /jobs?order=queue lists them in the order the scheduler takes
    them instead. total counts every job that matches the filters, the search q included;
    items holds at most limit of them, starting offset jobs into that order."""

    items: list[JobOut]
    total: int
    limit: int
    offset: int


class ProjectOut(BaseModel):
    project_id: str
    name: str
    path: str
    created_at: datetime
    route: Route
    actor: str | None
    available: bool
    job_count: int = Field(description="How many jobs the project holds.")
    set_count: int = Field(description="How many job sets the project holds.")


def project_out(info: ProjectInfo, storage: FolderStorage) -> ProjectOut:
    r = info.record
    return ProjectOut(project_id=r.project_id, name=r.name, path=str(info.path),
                      created_at=r.created_at, route=r.route, actor=r.actor,
                      available=info.available,
                      job_count=storage.job_count(project_id=r.project_id),
                      set_count=storage.set_count(r.project_id))


class ProjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=MAX_NAME_CHARS,
                      description="The new name. 409 when another project has it.")


class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=MAX_NAME_CHARS)
    path: str | None = Field(default=None, min_length=1, max_length=MAX_PATH_CHARS)


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=MAX_PATH_CHARS)


class SubmissionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = Field(min_length=1, max_length=MAX_NAME_CHARS)  # the project's name or ID
    input_toml: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)
    files: XyzFiles = Field(default_factory=dict, max_length=MAX_FILES)
    target: str = Field(default="local", min_length=1, max_length=MAX_TARGET_NAME_CHARS)
    device: Device | None = None
    not_before: datetime | None = None
    after: list[Id] = Field(default_factory=list, max_length=MAX_DEPENDENCIES)
    priority: Priority = 0
    set_name: str | None = Field(default=None, min_length=1, max_length=MAX_NAME_CHARS)
    script_files: ScriptFiles = Field(default_factory=dict, max_length=MAX_SCRIPT_FILES)


class SubmissionOut(BaseModel):
    jobs: list[JobOut]
    set_id: str | None
    submission_id: str = Field(description=(
        "The submission's ID, which every job of it carries. POST "
        "/submissions/{submission_id}/cancel-waiting cancels the jobs that still wait for "
        "approval."))
    approval_required: bool = Field(description=(
        "True when at least one job of the submission waits for the researcher's approval; "
        "waiting_job_ids names them."))
    waiting_job_ids: list[str] = Field(description=(
        "The jobs that wait for approval, in submission order. A job waits for its own reasons "
        "or for the submission's; the other jobs start without approval."))
    approval_reasons: list[str] = Field(description=(
        "Why the waiting jobs wait, each reason once: the submission's reasons, then each "
        "waiting job's own reasons."))


class SetOut(BaseModel):
    set_id: str
    project_id: str
    name: str
    created_at: datetime
    route: Route
    actor: str | None
    kind: JobKind = Field(description=(
        "script when the set's jobs run a script, which has no energy comparison; calculation "
        "otherwise."))
    set_kind: Literal["plain", "nmr", "reaction", "equation-of-state",
                      "elastic-constants", "magnetic-orders"] = Field(
        default="plain", description=(
            "nmr for an NMR set of candidates and conformers, reaction for a reaction set whose "
            "barrier table GET /sets/{set_id}/reaction serves, equation-of-state for one crystal "
            "at several volumes, elastic-constants for one crystal in several strained cells, "
            "magnetic-orders for one crystal in several magnetic orders, plain otherwise."))
    jobs: list[JobOut]


class SetPage(BaseModel):
    """One page of a project's job sets. Sets come newest first: by created_at, latest first,
    then by set_id in descending order. total counts every set of the project."""

    items: list[SetOut]
    total: int
    limit: int
    offset: int


class StateCounts(BaseModel):
    """How many of a set's jobs are in each state."""

    queued: int = 0
    submitted: int = 0
    running: int = 0
    finished: int = 0
    failed: int = 0
    cancelled: int = 0


class SetCalculation(BaseModel):
    task: Task
    method: str
    basis: str
    method_display: str = Field(description=(
        "The method and basis set as researchers write them, such as r2SCAN-3c or "
        "B3LYP-D3(BJ)/def2-TZVP."))
    uv_vis_display: str | None = Field(description=(
        "A short description of the UV-Vis step the jobs of this calculation have, as on "
        "JobOut; null when they have none. A set whose jobs differ in the step lists each "
        "as its own calculation."))


class SetSummaryOut(BaseModel):
    set_id: str
    project_id: str
    name: str
    created_at: datetime
    route: Route
    actor: str | None
    kind: JobKind = Field(description=(
        "script when the set's jobs run a script, which has no energy comparison; calculation "
        "otherwise."))
    job_count: int = Field(description="How many jobs the set holds, matching or not.")
    state_counts: StateCounts = Field(description=(
        "How many of the set's jobs are in each state, counted over every job of the set."))
    not_minimum: int = Field(description=(
        "How many of the set's finished jobs have a structure that is not a minimum "
        "(is_minimum false, as recorded when each job finished). A transition-state search with "
        "one imaginary frequency is not counted."))
    targets: list[str] = Field(description=(
        "The targets of the set's jobs, every job counted, in the order of submission."))
    calculations: list[SetCalculation] = Field(description=(
        "The different calculations of the set's jobs, every job counted, in the order of "
        "submission; empty for a set of script jobs."))
    members: list[JobOut] | None = Field(description=(
        "With a state filter or a search: the set's jobs that match, in the order of their "
        "submission. Null without either, so the listing stays small; GET /sets/{set_id} "
        "gives every job of the set."))


class JobEntry(BaseModel):
    """One entry of the grouped job listing: a job outside a set (kind job, set null) or a job
    set (kind set, job null)."""

    kind: Literal["job", "set"]
    job: JobOut | None
    set: SetSummaryOut | None


class EntryPage(BaseModel):
    """One page of the grouped job listing, newest first. Each job outside a set is one entry
    and each job set with at least one matching job is one entry, placed by its newest matching
    job's created_at. total counts the matching entries, across all pages."""

    items: list[JobEntry]
    total: int
    limit: int
    offset: int


class ResultSummary(BaseModel):
    """A result's summary, with the same chemistry warnings, minimum markings and gas-phase
    label as the interface (spec section 4, "Same chemistry checks")."""

    status: Literal["completed", "failed"]
    phase: Literal["gas"]
    energy_hartree: float | None
    is_minimum: bool | None
    imaginary_count: int | None
    not_minimum_cause: str | None = Field(description=(
        "What makes the structure not a minimum, for example \"1 imaginary frequency (845i "
        "cm⁻¹)\"; null for a minimum or a result without frequencies."))
    warnings: list[str]
    device: Literal["cpu", "gpu"] | None
    # enthalpy_hartree and gibbs_hartree are absolute totals that include E0.
    thermochemistry: Thermochemistry | None
    failure: Failure | None
    methods_paragraph: str | None
    citations: list[Citation]
    stand_in: bool = Field(description="True when the stub engine wrote the result: its values "
                                       "are stand-ins and no calculation was run.")
    ground_state_kept: bool = Field(description=(
        "True for a failed result whose ground-state task finished and whose UV-Vis or NMR "
        "step then failed: it keeps the structure, energies, dipole, orbitals, frequencies and "
        "thermochemistry, and the failure names the step."))
    failed_step: Literal["UV-Vis", "NMR"] | None = Field(default=None, description=(
        "The step that failed when ground_state_kept is true; null otherwise."))


class ResultOut(BaseModel):
    """A preset calculation's result with its summary."""

    kind: Literal["calculation"] = "calculation"
    job_id: str
    summary: ResultSummary
    script_refusal: str | None = Field(description=(
        "Why the workbench cannot save this job as a PySCF script (GET /jobs/{job_id}/script), "
        "or null when it can."))
    result: Result


class ScriptResultOut(BaseModel):
    """A script job's result: how the script ended, the energies, structures and values it
    reported, the files it wrote and the provenance of the run. The workbench makes no claim
    about a script's method or its results, so every place that shows one carries
    trust_label."""

    kind: Literal["script"] = "script"
    job_id: str
    trust_label: Literal["Computed by your script"] = TRUST_LABEL
    unvalidated_notes: list[str] = Field(description=(
        "The notes of the job's unvalidated capabilities, such as \"Your own scripts are "
        "unvalidated. Please check your work.\" (docs/validation-status.md)."))
    stand_in: bool = Field(description=(
        "True when the demonstration target's stub engine wrote the result: no script was "
        "run, and its energy, structure and file are stand-ins."))
    result: ScriptResult


class QmmmResultOut(BaseModel):
    """A QM/MM job's result: the energy and its parts, the quantum region's orbitals, the
    optimisation, the boundary, the partition hash and the provenance."""

    kind: Literal["qmmm"] = "qmmm"
    job_id: str
    unvalidated_notes: list[str] = Field(description=(
        "The notes of the job's unvalidated capabilities, such as \"QM/MM is unvalidated. "
        "Please check your work.\" (docs/validation-status.md)."))
    result: QmmmResult


class QmmmCheckIn(BaseModel):
    """A protein system and a QM/MM setup on it, as the 3D editor holds them while the
    researcher selects the quantum region."""

    model_config = ConfigDict(extra="forbid")

    system: ProteinSystem
    setup: QmmmSetup
    movable_radius_angstrom: float | None = Field(default=None, ge=0, le=20, description=(
        "The movable radius of the job; null takes the QM/MM default."))


class QmmmCheckOut(BaseModel):
    problems: list[str] = Field(description=(
        "Every reason a QM/MM job would refuse the setup, in plain words; empty when it can "
        "run."))
    metal_note: str | None = Field(description=(
        "\"Metals are unvalidated. Please check your work.\" when the quantum region holds a "
        "metal; null otherwise."))
    open_shell_note: str | None = Field(default=None, description=(
        "A warning when the quantum region holds a transition metal of groups 3 to 11 in a "
        "high-spin state (multiplicity above 2), which the engine's own test could not "
        "converge for iron(II); null otherwise. The job still runs."))
    boundary_bonds: list[tuple[int, int]] = Field(description=(
        "Each cut bond as (quantum atom, classical atom), by atom index."))
    movable_atoms: list[int] = Field(description="The atoms an optimisation would move.")


class PreparationResultOut(BaseModel):
    """A protein preparation's result: the pKa values and states, the chain breaks, the removed
    heterogens and the warnings. GET /jobs/{job_id}/system serves the prepared system."""

    kind: Literal["prepare-protein"] = "prepare-protein"
    job_id: str
    unvalidated_notes: list[str]
    result: PreparationResult


class PeriodicResultOut(BaseModel):
    """A periodic job's result: the energy, the structure, the band edges and densities of states
    of a crystal or slab, with the labels and the methods paragraph that go with it."""

    kind: Literal["periodic"] = "periodic"
    job_id: str
    unvalidated_notes: list[str] = Field(description=(
        "The notes of the job's unvalidated capabilities, such as \"Periodic DFT is "
        "unvalidated. Please check your work.\" (docs/validation-status.md)."))
    labels: list[str] = Field(description=(
        "The sentences that go with the result wherever it is shown, first \"Periodic solid\" or "
        "\"Periodic slab\"."))
    methods_paragraph: str | None = Field(description="Null for a failed result.")
    citations: list[Citation]
    result: PeriodicResult


class PeriodicCheckIn(BaseModel):
    """A job input with a [periodic] table and the crystal files it names."""

    model_config = ConfigDict(extra="forbid")

    input_toml: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)
    script_files: ScriptFiles = Field(default_factory=dict, max_length=MAX_SCRIPT_FILES)
    target: str | None = Field(default=None, max_length=200, description=(
        "The target the jobs would run on, so that each job's size can be compared with the "
        "memory it gives a job."))


class EquationOfStatePlanOut(BaseModel):
    """What the [equation_of_state] table of a job input gives."""

    volume_fractions: list[float] = Field(description=(
        "The volume of each job over the crystal's own, in the order of jobs."))
    settings: dict[str, ResolvedSetting] = Field(description=(
        "points, range_percent and relax_atoms, each with its source. The source of relax_atoms "
        "says what the crystal's symmetry leaves free."))


class StrainOut(BaseModel):
    """The strain of one job of a set of elastic constants."""

    component: int = Field(ge=1, le=6, description=(
        "The strained component in Voigt's order: xx, yy, zz, yz, xz, xy."))
    strain: float = Field(description="The strain tensor's component, as a fraction.")


class ElasticConstantsPlanOut(BaseModel):
    """What the [elastic_constants] table of a job input gives."""

    space_group: SpaceGroup
    crystal_system: str
    conventional_cell: LatticeParameters
    independent_constants: list[str] = Field(description=(
        "The constants that the crystal's symmetry leaves independent, such as C11."))
    strains: list[StrainOut] = Field(description="The strain of each job, in the order of jobs.")
    settings: dict[str, ResolvedSetting] = Field(description=(
        "max_strain_percent, with its source."))


class PeriodicCheckOut(BaseModel):
    problem: str | None = Field(description="Why a submission would be refused, or null.")
    jobs: list[PeriodicSummaryOut] = Field(description=(
        "The jobs a submission would create, in order; empty when it would be refused."))
    equation_of_state: EquationOfStatePlanOut | None = Field(default=None, description=(
        "The volumes of an equation of state; null for other job inputs."))
    elastic_constants: ElasticConstantsPlanOut | None = Field(default=None, description=(
        "The symmetry and the strains of a set of elastic constants; null for other job inputs."))


AnyResultOut = Annotated[ResultOut | ScriptResultOut | QmmmResultOut | PreparationResultOut
                         | PeriodicResultOut,
                         Field(discriminator="kind")]


class OutputFileOut(BaseModel):
    """A file a script job wrote, by its path relative to output/files, or its log,
    script.log."""

    path: str
    bytes: int
    sha256: str


class ScriptFilesOut(BaseModel):
    job_id: str
    trust_label: Literal["Computed by your script"] = TRUST_LABEL
    unvalidated_notes: list[str] = Field(description=(
        "The notes of the job's unvalidated capabilities, as on GET /jobs/{job_id}/result."))
    files: list[OutputFileOut] = Field(description=(
        "The files the script wrote, as its result lists them, then script.log, the script's "
        "output, when the job folder holds it. GET /jobs/{job_id}/files/{path} downloads "
        "each."))


class ScriptTemplateOut(BaseModel):
    """A starter template for a script job, made from a preset (script_templates/)."""

    id: str
    title: str
    description: str
    file_name: str = Field(description="The name the template is saved under, such as "
                                       "single_point.py.")
    text: str
    needs_structure: bool = Field(description="True when the script reads the job's structure, "
                                              "so the job needs a molecule.")
    device: Literal["cpu", "gpu"]


class ScriptOut(BaseModel):
    """A job's script: a script job's own, with its input files by size and SHA-256, or the
    PySCF script the workbench writes for a finished calculation."""

    job_id: str
    origin: Literal["submitted", "generated"] = Field(description=(
        "submitted: the script the job runs. generated: the plain PySCF script that runs the "
        "same calculation as this job, written from the job's result."))
    name: str
    text: str
    sha256: str
    device: Literal["cpu", "gpu"]
    time_limit_minutes: int = Field(description=(
        "The job's time limit; for a generated script, the default of a new script job."))
    inputs: list[ScriptInput]


class PriorityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    priority: Priority


class MoveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    before: Id | None = None
    after: Id | None = None
    to: Literal["top", "bottom"] | None = None


class RescheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    not_before: datetime | None


class RerunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str | None = Field(default=None, min_length=1, max_length=MAX_TARGET_NAME_CHARS)


# ---------------------------------------------------------------------------------------------
# Targets, settings and the service
# ---------------------------------------------------------------------------------------------

class PromptFieldOut(BaseModel):
    text: str
    echo: bool = Field(description="False for a secret: the browser masks what is typed")


class HostKeyOut(BaseModel):
    host: str
    port: int
    algorithm: str
    fingerprint: str = Field(description="SHA256:... as ssh-keygen -l prints it")


class AuthPromptOut(BaseModel):
    """A login prompt waiting for the researcher's answer in the browser. Only a browser
    session can read or answer it (spec section 4: authentication stays with the
    researcher)."""

    prompt_id: str
    target: str
    kind: Literal["keyboard_interactive", "password", "passphrase", "host_key"]
    name: str
    instructions: str
    fields: list[PromptFieldOut]
    host_key: HostKeyOut | None
    device_url: str | None = Field(default=None, description=(
        "For a device-code sign-in (CILogon): the https URL on cilogon.org from the prompt's "
        "text, parsed and rebuilt; the researcher opens it, signs in, then answers the prompt "
        "with no responses. Absent for every other prompt."))
    requested_by: Literal["interface", "cli", "service"]
    created_at: datetime
    expires_at: datetime


class AuthAnswerIn(BaseModel):
    """The answer to one prompt. For a host-key prompt, accept_host_key decides; for every
    other prompt, responses holds one answer per field. Answers go straight to the waiting
    login and are never stored or logged."""

    model_config = ConfigDict(extra="forbid")

    responses: list[Annotated[SecretStr, Field(max_length=MAX_PASSWORD_CHARS)]] = Field(
        default_factory=list, max_length=16)
    accept_host_key: bool | None = None


class RemoteFactsOut(BaseModel):
    user: str
    cpus: int
    tools: list[str]
    gpus: list[str]
    arch: str | None = Field(default=None, description=(
        "The login host's architecture as uname -m reports it (x86_64, aarch64); null before "
        "the probe reports it."))
    registry_reachable: bool | None = Field(default=None, description=(
        "Whether GHCR (ghcr.io) answered from the login host; null when the host has no curl. "
        "The login host's answer says nothing about the compute nodes."))


class AutomationCheckOut(BaseModel):
    """One check of the automation host. A new check replaces the last one's outcome."""

    started_at: datetime
    finished_at: datetime | None = Field(description=(
        "Null while the check runs, which includes the wait for an answer to a host key prompt."))
    ok: bool | None = Field(description="True when the host answered the login and one squeue; "
                                        "null while the check runs.")
    error: str | None = Field(description="Why the host did not answer; null otherwise.")


class ConnectionOut(BaseModel):
    """The connection state of a remote target (spec section 3, interface requirements). The
    interface shows summary with a colour, an icon and a label, and message as the tooltip
    that says what happens next."""

    interactive: Literal["closed", "connecting", "waiting_for_answer", "open"]
    automation: Literal["not_configured", "idle", "open", "failed"]
    summary: Literal["connected", "automation_only", "connecting", "waiting_for_you",
                     "waiting_for_capacity", "disconnected"]
    message: str
    connected_since: datetime | None
    last_error: str | None
    automation_error: str | None
    last_checked_at: datetime | None = Field(description="When the workbench last polled the "
                                                         "target's jobs")
    next_check_at: datetime | None
    waiting_prompts: int = Field(description="Login prompts waiting in the browser; their text "
                                             "is read with GET /api/v1/auth/prompts")
    facts: RemoteFactsOut | None
    host_key_fingerprints: list[str]
    automation_check: AutomationCheckOut | None = Field(default=None, description=(
        "The last check of the automation host, or the one under way; null before any check "
        "since the service started."))
    login_pod: Literal["waiting", "unavailable"] | None = Field(
        default=None, description=(
            "A login pod that the cluster's Slurm starts after the sign-in: waiting while it "
            "waits for room (summary waiting_for_capacity), or unavailable when the last login "
            "ended because there was none. That is a busy cluster, not a refused password or "
            "code, so connecting again later can succeed."))


class ImageStateOut(BaseModel):
    """The engine image on a remote target (remote/images.py). A build that is uploading or
    building can be cancelled with POST /api/v1/targets/{name}/image/cancel, and one that
    failed or was cancelled is started again with POST /api/v1/targets/{name}/image. A target
    with the stub engine reports "stand_in": its jobs run no image."""

    state: Literal["unknown", "missing", "uploading", "building", "ready", "failed",
                   "cancelled", "stand_in"]
    reference: str | None
    digest: str | None
    message: str
    updated_at: datetime | None
    build_job: str | None = Field(description="The Slurm job ID of a build on a cluster, from "
                                              "its submission on; None on a workstation")
    variant: str | None = Field(default=None, description=(
        "The engine image variant the target's image_variant setting chooses (cpu, gpu, "
        "cpu-full, gpu-full); null for auto before the probe has reported the architecture, "
        "and for a target with the stand-in engine."))
    variant_note: str | None = Field(default=None, description=(
        "Why the chosen variant differs from what the hardware could use; null otherwise."))
    built_variant: str | None = Field(default=None, description=(
        "The variant of the image the workbench last put on the target, from its label; null "
        "when it is not known."))


class EnvironmentSetupOut(BaseModel):
    """The last setup of the target's environment that this service ran, with its output."""

    state: Literal["idle", "running", "succeeded", "failed"]
    commands: list[str]
    output: list[str] = Field(description="The setup's output so far, its last 400 lines.")
    started_at: datetime | None
    finished_at: datetime | None
    exit_status: int | None
    message: str


class EnvironmentOut(BaseModel):
    """The cluster's own Python and PySCF on a target with runtime "cluster"
    (remote/environment.py). POST /api/v1/targets/{name}/environment/check checks it again, and
    POST /api/v1/targets/{name}/environment/setup runs the proposed commands."""

    state: Literal["unchecked", "ready", "not_set_up", "problem"]
    message: str
    checked_at: datetime | None
    home: str | None
    environment: str | None = Field(description="The environment jobs activate, an absolute "
                                                "path; null before the first check.")
    engine_modules: list[str] = Field(description=(
        "The quachem-engine modules the cluster lists, oldest first, which its operators "
        "installed for every user. A target uses one with remote.setup module and "
        "remote.engine_module."))
    module_system: Literal["lmod", "environment-modules"] | None
    python_modules: list[str]
    wheelhouse: bool = Field(description="Whether pip on the cluster is set up for a site wheel "
                                         "collection.")
    python_version: str | None
    packages: dict[str, str]
    made_with: Literal["cluster", "uv"] | None = Field(description=(
        "How ~/quachem/env was made, read from its base Python: uv (under ~/quachem/python) or "
        "cluster (a module or the system's python3); null when it was not found or the target "
        "names its own environment. The target's remote.setup says which way it should be made."))
    machine: str | None = Field(description="The login node's `uname -m`.")
    reaches_github: bool | None = Field(description=(
        "Whether the login node reached github.com, which the uv setup downloads uv and Python "
        "from; null when it was not tested."))
    reaches_pypi: bool | None = Field(description=(
        "Whether the login node reached pypi.org; null when it was not tested."))
    setup_commands: list[str] = Field(description=(
        "The commands that set up ~/quachem/env, for a target that uses it; empty for a target "
        "with its own environment or when setup_problem says why none can be proposed."))
    setup_modules: list[str]
    setup_problem: str | None
    limits: list[str] = Field(description=(
        "What the environment's package versions cannot run, in plain sentences, for a ready "
        "environment; for example UV-Vis with a solvent below PySCF 2.15."))
    setup: EnvironmentSetupOut


class JobScriptOut(BaseModel):
    """The batch or launch script the workbench wrote for a remote job."""

    job_id: str
    text: str


class AutomationKeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # AutomationConfig checks the full value when the route builds it.
    host: str = Field(pattern=r"^[A-Za-z0-9.:-]{1,253}$")
    port: int = Field(default=22, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=64)
    source_addresses: list[Annotated[str, Field(min_length=1, max_length=43)]] = Field(
        min_length=1, max_length=8)
    address_family: Literal["any", "ipv4", "ipv6"] = "any"
    regenerate: bool = False


class AutomationSetupOut(BaseModel):
    key_path: str
    public_key: str
    fingerprint: str
    authorized_keys_line: str = Field(description="The line to add to ~/.ssh/authorized_keys on "
                                                  "the cluster, with restrict, from= and "
                                                  "command=")
    guard_path: str
    guard_installed: bool
    guard_version: int | None = Field(description=(
        "The version of qcw-remote-guard that this call installed; null when it installed "
        "nothing."))


class ImageBuildIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image: str | None = Field(default=None, min_length=1, max_length=MAX_IMAGE_CHARS,
                              pattern=LOCAL_IMAGE_PATTERN,
                              description="The local engine image, a Docker reference that "
                                          "starts with a letter or digit; default: the "
                                          "engine_image setting")
    variant: Literal["auto", "cpu", "gpu", "cpu-full", "gpu-full"] = Field(
        default="auto", description=(
            "The engine image variant to put on the target; auto uses the target's "
            "image_variant setting, or chooses from its architecture and GPUs. The target "
            "fetches the published image of this variant for its architecture from GHCR where "
            "it can, and otherwise the workbench uploads it from this computer."))


class AutomationGuardOut(BaseModel):
    """The automation host's qcw-remote-guard, when it refused a command this workbench's guard
    allows (docs/decisions.md, "Live progress of running jobs")."""

    installed_version: int = Field(description=(
        "The newest version the guard on the host can be, from the commands it refused; 1 for "
        "a copy that states none."))
    required_version: int = Field(description="The version this workbench's commands need.")
    outdated: bool
    message: str = Field(description=(
        "What to do, naming the host and the command that reinstalls the guard."))


class TargetOut(BaseModel):
    """A target as the service last learned it. The service never waits on the target to
    answer: available and unavailable_reason are the last known state, checked_at says when
    the target was last asked about its engine and GPUs, and checking is true while that answer
    is older than 30 seconds (or there is none yet) and a new check is due. checked_at null
    means the service has not asked the target since it started; available is then null
    (unknown), or false when a call to the target, such as a poll of a running job, has already
    failed. A "target" event follows when the check ends or the state changes, and whenever a
    remote target's connection, login prompts, polling or engine image changes."""

    name: str
    config: TargetConfig
    available: bool | None
    unavailable_reason: str | None
    checked_at: datetime | None
    checking: bool
    running: int
    queued: int
    connection: ConnectionOut | None = Field(description="None for a local target")
    image: ImageStateOut | None = Field(description="None for a local target")
    automation_guard: AutomationGuardOut | None = Field(description=(
        "Set while the automation host's guard is outdated: it refused the progress read or "
        "the sacct that lists job steps. Null otherwise, including for a target without an "
        "automation host."))
    environment: EnvironmentOut | None = Field(default=None, description=(
        "The cluster's own Python and PySCF, for a target with runtime cluster; null for any "
        "other target."))


SettingValue = str | int | None


class ClusterSetupIn(BaseModel):
    """The address and the login of a Slurm cluster to set up: its SSH address (host), or the
    address of its Open OnDemand website (portal_url)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=TARGET_NAME_PATTERN,
                      description="The name of the target that the setup becomes.")
    host: str | None = Field(default=None, pattern=HOST_PATTERN,
                             description="The SSH address. None with portal_url.")
    portal_url: str | None = Field(default=None, max_length=1024, description=(
        "The address of the cluster's Open OnDemand website, to sign in there in your browser. "
        "The SSH settings are then not used."))
    portal_description: str | None = Field(default=None, min_length=1, max_length=4096,
                                           description=(
        "A file on this computer that describes the portal's version, for one the workbench does "
        "not know yet."))
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(pattern=USERNAME_PATTERN)
    identity_file: str | None = Field(default=None, min_length=1, max_length=4096)
    use_agent: bool = True
    use_ssh_config: bool = True

    @model_validator(mode="after")
    def _one_address(self) -> "ClusterSetupIn":
        if (self.host is None) == (self.portal_url is None):
            raise ValueError("give the SSH address (host) or the portal's address (portal_url)")
        if self.portal_url is not None:
            origin_of(self.portal_url)
        return self


class SetupCheckOut(BaseModel):
    """One of the things the workbench looks for on the login node."""

    id: str
    label: str
    optional: bool = Field(description="True when the proposal does not need the answer.")
    state: Literal["waiting", "running", "known", "unknown"]
    source: str | None = Field(description="The command that answered.")
    reason: str = Field(description="Why commands gave no answer; empty when the first one did.")


class SettingOptionOut(BaseModel):
    value: SettingValue
    label: str
    also: dict[str, SettingValue] = Field(description=(
        "Other settings that go with this option, such as the partition that has the GPUs."))


class SettingOut(BaseModel):
    """A proposed setting."""

    key: str = Field(description="The field of ClusterSettings that changes it.")
    label: str
    value: SettingValue
    reason: str
    needs_choice: bool = Field(description=(
        "True when what the workbench found does not decide the setting, so the researcher "
        "chooses."))
    options: list[SettingOptionOut]


class SetupProposalOut(BaseModel):
    settings: list[SettingOut]
    missing: list[str] = Field(description="What the cluster lacks for jobs to run.")
    notes: list[str]


class SettingAlternativeOut(BaseModel):
    text: str
    changes: dict[str, SettingValue]


class ClusterTestOut(BaseModel):
    """The short test job of a cluster setup."""

    state: Literal["none", "waiting", "running", "passed", "failed", "refused"]
    message: str
    slurm_id: str | None
    slurm_message: str | None = Field(description="Slurm's own words after a refusal or a "
                                                  "failure.")
    alternative: SettingAlternativeOut | None = Field(description=(
        "The settings to try next after a refusal; null when nothing else was found."))
    findings: list[str]
    missing: list[str]
    submitted_at: datetime | None
    next_check_at: datetime | None = Field(description=(
        "When the workbench next asks about the job, at most every two minutes."))


class ClusterSetupOut(BaseModel):
    """A Slurm cluster that is being set up from its address. It is not a target and takes no
    jobs until its settings are accepted."""

    name: str
    host: str
    portal_url: str | None = Field(description="None for a cluster reached over SSH.")
    port: int
    username: str
    connection: ConnectionOut
    checking: bool
    checked_at: datetime | None
    checks: list[SetupCheckOut]
    proposal: SetupProposalOut | None = Field(description="Null until the checks have ended.")
    test: ClusterTestOut
    report: str | None = Field(description=(
        "A text for the cluster's support when something is missing or Slurm refused the test "
        "job. It names no user, host, home folder or address."))


class ClusterTestScriptOut(BaseModel):
    script: str
    sha256: str = Field(description="Sent back to submit exactly this script.")
    folder: str = Field(description="The folder on the cluster that the job writes to.")


class ClusterTestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    settings: ClusterSettings = ClusterSettings()
    script_sha256: str = Field(pattern="^[0-9a-f]{64}$")


class TargetPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The bounds repeat TargetConfig's, so a client learns them from the contract.
    max_concurrent: int | None = Field(default=None, ge=1, le=64)
    cpus_per_job: int | None = Field(default=None, ge=1)
    gpu_devices: list[Annotated[str, Field(min_length=1, max_length=MAX_ID_CHARS)]] | None = (
        Field(default=None, max_length=MAX_TARGET_LIST_ITEMS))
    jobs_per_gpu: int | None = Field(default=None, ge=1, le=16)
    run_windows: list[Annotated[str, Field(min_length=1, max_length=MAX_WINDOW_CHARS)]] | None = (
        Field(default=None, max_length=MAX_TARGET_LIST_ITEMS))
    min_free_disk_mb: int | None = Field(default=None, ge=0)
    # Each GPU job's share of its GPU's memory, in GB; clear it for the default.
    gpu_memory_gb: float | None = Field(default=None, ge=MIN_LIMIT_GB, le=MAX_LIMIT_GB)
    engine: Literal["real", "stub"] | None = None
    # The whole remote settings of an SSH or Slurm target; the kind cannot change.
    remote: RemoteConfig | None = None
    # Settings to return to their defaults (every CPU, every GPU, the default GPU memory share).
    clear: list[Literal["cpus_per_job", "gpu_devices", "gpu_memory_gb"]] = Field(
        default_factory=list, max_length=3)


class SettingsPatch(BaseModel):
    """Settings the command line may change. Approval limits change only in the browser."""

    model_config = ConfigDict(extra="forbid")

    port: int | None = Field(default=None, ge=0, le=65535)
    engine_image: str | None = Field(default=None, min_length=1, max_length=MAX_IMAGE_CHARS)
    projects_root: str | None = Field(default=None, min_length=1, max_length=MAX_PATH_CHARS)
    notifications: NotificationSettings | None = None
    # False stops every molecule-name lookup: no name is sent to PubChem.
    name_lookup: bool | None = None
    # Recorded by qcw service install and uninstall, which set up the autostart itself;
    # changing it alone installs nothing.
    start_mode: Literal["none", "login", "boot"] | None = None


class ScriptSwitchesOut(BaseModel):
    """The settings for script jobs as they apply now, after the administrator's policy file."""

    script_jobs: ScriptJobsState = Field(description=(
        "on: script jobs are accepted and run. off: the researcher switched them off in "
        "Settings. off_by_policy: the administrator's policy file switches them off, whatever "
        "the researcher's setting says. While they are off, a script submission is refused "
        "with 409 and a queued script job waits; a running one continues."))
    agent_script_approval: AgentApprovalState = Field(description=(
        "on: a script that a request with an actor label submits waits for the researcher's "
        "approval. off: the researcher turned that approval off. forced_by_policy: the "
        "administrator's policy file requires it, whatever the researcher's setting says."))
    policy_problem: str | None = Field(description=(
        "Why the administrator's policy file could not be used, in which case the workbench "
        "applies every restriction the file can make; null when it was read or is absent."))


class ServiceOut(BaseModel):
    version: str
    pid: int
    port: int
    url: str
    started_at: datetime
    code_dir: str = Field(description=(
        "The folder of the qchem_workbench package this service runs; the command line "
        "compares it with its own to notice a service started from another install."))
    reconciled: bool
    sleep: str
    notifications: str
    storage_problem: str | None
    # True while the search index is rebuilt after an unclean stop; meanwhile other routes
    # answer 503 with reason not_ready.
    rebuilding_index: bool
    unavailable_targets: dict[str, str]
    default_projects_folder: str = Field(description=(
        "The folder the service puts a new project in when neither the request nor the "
        "projects_root setting names one."))
    scripts: ScriptSwitchesOut = Field(description=(
        "The settings for script jobs as they apply now, after the policy file."))


class StopOut(BaseModel):
    stopping: Literal[True]


class BrowserCodeOut(BaseModel):
    """The sign-in page the service wrote for the browser: a file in the data folder that only
    the researcher can read. It holds the one-time code, so the code never appears on a command
    line or in this response. The service deletes the file when the code is used or expires."""

    path: str


class RebuildOut(BaseModel):
    projects: int
    jobs: int
    sets: int
    problems: list[str]


class EnabledIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stop_asking_for_agent_scripts: bool = Field(default=False, description=(
        "True turns the approval of scripts that agents submit off together with this "
        "approval, as PUT /settings/agent-script-approval with enabled false does: refused with "
        "403 for a request with an actor label and 409 while the administrator's policy file "
        "requires the approval, and then nothing is approved."))


class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=MAX_PASSWORD_CHARS)


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str
    instance: str = Field(description="A random name for this run of the service, also "
                                      "written to service.json in the data folder. Not a "
                                      "secret. Empty while the service is not ready.")
    proof: str | None = Field(default=None, description=(
        "With ?nonce=: HMAC-SHA256, in hex, keyed with the service's token, of the nonce, the "
        "instance and the port joined by newline characters, as UTF-8. A client that holds "
        "the token checks it before it "
        "sends the token; a recorded answer fails the check for a new nonce. Absent without a "
        "nonce or while the service is not ready."))


# ---------------------------------------------------------------------------------------------
# Server-Sent Events on GET /api/v1/events (api/events.py, Plan 2b Task 5)
# ---------------------------------------------------------------------------------------------

class ResyncData(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobMessage(BaseModel):
    """An "event: job" message, sent when a job changes. Its data line holds a JobOut as JSON."""

    event: Literal["job"]
    id: str = Field(description="The event ID, '<epoch>:<sequence>'. A client that reconnects "
                                "sends the last ID it received as the Last-Event-ID header.")
    data: JobOut


class TargetMessage(BaseModel):
    """An "event: target" message, sent when a target's availability changes, a requested
    check of it ends, or a remote target's connection, login prompts, polling or engine image
    changes. Its data line holds a TargetOut as JSON."""

    event: Literal["target"]
    id: str = Field(description="The event ID, '<epoch>:<sequence>', as for job messages.")
    data: TargetOut


class ClusterSetupMessage(BaseModel):
    """An "event: cluster-setup" message, sent when the login, the checks or the test job of a
    cluster setup changes. Its data line holds a ClusterSetupOut as JSON."""

    event: Literal["cluster-setup"]
    id: str = Field(description="The event ID, '<epoch>:<sequence>', as for job messages.")
    data: ClusterSetupOut


class ProgressData(BaseModel):
    """The data of a "progress" message."""

    job_id: str
    progress: ProgressOut


class ProgressMessage(BaseModel):
    """An "event: progress" message, sent when a status check of a running job finds new
    progress: at most one per job per check, carrying the latest. The job's own fields are
    unchanged by it, so no "job" message goes with it."""

    event: Literal["progress"]
    id: str = Field(description="The event ID, '<epoch>:<sequence>', as for job messages.")
    data: ProgressData


class ProjectMessage(BaseModel):
    """An "event: project" message, sent when a project is created, renamed or registered. Its
    data line holds a ProjectOut as JSON; the jobs and job sets of the project carry the new name
    when they are read again."""

    event: Literal["project"]
    id: str = Field(description="The event ID, '<epoch>:<sequence>', as for job messages.")
    data: ProjectOut


class ResyncMessage(BaseModel):
    """An "event: resync" message, without an ID. The service sends it when a client's
    Last-Event-ID comes from an earlier service run or from before the 1,000-event buffer; the
    client then fetches the current state again."""

    event: Literal["resync"]
    data: ResyncData


class EventMessage(RootModel[Annotated[JobMessage | TargetMessage | ClusterSetupMessage
                                       | ProgressMessage | ProjectMessage | ResyncMessage,
                                       Field(discriminator="event")]]):
    """One Server-Sent Events message. Each message is the lines "id: <id>" (job, target and
    progress messages), "event: <event>" and "data: <data as compact JSON>", followed by a
    blank line. The stream also sends ": keep-alive" comment lines, which carry no message."""


GAS_PHASE = "All results are gas-phase values."


class ComparisonOut(BaseModel):
    """The comparison of a job set's energies, one group per method and basis set (core/
    isomers.py). The chemistry choices it makes are provisional until the chemist collaborator's
    review (docs/decisions.md, "Job-set comparison (provisional)")."""

    groups: list[IsomerGroup]
    gas_phase: Literal["All results are gas-phase values."] | None = Field(description=(
        "The phase statement of a gas-phase set; null for a QM/MM or periodic set, whose "
        "comparison is in qmmm or periodic."))
    qmmm: QmmmComparison | None = Field(default=None, description=(
        "A QM/MM set's comparison: one group per partition hash, each job's total energy "
        "relative to the lowest of its group in kJ/mol, labelled one structure each; null for "
        "other sets."))
    periodic: PeriodicComparison | None = Field(default=None, description=(
        "A periodic set's comparison: polymorph energies per formula unit, an adsorption "
        "energy, an equation of state, elastic constants or the energies of magnetic orders, or "
        "the reason there is none; null for other sets."))
    stand_in: bool = Field(description="True when the stub engine wrote any of the results: "
                                       "their values are stand-ins and no calculation was run.")
    methods_paragraph: str | None = Field(description=(
        "The methods text of the set's completed results: one paragraph per level of theory, "
        "each naming its molecules, separated by a blank line; null before any job of the set "
        "has a completed result."))
    citations: list[Citation] = Field(description=(
        "The references the methods text cites, in the order it first cites them; empty for "
        "stand-in results."))


# The largest measured spectrum and peak list the spectrum match reads; an instrument's export
# at 0.5 cm-1 over 400 to 4000 cm-1 has about 7,200 points.
MAX_TRACE_POINTS = 100_000
MAX_MEASURED_PEAKS = 1000
FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class TraceIn(BaseModel):
    """A measured spectrum as two columns of the same length: wavenumbers in cm-1 and the
    instrument's absorbance or transmittance values, in any units."""

    model_config = ConfigDict(extra="forbid")

    x: list[FiniteFloat] = Field(min_length=2, max_length=MAX_TRACE_POINTS)
    y: list[FiniteFloat] = Field(min_length=2, max_length=MAX_TRACE_POINTS)
    kind: Literal["absorbance", "transmittance"]


class SpectrumMatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factor: FiniteFloat = Field(gt=0, le=2, description="Frequency scale factor.")
    fwhm: FiniteFloat = Field(gt=0, le=500, description=(
        "Line width (full width at half maximum, cm-1) of the predicted spectrum."))
    trace: TraceIn | None = None
    peaks: list[Annotated[float, Field(gt=0, lt=10000)]] | None = Field(
        default=None, min_length=1, max_length=MAX_MEASURED_PEAKS,
        description="Measured peak positions in cm-1.")


class SpectrumMatchRow(BaseModel):
    job_id: str
    name: str
    score: float | None = Field(description=(
        "0 to 1; null when the job has no frequencies to compare (see reason)."))
    reason: str | None


SPECTRUM_MATCH_NOTE = (
    "A match score compares the shapes of the predicted and measured spectra; it suggests which "
    "candidate fits best and does not prove the structure. The method is provisional.")


class SpectrumMatchOut(BaseModel):
    """The set's jobs ranked by how well their predicted IR spectra match the measured one,
    highest score first; jobs without frequencies come last."""

    rows: list[SpectrumMatchRow]
    kind: Literal["peaks", "trace"] = Field(description="What the scores compare against.")
    explanation: str = Field(description="What a score of this kind means, in plain words.")
    best_job_id: str | None = Field(description=(
        "The best match, named only when its score leads the next by 0.10 or more "
        "(provisional)."))
    best_note: str | None = Field(description="Why no best match is named, when none is.")
    note: Literal[
        "A match score compares the shapes of the predicted and measured spectra; it suggests "
        "which candidate fits best and does not prove the structure. The method is provisional."]


class ScaleFactorOut(BaseModel):
    factor: float = Field(description="The frequency scale factor.")
    label: str = Field(description="The model chemistry as the source labels it.")
    source: str = Field(description=(
        "Where the factor comes from: the validation report and engine image for a fitted "
        "factor, or the publication and the program its authors used for a published one."))
    citation: str = Field(description=(
        "A short citation for the button that applies the factor, such as "
        "\"Tikhonov et al. 2024\"."))
    provisional: bool = Field(description=(
        "True until the chemist collaborator reviews the factor."))
    kind: Literal["fitted", "published"]


class PaperLinkOut(BaseModel):
    url: str = Field(description="The address of the download, relative to the service; it works "
                                 "once, within `expires_in_seconds`.")
    filename: str
    expires_in_seconds: int
    files: int = Field(description="How many files the ZIP holds.")
    bytes: int = Field(description="The size of the ZIP in bytes.")


class ScaleFactorsOut(BaseModel):
    """The scale factors the job page offers for a finished job."""

    fitted: ScaleFactorOut | None = Field(description=(
        "The workbench's own factor for the job's method and basis set, fitted by the validation "
        "suite on the engine image that computed this result; null when there is none."))
    fitted_note: str | None = Field(description=(
        "Why fitted is null, in plain words; null when fitted is given."))
    published: list[ScaleFactorOut] = Field(description=(
        "Published factors for the job's method and basis set, each with its source."))



class IrTraceIn(BaseModel):
    """A measured spectrum to save with a job: wavenumbers in cm-1 and the file's own values."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=200, description="The file the trace came from.")
    kind: Literal["absorbance", "transmittance"]
    # The service refuses more than 20,000 points with 413 (storage/annotations.py).
    x: list[FiniteFloat]
    y: list[FiniteFloat]


class IrAnnotationsIn(BaseModel):
    """The researcher's IR data for a job, saved in place of what the job had."""

    model_config = ConfigDict(extra="forbid")

    peaks: list[IrPeak] = Field(description=(
        "Measured peaks; the service refuses more than 2,000 with 413."))
    trace: IrTraceIn | None = None
    scale_factor: FiniteFloat | None = Field(default=None, gt=0, le=2)
    fwhm: FiniteFloat | None = Field(default=None, gt=0, le=500, description=(
        "Line width (full width at half maximum) in cm-1."))
    base_updated_at: datetime | None = Field(description=(
        "The updated_at of the record this change was based on, or null when it was based on "
        "no saved record. The service answers 409 when the saved record has changed since."))


class UvVisTraceIn(BaseModel):
    """A measured UV-Vis spectrum to save with a job: wavelengths in nm and the file's own values
    (absorbance, ε in L mol-1 cm-1, or log10 ε)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=200, description="The file the trace came from.")
    kind: Literal["absorbance", "epsilon", "log-epsilon"]
    # The service refuses more than 20,000 points with 413 (storage/annotations.py).
    x_nm: list[Annotated[FiniteFloat, Field(gt=0)]]
    y: list[FiniteFloat]


class UvVisAnnotationsIn(BaseModel):
    """The researcher's UV-Vis data for a job, saved in place of what the job had."""

    model_config = ConfigDict(extra="forbid")

    bands: list[UvVisBand] = Field(description=(
        "Measured absorption maxima; the service refuses more than 2,000 with 413."))
    trace: UvVisTraceIn | None = None
    fwhm_ev: FiniteFloat = Field(default=DEFAULT_FWHM_EV, description=FWHM_EV_DESCRIPTION,
                                 json_schema_extra=FWHM_EV_LIMITS)
    shift_ev: FiniteFloat = Field(default=0.0, description=SHIFT_EV_DESCRIPTION,
                                  json_schema_extra=SHIFT_EV_LIMITS)
    axis: Literal["nm", "ev", "cm-1"] = Field(default="nm", description=AXIS_DESCRIPTION)
    base_updated_at: datetime | None = Field(description=(
        "The updated_at of the record this change was based on, or null when it was based on "
        "no saved record. The service answers 409 when the saved record has changed since."))

    @field_validator("fwhm_ev")
    @classmethod
    def _fwhm(cls, value: float) -> float:
        return check_fwhm_ev(value)

    @field_validator("shift_ev")
    @classmethod
    def _shift(cls, value: float) -> float:
        return check_shift_ev(value)


class UvVisMethodOut(BaseModel):
    name: str
    display: str
    default_basis: str
    basis_fixed: bool = Field(description="True when the method is defined with its own basis "
                                          "set, so the basis cannot be chosen.")
    gpu_enabled: bool = Field(description=(
        "True when the UV-Vis step of this method may run on the GPU, because its "
        "GPU-against-CPU engine test passes."))
    pcm_gpu_enabled: bool = Field(description=(
        "True when the step with a solvent model may run on the GPU, because its own "
        "GPU-against-CPU engine test passes."))
    notes: str = Field(description="Plain-language caveats, shown wherever a researcher chooses "
                                   "a method.")
    source: str


class UvVisRefusedOut(BaseModel):
    name: str = Field(description="A ground-state method the UV-Vis step does not offer.")
    display: str
    reason: str = Field(description="Why the UV-Vis step refuses it, in plain words.")


class UvVisDefaultOut(BaseModel):
    label: str = Field(description="The setting's plain name, as the interface prints it, such "
                                   "as \"UV-Vis approximation\".")
    value: Any = Field(description="The value the UV-Vis step uses when the job leaves the "
                                   "setting alone.")
    source: str
    provisional: bool = Field(description="True until a chemist has reviewed the default.")


class SolventOut(BaseModel):
    name: str = Field(description="The name a job input gives in [calculation.uv_vis] solvent.")
    epsilon: float = Field(description="Static dielectric constant ε.")
    refractive_index: float = Field(description="Refractive index n; the optical dielectric "
                                                "constant is n².")
