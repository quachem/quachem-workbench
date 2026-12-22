"""Routes for a job's NMR view: the 1H and 13C shifts of its shieldings with the conversion that
produced them, and a new TMS reference job for its level."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from ..core.bundle import engine_key
from ..core.nmr_level import level_of_result, same_level
from ..core.nmr_regressions import published_regressions
from ..core.nmr_shifts import (
    SHIFT_NUCLEI,
    NmrDisplay,
    NmrShifts,
    TmsConversion,
    choose_conversions,
    shifts_for,
    tms_conversion,
)
from ..core.result import Result
from ..jobs.manager import SubmissionRequest
from ..jobs.references import ReferenceState, reference_state
from ..storage.base import NotFound
from .app import Ctx, Who, _checked_id, errors, finished_result

router = APIRouter(prefix="/api/v1")


class PublishedRegressionOut(BaseModel):
    id: str
    nucleus: Literal["H", "C"]
    label: str
    citation: str


class NmrShiftsOut(NmrShifts):
    published: list[PublishedRegressionOut] = Field(description=(
        "The published regressions fitted at this job's levels, which reference=published:<id> "
        "chooses."))
    reference_job_id: str | None = Field(description="The newest TMS reference job at the "
                                         "job's level; null when there is none.")
    reference_state: ReferenceState = Field(description=(
        "finished: its shieldings convert this job's; pending: it has not finished; failed: it "
        "ended without shieldings; missing: there is none, or it ran on another engine."))


class NmrReferenceOut(BaseModel):
    reference_job_id: str


def _nmr_result(ctx, job_id: str) -> Result:
    result = finished_result(ctx, job_id)
    if result.nmr is None:
        raise NotFound(f"job {job_id} has no NMR shieldings: its input has no "
                       "[calculation.nmr] step, or the step did not finish")
    return result


def _reference(ctx, result: Result) -> tuple[ReferenceState, str | None, TmsConversion | None,
                                              str | None]:
    """(state, reference job ID, TMS conversion when finished at the same engine, a note)."""
    level = level_of_result(result)
    state, spec = reference_state(ctx.storage, level)
    if spec is None:
        return state, None, None, ("No TMS reference job exists at this level. Choose Compute "
                                   "the TMS reference to submit one.")
    if state == "pending":
        return state, spec.job_id, None, (f"The shifts appear when the TMS reference job "
                                          f"{spec.name} has finished.")
    if state == "failed":
        return state, spec.job_id, None, ("The TMS reference job failed. Choose Compute the TMS "
                                          "reference again.")
    reference = finished_result(ctx, spec.job_id)
    if reference.nmr is None or not same_level(level_of_result(reference), level):
        return "missing", spec.job_id, None, (
            "The TMS reference at this level ran on another engine version, so it is not used. "
            "Choose Compute the TMS reference to submit one with this engine.")
    return state, spec.job_id, tms_conversion(reference, spec.job_id, level), None


def nmr_display(ctx, result: Result, policy: str = "auto") -> NmrDisplay | None:
    """The conversions the job's NMR view uses, for its methods paragraph; None for a result
    without shieldings. A conversion that cannot be chosen leaves the paragraph's general
    sentence."""
    if result.nmr is None:
        return None
    try:
        _, _, tms, _ = _reference(ctx, result)
        conversions, _ = choose_conversions(result, policy=policy, tms=tms,
                                            engine=engine_key(result.provenance))
    except (ValueError, NotFound):
        return NmrDisplay()
    return NmrDisplay(conversions=conversions)


@router.get("/jobs/{job_id}/nmr", response_model=NmrShiftsOut,
            responses=errors(404, 409))
def job_nmr(job_id: str, ctx: Ctx, who: Who,
            reference: Annotated[str, Query(description=(
                "How shieldings become shifts: auto (the workbench's fitted regression when one "
                "applies, otherwise TMS), tms, regression, or published:<id>."))] = "auto",
            ) -> NmrShiftsOut:
    """The 1H and 13C shifts of a finished job's NMR shieldings, per atom and per group of
    equivalent atoms, with the conversion of each nucleus and notes that say which and why.
    Other nuclei show shieldings only. Without a finished TMS reference at the job's level and
    without a regression, every shift is null and a note says why. 404 when the result has no
    NMR shieldings; 422 for a published regression that was not fitted at the job's levels."""
    from ..chem.nmr_equivalence import GROUPING_SOURCE, equivalence_groups
    from ..core.errors import InputError

    result = _nmr_result(ctx, job_id)
    state, ref_id, tms, ref_note = _reference(ctx, result)
    try:
        conversions, notes = choose_conversions(result, policy=reference, tms=tms,
                                                engine=engine_key(result.provenance))
    except ValueError as exc:
        raise InputError(str(exc)) from exc
    if ref_note is not None and any(n not in conversions for n in SHIFT_NUCLEI):
        notes.append(ref_note)
    grouping = equivalence_groups(result.final_molecule)
    shifts = shifts_for(result, conversions, grouping.groups, job_id=job_id,
                        rdkit_version=grouping.rdkit_version, grouping_source=GROUPING_SOURCE,
                        warnings=grouping.warnings, notes=notes)
    level = level_of_result(result)
    published = [PublishedRegressionOut(id=r.id, nucleus=r.nucleus,
                                        label=f"{r.source} ({r.program})", citation=r.citation)
                 for nucleus in SHIFT_NUCLEI for r in published_regressions(level, nucleus)]
    return NmrShiftsOut(**shifts.model_dump(), published=published, reference_job_id=ref_id,
                        reference_state=state)


@router.post("/jobs/{job_id}/nmr/reference", response_model=NmrReferenceOut,
             responses=errors(403, 404, 409, validates=False))
def submit_nmr_reference(job_id: str, ctx: Ctx, who: Who) -> NmrReferenceOut:
    """Submit a TMS reference job at the job's level on the job's target, in the "NMR
    references" project, and answer its job ID. A pending reference at the level is answered
    instead of a new one; a failed one, or one that ran on another engine version, is replaced."""
    result = _nmr_result(ctx, job_id)
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    state, ref_id, tms, _ = _reference(ctx, result)
    if state == "pending" or tms is not None:
        return NmrReferenceOut(reference_job_id=ref_id)
    request = SubmissionRequest(project_id=spec.project_id, calculation=spec.calculation,
                                molecules=(), route=who.route, target=spec.target,
                                actor=who.actor)
    new_id = ctx.manager.ensure_reference(request, force=state != "missing" or ref_id is not None)
    return NmrReferenceOut(reference_job_id=new_id)
