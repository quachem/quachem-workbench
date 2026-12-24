"""Routes for a job's IR tab, UV-Vis view and Export tab: the scale factors on offer for its
result, the researcher's IR data saved with the job (measured peaks, a measured trace, the chosen
factor and line width), the researcher's UV-Vis data (measured bands, a measured trace, the
broadening width, the energy shift and the axis), the job's spectra as files, and the download
for a paper."""

import contextlib
import dataclasses
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import ValidationError

from ..core import scale_factors
from ..core.bundle import OUTPUT_DIR, STRUCTURE_XYZ, engine_key, structure_files
from ..core.errors import InputError
from ..core.periodic_exports import bands_csv, dos_csv
from ..core.result import Result
from ..core.spectrum_files import (
    DEFAULT_IR_FWHM_CM1,
    NoSpectrum,
    ir_csv,
    ir_jcamp,
    uv_vis_csv,
    uv_vis_jcamp,
)
from ..core.validation_status import result_notes
from ..jobs.manager import InvalidOperation
from ..saved_script import ScriptRefused, save_as_script
from ..storage.annotations import (
    IrAnnotations,
    IrAnnotationStore,
    Trace,
    UvVisAnnotations,
    UvVisAnnotationStore,
    UvVisTrace,
    check_size,
)
from ..storage.base import CorruptRecord, NotFound
from ..storage.output_files import OutputFileRefused
from ..storage.paper import (
    PaperArchive,
    PaperEntry,
    ScriptPaperEntry,
    paper_zip,
    script_paper_zip,
)
from ..storage.periodic_paper import periodic_paper_zip
from .app import (
    Ctx,
    Who,
    _checked_id,
    _validation_text,
    errors,
    finished_periodic_result,
    finished_result,
    finished_script_result,
    uv_vis_display,
)
from .downloads import ZipDownload, zip_response
from .models import (
    IrAnnotationsIn,
    PaperLinkOut,
    ScaleFactorOut,
    ScaleFactorsOut,
    UvVisAnnotationsIn,
)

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
                                          engine_key(result.provenance))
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
            scale_factor=body.scale_factor, fwhm=body.fwhm, route=who.route, actor=who.actor)
    except ValidationError as exc:
        raise InputError(_validation_text(exc.errors())) from exc
    return store.save(record, base=body.base_updated_at)


# The researcher's UV-Vis data saved with a job ----------------------------------------------

def _uv_store(ctx, job_id: str) -> UvVisAnnotationStore:
    return UvVisAnnotationStore(ctx.storage.job_path(_checked_id(job_id, "job")))


@router.get("/jobs/{job_id}/uv-vis-annotations", response_model=UvVisAnnotations,
            responses=errors(404, validates=False))
def job_uv_vis_annotations(job_id: str, ctx: Ctx, who: Who) -> UvVisAnnotations:
    """The researcher's UV-Vis data saved with the job: measured bands, a measured trace, and
    the broadening width, energy shift and axis chosen on the UV-Vis view. A job without saved
    data answers a record of the defaults (0.3 eV width, no shift, wavelength axis) whose
    updated_at is null."""
    return _uv_store(ctx, job_id).load() or UvVisAnnotations()


@router.put("/jobs/{job_id}/uv-vis-annotations", response_model=UvVisAnnotations,
            responses=errors(403, 404, 409, 507))
def save_job_uv_vis_annotations(job_id: str, body: UvVisAnnotationsIn, ctx: Ctx,
                                who: Who) -> UvVisAnnotations:
    """Save the researcher's UV-Vis data with the job, in place of what it had, as
    <job folder>/researcher/uv-vis.json. The methods paragraph and the spectrum files then state
    the saved width and shift. When the change names the updated_at of the record it was based
    on (base_updated_at) and another window or the command line has saved since, the service
    answers 409 and saves nothing. More than 2,000 bands or a trace of more than 20,000 points
    is refused with 413 and the reason. A re-run job starts without the data."""
    store = _uv_store(ctx, job_id)
    check_size(len(body.bands), len(body.trace.x_nm) if body.trace else 0, kind="uv-vis")
    try:
        record = UvVisAnnotations(
            bands=body.bands,
            trace=UvVisTrace(**body.trace.model_dump()) if body.trace else None,
            fwhm_ev=body.fwhm_ev, shift_ev=body.shift_ev, axis=body.axis,
            route=who.route, actor=who.actor)
    except ValidationError as exc:
        raise InputError(_validation_text(exc.errors())) from exc
    return store.save(record, base=body.base_updated_at)


# A job's spectra as files ------------------------------------------------------------------

SPECTRUM_TYPES = {"csv": "text/csv; charset=utf-8",
                  "jcamp": "chemical/x-jcamp-dx; charset=utf-8"}
