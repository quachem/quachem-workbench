"""Routes for a job's IR tab and Export tab: the scale factors on offer for its result, the
researcher's IR data saved with the job (measured peaks, a measured trace, the chosen factor and
line width), and the download for a paper."""

import dataclasses
import logging
from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import ValidationError

from ..core import scale_factors
from ..core.errors import InputError
from ..core.result import Result
from ..jobs.manager import InvalidOperation
from ..storage.annotations import IrAnnotations, IrAnnotationStore, Trace, check_size
from ..storage.base import CorruptRecord
from ..storage.paper import PaperArchive, PaperEntry, paper_zip
from .app import Ctx, Who, _checked_id, _validation_text, errors, finished_result
from .downloads import ZipDownload, zip_response
from .models import IrAnnotationsIn, PaperLinkOut, ScaleFactorOut, ScaleFactorsOut

log = logging.getLogger(__name__)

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


# The download for a paper ------------------------------------------------------------------

PAPER_ZIP_RESPONSE = {
    200: {"description": "The ZIP for a paper. The header X-QCW-Archive-Files says how many files "
                         "it holds.",
          "headers": {"X-QCW-Archive-Files": {"schema": {"type": "integer"}}},
          "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}}


def paper_entry(ctx, job_id: str, result: Result | None) -> PaperEntry:
    """One job of a download for a paper, with the IR data saved with it. An IR record that
    cannot be read is left out, and the service log says why."""
    spec = ctx.storage.spec(job_id)
    calc = spec.calculation
    annotations = None
    try:
        annotations = _store(ctx, job_id).load()
    except CorruptRecord as exc:
        log.warning("the download for a paper leaves out the IR data of job %s: %s", job_id, exc)
    method, basis = calc.value("method"), calc.value("basis")
    # The factors the IR tab offers, so the frequencies are scaled as the IR tab starts.
    offers = (scale_factors.factors_for_job(method, basis, result.provenance.image.digest)
              if result is not None and result.vibrations is not None else None)
    return PaperEntry(job_id=job_id, name=spec.name, task=calc.task.value,
                      method=method, basis=basis, result=result,
                      provisional_defaults=tuple(calc.provisional_defaults()),
                      annotations=annotations, offers=offers)


def paper_download(stem: str, archive: PaperArchive) -> ZipDownload:
    return ZipDownload(stem=f"{stem}-for-paper", archive=archive)


def job_paper_download(ctx, job_id: str) -> ZipDownload:
    result = finished_result(ctx, job_id)
    if result.status != "completed" and not result.keeps_ground_state:
        raise InvalidOperation(f"the calculation of job {job_id} failed, so there is nothing "
                               "to download for a paper")
    entry = paper_entry(ctx, job_id, result)
    return paper_download(entry.name, paper_zip([entry], set_name=None))


def paper_link(ctx, project_id: str, download: ZipDownload) -> PaperLinkOut:
    token = ctx.downloads.issue(project_id, download)
    return PaperLinkOut(url=f"/api/v1/downloads/archive?token={token}",
                        filename=f"{download.stem}.zip", expires_in_seconds=ctx.downloads.ttl,
                        files=download.files, bytes=download.archive.size)


@router.get("/jobs/{job_id}/paper", response_class=Response,
            responses={**errors(404, 409, validates=False), **PAPER_ZIP_RESPONSE})
def job_paper(job_id: str, ctx: Ctx, who: Who) -> Response:
    """A finished job as one ZIP for a paper: the structure (XYZ), the summary (text), the full
    result (JSON), the frequencies scaled by the factor the IR tab starts with (CSV), the measured
    peaks saved with it (JSON), METHODS.md with the methods paragraph and its numbered references,
    and README.txt, which says what each file holds. 409 for a job without a completed result or
    a ZIP above 200 MB."""
    return zip_response(job_paper_download(ctx, _checked_id(job_id, "job")))


@router.post("/jobs/{job_id}/paper-link", response_model=PaperLinkOut,
             responses=errors(403, 404, 409, validates=False))
def job_paper_link(job_id: str, ctx: Ctx, who: Who) -> PaperLinkOut:
    """A single-use link to the ZIP of GET /jobs/{job_id}/paper, for a browser that downloads by
    following a link. The ZIP is built now, so a job that cannot be downloaded answers 409 here;
    the link works once, for 60 seconds."""
    download = job_paper_download(ctx, _checked_id(job_id, "job"))
    return paper_link(ctx, ctx.storage.spec(job_id).project_id, download)
