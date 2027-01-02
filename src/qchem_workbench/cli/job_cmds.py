"""qcw submit, qcw jobs ... and qcw sets ...: jobs through the workbench service."""

import base64
import json
import queue
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote

import typer
from pydantic import ValidationError

from ..api.models import MAX_FILE_PATH_CHARS, MAX_TRACE_POINTS, RELATIVE_PATH_PATTERN
from ..chem.materialise import build_molecules
from ..core.basis import check_basis_covers, check_method_basis_covers
from ..core.calculation import resolve
from ..core.elastic import VOIGT_NAMES
from ..core.elastic_sets import ElasticConstants, elastic_lines
from ..core.eos_sets import EquationOfState, fit_lines, percent_text
from ..core.errors import InputError, SettingError
from ..core.inputfile import (
    JobInput,
    crystal_file,
    load_job_input,
    prepare_payload,
    qmmm_payload,
    referenced_files,
    refuse_roles,
    script_payload,
)
from ..core.isomers import (
    Conditions,
    EnergyUnit,
    conditions_text,
    convert,
)
from ..core.magnetic_sets import MagneticOrders, order_lines
from ..core.methods import METHODS
from ..core.minimum import not_minimum_label
from ..core.molecule import format_xyz
from ..core.nmr_step import check_nmr_basis_covers
from ..core.periodic_result import PeriodicResult
from ..core.periodic_summary import periodic_summary_lines
from ..core.qmmm import QmmmRequest
from ..core.qmmm_job import prepare_qmmm_job
from ..core.qmmm_methods import qmmm_methods_paragraph
from ..core.qmmm_result import QmmmResult
from ..core.script import resolve_script
from ..core.ts_settings import check_scan_atoms
from ..core.units import HARTREE_TO_EV, HARTREE_TO_KJ_PER_MOL
from ..structio.crystals import periodic_jobs
from . import common
from .client import ApiError, ServiceClient, ServiceUnavailable, parse_events
from .common import (
    EXIT_APPROVAL,
    EXIT_FAILED,
    EXIT_INPUT,
    EXIT_OK,
    EXIT_TIMEOUT,
    ActorOption,
    AllOption,
    DeviceChoice,
    JsonOption,
    OffsetOption,
    api,
    count_line,
    emit,
    fail,
    fetch_page,
)
from .documents import document
from .interaction import interactive

# Without the event stream, and while jobs wait on an unreachable target, the jobs are read
# at most once in this many seconds; with the stream, a listing every RESYNC_SECONDS catches
# any change an event missed.
POLL_SECONDS = 2.0
RESYNC_SECONDS = 30.0
BATCH = 100  # job IDs in one listing request (api/models.py, MAX_JOB_ID_FILTER)
# A wait rides through a restart of the service: it keeps trying for this long, once a second.
RIDE_THROUGH_SECONDS = 60.0
RETRY_SECONDS = 1.0
UNAVAILABLE_GRACE = 10.0  # seconds every unfinished job must wait on an unreachable target
TERMINAL = {"finished", "failed", "cancelled"}
# The largest page GET /jobs and GET /sets answer (api/app.py, list_jobs and list_sets).
JOB_PAGE = 1000
SET_PAGE = 200
NAME_TAKEN = "a project named "

jobs_app = typer.Typer(no_args_is_help=True, help="List, follow and change jobs.")
sets_app = typer.Typer(no_args_is_help=True,
                       help="Show, cancel and reschedule job sets.")


def _url(*parts: str) -> str:
    """An API path whose job, set or project parts are quoted, so a typed ID never names
    another route."""
    return "/" + "/".join(quote(p, safe="") for p in parts)


def validation_message(source: Path, exc: ValidationError) -> str:
    details = "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors())
    return f"{source}: {details}"


def _check_file_name(source: Path, name: str) -> None:
    """The service accepts an XYZ file only under the relative path the input gives it, in the
    form the API's contract states (api/models.py, RELATIVE_PATH_PATTERN)."""
    if len(name) > MAX_FILE_PATH_CHARS or re.fullmatch(RELATIVE_PATH_PATTERN, name) is None:
        raise InputError(
            f'{source}: xyz_file "{name}" must be a relative path such as geoms/water.xyz: '
            "names joined by '/', without '.' or '..', an empty part, a leading '/', a drive "
            "letter, a ':' or a backslash")


def _qmmm_files(job: JobInput, device: str | None) -> dict[str, str]:
    """Check each setup of a [qmmm] table as the service will, and return the setup, system and
    topology files by name as base64 text for the request body."""
    table = job.qmmm
    request = QmmmRequest.model_validate(table.model_dump(exclude={"setup", "system",
                                                                   "topology"}))
    if device is not None:
        request = request.model_copy(update={"device": device})
    setups, system, topology = qmmm_payload(job)
    for name, setup in setups:
        prepare_qmmm_job(system, setup, request, topology, source=f"{job.source_path}: {name}")
    raw = {table.system: system, **({table.topology: topology} if table.topology else {})}
    for name in table.setup_names():
        raw[name] = (job.base_dir / name).read_bytes()
    return {name: base64.b64encode(data).decode("ascii") for name, data in raw.items()}


def read_input(path: Path, as_json: bool,
               device: str | None = None) -> tuple[str, dict[str, str], dict[str, str]]:
    """Check a job input and the files it names on this computer, so that errors name the
    local files. Return its text, the XYZ files keyed by the xyz_file path as written in the
    input (as the service matches them), and, for a script job, the script and its input files
    keyed by name as base64 text for the request body."""
    try:
        job = load_job_input(path)
        for name in referenced_files(job):
            _check_file_name(path, name)
        script_files: dict[str, str] = {}
        if job.script is not None:
            request = job.script
            if device is not None:
                if device not in ("cpu", "gpu"):
                    raise InputError(f"{path}: a script job runs on cpu or gpu, so --device "
                                     f"{device} does not apply to it")
                request = request.model_copy(update={"device": device})
            text, inputs = script_payload(job)
            try:
                resolve_script(request, text, inputs)
            except InputError as exc:
                raise InputError(f"{path}: {exc}") from exc
            build_molecules(job)
            script_files = {name: base64.b64encode(data).decode("ascii") for name, data in
                            {request.file: text.encode("utf-8"), **inputs}.items()}
        elif job.qmmm is not None:
            script_files = _qmmm_files(job, device)
        elif job.periodic is not None:
            periodic_jobs(job, device)
            script_files = {c.file: base64.b64encode(crystal_file(job, c)).decode("ascii")
                            for c in job.crystals if c.file is not None}
        elif job.prepare is not None:
            script_files = {job.prepare.structure: base64.b64encode(
                prepare_payload(job)).decode("ascii")}
        else:
            _check_calculation(job, device)
        files = {}
        for name in referenced_files(job):
            try:
                files[name] = (job.base_dir / name).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise InputError(f"{path}: cannot read XYZ file {job.base_dir / name}: "
                                 f"{exc}") from exc
        return Path(path).read_text(encoding="utf-8"), files, script_files
    except InputError as exc:
        fail(str(exc), EXIT_INPUT, as_json)
    except SettingError as exc:
        fail(f"{path}: {exc}", EXIT_INPUT, as_json)
    except ValidationError as exc:
        fail(validation_message(path, exc), EXIT_INPUT, as_json)


def _check_calculation(job: JobInput, device: str | None) -> None:
    """Resolve a calculation and check that its basis set covers every molecule's elements."""
    refuse_roles(job)
    request = job.calculation
    if device is not None:
        request = request.model_copy(update={"device": device})
    calc = resolve(request)
    molecules = build_molecules(job)
    method = calc.value("method")
    problems = []
    for molecule in molecules:
        try:
            if METHODS[method].basis_fixed:
                check_method_basis_covers(method, molecule.elements)
            else:
                check_basis_covers(calc.value("basis"), molecule.elements)
            if calc.scan is not None:
                check_scan_atoms(molecule, calc.scan)
            if calc.nmr is not None:
                check_nmr_basis_covers(calc.nmr, molecule.elements)
        except SettingError as exc:
            problems.append(f"molecule {molecule.name!r}: {exc}")
    if problems:
        raise SettingError("; ".join(problems))


def _same_folder(a: str | Path, b: Path) -> bool:
    try:
        return Path(a).resolve() == b
    except OSError:
        return False


def _registered_project(client: ServiceClient, folder: Path) -> str | None:
    for project in client.get("/projects"):
        if _same_folder(project["path"], folder):
            return project["project_id"]
    return None


def project_for_folder(client: ServiceClient, folder: Path) -> str:
    """The project in `folder`: registered already, registered now, or created there. A new
    project is named after the folder; when another project has that name, the parent folder's
    name is added, then a number. Several `qcw run --out` commands for one new folder can run at
    once: when another command creates or registers the project first, the service refuses this
    one with 409, and the project the other command made is used."""
    folder = Path(folder).resolve()
    found = _registered_project(client, folder)
    if found is not None:
        return found
    try:
        if (folder / "project.json").is_file():
            return client.post("/projects/register", {"path": str(folder)})["project_id"]
    except ApiError as exc:
        if exc.status == 409 and (found := _registered_project(client, folder)) is not None:
            return found
        raise
    names = [folder.name, f"{folder.parent.name}-{folder.name}",
             *(f"{folder.name}-{i}" for i in range(2, 100))]
    for name in names:
        try:
            return client.post("/projects", {"name": name, "path": str(folder)})["project_id"]
        except ApiError as exc:
            if exc.status == 409 and (found := _registered_project(client, folder)) is not None:
                return found
            if exc.status != 409 or not exc.message.startswith(NAME_TAKEN):
                raise
    raise ApiError(409, f"every project name tried for {folder} is in use; create the project "
                        "with qcw project create NAME --path FOLDER and give --project")


def when(text: str | None, as_json: bool) -> str | None:
    """--start-at as an ISO time with its zone; a time without a zone is local time."""
    if text is None:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        fail(f"--start-at must be a date and time such as 2026-11-24T20:00, not {text!r}",
             EXIT_INPUT, as_json)
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return moment.isoformat()


def fetch_jobs(client: ServiceClient, ids: list[str]) -> dict[str, dict]:
    """The named jobs, read with GET /jobs?job_id=..., at most BATCH IDs per request, so
    reading N jobs takes ceil(N / BATCH) requests. A job the service does not know is 404."""
    found: dict[str, dict] = {}
    for start in range(0, len(ids), BATCH):
        chunk = ids[start:start + BATCH]
        page = client.get("/jobs", job_id=chunk, limit=len(chunk))
        found.update((job["job_id"], job) for job in page["items"])
    for job_id in ids:
        if job_id not in found:
            raise ApiError(404, f"no job has the identifier {job_id}")
    return found


def _fetch_riding_through(client: ServiceClient, ids: list[str]) -> dict[str, dict]:
    """fetch_jobs, riding through a restart of the service: while the service does not answer,
    try again every second for up to RIDE_THROUGH_SECONDS, reconnecting through service.json
    (the port or token may be new), then give up with ServiceUnavailable."""
    give_up = None
    while True:
        try:
            return fetch_jobs(client, ids)
        except ServiceUnavailable:
            give_up = give_up or time.monotonic() + RIDE_THROUGH_SECONDS
            if time.monotonic() >= give_up:
                raise
            time.sleep(RETRY_SECONDS)
            reconnect = getattr(client, "reconnect", None)
            if reconnect is not None:
                try:
                    reconnect()
                except ServiceUnavailable:
                    pass  # not back yet


