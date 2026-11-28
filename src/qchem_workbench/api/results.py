"""Routes for a finished job's IR tab: the scale factors on offer for its result."""

import dataclasses

from fastapi import APIRouter

from ..core import scale_factors
from .app import Ctx, Who, errors, finished_result
from .models import ScaleFactorOut, ScaleFactorsOut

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
