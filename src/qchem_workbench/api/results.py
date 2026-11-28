"""Routes for a job's IR tab: the scale factors on offer for its result, and the researcher's IR
data saved with the job (measured peaks, a measured trace, the chosen factor and line width)."""

import dataclasses
from datetime import UTC, datetime

from fastapi import APIRouter
from pydantic import ValidationError

from ..core import scale_factors
from ..core.errors import InputError
from ..storage.annotations import IrAnnotations, IrAnnotationStore, Trace, check_size
from .app import Ctx, Who, _checked_id, _validation_text, errors, finished_result
from .models import IrAnnotationsIn, ScaleFactorOut, ScaleFactorsOut

router = APIRouter(prefix="/api/v1")


@router.get("/jobs/{job_id}/scale-factors", response_model=ScaleFactorsOut,
            responses=errors(404, 409, validates=False))
def job_scale_factors(job_id: str, ctx: Ctx, who: Who) -> ScaleFactorsOut:
    """The frequency scale factors on offer for a finished job's result: the workbench's own
    factor for the job's method and basis set when the validation suite fitted it on the engine
    image that computed the result (otherwise fitted_note says why there is none), and the
    published factors for the method and basis set with their sources. Every factor is
    provisional until the chemist collaborator reviews it."""
    result = finished_result(ctx, job_id)
    calculation = ctx.storage.spec(job_id).calculation
    found = scale_factors.factors_for_job(calculation.value("method"),
                                          calculation.value("basis"),
                                          result.provenance.image.digest)
    return ScaleFactorsOut(
        fitted=ScaleFactorOut(**dataclasses.asdict(found.fitted)) if found.fitted else None,
        fitted_note=found.fitted_note,
        published=[ScaleFactorOut(**dataclasses.asdict(f)) for f in found.published])


def _store(ctx, job_id: str) -> IrAnnotationStore:
    return IrAnnotationStore(ctx.storage.job_path(_checked_id(job_id, "job")))


@router.get("/jobs/{job_id}/ir-annotations", response_model=IrAnnotations,
            responses=errors(404, validates=False))
def job_ir_annotations(job_id: str, ctx: Ctx, who: Who) -> IrAnnotations:
    """The researcher's IR data saved with the job: measured peaks, a measured trace, and the scale
    factor and line width chosen on the IR tab. A job without saved data answers an empty record
    whose updated_at is null."""
    return _store(ctx, job_id).load() or IrAnnotations()


@router.put("/jobs/{job_id}/ir-annotations", response_model=IrAnnotations,
            responses=errors(403, 404, 409, 507))
def save_job_ir_annotations(job_id: str, body: IrAnnotationsIn, ctx: Ctx,
                            who: Who) -> IrAnnotations:
    """Save the researcher's IR data with the job, in place of what it had, as
    <job folder>/researcher/ir.json. The change must name the updated_at of the record it was
    based on (base_updated_at); when another window or the command line has saved since, the
    service answers 409 and saves nothing. More than 2,000 peaks or a trace of more than 20,000
    points is refused with 413 and the reason. A re-run job starts without the data."""
    store = _store(ctx, job_id)
    check_size(len(body.peaks), len(body.trace.x) if body.trace else 0)
    try:
        record = IrAnnotations(
            peaks=body.peaks, trace=Trace(**body.trace.model_dump()) if body.trace else None,
            scale_factor=body.scale_factor, fwhm=body.fwhm, updated_at=datetime.now(UTC),
            route=who.route, actor=who.actor)
    except ValidationError as exc:
        raise InputError(_validation_text(exc.errors())) from exc
    store.save(record, base=body.base_updated_at)
    return record