class _EventListener(threading.Thread):
    """Reads the service's event stream on its own thread and queues each message. opened is
    set once the service has answered 200; done is set when the stream ends or fails."""

    def __init__(self, client: ServiceClient):
        super().__init__(daemon=True, name="qcw-events")
        self.client = client
        self.messages: queue.Queue[tuple[str, dict]] = queue.Queue()
        self.opened, self.done = threading.Event(), threading.Event()
        self._response = None
        self._closing = False

    def run(self) -> None:
        try:
            with self.client.open_events() as response:
                if response.status_code != 200:
                    return
                self._response = response
                self.opened.set()
                for message in parse_events(response.iter_lines()):
                    if self._closing:
                        return
                    self.messages.put(message)
        except Exception:  # a broken stream: wait_for reads listings instead
            return
        finally:
            self.done.set()

    @property
    def live(self) -> bool:
        return self.opened.is_set() and not self.done.is_set()

    def close(self) -> None:
        self._closing = True
        response = self._response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass


def _newer(update: dict, current: dict | None) -> bool:
    """Whether a job from an event is at least as new as the one in hand. An event published
    just before a listing can arrive after it; a job's history only grows."""
    return current is None or len(update["history"]) >= len(current["history"])


def awaits_approval(job: dict) -> bool:
    """Whether a job waits for the researcher's approval. A job's approval is "pending" from
    its submission on, while its holds list awaiting_approval only after the next scheduler
    pass, so the approval field decides."""
    return job["state"] not in TERMINAL and job.get("approval") == "pending"


def wait_for(client: ServiceClient, ids: list[str], *, timeout: float | None = None,
             stop_when_unavailable: bool = False,
             stop_when_awaiting_approval: bool = False) -> tuple[list[dict], str]:
    """Follow the jobs until every one has ended ("done"), the timeout passes ("timeout"),
    with stop_when_unavailable, every unfinished job has waited UNAVAILABLE_GRACE seconds on an
    unreachable target ("engine_unavailable"), or, with stop_when_awaiting_approval, every
    unfinished job waits for the researcher's approval ("awaiting_approval").

    The jobs are followed on the service's event stream where the client can hold it open,
    with a listing every RESYNC_SECONDS in case an event was missed, and every POLL_SECONDS
    after a target event or while the jobs wait on an unreachable target. Without the stream,
    the jobs are read with one listing every POLL_SECONDS. A listing reads the jobs BATCH at a
    time (fetch_jobs), so following N jobs never sends a request per job."""
    ids = list(dict.fromkeys(ids))
    deadline = None if timeout is None else time.monotonic() + timeout
    listener = _EventListener(client) if getattr(client, "streams", False) else None
    opened_at = time.monotonic()
    if listener is not None:
        listener.start()
        # The stream is open before the first listing, so no change falls between the two.
        while not listener.opened.wait(0.05) and not listener.done.is_set():
            if time.monotonic() > (deadline or float("inf")) or not listener.is_alive():
                break
    try:
        jobs = _fetch_riding_through(client, ids)
        fetched_at = time.monotonic()
        refresh = False
        blocked_since = None
        while True:
            now = time.monotonic()
            if (listener is not None and listener.done.is_set()
                    and now - opened_at >= POLL_SECONDS):
                # The stream ended, for example because the service restarted: open it again,
                # and read the jobs once more in case an event fell in the gap.
                listener.close()
                listener = _EventListener(client)
                listener.start()
                opened_at, refresh = now, True
            unfinished = [j for j in jobs.values() if j["state"] not in TERMINAL]
            ordered = [jobs[i] for i in ids]
            if not unfinished:
                return ordered, "done"
            if stop_when_awaiting_approval and all(awaits_approval(j) for j in unfinished):
                return ordered, "awaiting_approval"
            blocked = stop_when_unavailable and all(
                j["state"] == "queued" and any(h["code"] == "target_unavailable"
                                               for h in j["holds"]) for j in unfinished)
            if blocked:
                blocked_since = blocked_since or now
                if now - blocked_since >= UNAVAILABLE_GRACE:
                    return ordered, "engine_unavailable"
            else:
                blocked_since = None
            if deadline is not None and now >= deadline:
                return ordered, "timeout"
            live = listener is not None and listener.live
            interval = POLL_SECONDS if (not live or refresh or blocked) else RESYNC_SECONDS
            due = fetched_at + interval
            until = due if deadline is None else min(due, deadline)
            if live:
                try:
                    kind, data = listener.messages.get(timeout=max(0.0, until - now))
                except queue.Empty:
                    pass
                else:
                    if kind == "job" and data.get("job_id") in jobs:
                        if _newer(data, jobs[data["job_id"]]):
                            jobs[data["job_id"]] = data
                    elif kind in ("target", "resync"):
                        refresh = True
                    continue
            else:
                time.sleep(max(0.0, until - now))
            if time.monotonic() >= due:
                jobs = _fetch_riding_through(client, ids)
                fetched_at = time.monotonic()
                refresh = False
    finally:
        if listener is not None:
            listener.close()


def _script_entry(entry: dict[str, Any], body: dict) -> dict[str, Any]:
    """A qcw.run.v1 entry for a finished script job from its result (GET /jobs/{job_id}/result
    with kind "script"): no calculation values, and the script's reports in "script"."""
    result = body["result"]
    failure = result["failure"]
    entry.update(
        status=result["status"], energy_hartree=None, is_minimum=None, imaginary_count=None,
        warnings=[*result["warnings"], *body["unvalidated_notes"]],
        device=result["provenance"]["device"], thermochemistry=None, methods_paragraph=None,
        citations=[], stand_in=body["stand_in"], ground_state_kept=False,
        failure=None if failure is None else {
            "reason": failure["reason"], "message": failure["message"], "suggestions": [],
            "last_energy_hartree": None, "log_tail": failure["log_tail"]},
        script={"name": result["provenance"]["script"]["name"],
                "exit_code": result["exit_code"], "trust_label": body["trust_label"],
                "reported": result["reported"], "files": result["files"],
                "unvalidated_notes": body["unvalidated_notes"]})
    return entry


def _own_kind_entry(entry: dict[str, Any], body: dict) -> dict[str, Any]:
    """The entry of a finished periodic, QM/MM or preparation job."""
    result, energy, methods = body["result"], None, None
    if body["kind"] == "periodic":
        lines = periodic_lines(body)
        energy, methods = result["energy_hartree"], body["methods_paragraph"]
    elif body["kind"] == "qmmm":
        methods = qmmm_methods_paragraph(QmmmResult.model_validate(result))
        lines = qmmm_result_lines(body, methods)
        energy = (result["energies"] or {}).get("total_hartree")
    else:
        lines = preparation_result_lines(body)
    entry.update(status=result["status"], energy_hartree=energy, is_minimum=None,
                 imaginary_count=None, warnings=list(result["warnings"]),
                 device=result["provenance"].get("device"), thermochemistry=None,
                 failure=result["failure"], methods_paragraph=methods,
                 citations=body.get("citations", []), stand_in=False, summary_lines=lines)
    return entry


def run_entry(client: ServiceClient, job: dict) -> dict:
    """One qcw.run.v1 entry, with the same fields as Plan 1's; a script job's entry has kind
    "script", no phase, and its reports in "script", and a periodic, QM/MM or preparation job's
    has its kind, no phase and its result in "summary_lines"."""
    kind = job.get("kind", "calculation")
    entry: dict[str, Any] = {"job_id": job["job_id"], "molecule": job["name"],
                             "task": job.get("task"), "directory": job["bundle_dir"],
                             "phase": "gas" if kind == "calculation" else None,
                             "provisional_defaults": job["provisional_defaults"]}
    if kind != "calculation":
        entry["kind"] = kind
    if job["state"] == "finished":
        try:
            body = client.get(_url("jobs", job["job_id"], "result"))
            if body.get("kind") == "script":
                return _script_entry(entry, body)
            if kind != "calculation":
                return _own_kind_entry(entry, body)
            entry.update(body["summary"])
            return entry
        except ApiError as exc:
            status, reason, message = "failed", "result_unreadable", exc.message
    elif job["state"] == "cancelled":
        status, reason, message = "cancelled", "cancelled", "The job was cancelled."
    elif job["state"] == "failed":
        failure = job["failure"]
        status = "failed"
        reason = "engine_error" if failure["reason"] == "submission_failed" else failure["reason"]
        message = failure["message"]
    elif awaits_approval(job):
        status, reason = "awaiting_approval", "awaiting_approval"
        message = ("waiting for the researcher's approval in the workbench window: "
                   + "; ".join((*job["submission_reasons"], *job["approval_reasons"])))
    else:
        status, reason = "waiting", "waiting"
        message = "; ".join(h["message"] for h in job["holds"]) or f"the job is {job['state']}"
    entry.update(status=status, energy_hartree=None, is_minimum=None, imaginary_count=None,
                 warnings=[], device=None, thermochemistry=None, methods_paragraph=None,
                 citations=[], stand_in=False, ground_state_kept=False,
                 failure={"reason": reason, "message": message, "suggestions": [],
                          "last_energy_hartree": None})
    return entry


AGENT_APPROVAL_TEXT = {
    "on": ("Scripts that agents submit wait for the researcher's approval; only the researcher "
           "can turn that off, in the workbench window."),
    "off": "The researcher turned off the approval of scripts that agents submit.",
    "forced_by_policy": ("The administrator's policy file requires the approval of scripts that "
                         "agents submit."),
}

WaitForApprovalOption = Annotated[bool, typer.Option(
    "--wait-for-approval", help="Keep waiting while jobs wait for the researcher's approval. "
    "Without it, a non-interactive command (an actor label, --no-input, --json, or no console) "
    "stops with exit code 9 once every unfinished job waits for approval, and the jobs stay "
    "queued")]


def stops_for_approval(wait_for_approval: bool, as_json: bool) -> bool:
    """Whether a command that follows jobs stops (exit code 9) once every unfinished job waits
    for the researcher's approval: in non-interactive mode, unless --wait-for-approval is given.
    A person at a console sees the message and can approve in the workbench window while the
    command waits."""
    return not wait_for_approval and not interactive(as_json=as_json)


def approval_wait(client: ServiceClient, jobs: list[dict]) -> dict:
    """The qcw.run.v1 and qcw.wait.v1 "approval" block for jobs that wait for the researcher's
    approval: which jobs, why, whether the approval of agent scripts is on, what to tell the
    researcher, and the commands that check the jobs."""
    waiting = [j for j in jobs if awaits_approval(j)]
    ids = [j["job_id"] for j in waiting]
    reasons = list(dict.fromkeys(r for j in waiting
                                 for r in (*j["submission_reasons"], *j["approval_reasons"])))
    try:
        state = client.get("/service")["scripts"]["agent_script_approval"]
    except (ApiError, ServiceUnavailable, KeyError, TypeError):
        state = None
    joined = " ".join(ids)
    check = [f"qcw jobs show {ids[0]} --json", "qcw approvals list --json",
             f"qcw jobs wait {joined} --wait-for-approval --json"]
    one = len(ids) == 1
    message = (f"{'1 job waits' if one else f'{len(ids)} jobs wait'} for the researcher's "
               "approval in the workbench window (qcw open)"
               + (f": {'; '.join(reasons)}" if reasons else "")
               + f". Ask the researcher to approve {'it' if one else 'them'} there; the "
               f"command line cannot approve jobs. {'It stays' if one else 'They stay'} queued "
               f"and {'starts' if one else 'start'} once approved. Check with qcw jobs show "
               f"{ids[0]}, or follow to the end with qcw jobs wait {joined} "
               "--wait-for-approval.")
    if state in AGENT_APPROVAL_TEXT and any(j.get("kind") == "script" for j in waiting):
        message += " " + AGENT_APPROVAL_TEXT[state]
    return {"job_ids": ids, "reasons": reasons, "agent_script_approval": state,
            "message": message, "check": check}


# A result that failed with gpu_unavailable (runner/run.py): CUDA refused the GPU before the
# calculation started. The interface heads it "The job stopped before the calculation started".
GPU_UNAVAILABLE_LINE = ("the job stopped before the calculation started, because the GPU "
                        "could not be used; running it again usually works")


def job_what(job: dict) -> str:
    """What a job runs, for its one-line description: "script scan.py", or the task and method
    of a calculation, with its UV-Vis step."""
    if job.get("kind") == "script":
        return f"script {job['script']['name']}"
    uv_vis = f"; then {job['uv_vis_display']}" if job.get("uv_vis_display") else ""
    return f"{job['task']}, {job['method']}{uv_vis}"


