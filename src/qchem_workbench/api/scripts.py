"""Routes for a script job's output files, its log and its script.

A download serves only a file the job's result lists, or the script's log, script.log. The
service opens it inside the job's output folder one path part at a time and refuses any part
that is a symbolic link, so a link the script left in output/files is never followed, and a
request can name no file outside that folder. A listed file is served only while its size and
SHA-256 match the result's record."""

import hashlib
import os
import stat
from collections.abc import Iterator
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..core.bundle import FILES_DIR, OUTPUT_DIR, SCRIPT_LOG
from ..jobs.manager import InvalidOperation
from ..script_templates import list_templates
from ..storage.base import NotFound
from .app import Ctx, Who, _checked_id, errors, finished_script_result
from .downloads import attachment
from .models import OutputFileOut, ScriptFilesOut, ScriptOut, ScriptTemplateOut

router = APIRouter(prefix="/api/v1")

_CHUNK = 256 * 1024
# O_NOFOLLOW where the system has it; elsewhere the lstat of every part stands alone.
_OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)


class _Refused(Exception):
    """The file cannot be served: the message says why."""


def _open_inside(base: Path, parts: list[str]) -> tuple[int, int]:
    """Open base/parts... for reading, refusing a part that is a symbolic link, a folder that is
    not a folder, and a last part that is not a regular file. `base` itself must be a real
    folder. Returns the open descriptor and the file's size."""
    current = base
    for index, part in enumerate(["", *parts]):
        current = current / part if part else current
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            raise _Refused("is missing") from None
        except OSError as exc:
            raise _Refused(f"cannot be read ({exc.strerror or exc})") from None
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0):
            raise _Refused("is reached through a link, which the service does not follow")
        last = index == len(parts)
        if not last and not stat.S_ISDIR(info.st_mode):
            raise _Refused("is reached through a part that is not a folder")
        if last and not stat.S_ISREG(info.st_mode):
            raise _Refused("is not a regular file")
    try:
        fd = os.open(current, _OPEN_FLAGS)
    except OSError as exc:  # ELOOP: a link put in place after the check
        raise _Refused(f"cannot be opened ({exc.strerror or exc})") from None
    opened = os.fstat(fd)
    if not stat.S_ISREG(opened.st_mode) or (
            info.st_ino and opened.st_ino and (info.st_ino, info.st_dev)
            != (opened.st_ino, opened.st_dev)):
        os.close(fd)
        raise _Refused("changed while it was opened")
    return fd, opened.st_size


def _digest(fd: int) -> str:
    sha = hashlib.sha256()
    os.lseek(fd, 0, os.SEEK_SET)
    while chunk := os.read(fd, _CHUNK):
        sha.update(chunk)
    os.lseek(fd, 0, os.SEEK_SET)
    return sha.hexdigest()


def _stream(fd: int) -> Iterator[bytes]:
    try:
        while chunk := os.read(fd, _CHUNK):
            yield chunk
    finally:
        os.close(fd)


def _log_entry(output: Path) -> OutputFileOut | None:
    """script.log by its size and SHA-256, or None when it is missing or cannot be served."""
    try:
        fd, size = _open_inside(output, [SCRIPT_LOG])
    except _Refused:
        return None
    try:
        return OutputFileOut(path=SCRIPT_LOG, bytes=size, sha256=_digest(fd))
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
    if path in listed:
        record, parts = listed[path], [FILES_DIR, *path.split("/")]
    elif path == SCRIPT_LOG:
        record, parts = None, [SCRIPT_LOG]
    else:
        raise NotFound(f"job {job_id} has no output file {path!r}; GET /jobs/{job_id}/files "
                       "lists its files")
    try:
        fd, size = _open_inside(output, parts)
    except _Refused as exc:
        raise InvalidOperation(f"the output file {path} of job {job_id} {exc}") from None
    try:
        if record is not None and (size != record.bytes or _digest(fd) != record.sha256):
            raise InvalidOperation(f"the output file {path} of job {job_id} has changed since "
                                   "the job finished: its size or SHA-256 differs from the "
                                   "result's record")
    except BaseException:
        os.close(fd)
        raise
    return StreamingResponse(_stream(fd), media_type="application/octet-stream",
                             headers={"Content-Disposition": attachment(path.split("/")[-1]),
                                      "Content-Length": str(size)})


@router.get("/jobs/{job_id}/script", response_model=ScriptOut,
            responses=errors(404, 409, validates=False))
def job_script(job_id: str, ctx: Ctx, who: Who) -> ScriptOut:
    """A script job's script as the job runs it, with its device, its time limit and its input
    files by size and SHA-256. 409 for a calculation."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    script = spec.script
    if script is None:
        raise InvalidOperation(f"job {job_id} runs a calculation, which has no script")
    return ScriptOut(job_id=job_id, name=script.name, text=script.text, sha256=script.sha256,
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