SPECTRUM_RESPONSE = {
    200: {"description": "The spectrum as CSV or JCAMP-DX text.",
          "content": {"text/csv": {"schema": {"type": "string"}},
                      "chemical/x-jcamp-dx": {"schema": {"type": "string"}}}}}


SpectrumKind = Literal["uv-vis", "ir", "bands", "dos"]


def spectrum_text(ctx, job_id: str, kind: SpectrumKind,
                  fmt: Literal["csv", "jcamp"]) -> str:
    """The job's spectrum file as GET /jobs/{job_id}/spectrum serves it."""
    if kind in ("bands", "dos"):
        if fmt != "csv":
            raise InputError(f"{kind} is written as csv only")
        found = finished_periodic_result(ctx, job_id)
        try:
            return (bands_csv if kind == "bands" else dos_csv)(ctx.storage.spec(job_id).name,
                                                              found)
        except NoSpectrum as exc:
            raise NotFound(str(exc)) from exc
    result = finished_result(ctx, job_id)
    spec = ctx.storage.spec(job_id)
    try:
        if kind == "uv-vis":
            display = uv_vis_display(ctx, job_id)
            return (uv_vis_csv if fmt == "csv" else uv_vis_jcamp)(spec.name, result, display)
        calc = spec.calculation
        saved = _store(ctx, job_id).load()
        offers = (scale_factors.factors_for_job(calc.value("method"), calc.value("basis"),
                                                engine_key(result.provenance))
                  if result.vibrations is not None else None)
        factor = scale_factors.starting_factor(saved.scale_factor if saved else None, offers)
        fwhm = (saved.fwhm if saved is not None and saved.fwhm is not None
                else DEFAULT_IR_FWHM_CM1)
        return (ir_csv if fmt == "csv" else ir_jcamp)(spec.name, result, factor, fwhm)
    except NoSpectrum as exc:
        raise NotFound(str(exc)) from exc


@router.get("/jobs/{job_id}/spectrum", response_class=Response,
            responses={**errors(404, 409), **SPECTRUM_RESPONSE})
def job_spectrum(job_id: str, ctx: Ctx, who: Who,
                 kind: Annotated[SpectrumKind, Query(description=(
                     "uv-vis: the broadened UV-Vis spectrum, molar absorption coefficient in "
                     "L mol-1 cm-1 from 190 to 800 nm; ir: the broadened IR spectrum from 400 "
                     "to 4000 cm-1; bands: a periodic job's band structure, in eV relative to "
                     "the valence-band maximum; dos: its density of states, total and per "
                     "element. bands and dos are csv only."))],
                 format: Annotated[Literal["csv", "jcamp"], Query(description=(
                     "csv for text/csv, jcamp for JCAMP-DX (chemical/x-jcamp-dx)."))] = "csv",
                 ) -> Response:
    """A finished job's spectrum as a file. The UV-Vis spectrum uses the broadening width and
    energy shift saved with the job; the IR spectrum uses the saved scale factor and line width,
    otherwise the factor and width the IR tab starts with. Each file states its width, shift or
    factor in its header. 404 when the result has no finished excited states (for uv-vis), for
    example because its UV-Vis step failed, or no frequencies (for ir); 409 when the job has no
    result, or for bands and dos when it is not a periodic job."""
    text = spectrum_text(ctx, _checked_id(job_id, "job"), kind, format)
    return Response(content=text.encode("utf-8"), media_type=SPECTRUM_TYPES[format])


# The download for a paper ------------------------------------------------------------------