def job_line(job: dict) -> str:
    line = (f"{job['job_id']}  {job['state']:<9}  {job['name']}  ({job_what(job)}, "
            f"target {job['target']})")
    if job["outcome"] == "failed" and job.get("outcome_reason") == "gpu_unavailable":
        line += "  " + GPU_UNAVAILABLE_LINE
    elif job["outcome"] == "failed":
        line += "  script failed" if job.get("kind") == "script" else "  calculation failed"
    if job.get("is_minimum") is False:  # the same marking as qcw run and the interface
        line += "  " + not_minimum_label(job.get("imaginary_count"), job.get("task"))
    if job["failure"]:
        line += f"  {job['failure']['reason']}: {job['failure']['message']}"
    if job.get("progress"):
        line += (f"\n    progress: {job['progress']['summary']} "
                 f"(reported {job['progress']['at']})")
    for hold in job["holds"]:
        line += f"\n    waiting: {hold['message']}"
    if job["late_start"]:
        line += f"\n    started late: {job['late_start']['reason']}"
    if not job["confirmed_current"]:
        line += f"\n    last confirmed {job['last_confirmed_at']}"
        if job.get("confirmation") == "checking":
            line += f"; checking target {job['target']} now"
        elif job.get("confirmation") == "target_unreachable":
            line += f"; target {job['target']} cannot be reached"
    return line


def _print_jobs(jobs: list[dict]) -> None:
    for job in jobs:
        typer.echo(job_line(job))


def waiting_text(sub: dict) -> str | None:
    """Which jobs of a submission wait for the researcher's approval and why, or None when none
    waits: "These jobs wait ..." when every job waits, and the waiting jobs by name when only
    some do."""
    waiting = set(sub["waiting_job_ids"])
    if not waiting:
        return None
    reasons = "; ".join(sub["approval_reasons"])
    if len(waiting) == len(sub["jobs"]):
        return ("These jobs wait for the researcher's approval in the workbench window "
                f"(qcw open): {reasons}")
    names = ", ".join(j["name"] for j in sub["jobs"] if j["job_id"] in waiting)
    others = len(sub["jobs"]) - len(waiting)
    verb = "waits" if len(waiting) == 1 else "wait"
    return (f"{len(waiting)} of the {len(sub['jobs'])} jobs ({names}) {verb} for the "
            f"researcher's approval in the workbench window (qcw open): {reasons}. The other "
            f"{others} {'job needs' if others == 1 else 'jobs need'} no approval and "
            f"{'starts' if others == 1 else 'start'} as usual")


def unvalidated_text(jobs: list[dict]) -> list[str]:
    """Each note of the jobs' unvalidated capabilities once, in the order the jobs give them
    (core/validation_status.py)."""
    notes = dict.fromkeys(u["note"] for job in jobs for u in job.get("unvalidated") or [])
    return [f"note: {n}" for n in notes]


def size_warnings(jobs: list[dict]) -> list[str]:
    """What to consider before large crystals run on the CPU (core/periodic_cost.py)."""
    return [f"warning: {job['name']}: {job['periodic']['size']['warning']}" for job in jobs
            if job.get("periodic") and job["periodic"]["size"]["warning"]]


def _print_submission(sub: dict) -> None:
    _print_jobs(sub["jobs"])
    for line in size_warnings(sub["jobs"]):
        typer.echo(line)
    for line in unvalidated_text(sub["jobs"]):
        typer.echo(line)
    text = waiting_text(sub)
    if text is not None:
        typer.echo(text)


StartAtOption = Annotated[str | None, typer.Option(
    "--start-at", help="Earliest start, for example 2026-11-24T20:00 (local time unless a zone "
                       "is given)")]
NowOption = Annotated[bool, typer.Option("--now", help="Remove the start time")]


