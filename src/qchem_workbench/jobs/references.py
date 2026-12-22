"""TMS reference jobs for NMR shifts, created on demand and reused (docs/decisions.md, "NMR
references").

The workbench converts shieldings to shifts against tetramethylsilane optimised and computed at
the same levels as the job. It keeps these reference jobs in one project, "NMR references", so
every project reuses them, and submits one the first time a job at a new level is submitted.
The NMR job never waits for its reference: its shifts appear when both have finished.
"""

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from ..core.calculation import CalculationRequest, ResolvedCalculation, Task, resolve
from ..core.methods import METHODS
from ..core.nmr_level import TMS_FORMULA, TMS_SMILES, NmrLevel, level_of_calculation, same_level
from ..core.nmr_step import NmrRequest
from .model import JobSpec, JobState, JobStatus

if TYPE_CHECKING:
    from ..storage.folders import FolderStorage
    from .manager import JobManager, SubmissionRequest

REFERENCE_PROJECT_NAME = "NMR references"
REFERENCE_FOLDER_NAME = "nmr-references"


def reference_project_id(storage: "FolderStorage") -> str | None:
    for info in storage.projects():
        if info.record.name.lower() == REFERENCE_PROJECT_NAME.lower():
            return info.record.project_id
    return None


def _counts(status: JobStatus) -> bool:
    """A reference counts while it may still give shieldings, or once it gave them."""
    if status.state in (JobState.FAILED, JobState.CANCELLED):
        return False
    return status.state != JobState.FINISHED or status.outcome == "completed"


def tms_references(storage: "FolderStorage", level: NmrLevel, *,
                   finished_only: bool) -> list[tuple[JobSpec, JobStatus]]:
    """The TMS reference jobs at the level, oldest first: finished and completed ones only, or
    also the pending ones."""
    project_id = reference_project_id(storage)
    if project_id is None:
        return []
    found = []
    for spec, status in storage.jobs(project_id=project_id):
        if (spec.molecule is None or spec.calculation is None or spec.calculation.nmr is None
                or spec.molecule.formula != TMS_FORMULA or not _counts(status)):
            continue
        if finished_only and status.state != JobState.FINISHED:
            continue
        if same_level(level_of_calculation(spec.calculation), level):
            found.append((spec, status))
    return found


ReferenceState = Literal["finished", "pending", "failed", "missing"]


def reference_state(storage: "FolderStorage", level: NmrLevel
                    ) -> tuple[ReferenceState, JobSpec | None]:
    """The state of the newest TMS reference at the level: "finished" with a completed result,
    "pending" while it may still give one, "failed" when the newest ended without one, or
    "missing" when there is none."""
    project_id = reference_project_id(storage)
    if project_id is None:
        return "missing", None
    newest = None
    for spec, status in storage.jobs(project_id=project_id):
        if (spec.molecule is not None and spec.calculation is not None
                and spec.calculation.nmr is not None and spec.molecule.formula == TMS_FORMULA
                and same_level(level_of_calculation(spec.calculation), level)):
            newest = (spec, status)
    if newest is None:
        return "missing", None
    spec, status = newest
    if not _counts(status):
        return "failed", spec
    return ("finished" if status.state == JobState.FINISHED else "pending"), spec


def reference_request(calc: ResolvedCalculation) -> ResolvedCalculation:
    """The TMS reference calculation for a job's calculation: an optimisation with the job's
    ground-state method, basis and grid level and the same NMR step."""
    method = calc.value("method")
    spec = METHODS[method]
    nmr = calc.nmr
    return resolve(CalculationRequest(
        task=Task.OPT, method=method,
        basis=None if spec.basis_fixed else calc.value("basis"),
        grid_level=None if spec.kind == "hf" else calc.value("grid_level"),
        device=calc.value("device"),
        nmr=NmrRequest(method=nmr["method"].value, basis=nmr["basis"].value,
                       grid_level=nmr["grid_level"].value)))


def ensure_tms_reference(manager: "JobManager", request: "SubmissionRequest",
                         folder: Callable[[], Path], *, force: bool = False) -> str | None:
    """The job ID of a TMS reference at the level of the request's calculation: a finished or
    pending one when it exists, otherwise a new job in the "NMR references" project (created in
    folder() when absent) on the request's target, route and actor. None for a request without
    an NMR step, and for a submission into the references project itself. force submits a new
    reference even when one exists, for a finished reference that another engine computed."""
    from ..chem.smiles import molecule_from_smiles
    from .manager import NewJob, SubmissionRequest

    calc = request.calculation
    if calc is None or calc.nmr is None:
        return None
    storage = manager.storage
    project_id = reference_project_id(storage)
    if project_id == request.project_id:
        return None
    level = level_of_calculation(calc)
    existing = [] if force else tms_references(storage, level, finished_only=False)
    if existing:
        return existing[-1][0].job_id
    if project_id is None:
        project_id = storage.create_project(REFERENCE_PROJECT_NAME, folder(),
                                            route=request.route,
                                            actor=request.actor).record.project_id
    tms = molecule_from_smiles(TMS_SMILES, name="TMS")
    [view] = manager.submit(SubmissionRequest(
        project_id=project_id, calculation=reference_request(calc),
        molecules=(NewJob(name=f"TMS reference, {level.label()}", molecule=tms),),
        route=request.route, target=request.target, actor=request.actor,
        approval_reasons=request.approval_reasons))
    return view.spec.job_id