PAPER_ZIP_RESPONSE = {
    200: {"description": "The ZIP for a paper. The header X-QCW-Archive-Files says how many files "
                         "it holds.",
          "headers": {"X-QCW-Archive-Files": {"schema": {"type": "integer"}}},
          "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}}


def paper_entry(ctx, job_id: str, result: Result | None) -> PaperEntry:
    """One job of a download for a paper, with the IR and UV-Vis data saved with it. A record
    that cannot be read is left out, and the service log says why."""
    spec = ctx.storage.spec(job_id)
    calc = spec.calculation
    annotations = uv_vis = None
    try:
        annotations = _store(ctx, job_id).load()
    except CorruptRecord as exc:
        log.warning("the download for a paper leaves out the IR data of job %s: %s", job_id, exc)
    try:
        uv_vis = _uv_store(ctx, job_id).load()
    except CorruptRecord as exc:
        log.warning("the download for a paper leaves out the UV-Vis data of job %s: %s", job_id,
                    exc)
    method, basis = calc.value("method"), calc.value("basis")
    # The factors the IR tab offers, so the frequencies are scaled as the IR tab starts.
    offers = (scale_factors.factors_for_job(method, basis, engine_key(result.provenance))
              if result is not None and result.vibrations is not None else None)
    nmr_files: tuple[tuple[str, str], ...] = ()
    if result is not None and result.nmr is not None:
        from .nmr import paper_nmr_files

        nmr_files = paper_nmr_files(ctx, job_id, spec.name)
    script = None
    if result is not None:
        with contextlib.suppress(ScriptRefused):
            saved = save_as_script(spec.name, spec.molecule, result)
            script = (saved.file_name, saved.text)
    return PaperEntry(job_id=job_id, name=spec.name, task=calc.task.value, script=script,
                      method=method, basis=basis, result=result,
                      provisional_defaults=tuple(calc.provisional_defaults()),
                      annotations=annotations, offers=offers, uv_vis=uv_vis,
                      nmr_files=nmr_files,
                      unvalidated=tuple(result_notes(
                          (u.note for u in spec.unvalidated_notes()), result)))


def paper_download(stem: str, archive: PaperArchive) -> ZipDownload:
    return ZipDownload(stem=f"{stem}-for-paper", archive=archive)


def script_paper_download(ctx, job_id: str) -> ZipDownload:
    """The download for a paper of a finished script job: its script, input files, structure,
    the output files its result lists, its log, its result and README.txt. 409 when the script
    failed, an input file no longer matches its record, or an output file is missing, is
    reached through a link or no longer matches the result's record."""
    result = finished_script_result(ctx, job_id)
    if result.status != "completed":
        raise InvalidOperation(f"the script of job {job_id} failed, so there is nothing to "
                               "download for a paper")
    spec = ctx.storage.spec(job_id)
    try:
        inputs = ctx.storage.script_inputs(job_id)
    except ValueError as exc:
        raise InvalidOperation(str(exc)) from exc
    entry = ScriptPaperEntry(
        job_id=job_id, name=spec.name, result=result, script_name=spec.script.name,
        script_text=spec.script.text, inputs=tuple(inputs.items()),
        structure_xyz=(structure_files(spec.molecule)[STRUCTURE_XYZ]
                       if spec.molecule is not None else None),
        output=ctx.storage.bundle_dir(job_id) / OUTPUT_DIR,
        unvalidated=tuple(result_notes((u.note for u in spec.unvalidated_notes()), result)))
    try:
        archive = script_paper_zip(entry)
    except OutputFileRefused as exc:
        raise InvalidOperation(f"the output file {exc.path} of job {job_id} {exc}") from None
    return paper_download(entry.name, archive)


def job_paper_download(ctx, job_id: str) -> ZipDownload:
    if ctx.storage.spec(job_id).script is not None:
        return script_paper_download(ctx, job_id)
    spec = ctx.storage.spec(job_id)
    if spec.periodic is not None:
        found = finished_periodic_result(ctx, job_id)
        if found.status != "completed":
            raise InvalidOperation(f"the calculation of job {job_id} failed, so there is "
                                   "nothing to download for a paper")
        return paper_download(spec.name, periodic_paper_zip(
            job_id, spec.name, found, [u.note for u in spec.unvalidated_notes()]))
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
    peaks saved with it (JSON), the PySCF script that runs the same calculation when the
    workbench can write one, the UV-Vis spectrum broadened with the saved width and shift and
    the excited states (CSV, when the UV-Vis step finished with states), the measured UV-Vis bands
    saved with it (JSON), METHODS.md with the methods paragraph and its numbered references, and
    README.txt, which says what each file holds. For a script job the ZIP holds one folder with
    the script, its input files, its structure, the output files its result lists, its log, its
    result (JSON) and README.txt with the label "Computed by your script", the job's notes, the
    methods sentence and a docker run line for the same engine image; an output file is read
    only while its size and SHA-256 match the result's record, and never through a link. 409 for
    a job without a completed result, an output file that is missing or changed, or a ZIP above
    200 MB."""
    return zip_response(job_paper_download(ctx, _checked_id(job_id, "job")))


@router.post("/jobs/{job_id}/paper-link", response_model=PaperLinkOut,
             responses=errors(403, 404, 409, validates=False))
def job_paper_link(job_id: str, ctx: Ctx, who: Who) -> PaperLinkOut:
    """A single-use link to the ZIP of GET /jobs/{job_id}/paper, for a browser that downloads by
    following a link. The ZIP is built now, so a job that cannot be downloaded answers 409 here;
    the link works once, for 60 seconds."""
    download = job_paper_download(ctx, _checked_id(job_id, "job"))
    return paper_link(ctx, ctx.storage.spec(job_id).project_id, download)