def submit(
    input_file: Annotated[Path, typer.Argument(help="TOML job input")],
    project: Annotated[str | None, typer.Option(help="Project name or ID")] = None,
    out: Annotated[Path | None, typer.Option(help="Project folder, created and registered when "
                                                  "new (default: ./results)")] = None,
    target: Annotated[str, typer.Option(help="Compute target, for example local, or stub "
                                             "when the service runs with --demo")] = "local",
    device: Annotated[DeviceChoice | None, typer.Option(help="Where to run")] = None,
    start_at: StartAtOption = None,
    after: Annotated[list[str] | None, typer.Option("--after", help="A job or job-set ID to "
                     "wait for; repeat for several")] = None,
    priority: Annotated[int, typer.Option(help="Higher starts first")] = 0,
    set_name: Annotated[str | None, typer.Option("--set-name", help="Name of the job set")] = None,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    if project is not None and out is not None:
        fail("give --project or --out, not both", EXIT_INPUT, as_json)
    not_before = when(start_at, as_json)
    text, files, script_files = read_input(input_file, as_json,
                                           device.value if device else None)
    client = common.service(actor, as_json)
    project_ref = project or api(as_json, lambda: project_for_folder(client,
                                                                     out or Path("results")))
    body = {"project": project_ref, "input_toml": text, "files": files, "target": target,
            "device": device.value if device else None, "not_before": not_before,
            "after": after or [], "priority": priority, "set_name": set_name}
    if script_files:  # the service reads the script and its inputs from the request
        body["script_files"] = script_files
    sub = api(as_json, lambda: client.post("/submissions", body))
    emit(document("qcw.submit.v1", **sub), as_json, lambda: _print_submission(sub))


def unvalidated(input_file: Annotated[Path, typer.Argument(help="TOML job input")],
                as_json: JsonOption = False) -> None:
    text, files, _ = read_input(input_file, as_json)
    client = common.service(None, as_json)
    found = api(as_json, lambda: client.post("/validation-status/check",
                                             {"input_toml": text, "files": files}))

    def text_out() -> None:
        for item in found["unvalidated"]:
            typer.echo(item["note"])
        if not found["unvalidated"]:
            typer.echo("Every capability these jobs use is validated.")

    emit(document("qcw.unvalidated.v1", **found), as_json, text_out)


@jobs_app.command("list", help="List jobs a page at a time, newest first (or in the order the "
                  "scheduler takes them, with --order queue), and say how many of the total are "
                  "shown. Example: qcw jobs list --state running --json")
def list_jobs(
    project: Annotated[str | None, typer.Option(help="Project name or ID")] = None,
    state: Annotated[list[str] | None, typer.Option("--state", help="queued, submitted, "
                     "running, finished, failed or cancelled; repeat for several")] = None,
    set_id: Annotated[str | None, typer.Option("--set", help="Job-set ID")] = None,
    target: Annotated[str | None, typer.Option(help="Compute target")] = None,
    search: Annotated[str | None, typer.Option("--search", help="Only jobs whose name, "
                      "molecule name, formula, script name or ID contains this text, ignoring "
                      "case")] = None,
    order: Annotated[Literal["newest", "queue"], typer.Option(
        help="newest: latest first; queue: the order in which the scheduler takes them")
    ] = "newest",
    limit: Annotated[int, typer.Option("--limit", min=1, help="Show at most this many")] = 50,
    offset: OffsetOption = 0, every: AllOption = False, as_json: JsonOption = False,
) -> None:
    client = common.service(None, as_json)
    jobs, total, start = fetch_page(client, "/jobs", as_json, limit=limit, offset=offset,
                                    every=every, page_size=JOB_PAGE, project=project,
                                    state=state or None, set_id=set_id, target=target,
                                    q=search, order=order)

    def text() -> None:
        _print_jobs(jobs)
        typer.echo(count_line(len(jobs), total, start, "jobs"))
    emit(document("qcw.jobs.v1", jobs=jobs, total=total, offset=start), as_json, text)


_SET_STATE_ORDER = ("running", "submitted", "queued", "failed", "cancelled")


def set_state_text(summary: dict) -> str:
    """A job set's state in one line, as the Jobs list shows it: "1 running, 2 queued",
    "2 of 3 finished, 1 failed", with "1 not a minimum" added when a structure is not one."""
    counts = summary["state_counts"]
    parts = []
    if counts["finished"]:
        parts.append(f"{counts['finished']} of {summary['job_count']} finished")
    parts += [f"{counts[s]} {s}" for s in _SET_STATE_ORDER if counts[s]]
    if summary["not_minimum"]:
        parts.append(f"{summary['not_minimum']} not a minimum")
    return ", ".join(parts) or "no jobs"


@jobs_app.command("grouped", help="List jobs a page at a time, newest first, with each job set "
                  "as one entry: the set's state on one line and, with --state or --search, "
                  "its jobs that match below it. "
                  "Example: qcw jobs grouped --search oxirane")
def list_grouped(
    project: Annotated[str | None, typer.Option(help="Project name or ID")] = None,
    state: Annotated[list[str] | None, typer.Option("--state", help="queued, submitted, "
                     "running, finished, failed or cancelled; repeat for several")] = None,
    search: Annotated[str | None, typer.Option("--search", help="Only jobs whose name, "
                      "molecule name, formula, script name or ID contains this text, ignoring "
                      "case")] = None,
    limit: Annotated[int, typer.Option("--limit", min=1, help="Show at most this many "
                                                              "entries")] = 50,
    offset: OffsetOption = 0, every: AllOption = False, as_json: JsonOption = False,
) -> None:
    client = common.service(None, as_json)
    entries, total, start = fetch_page(client, "/job-entries", as_json, limit=limit,
                                       offset=offset, every=every, page_size=JOB_PAGE,
                                       project=project, state=state or None, q=search)

    def text() -> None:
        for entry in entries:
            if entry["kind"] == "job":
                typer.echo(job_line(entry["job"]))
                continue
            summary = entry["set"]
            typer.echo(f"set {summary['name']}  {summary['set_id']}: "
                       f"{set_state_text(summary)}")
            for member in summary["members"] or []:  # listed only with --state or --search
                typer.echo("  " + job_line(member))
        typer.echo(count_line(len(entries), total, start, "entries"))
    emit(document("qcw.job-entries.v1", entries=entries, total=total, offset=start), as_json,
         text)


@jobs_app.command("show", help="Show one job, why it waits, and when its state was last "
                  "confirmed. Example: qcw jobs show 1f0c...")
def show(job_id: Annotated[str, typer.Argument(help="Job ID")],
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    job = api(as_json, lambda: client.get(_url("jobs", job_id)))
    def show_text() -> None:
        _print_jobs([job])
        for line in unvalidated_text([job]):
            typer.echo("    " + line)

    emit(document("qcw.job.v1", job=job), as_json, show_text)


@jobs_app.command("wait", help="Wait until every named job has ended. Exits 0 when all "
                  "completed, 3 when one failed or was cancelled, 6 on --timeout. In "
                  "non-interactive mode it exits 9 once every unfinished job waits for the "
                  "researcher's approval in the workbench window, unless --wait-for-approval is "
                  "given. Example: qcw jobs wait ID1 ID2 --timeout 3600 --json")
def wait(job_ids: Annotated[list[str], typer.Argument(help="Job IDs")],
         timeout: Annotated[float | None, typer.Option(help="Give up after this many "
                                                            "seconds")] = None,
         wait_for_approval: WaitForApprovalOption = False,
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    if timeout is not None:  # also bounds a wait for a service that is not ready
        client.deadline = time.monotonic() + timeout
    stop = stops_for_approval(wait_for_approval, as_json)
    jobs, outcome = api(as_json, lambda: wait_for(client, job_ids, timeout=timeout,
                                                  stop_when_awaiting_approval=stop))
    timed_out = outcome == "timeout"
    if outcome == "awaiting_approval":
        approval = approval_wait(client, jobs)

        def text() -> None:
            _print_jobs(jobs)
            typer.echo(f"qcw: {approval['message']}", err=True)
        emit(document("qcw.wait.v1", jobs=jobs, timed_out=False, approval=approval), as_json,
             text)
        raise typer.Exit(EXIT_APPROVAL)
    emit(document("qcw.wait.v1", jobs=jobs, timed_out=timed_out), as_json,
         lambda: _print_jobs(jobs))
    if timed_out:
        raise typer.Exit(EXIT_TIMEOUT)
    ok = all(j["state"] == "finished" and j["outcome"] == "completed" for j in jobs)
    raise typer.Exit(EXIT_OK if ok else EXIT_FAILED)


@jobs_app.command("cancel", help="Cancel jobs. A running job's container is removed; the cancel "
                  "is kept and retried if the target cannot be reached. Example: qcw jobs "
                  "cancel ID")
def cancel(job_ids: Annotated[list[str], typer.Argument(help="Job IDs")],
           actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    jobs = [api(as_json, lambda j=j: client.post(_url("jobs", j, "cancel"))) for j in job_ids]
    emit(document("qcw.jobs.v1", jobs=jobs, total=len(jobs), offset=0), as_json,
         lambda: _print_jobs(jobs))


@jobs_app.command("priority", help="Set a queued job's priority; higher starts first. Example: "
                  "qcw jobs priority ID 5")
def priority(job_id: Annotated[str, typer.Argument(help="Job ID")],
             value: Annotated[int, typer.Argument(help="New priority")],
             actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    job = api(as_json, lambda: client.post(_url("jobs", job_id, "priority"),
                                           {"priority": value}))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


@jobs_app.command("move", help="Move a queued job in its target's queue. Example: qcw jobs move "
                  "ID --top")
def move(job_id: Annotated[str, typer.Argument(help="Job ID")],
         before: Annotated[str | None, typer.Option(help="Place it just ahead of this job")] = None,
         after: Annotated[str | None, typer.Option(help="Place it just after this job")] = None,
         top: Annotated[bool, typer.Option("--top", help="First in the queue")] = False,
         bottom: Annotated[bool, typer.Option("--bottom", help="Last in the queue")] = False,
         actor: ActorOption = None, as_json: JsonOption = False) -> None:
    choices = [c for c in (before and "before", after and "after", top and "top",
                           bottom and "bottom") if c]
    if len(choices) != 1:
        fail("give exactly one of --before, --after, --top or --bottom", EXIT_INPUT, as_json)
    body = {"before": before, "after": after,
            "to": "top" if top else "bottom" if bottom else None}
    client = common.service(actor, as_json)
    job = api(as_json, lambda: client.post(_url("jobs", job_id, "move"), body))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


def _start_time(start_at: str | None, now: bool, as_json: bool) -> str | None:
    if (start_at is None) == (not now):
        fail("give --start-at or --now", EXIT_INPUT, as_json)
    return when(start_at, as_json)


@jobs_app.command("reschedule", help="Change when a queued job may start. Example: qcw jobs "
                  "reschedule ID --start-at 2026-11-24T20:00")
def reschedule(job_id: Annotated[str, typer.Argument(help="Job ID")],
               start_at: StartAtOption = None, now: NowOption = False,
               actor: ActorOption = None, as_json: JsonOption = False) -> None:
    not_before = _start_time(start_at, now, as_json)
    client = common.service(actor, as_json)
    job = api(as_json, lambda: client.post(_url("jobs", job_id, "reschedule"),
                                           {"not_before": not_before}))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


@jobs_app.command("rerun", help="Run a job again as a new job; the original and its result stay. "
                  "Example: qcw jobs rerun ID")
def rerun(job_id: Annotated[str, typer.Argument(help="Job ID")],
          target: Annotated[str | None, typer.Option(help="Another compute target")] = None,
          actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    sub = api(as_json, lambda: client.post(_url("jobs", job_id, "rerun"), {"target": target}))
    emit(document("qcw.submit.v1", **sub), as_json, lambda: _print_submission(sub))


@jobs_app.command("result", help="Print a finished job's result with its warnings, minimum "
                  "marking, gas-phase label and methods paragraph. Example: qcw jobs result ID "
                  "--json")
def result(job_id: Annotated[str, typer.Argument(help="Job ID")],
           as_json: JsonOption = False) -> None:
    from .main import _print_job

    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(_url("jobs", job_id, "result")))
    if body.get("kind") == "script":
        emit(document("qcw.script-result.v1", **body), as_json,
             lambda: _print_script_result(body))
        return
    if body.get("kind") == "prepare-protein":
        emit(document("qcw.preparation-result.v1", **body), as_json,
             lambda: [typer.echo(line) for line in preparation_result_lines(body)])
        return
    if body.get("kind") == "periodic":
        lines = [f"job {job_id}", *(f"  {line}" for line in periodic_lines(body))]
        if body["methods_paragraph"]:
            lines.append(body["methods_paragraph"])
        emit(document("qcw.periodic-result.v1", **body), as_json,
             lambda: [typer.echo(line) for line in lines])
        return
    if body.get("kind") == "qmmm":
        result = QmmmResult.model_validate(body["result"])
        methods = qmmm_methods_paragraph(result)
        emit(document("qcw.qmmm-result.v1", **body, methods_paragraph=methods), as_json,
             lambda: [typer.echo(line) for line in qmmm_result_lines(body, methods)])
        return
    annotations, problem = None, None
    try:
        annotations = client.get(_url("jobs", job_id, "ir-annotations"))
    except ApiError as exc:  # an unreadable researcher/ir.json does not hide the result
        problem = f"the IR data saved with the job cannot be read: {exc.message}"

    def text() -> None:
        summary = body["summary"]
        _print_job(summary)
        for line in property_lines(body.get("result") or {}):
            typer.echo(f"  {line}")
        typer.echo(f"  {summary['phase']}-phase value")
        if summary["methods_paragraph"]:
            typer.echo(summary["methods_paragraph"])
        if annotations and annotations["peaks"]:
            typer.echo(f"  {len(annotations['peaks'])} measured peaks saved with the job "
                       f"(qcw jobs peaks {job_id} lists them)")
        for line in uv_vis_lines(summary, body.get("result") or {}):
            typer.echo(f"  {line}")
        if problem:
            typer.echo(f"  Warning: {problem}")
    emit(document("qcw.result.v1", **body, annotations=annotations,
                  annotations_problem=problem), as_json, text)


def periodic_lines(body: dict) -> list[str]:
    """A periodic job's result as `qcw jobs result` prints it, each line once: its notes, then
    its summary (core/periodic_summary.py)."""
    found = PeriodicResult.model_validate(body["result"])
    return list(dict.fromkeys([*body["unvalidated_notes"], *periodic_summary_lines(found)]))


def preparation_result_lines(body: dict) -> list[str]:
    """A preparation's result as `qcw jobs result` prints it: the status, the size, each
    titratable residue's pKa and state, the chain breaks and the warnings."""
    result = body["result"]
    lines = list(body["unvalidated_notes"]) + [f"status: {result['status']}"]
    if result["failure"]:
        lines.append(f"failed: {result['failure']['reason']}: {result['failure']['message']}")
    if result["atom_count"] is not None:
        lines.append(f"{result['atom_count']} atoms, {result['water_count']} waters")
    for entry in result["protonation"]:
        pka = f"pKa {entry['pka']:.2f}" if entry["pka"] is not None else "no pKa"
        lines.append(f"{entry['chain']}{entry['residue_number']} {entry['residue']}: {pka}, "
                     f"{entry['state']} ({entry['source']})")
    lines.extend(f"warning: {w}" for w in result["warnings"])
    return lines


def qmmm_result_lines(body: dict, methods: str) -> list[str]:
    """A QM/MM job's result as `qcw jobs result` prints it: the notes, the status, each energy in
    hartree and kJ/mol, the boundary and the methods paragraph."""
    result = body["result"]
    lines = list(body["unvalidated_notes"])
    lines.append(f"status: {result['status']}")
    if result["failure"]:
        lines.append(f"failed: {result['failure']['reason']}: {result['failure']['message']}")
    energies = result.get("energies")
    if energies:
        names = (("total_hartree", "total energy"),
                 ("embedded_quantum_hartree", "embedded quantum region"),
                 ("classical_hartree", "classical (MM) energy"),
                 ("classical_environment_hartree", "  classical environment"),
                 ("quantum_classical_lj_hartree", "  quantum-classical Lennard-Jones"),
                 ("boundary_bonded_hartree", "  bonded terms across the boundary"))
        for key, label in names:
            value = energies[key]
            lines.append(f"{label}: {value:.10f} hartree ({value * HARTREE_TO_KJ_PER_MOL:.3f} "
                         "kJ/mol)")
    prov = result["provenance"]
    lines.append(f"quantum atoms: {len(prov['quantum_atoms'])}, link atoms: "
                 f"{len(prov['boundary_bonds'])}, movable atoms: {len(prov['movable_atoms'])}, "
                 f"boundary charges: {prov['boundary_scheme'].upper()}")
    lines.append(f"partition: {result['partition_hash']}")
    lines.append(methods)
    return lines


def script_result_lines(body: dict) -> list[str]:
    """A script job's result as `qcw jobs result` prints it: the trust label, how the script
    ended, the energies, structures and values it reported, its files and the warnings."""
    result = body["result"]
    lines = [body["trust_label"]]
    if body["stand_in"]:
        lines.append("STAND-IN VALUES from the stub engine: no script was run, so they must "
                     "not be reported as results")
    if result["status"] == "completed":
        lines.append("status: completed (exit code 0)")
    else:
        failure = result["failure"]
        code = "" if result["exit_code"] is None else f", exit code {result['exit_code']}"
        lines.append(f"status: failed ({failure['reason']}{code}): {failure['message']}")
        lines += [f"  log: {line}" for line in failure["log_tail"]]
    reported = result["reported"]
    for energy in reported["energies"]:
        method = f" ({energy['method']})" if energy.get("method") else ""
        lines.append(f"energy {energy['label']}: {energy['energy_hartree']:.8f} hartree{method}")
    for structure in reported["structures"]:
        lines.append(f"structure {structure['label']}: {len(structure['elements'])} atoms")
    for value in reported["values"]:
        unit = f" {value['unit']}" if value.get("unit") else ""
        lines.append(f"value {value['label']}: {value['value']}{unit}")
    for item in result["files"]:
        lines.append(f"file {item['path']} ({item['bytes']} bytes)")
    lines += [f"Warning: {w}" for w in (*result["warnings"], *body["unvalidated_notes"])]
    return lines


def _print_script_result(body: dict) -> None:
    typer.echo(f"job {body['job_id']}  script {body['result']['provenance']['script']['name']}")
    for line in script_result_lines(body):
        typer.echo(f"  {line}")


FilesOutOption = Annotated[Path | None, typer.Option(
    "--out", help="The folder to copy the files into; by default <job name>-files in the "
                  "current folder")]


def _plain_relative(path: str) -> bool:
    parts = path.split("/")
    return all(p not in ("", ".", "..") and "\\" not in p and ":" not in p for p in parts)


@jobs_app.command("files", help="Copy a finished script job's output files and its log, "
                  "script.log, into a folder, keeping each file's path. Example: qcw jobs files "
                  "ID --out results")
def files(job_id: Annotated[str, typer.Argument(help="Job ID")], out: FilesOutOption = None,
          force: Annotated[bool, typer.Option("--force", help="Replace files that exist")] = False,
          as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    listing = api(as_json, lambda: client.get(_url("jobs", job_id, "files")))
    if out is None:
        job = api(as_json, lambda: client.get(_url("jobs", job_id)))
        out = Path(f"{job['name']}-files")
    folder = out.resolve()
    for item in listing["files"]:
        if not _plain_relative(item["path"]):  # the service lists only such paths
            fail(f"the service listed the file {item['path']!r}, which is not a relative path",
                 EXIT_INPUT, as_json)
        if (folder / item["path"]).exists() and not force:
            fail(f"{folder / item['path']} exists; give --force to replace it", EXIT_INPUT,
                 as_json)
    for item in listing["files"]:
        target = folder / item["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        common.write_download(client, _url("jobs", job_id, "files") + "/" + "/".join(
            quote(p, safe="") for p in item["path"].split("/")), target, True, as_json)

    def text() -> None:
        for item in listing["files"]:
            typer.echo(f"wrote {folder / item['path']} ({item['bytes']} bytes)")
        typer.echo(listing["trust_label"])
    emit(document("qcw.files.v1", job_id=job_id, folder=str(folder), files=listing["files"],
                  trust_label=listing["trust_label"],
                  unvalidated_notes=listing["unvalidated_notes"]), as_json, text)


@jobs_app.command("script", help="Print or save a job's script. For a finished calculation it is "
                  "the plain PySCF script that runs the same calculation; for a script job, the "
                  "script as the job runs it. The device, time limit and input files are in the "
                  "--json output. Example: qcw jobs script ID --out run.py")
def script(job_id: Annotated[str, typer.Argument(help="Job ID")],
           out: Annotated[Path | None, typer.Option(
               "--out", help="The file to write; without it, the script is printed")] = None,
           force: Annotated[bool, typer.Option("--force",
                                               help="Replace the file if it exists")] = False,
           as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(_url("jobs", job_id, "script")))
    target = out.resolve() if out is not None else None
    if target is not None:
        if target.exists() and not force:
            fail(f"{target} exists; give --force to replace it", EXIT_INPUT, as_json)
        try:
            target.write_text(body["text"], encoding="utf-8", newline="\n")
        except OSError as exc:
            fail(f"could not write {target}: {exc.strerror or exc}", EXIT_INPUT, as_json)

    def text() -> None:
        if target is not None:
            typer.echo(f"wrote {target}")
        else:
            typer.echo(body["text"], nl=False)
    emit(document("qcw.script.v1", script=body, path=str(target) if target else None), as_json,
         text)


@jobs_app.command("system", help="Print the protein system a finished preparation or QM/MM "
                  "job made, as ProteinSystem JSON; a QM/MM job's movable atoms are at their "
                  "final coordinates. Example: qcw jobs system ID > prepared.system.json")
def system(job_id: Annotated[str, typer.Argument(help="Job ID")],
           as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(_url("jobs", job_id, "system")))
    emit(document("qcw.system.v1", system=body), as_json,
         lambda: typer.echo(json.dumps(body, indent=1)))


@jobs_app.command("job-script", help="Print the batch script (Slurm) or launch script (SSH "
                  "workstation) the workbench wrote for a remote job. Example: qcw jobs "
                  "job-script ID")
def job_script(job_id: Annotated[str, typer.Argument(help="Job ID")],
               as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(_url("jobs", job_id, "job-script")))
    emit(document("qcw.job-script.v1", job_script=body), as_json,
         lambda: typer.echo(body["text"], nl=False))


def _finished_states(summary: dict, result: dict) -> dict | None:
    """The excited-states block when the UV-Vis step finished with states, as the service's
    exports read it (core/methods_text.py, finished_excited_states); None otherwise."""
    block = result.get("excited_states")
    if summary.get("status") != "completed" or not block or not block.get("states"):
        return None
    return block


def uv_vis_lines(summary: dict, result: dict) -> list[str]:
    """The UV-Vis section of `qcw jobs result`: the step's level and phase, then one line per
    state with its wavelength, energy, oscillator strength, strongest orbital pair and Λ when
    the step computed it. The warnings that go with the spectrum are among the summary's."""
    from ..core.result import ExcitedStates
    from ..core.spectrum_files import uv_vis_level

    raw = _finished_states(summary, result)
    if raw is None:
        return []
    block = ExcitedStates.model_validate(raw)
    phase = ("gas phase" if block.solvation is None
             else f"IEF-PCM ({block.solvation.solvent})")
    lines = [f"UV-Vis: {uv_vis_level(block)}, {phase}, {len(block.states)} states "
             f"(qcw jobs spectrum {result.get('job_id', 'ID')} --kind uv-vis writes the "
             "spectrum)"
             + ("  (stand-in values)" if summary.get("stand_in") else "")]
    for st in block.states:
        pair = st.pairs[0] if st.pairs else None
        pair_text = f"  {pair.label} ({pair.weight:.2f})" if pair else ""
        lam = f"  Λ = {st.overlap_lambda:.2f}" if st.overlap_lambda is not None else ""
        spin = "  triplet" if st.spin == "triplet" else ""
        lines.append(f"  state {st.index:>2}  {st.wavelength_nm:7.1f} nm  {st.energy_ev:7.3f} eV"
                     f"  f = {st.oscillator_strength:.4f}{spin}{pair_text}{lam}")
    return lines


def property_lines(result: dict) -> list[str]:
    """The dipole moment and the frontier orbitals of a result, in the words and precision of
    the result page's text export (web/app/src/chem/export.ts)."""
    lines: list[str] = []
    dipole = result.get("dipole_debye")
    if dipole:
        x, y, z = dipole
        size = (x * x + y * y + z * z) ** 0.5
        lines.append(f"Dipole moment about the centre of mass: {size:.4f} D (x {x:.4f}, "
                     f"y {y:.4f}, z {z:.4f} D)")
    orbitals = result.get("orbitals")
    if orbitals:
        homo, lumo = orbitals["homo_hartree"], orbitals.get("lumo_hartree")
        lines.append(f"HOMO: {homo:.6f} hartree ({homo * HARTREE_TO_EV:.3f} eV)")
        if lumo is not None:
            lines.append(f"LUMO: {lumo:.6f} hartree ({lumo * HARTREE_TO_EV:.3f} eV)")
            lines.append(f"HOMO-LUMO gap: {(lumo - homo) * HARTREE_TO_EV:.3f} eV")
    return lines


def peak_line(peak: dict) -> str:
    """One measured peak as a peak list line: "1715 s C=O"."""
    return " ".join(str(part) for part in (f"{peak['wavenumber']:g}", peak["intensity"],
                                           peak["label"]) if part)


def _pairing(client: ServiceClient, job_id: str, peaks: list[dict],
             factor: float | None) -> list[str]:
    """For each saved peak, the mode the job page's table names, when the job has frequencies."""
    from ..core.spectrum_match import peak_rows

    try:
        vib = client.get(_url("jobs", job_id, "result"))["result"].get("vibrations")
    except ApiError:  # no finished result: the peaks are listed without modes
        return [""] * len(peaks)
    if not vib:
        return [""] * len(peaks)
    f = factor
    if f is None:  # the factor the IR tab starts with: the fitted one, else the first published
        offers = client.get(_url("jobs", job_id, "scale-factors"))
        start = offers["fitted"] or (offers["published"] or [None])[0]
        f = start["factor"] if start else 1.0
    modes = list(zip(vib["frequencies_cm1"], vib["ir_intensities_km_mol"], strict=True))
    out = []
    for row in peak_rows(modes, f, [p["wavenumber"] for p in peaks]):
        if row is None:
            out.append("  (no predicted mode nearby)")
        else:
            m, kind = row
            weak = ", weak" if kind == "weak" else ""
            out.append(f"  (mode {m + 1}, {modes[m][0] * f:.1f} cm-1{weak})")
    return out


PaperOutOption = Annotated[Path, typer.Option("--out", help="The ZIP file to write")]
ForceOption = Annotated[bool, typer.Option("--force", help="Replace the file if it exists")]


def _write_paper(route: str, out: Path, force: bool, as_json: bool, **ids) -> None:
    out = out.resolve()
    client = common.service(None, as_json)
    size, headers = common.write_download(client, route, out, force, as_json)
    files = int(headers.get("x-qcw-archive-files", "0"))
    emit(document("qcw.paper.v1", **ids, path=str(out), bytes=size, files=files), as_json,
         lambda: typer.echo(f"wrote {out} ({size} bytes, {files} files)"))


@jobs_app.command("export", help="Write a finished job as one ZIP for a paper: the structure "
                  "(XYZ), the summary, the full result (JSON), the frequencies scaled by the "
                  "factor the IR tab starts with (CSV), the saved measured peaks, the UV-Vis "
                  "spectrum with the saved width and shift and the excited states (CSV), the "
                  "saved measured UV-Vis bands, METHODS.md with the methods paragraph and its "
                  "numbered references, and README.txt. Example: qcw jobs export 3f2a --out "
                  "water.zip")
def export_job(job_id: Annotated[str, typer.Argument(help="Job ID")], out: PaperOutOption,
               force: ForceOption = False, as_json: JsonOption = False) -> None:
    _write_paper(_url("jobs", job_id, "paper"), out, force, as_json, job_id=job_id, set_id=None)


@jobs_app.command("peaks", help="List or save the measured IR peaks of a job, which the job page's "
                  "IR tab shows and saves too. Each --set value holds one or more peaks separated "
                  "by commas: a wavenumber in cm-1, then an optional intensity letter (vs, s, m, "
                  "w, vw, br) and label. --set replaces the saved peaks and keeps the saved trace, "
                  "scale factor and line width. Example: qcw jobs peaks ID --set \"1715 s C=O\" "
                  "--set \"2970 m\"")
def peaks(job_id: Annotated[str, typer.Argument(help="Job ID")],
          set_: Annotated[list[str] | None, typer.Option(
              "--set", help="Measured peaks, such as \"1715 s C=O\" or \"1715 s, 2970 m\"; "
              "repeat for more")] = None,
          clear: Annotated[bool, typer.Option(
              "--clear", help="Remove every saved peak")] = False,
          factor: Annotated[float | None, typer.Option(
              help="Save this frequency scale factor (above 0, at most 2) with the job")] = None,
          fwhm: Annotated[float | None, typer.Option(
              help="Save this line width (full width at half maximum, above 0 and at most 500 "
              "cm-1) with the job")] = None,
          actor: ActorOption = None, as_json: JsonOption = False) -> None:
    from ..chem.measured import read_peak_entries
    from ..storage.annotations import MAX_PEAKS

    if set_ and clear:
        fail("give --set or --clear, not both", EXIT_INPUT, as_json)
    if factor is not None and not 0 < factor <= 2:
        fail(f"--factor {factor:g}: a scale factor must be above 0 and at most 2", EXIT_INPUT,
             as_json)
    if fwhm is not None and not 0 < fwhm <= 500:
        fail(f"--fwhm {fwhm:g}: a line width must be above 0 and at most 500 cm-1", EXIT_INPUT,
             as_json)
    entries = None
    if set_:
        try:
            entries = [p for line in set_ for p in read_peak_entries(line, split_commas=True)]
        except ValueError as exc:
            fail(f"--set: {exc}", EXIT_INPUT, as_json)
        if len(entries) > MAX_PEAKS:
            fail(f"--set gives {len(entries)} peaks; a job may save at most {MAX_PEAKS}",
                 EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    # Read the saved record first: the change names the version it is based on, so a save from
    # the job page in between is never overwritten (the service answers 409).
    saved = api(as_json, lambda: client.get(_url("jobs", job_id, "ir-annotations")))
    if entries is not None or clear or factor is not None or fwhm is not None:
        new_peaks = saved["peaks"] if entries is None and not clear else [
            {"wavenumber": p.wavenumber, "label": p.label, "intensity": p.intensity}
            for p in entries or []]
        body = {"peaks": new_peaks, "trace": saved["trace"],
                "scale_factor": saved["scale_factor"] if factor is None else factor,
                "fwhm": saved["fwhm"] if fwhm is None else fwhm,
                "base_updated_at": saved["updated_at"]}
        if body["trace"] is not None:
            body["trace"] = {k: body["trace"][k] for k in ("name", "kind", "x", "y")}
        saved = api(as_json, lambda: client.put(_url("jobs", job_id, "ir-annotations"), body))

    def text() -> None:
        if not saved["peaks"]:
            typer.echo("  No measured peaks are saved with this job.")
        pairing = _pairing(client, job_id, saved["peaks"], saved["scale_factor"])
        if saved["peaks"] and any(pairing):
            typer.echo("  Each peak is followed by the predicted mode the job page pairs it with "
                       "(provisional).")
        for p, paired in zip(saved["peaks"], pairing, strict=True):
            typer.echo(f"  {peak_line(p)}{paired}")
        if saved["scale_factor"] is not None:
            typer.echo(f"  Scale factor {saved['scale_factor']:g}")
        if saved["trace"] is not None:
            typer.echo(f"  Measured trace {saved['trace']['name']} "
                       f"({len(saved['trace']['x'])} points)")
    emit(document("qcw.ir-annotations.v1", job_id=job_id, annotations=saved), as_json, text)


def band_line(band: dict) -> str:
    """One measured band as a band list line: "254 12000 benzenoid"."""
    eps = band["epsilon"]
    return " ".join(part for part in (f"{band['wavelength_nm']:g}",
                                      "" if eps is None else f"{eps:g}", band["label"]) if part)


def _band_pairing(client: ServiceClient, job_id: str, bands: list[dict],
                  shift_ev: float) -> list[str]:
    """For each saved band, the computed state the job page pairs it with, when the job has
    finished excited states."""
    from ..core.spectrum import MIN_MATCH_F, Stick, match_bands

    try:
        body = client.get(_url("jobs", job_id, "result"))
    except ApiError:  # no finished result: the bands are listed without states
        return [""] * len(bands)
    block = _finished_states(body["summary"], body["result"])
    if block is None:
        return [""] * len(bands)
    states = block["states"]
    sticks = [Stick(st["energy_ev"], st["oscillator_strength"]) for st in states]
    out = []
    for m in match_bands([b["wavelength_nm"] for b in bands], sticks, MIN_MATCH_F, shift_ev):
        if m.state_index is None:
            out.append(f"  (no computed state with f of {MIN_MATCH_F:g} or more)")
        else:
            nm = round(m.difference_nm)  # an int, so a near-zero difference has no minus sign
            out.append(f"  (state {states[m.state_index]['index']}, {m.difference_ev:+.2f} eV, "
                       f"{'0' if nm == 0 else f'{nm:+d}'} nm)")
    return out


@jobs_app.command("uv-vis-bands", help="List or save the measured UV-Vis bands of a job, which "
                  "the job page's UV-Vis view shows and saves too, and the broadening width and "
                  "energy shift the spectrum is drawn with. Each --set value is one band: a "
                  "wavelength in nm, then an optional molar absorption coefficient in L mol-1 "
                  "cm-1 (or \"log ε\" and its value) and an optional label. --set replaces the "
                  "saved bands and keeps the saved trace, width and shift. Example: qcw jobs "
                  "uv-vis-bands ID --set \"254 12000 benzenoid\" --set \"205\"")
def uv_vis_bands(job_id: Annotated[str, typer.Argument(help="Job ID")],
                 set_: Annotated[list[str] | None, typer.Option(
                     "--set", help="A measured band, such as \"254 12000 benzenoid\"; repeat "
                     "for more")] = None,
                 clear: Annotated[bool, typer.Option(
                     "--clear", help="Remove every saved band")] = False,
                 fwhm: Annotated[float | None, typer.Option(
                     "--fwhm", help="Save this broadening width (full width at half maximum, "
                     "0.01 to 2 eV) with the job")] = None,
                 shift: Annotated[float | None, typer.Option(
                     "--shift", help="Save this uniform energy shift (-3 to 3 eV), an "
                     "empirical adjustment, with the job")] = None,
                 actor: ActorOption = None, as_json: JsonOption = False) -> None:
    from ..chem.measured import read_band_entries
    from ..storage.annotations import MAX_PEAKS, check_fwhm_ev, check_shift_ev

    if set_ and clear:
        fail("give --set or --clear, not both", EXIT_INPUT, as_json)
    for option, value, check in (("--fwhm", fwhm, check_fwhm_ev),
                                 ("--shift", shift, check_shift_ev)):
        if value is not None:
            try:
                check(value)
            except ValueError as exc:
                fail(f"{option} {value:g}: {exc}", EXIT_INPUT, as_json)
    entries = None
    if set_:
        try:
            entries = [b for line in set_ for b in read_band_entries(line)]
        except ValueError as exc:
            fail(f"--set: {exc}", EXIT_INPUT, as_json)
        if len(entries) > MAX_PEAKS:
            fail(f"--set gives {len(entries)} bands; a job may save at most {MAX_PEAKS}",
                 EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    # Read the saved record first: the change names the version it is based on, so a save from
    # the job page in between is never overwritten (the service answers 409).
    saved = api(as_json, lambda: client.get(_url("jobs", job_id, "uv-vis-annotations")))
    if entries is not None or clear or fwhm is not None or shift is not None:
        new_bands = saved["bands"] if entries is None and not clear else [
            {"wavelength_nm": b.wavelength_nm, "epsilon": b.epsilon, "label": b.label}
            for b in entries or []]
        body = {"bands": new_bands, "trace": saved["trace"],
                "fwhm_ev": saved["fwhm_ev"] if fwhm is None else fwhm,
                "shift_ev": saved["shift_ev"] if shift is None else shift,
                "axis": saved["axis"], "base_updated_at": saved["updated_at"]}
        if body["trace"] is not None:
            body["trace"] = {k: body["trace"][k] for k in ("name", "kind", "x_nm", "y")}
        saved = api(as_json, lambda: client.put(_url("jobs", job_id, "uv-vis-annotations"),
                                                body))

    def text() -> None:
        bands = saved["bands"]
        if not bands:
            typer.echo("  No measured UV-Vis bands are saved with this job.")
        pairing = _band_pairing(client, job_id, bands, saved["shift_ev"]) if bands else []
        if any(pairing):
            typer.echo("  Each band is followed by the computed state the job page pairs it "
                       "with and the difference (provisional).")
        for b, paired in zip(bands, pairing, strict=True):
            typer.echo(f"  {band_line(b)}{paired}")
        shift_text = (f"a uniform energy shift of {saved['shift_ev']:+g} eV (an empirical "
                      "adjustment)" if saved["shift_ev"] else "no energy shift")
        typer.echo(f"  Broadening width {saved['fwhm_ev']:g} eV, {shift_text}")
        if saved["trace"] is not None:
            typer.echo(f"  Measured trace {saved['trace']['name']} "
                       f"({len(saved['trace']['x_nm'])} points)")
    emit(document("qcw.uv-vis-annotations.v1", job_id=job_id, annotations=saved), as_json, text)


SpectrumKind = Literal["uv-vis", "ir", "bands", "dos"]
SpectrumFormat = Literal["csv", "jcamp"]


@jobs_app.command("crystal", help="Write the final structure of a finished periodic job as a "
                  "P 1 CIF, a VASP 5 POSCAR or extended XYZ. Without --out the file is printed. "
                  "Example: qcw jobs crystal ID --format poscar --out POSCAR")
def crystal(job_id: Annotated[str, typer.Argument(help="Job ID")],
            fmt: Annotated[Literal["cif", "poscar", "extxyz"], typer.Option(
                "--format", help="cif, poscar or extxyz")] = "cif",
            out: Annotated[Path | None, typer.Option(
                "--out", help="The file to write; without it the structure is printed")] = None,
            force: ForceOption = False, as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = f"{_url('jobs', job_id, 'crystal')}?format={fmt}"
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        emit(document("qcw.crystal.v1", job_id=job_id, format=fmt, path=str(out), bytes=size,
                      text=None), as_json, lambda: typer.echo(f"wrote {out} ({size} bytes)"))
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    emit(document("qcw.crystal.v1", job_id=job_id, format=fmt, path=None,
                  bytes=len(response.content), text=response.text), as_json,
         lambda: typer.echo(response.text, nl=False))


@jobs_app.command("spectrum", help="Write a finished job's broadened spectrum as CSV or "
                  "JCAMP-DX: the UV-Vis spectrum with the broadening width and energy shift "
                  "saved with the job, or the IR spectrum with the saved scale factor and line "
                  "width (otherwise the ones the IR tab starts with). The file's header states "
                  "them. Without --out the file is printed. Example: qcw jobs spectrum ID --kind "
                  "uv-vis --format jcamp --out water.jdx")
def spectrum(job_id: Annotated[str, typer.Argument(help="Job ID")],
             kind: Annotated[SpectrumKind, typer.Option(
                 "--kind", help="uv-vis or ir; bands or dos (CSV only) for a periodic job")],
             fmt: Annotated[SpectrumFormat, typer.Option(
                 "--format", help="csv or jcamp")] = "csv",
             out: Annotated[Path | None, typer.Option(
                 "--out", help="The file to write; without it the spectrum is printed")] = None,
             force: ForceOption = False, as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = f"{_url('jobs', job_id, 'spectrum')}?kind={kind}&format={fmt}"
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        emit(document("qcw.spectrum.v1", job_id=job_id, kind=kind, format=fmt, path=str(out),
                      bytes=size, text=None), as_json,
             lambda: typer.echo(f"wrote {out} ({size} bytes)"))
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    text = response.text
    emit(document("qcw.spectrum.v1", job_id=job_id, kind=kind, format=fmt, path=None,
                  bytes=len(response.content), text=text), as_json,
         lambda: typer.echo(text, nl=False))


def _ts_file(client, route: str, job_id: str, kind: str, fmt: str, out: Path | None,
             force: bool, as_json: bool) -> None:
    """Write the file at `route` to `out`, or print it."""
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        emit(document("qcw.ts-file.v1", job_id=job_id, kind=kind, format=fmt, path=str(out),
                      bytes=size, text=None), as_json,
             lambda: typer.echo(f"wrote {out} ({size} bytes)"))
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    text = response.text
    emit(document("qcw.ts-file.v1", job_id=job_id, kind=kind, format=fmt, path=None,
                  bytes=len(response.content), text=text), as_json,
         lambda: typer.echo(text, nl=False))


OutFileOption = Annotated[Path | None, typer.Option(
    "--out", help="The file to write; without it the file is printed")]


def _print_ts(out: dict) -> None:
    point = out["stationary_point"]
    label = {"first-order saddle": "first-order saddle point (a transition state)",
             "higher-order saddle": "higher-order saddle point", "minimum": "minimum",
             "not stationary": "not a stationary point"}.get(point, "no frequencies")
    typer.echo(f"Structure: {label}")
    if out["imaginary_cm1"] is not None:
        typer.echo(f"Imaginary frequency: {-out['imaginary_cm1']:.1f}i cm⁻¹")
    if out["message"]:
        typer.echo(out["message"])
    if out["guess_imaginary_count"] is not None:
        typer.echo(f"Imaginary frequencies at the guess: {out['guess_imaginary_count']}")
    typer.echo(f"Search steps: {len(out['trajectory'])}"
               + ("" if out["converged"] is not False else " (did not converge)"))
    irc = out["irc"]
    if irc is None:
        typer.echo("IRC: not run")
    else:
        typer.echo(f"IRC: {len(irc['points'])} points, {irc['evaluations']} evaluations")
        bond_sets = [{tuple(b) for b in e["bonds"]} for e in irc["ends"]]
        for end, other in zip(irc["ends"], reversed(bond_sets), strict=True):
            energy = ("not optimised" if end["relative_kj_mol"] is None
                      else f"{end['relative_kj_mol']:+.1f} kJ/mol")
            changed = sorted({tuple(b) for b in end["bonds"]} - other)
            listed = ", ".join(f"{a + 1}-{b + 1}" for a, b in changed)
            bonds = f", bonds only at this end: {listed}" if changed else ""
            typer.echo(f"  {end['direction']} end: {' + '.join(end['fragments'])}, "
                       f"{energy}{bonds}")
            if end["problem"]:
                typer.echo(f"    {end['problem']}")
        if irc["problem"]:
            typer.echo(f"  {irc['problem']}")
    if out["standalone_note"]:
        typer.echo(out["standalone_note"])


@jobs_app.command("ts", help="Show a transition-state search: whether the structure is a "
                  "first-order saddle point, its imaginary frequency, the search's steps and "
                  "the ends of the IRC with their energies relative to the saddle point. "
                  "Example: qcw jobs ts ID")
def ts(job_id: Annotated[str, typer.Argument(help="Job ID")],
       as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    out = api(as_json, lambda: client.get(_url("jobs", job_id, "ts")))
    emit(document("qcw.ts.v1", job_id=job_id, ts=out), as_json, lambda: _print_ts(out))


@jobs_app.command("irc", help="Write a transition-state search's IRC path as CSV (one row per "
                  "point from the backward end to the forward end, energies relative to the "
                  "saddle point) or XYZ frames. Example: qcw jobs irc ID --format xyz --out "
                  "path.xyz")
def irc(job_id: Annotated[str, typer.Argument(help="Job ID")],
        fmt: Annotated[Literal["csv", "xyz"], typer.Option("--format", help="csv or xyz")] = "csv",
        out: OutFileOption = None, force: ForceOption = False,
        as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    _ts_file(client, f"{_url('jobs', job_id, 'irc')}?format={fmt}", job_id, "irc", fmt, out,
             force, as_json)


@jobs_app.command("mode", help="Write a normal mode as an XYZ animation for any viewer; mode 0 "
                  "is the imaginary mode of a transition state. Example: qcw jobs mode ID --out "
                  "mode.xyz")
def mode(job_id: Annotated[str, typer.Argument(help="Job ID")],
         index: Annotated[int, typer.Option("--index", min=0,
                                            help="0-based mode, in frequency order")] = 0,
         frames: Annotated[int, typer.Option("--frames", min=2, max=100)] = 20,
         out: OutFileOption = None, force: ForceOption = False,
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    _ts_file(client, f"{_url('jobs', job_id, 'mode')}?index={index}&frames={frames}", job_id,
             "mode", "xyz", out, force, as_json)


def _print_scan(out: dict) -> None:
    units = {"angstrom": "Å", "degree": "°"}
    for c in out["coordinates"]:
        typer.echo(f"{c['kind']} {'-'.join(str(a) for a in c['atoms'])} "
                   f"({units[c['unit']]}): {len(c['values'])} points")
    for i, p in enumerate(out["points"]):
        targets = ", ".join(f"{t:.4g}" for t in p["targets"])
        achieved = (", ".join(f"{a:.4g}" for a in p["achieved"]) if p["achieved"] else "-")
        energy = "-" if p["relative_kj_mol"] is None else f"{p['relative_kj_mol']:.1f}"
        mark = " guess" if i == out["guess_point"] else ""
        typer.echo(f"  {i + 1:>3}  target {targets}  reached {achieved}  ΔE {energy} kJ/mol"
                   f"{'' if p['converged'] else '  not converged'}{mark}")
    if out["guess_warning"]:
        typer.echo(out["guess_warning"])
    if out["saddle_points"]:
        typer.echo("Saddle points: " + ", ".join(str(i + 1) for i in out["saddle_points"]))


@jobs_app.command("scan", help="Show a relaxed scan's points with their energies relative to the "
                  "lowest converged point, its guess and its saddle points, or write it as CSV "
                  "with --csv. Example: qcw jobs scan ID --csv --out scan.csv")
def scan(job_id: Annotated[str, typer.Argument(help="Job ID")],
         csv: Annotated[bool, typer.Option("--csv", help="Write the points as CSV")] = False,
         out: OutFileOption = None, force: ForceOption = False,
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    if csv:
        _ts_file(client, _url("jobs", job_id, "scan-csv"), job_id, "scan", "csv", out, force,
                 as_json)
        return
    data = api(as_json, lambda: client.get(_url("jobs", job_id, "scan")))
    emit(document("qcw.scan.v1", job_id=job_id, scan=data), as_json, lambda: _print_scan(data))


@jobs_app.command("scan-guess", help="Write a scan point's structure as XYZ (the scan's guess by "
                  "default), or with --submit start a transition-state search from it at the "
                  "scan's method and basis set. Example: qcw jobs scan-guess ID --submit")
def scan_guess(job_id: Annotated[str, typer.Argument(help="Job ID")],
               point: Annotated[int | None, typer.Option(
                   "--point", min=1, help="1-based point; the scan's guess by default")] = None,
               out: OutFileOption = None, force: ForceOption = False,
               submit: Annotated[bool, typer.Option(
                   "--submit", help="Submit a transition-state search from the point")] = False,
               no_irc: Annotated[bool, typer.Option(
                   "--no-irc", help="Leave out the IRC of the new search")] = False,
               target: Annotated[str | None, typer.Option(help="Another compute target")] = None,
               priority: Annotated[int, typer.Option(help="Queue priority")] = 0,
               actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    index = None if point is None else point - 1
    if submit:
        sub = api(as_json, lambda: client.post(_url("jobs", job_id, "ts-from-scan"), {
            "point": index, "irc": not no_irc, "target": target, "priority": priority}))
        emit(document("qcw.submit.v1", **sub), as_json, lambda: _print_submission(sub))
        return
    data = api(as_json, lambda: client.get(_url("jobs", job_id, "result")))
    block = data["result"].get("scan") if data.get("kind") == "calculation" else None
    if block is None:
        fail(f"job {job_id} has no relaxed scan", EXIT_INPUT, as_json)
    chosen = block["guess_point"] if index is None else index
    if chosen is None or not 0 <= chosen < len(block["points"]):
        fail("choose a point of the scan with --point", EXIT_INPUT, as_json)
    p = block["points"][chosen]
    if not p["converged"] or p["coordinates_angstrom"] is None:
        fail(f"Point {chosen + 1} of the scan did not converge, so it cannot be used as a guess.",
             EXIT_INPUT, as_json)
    elements = data["result"]["final_molecule"]["elements"]
    text = format_xyz(f"scan point {chosen + 1}", elements, p["coordinates_angstrom"])
    if out is not None:
        out = out.resolve()
        if out.exists() and not force:
            fail(f"{out} exists; give --force to replace it", EXIT_INPUT, as_json)
        out.write_text(text, encoding="utf-8")
    emit(document("qcw.ts-file.v1", job_id=job_id, kind="scan-point", format="xyz",
                  path=str(out) if out is not None else None, bytes=len(text.encode("utf-8")),
                  text=None if out is not None else text), as_json,
         lambda: typer.echo(f"wrote {out}") if out is not None else typer.echo(text, nl=False))


@jobs_app.command("scale-factors", help="List the frequency scale factors on offer for a "
                  "finished job: the workbench's own factor when its validation fitted one on "
                  "the engine image that computed the result, and published factors with their "
                  "sources. Every factor is provisional. Example: qcw jobs scale-factors ID")
def job_scale_factors(job_id: Annotated[str, typer.Argument(help="Job ID")],
                      as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(_url("jobs", job_id, "scale-factors")))

    def text() -> None:
        fitted = body["fitted"]
        if fitted:
            typer.echo(f"  {fitted['factor']}  fitted by the workbench's validation "
                       f"(provisional): {fitted['source']}")
        else:
            typer.echo(f"  {body['fitted_note']}")
        for f in body["published"]:
            typer.echo(f"  {f['factor']}  {f['label']}, {f['citation']} (provisional): "
                       f"{f['source']}")
        if not body["published"]:
            typer.echo("  No published factor is on offer for this method and basis set.")
    emit(document("qcw.scale-factors.v1", job_id=job_id, **body), as_json, text)


def _print_set(job_set: dict) -> None:
    typer.echo(f"{job_set['name']}  {job_set['set_id']}")
    _print_jobs(job_set["jobs"])


@sets_app.command("list", help="List a project's job sets a page at a time, newest first, and "
                  "say how many of the total are shown. Example: qcw sets list --project "
                  "Tautomers")
def list_sets(project: Annotated[str, typer.Option(help="Project name or ID")],
              limit: Annotated[int, typer.Option("--limit", min=1,
                                                 help="Show at most this many")] = 20,
              offset: OffsetOption = 0, every: AllOption = False,
              as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    sets, total, start = fetch_page(client, "/sets", as_json, limit=limit, offset=offset,
                                    every=every, page_size=SET_PAGE, project=project)

    def text() -> None:
        for s in sets:
            _print_set(s)
        typer.echo(count_line(len(sets), total, start, "job sets"))
    emit(document("qcw.sets.v1", sets=sets, total=total, offset=start), as_json, text)


# The largest measured spectrum file `qcw sets match` reads.
MAX_SPECTRUM_BYTES = 20_000_000

PROVISIONAL_COLUMNS = ("ΔE+ZPE, ΔH and the populations are provisional until a chemist reviews "
                       "how the workbench computes them.")


def _energy(kj: float | None, unit: EnergyUnit) -> str:
    return "" if kj is None else f"{convert(kj, unit):.2f}"


def population_text(value: float | None) -> str:
    """A Boltzmann population as a percentage, as the interface shows it."""
    if value is None:
        return ""
    return f"{value * 100:.1f}%" if value >= 0.0005 else "<0.1%"


def print_methods(comparison: dict) -> None:
    """The set's methods text and its numbered references, when a job has a completed result."""
    if not comparison.get("methods_paragraph"):
        return
    typer.echo("")
    typer.echo("Methods")
    typer.echo(comparison["methods_paragraph"])
    if comparison.get("citations"):
        typer.echo("")
        typer.echo("References")
        for i, c in enumerate(comparison["citations"], 1):
            typer.echo(f"{i}. {c['full']}")


def periodic_comparison_lines(comparison: dict, unit: EnergyUnit = "kJ/mol") -> list[str]:
    """A periodic set's comparison: the polymorph table, the adsorption energy, the equation of
    state, the elastic constants, the magnetic orders or the reason there is none."""
    lines = [comparison["reason"]] if comparison["reason"] else []
    if table := comparison["polymorphs"]:
        lines.append(f"{table['formula']}: energy per formula unit relative to the lowest")
        for row in table["rows"]:
            group = f" ({row['space_group']})" if row["space_group"] else ""
            lines.append(f"  {row['name']}{group}: {_energy(row['relative_kj_per_mol'], unit)} "
                         f"{unit}, {row['volume_per_formula_unit_angstrom3']:.2f} Å³")
    if energy := comparison["adsorption"]:
        lines.append(f"adsorption energy: {_energy(energy['kj_per_mol'], unit)} {unit} "
                     f"({energy['ev']:.3f} eV); negative when the adsorbate binds")
    if found := comparison["equation_of_state"]:
        eos = EquationOfState.model_validate(found)
        lines.append(f"equation of state of {eos.formula}: {len(eos.points)} of {eos.planned} "
                     "volumes" + (", third-order Birch-Murnaghan" if eos.fit else ""))
        lines += [f"  {line}" for line in fit_lines(eos)]
        lines += [f"  {percent_text(p.volume_fraction):>6}  {p.volume_angstrom3:.3f} Å³  "
                  f"{p.energy_hartree:.8f} hartree  {p.relative_mev_per_atom:.3f} meV per atom"
                  for p in eos.points]
        lines += [f"  warning: {w}" for w in eos.warnings]
        lines += [f"  {eos.shape_note}"] if eos.shape_note else []
    if found := comparison["elastic_constants"]:
        elastic = ElasticConstants.model_validate(found)
        lines.append(f"elastic constants of {elastic.formula}: {len(elastic.points)} of "
                     f"{elastic.planned} strained cells")
        lines += [f"  {line}" for line in elastic_lines(elastic)]
        lines += [f"  {VOIGT_NAMES[p.component - 1]} {p.strain * 100:+.4g}%: stress "
                  + " ".join(f"{x + 0.0:.3f}" for x in p.stress_gpa) + " GPa"
                  for p in elastic.points]
        lines += [f"  warning: {w}" for w in elastic.warnings]
    if found := comparison["magnetic_orders"]:
        orders = MagneticOrders.model_validate(found)
        lines.append(f"magnetic orders of {orders.formula}: {len(orders.rows)} of "
                     f"{orders.planned} orders")
        lines += [f"  {line}" for line in order_lines(orders)]
        lines += [f"  warning: {w}" for w in orders.warnings]
    lines += [f"  left out: {name} has no completed result" for name in comparison["left_out"]]
    return lines


def print_comparison(comparison: dict, unit: EnergyUnit = "kJ/mol") -> None:
    """The set's comparison as GET /sets/{set_id}/comparison gives it: each level of theory
    with its ranking sentence, warnings and a table in `unit`, then the set's methods text."""
    if comparison.get("periodic"):
        for line in periodic_comparison_lines(comparison["periodic"], unit):
            typer.echo(line)
        print_methods(comparison)
        return
    typer.echo(comparison["gas_phase"])
    if comparison["stand_in"]:
        typer.echo("STAND-IN VALUES from the stub engine: no calculation was run, so they must "
                   "not be reported as results")
    for group in comparison["groups"]:
        conditions = group["conditions"]
        by = (f"ranked by G at {conditions_text(Conditions(**conditions))}"
              if group["rank_by"] == "dG" and conditions else "ranked by E")
        rows = group["rows"]
        mixed_spin = len({r["spin_state"] for r in rows if r["spin_state"]}) > 1
        mixed_stub = len({r["stand_in"] for r in rows if r["formula"]}) > 1
        typer.echo("")
        typer.echo(f"{group['level_display']}, {by}" if group["lowest"] else group["level_display"])
        lines = ((group["sentences"] or {}).get(unit), group["summary_note"],
                 group["rank_by_reason"])
        for line in lines:
            if line:
                typer.echo(f"  {line}")
        for warning in group["warnings"]:
            typer.echo(f"  warning: {warning}")

        def label(r: dict, spin: bool = mixed_spin, stub: bool = mixed_stub) -> str:
            extra = [r["spin_state"]] if spin and r["spin_state"] else []
            extra += ["stand-in"] if stub and r["stand_in"] else []
            return r["name"] + (f" ({', '.join(extra)})" if extra else "")
        width = max([len("Molecule"), *(len(label(r)) for r in rows)])
        typer.echo(f"  {'Rank':<5}{'Molecule':<{width}}  {'ΔE':>10}{'ΔE+ZPE':>10}{'ΔG':>10}"
                   f"{'ΔH':>10}{'Population':>12}  Check")
        for r in rows:
            rank = "" if r["rank"] is None else str(r["rank"])
            typer.echo(f"  {rank:<5}{label(r):<{width}}  {_energy(r['delta_e_kj'], unit):>10}"
                       f"{_energy(r['delta_e_zpe_kj'], unit):>10}"
                       f"{_energy(r['delta_g_kj'], unit):>10}"
                       f"{_energy(r['delta_h_kj'], unit):>10}"
                       f"{population_text(r['population']):>12}  "
                       f"{r['minimum_check']}" + (f"; {r['note']}" if r["note"] else ""))
        typer.echo(f"  Relative energies in {unit}. " + PROVISIONAL_COLUMNS)
        if group["population_note"]:
            typer.echo(f"  {group['population_note']}")
    print_methods(comparison)


@sets_app.command("show", help="Show a job set, its jobs and the comparison of their energies: "
                  "each level of theory ranked lowest first, with ΔE, ΔE+ZPE, ΔG, ΔH, "
                  "Boltzmann populations and a minimum check per job. Example: qcw sets show SET "
                  "--unit kcal/mol")
def show_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
             unit: Annotated[EnergyUnit, typer.Option(
                 help="Unit of the relative energies and the ranking sentence")] = "kJ/mol",
             as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(_url("sets", set_id)))
    comparison = api(as_json, lambda: client.get(_url("sets", set_id, "comparison")))

    def text() -> None:
        _print_set(body)
        typer.echo("")
        if body["kind"] == "periodic":
            for note in dict.fromkeys(u["note"] for j in body["jobs"] for u in j["unvalidated"]):
                typer.echo(note)
        print_comparison(comparison, unit)
    emit(document("qcw.set.v1", set=body, comparison=comparison), as_json, text)


@sets_app.command("equation-of-state", help="Write a crystal's equation of state as CSV: the "
                  "equilibrium volume, the lattice and the bulk modulus as comment lines, then "
                  "the energy at each volume. Without --out the file is printed. Example: qcw "
                  "sets equation-of-state SET --out silicon-eos.csv")
def equation_of_state_csv(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
                          out: OutFileOption = None, force: ForceOption = False,
                          as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = _url("sets", set_id, "equation-of-state")
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        _emit_csv("qcw.equation-of-state.v1", set_id, as_json, out, size, None)
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    _emit_csv("qcw.equation-of-state.v1", set_id, as_json, None, len(response.content),
              response.text)


@sets_app.command("elastic-constants", help="Write a crystal's elastic constants as CSV: the "
                  "constants, the bulk and shear moduli and the stability as comment lines, then "
                  "the stress of each strained cell. Without --out the file is printed. Example: "
                  "qcw sets elastic-constants SET --out silicon-elastic.csv")
def elastic_constants_csv(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
                          out: OutFileOption = None, force: ForceOption = False,
                          as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = _url("sets", set_id, "elastic-constants")
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        _emit_csv("qcw.elastic-constants.v1", set_id, as_json, out, size, None)
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    _emit_csv("qcw.elastic-constants.v1", set_id, as_json, None, len(response.content),
              response.text)


@sets_app.command("magnetic-orders", help="Write the comparison of a crystal's magnetic orders as "
                  "CSV: the notes as comment lines, then each order's energy, total moment and "
                  "atom moments. Without --out the file is printed. Example: qcw sets "
                  "magnetic-orders SET --out nickel-oxide.csv")
def magnetic_orders_csv(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
                        out: OutFileOption = None, force: ForceOption = False,
                        as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = _url("sets", set_id, "magnetic-orders")
    if out is not None:
        out = out.resolve()
        size, _ = common.write_download(client, route, out, force, as_json)
        _emit_csv("qcw.magnetic-orders.v1", set_id, as_json, out, size, None)
        return
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    _emit_csv("qcw.magnetic-orders.v1", set_id, as_json, None, len(response.content),
              response.text)


def _emit_csv(schema: str, set_id: str, as_json: bool, out: Path | None, size: int,
              text: str | None) -> None:
    """Say where a job set's CSV file was written, or print its text."""
    emit(document(schema, set_id=set_id, path=None if out is None else str(out), bytes=size,
                  text=text), as_json,
         lambda: typer.echo(f"wrote {out} ({size} bytes)") if text is None
         else typer.echo(text, nl=False))


@sets_app.command("match", help="Rank a set's molecules by how well each predicted IR spectrum "
                  "matches a measured spectrum file (JCAMP-DX, or two columns: wavenumber, "
                  "value) or a list of measured peaks, highest score first. The score suggests "
                  "which candidate fits best and does not prove the structure; the method is "
                  "provisional. Example: qcw sets match SET --peaks 1748,2970")
def match_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
              spectrum: Annotated[Path | None, typer.Option(
                  "--spectrum", help="Measured spectrum file", exists=True, dir_okay=False)] = None,
              kind: Annotated[Literal["transmittance", "absorbance"], typer.Option(
                  help="What a two-column file's values are; a JCAMP-DX file states its own")
              ] = "transmittance",
              peaks: Annotated[str | None, typer.Option(
                  help="Measured peaks in cm-1, separated by commas")] = None,
              factor: Annotated[float, typer.Option(
                  help="Frequency scale factor (1: unscaled harmonic frequencies)")] = 1.0,
              fwhm: Annotated[float, typer.Option(
                  help="Line width (full width at half maximum) in cm-1")] = 10.0,
              as_json: JsonOption = False) -> None:
    from ..chem.measured import read_peaks, read_spectrum

    if (spectrum is None) == (peaks is None):
        fail("give exactly one of --spectrum and --peaks", EXIT_INPUT, as_json)
    body: dict[str, Any] = {"factor": factor, "fwhm": fwhm}
    try:
        if spectrum is not None:
            size = spectrum.stat().st_size
            if size > MAX_SPECTRUM_BYTES:
                fail(f"{spectrum} is {size / 1e6:.1f} MB; a measured spectrum file may be at most "
                     f"{MAX_SPECTRUM_BYTES // 1_000_000} MB", EXIT_INPUT, as_json)
            measured = read_spectrum(spectrum.name, spectrum.read_text("utf-8", errors="replace"),
                                     kind)
            if len(measured.x) > MAX_TRACE_POINTS:
                fail(f"{spectrum} has {len(measured.x)} points; the comparison reads at most "
                     f"{MAX_TRACE_POINTS}, so thin the spectrum or cut it to 400-4000 cm-1 first",
                     EXIT_INPUT, as_json)
            body["trace"] = {"x": measured.x, "y": measured.y, "kind": measured.kind}
        else:
            body["peaks"] = read_peaks(peaks or "")
    except (OSError, ValueError) as exc:
        fail(f"{spectrum or '--peaks'}: {exc}", EXIT_INPUT, as_json)
    client = common.service(None, as_json)
    out = api(as_json, lambda: client.post(_url("sets", set_id, "spectrum-match"), body))

    def text() -> None:
        for rank, row in enumerate(out["rows"], start=1):
            score = "" if row["score"] is None else f"{row['score']:.2f}"
            best = "  best match" if row["job_id"] == out["best_job_id"] else ""
            typer.echo(f"  {rank if row['score'] is not None else '':<4}{row['name']:<30} "
                       f"{score:>5}" + (f"  ({row['reason']})" if row["reason"] else "") + best)
        for line in (out["best_note"], out["explanation"], out["note"]):
            if line:
                typer.echo(line)
    emit(document("qcw.spectrum-match.v1", **out), as_json, text)


@sets_app.command("export", help="Write a job set as one ZIP for a paper: a folder per molecule "
                  "with the files of qcw jobs export, every structure in structures.xyz, the "
                  "comparison of the energies (comparison.csv), the predicted IR spectra on one "
                  "grid (spectra.csv) and one METHODS.md whose methods paragraph names every "
                  "molecule. Example: qcw sets export 7c1d --out isomers.zip")
def export_set(set_id: Annotated[str, typer.Argument(help="Job set ID")], out: PaperOutOption,
               force: ForceOption = False, as_json: JsonOption = False) -> None:
    _write_paper(_url("sets", set_id, "paper"), out, force, as_json, job_id=None, set_id=set_id)


@sets_app.command("cancel", help="Cancel every unfinished job in a set. Example: qcw sets "
                  "cancel SET")
def cancel_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
               actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    body = api(as_json, lambda: client.post(_url("sets", set_id, "cancel")))
    emit(document("qcw.set.v1", set=body), as_json, lambda: _print_set(body))


@sets_app.command("reschedule", help="Change when every queued job of a set may start. "
                  "Example: qcw sets reschedule SET --start-at 2026-11-24T20:00")
def reschedule_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
                   start_at: StartAtOption = None, now: NowOption = False,
                   actor: ActorOption = None, as_json: JsonOption = False) -> None:
    not_before = _start_time(start_at, now, as_json)
    client = common.service(actor, as_json)
    body = api(as_json, lambda: client.post(_url("sets", set_id, "reschedule"),
                                            {"not_before": not_before}))
    emit(document("qcw.set.v1", set=body), as_json, lambda: _print_set(body))


def register(app: typer.Typer) -> None:
    app.command("submit", help="Submit every molecule in INPUT_FILE as queued jobs and return at "
                "once. Several molecules form a job set. Example: qcw submit "
                "isomers.toml --project Tautomers --start-at 2026-11-24T20:00 --json")(submit)
    app.command("unvalidated", help="Print the notes the jobs of INPUT_FILE would carry for "
                "capabilities the validation suite has not yet shown correct, such as \"UV-Vis "
                "spectra are unvalidated. Please check your work.\" Nothing is submitted. "
                "docs/validation-status.md lists every capability. Example: qcw unvalidated "
                "uvvis.toml --json")(unvalidated)
    app.add_typer(jobs_app, name="jobs")
    app.add_typer(sets_app, name="sets")
