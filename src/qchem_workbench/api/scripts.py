"""Routes for a script job's output files and its log, and for a job's script.

A download serves only a file the job's result lists, or the script's log, script.log. The
service opens it inside the job's output folder one path part at a time and refuses any part
that is a symbolic link, so a link the script left in output/files is never followed, and a
request can name no file outside that folder. A listed file is served only while its size and
SHA-256 match the result's record."""

import os
from collections.abc import Iterator
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..core.bundle import OUTPUT_DIR, SCRIPT_LOG
from ..core.script import DEFAULT_TIME_LIMIT_MINUTES, sha256_hex
from ..jobs.manager import InvalidOperation
from ..saved_script import (
    OTHER_ENGINE_REFUSAL,
    PERIODIC_REFUSAL,
    SavedScript,
    ScriptRefused,
    save_as_script,
)
from ..script_templates import list_templates
from ..storage.base import NotFound
from ..storage.output_files import CHUNK, OutputFileRefused, file_digest, open_inside, open_listed
from .app import Ctx, Who, _checked_id, errors, finished_result, finished_script_result
from .downloads import attachment
from .models import OutputFileOut, ScriptFilesOut, ScriptOut, ScriptTemplateOut

router = APIRouter(prefix="/api/v1")


def _stream(fd: int) -> Iterator[bytes]:
    try:
        while chunk := os.read(fd, CHUNK):
            yield chunk
    finally:
        os.close(fd)


def _log_entry(output: Path) -> OutputFileOut | None:
    """script.log by its size and SHA-256, or None when it is missing or cannot be served."""
    try:
        fd, size = open_inside(output, [SCRIPT_LOG])
    except OutputFileRefused:
        return None
    try:
        return OutputFileOut(path=SCRIPT_LOG, bytes=size, sha256=file_digest(fd))
    finally:
        os.close(fd)


def _notes(ctx, job_id: str) -> list[str]:
    return [u.note for u in ctx.storage.spec(job_id).unvalidated_notes()]


@router.get("/jobs/{job_id}/files", response_model=ScriptFilesOut,
            responses=errors(404, 409, validates=False))
def job_files(job_id: str, ctx: Ctx, who: Who) -> ScriptFilesOut:
    """The files a finished script job wrote, as its result lists them by path, size and
    SHA-256, then the script's log, script.log. 409 for a calculation and before the job has
    finished."""
    result = finished_script_result(ctx, job_id)
    files = [OutputFileOut(path=f.path, bytes=f.bytes, sha256=f.sha256) for f in result.files]
    log = _log_entry(ctx.storage.bundle_dir(job_id) / OUTPUT_DIR)
    return ScriptFilesOut(job_id=job_id, unvalidated_notes=_notes(ctx, job_id),
                          files=files + ([log] if log is not None else []))


@router.get("/jobs/{job_id}/files/{path:path}", response_class=StreamingResponse,
            responses={**errors(404, 409, validates=False),
                       200: {"description": "The file's bytes, as an attachment.",
                             "content": {"application/octet-stream": {
                                 "schema": {"type": "string", "format": "binary"}}}}})
def job_file(job_id: str, path: str, ctx: Ctx, who: Who) -> StreamingResponse:
    """One file of a finished script job, as an attachment: a path that GET
    /jobs/{job_id}/files lists, such as plots/scan.png, or script.log. 404 for any other name.
    409 when the file is missing, is reached through a symbolic link, or no longer has the size
    and SHA-256 the result records."""
    result = finished_script_result(ctx, _checked_id(job_id, "job"))
    output = ctx.storage.bundle_dir(job_id) / OUTPUT_DIR
    listed = {f.path: f for f in result.files}
    if path not in listed and path != SCRIPT_LOG:
        raise NotFound(f"job {job_id} has no output file {path!r}; GET /jobs/{job_id}/files "
                       "lists its files")
    try:
        fd, size = (open_listed(output, listed[path]) if path in listed
                    else open_inside(output, [SCRIPT_LOG]))
    except OutputFileRefused as exc:
        raise InvalidOperation(f"the output file {path} of job {job_id} {exc}") from None
    return StreamingResponse(_stream(fd), media_type="application/octet-stream",
                             headers={"Content-Disposition": attachment(path.split("/")[-1]),
                                      "Content-Length": str(size)})


def _saved_script(ctx, job_id: str, spec) -> SavedScript:
    try:
        if spec.periodic is not None:
            raise ScriptRefused(PERIODIC_REFUSAL)
        if spec.calculation is None:
            raise ScriptRefused(OTHER_ENGINE_REFUSAL)
        return save_as_script(spec.name, spec.molecule, finished_result(ctx, job_id))
    except ScriptRefused as exc:
        raise InvalidOperation(f"the workbench cannot save job {job_id} as a script: "
                               f"{exc}") from None


@router.get("/jobs/{job_id}/script", response_model=ScriptOut,
            responses=errors(404, 409, validates=False))
def job_script(job_id: str, ctx: Ctx, who: Who) -> ScriptOut:
    """A script job's script as the job runs it, with its device, its time limit and its input
    files by size and SHA-256 (origin submitted). For a finished calculation, the plain PySCF
    script that runs the same calculation (origin generated), which a new script job can run.
    409 with the reason for a calculation that has not finished, that failed, or whose numbers
    a script would not repeat, such as a QM/MM job."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    script = spec.script
    if script is None:
        saved = _saved_script(ctx, job_id, spec)
        return ScriptOut(job_id=job_id, origin="generated", name=saved.file_name, text=saved.text,
                         sha256=sha256_hex(saved.text.encode("utf-8")), device=saved.device,
                         time_limit_minutes=DEFAULT_TIME_LIMIT_MINUTES, inputs=[])
    return ScriptOut(job_id=job_id, origin="submitted", name=script.name, text=script.text,
                     sha256=script.sha256,
                     device=script.device,
                     time_limit_minutes=script.time_limit_minutes.value,
                     inputs=list(script.inputs))


@router.get("/script-templates", response_model=list[ScriptTemplateOut],
            responses=errors(validates=False))
def script_templates(ctx: Ctx, who: Who) -> list[ScriptTemplateOut]:
    """The starter templates for a script job, in the order of the presets: single point,
    optimisation, optimisation with frequencies and UV-Vis. Each is a PySCF script that reads
    the job's structure and reports through qcw_script; its method and basis set are
    examples."""
    return [ScriptTemplateOut(id=t.id, title=t.title, description=t.description,
                              file_name=t.file_name, text=t.text,
                              needs_structure=t.needs_structure, device=t.device)
            for t in list_templates()]
