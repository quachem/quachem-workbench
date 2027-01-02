"""The workbench's local HTTP API (spec section 4, component api).

The interface and the command line both use these routes, so every operation the interface
offers has a command (spec section 4, "Use by local agents"). Every route except /health needs
a credential (api/security.py), and every change records the caller's route and actor.

This module declares the contract: every route with its path, method, request and response
models, status codes, error responses and credentials. The published OpenAPI document,
docs/api/openapi.json, is built from it (api/openapi.py). An app created without a context
(create_app(None)) serves only to build that document, and answers every route except /health
with 503.
"""

import dataclasses
import errno
import logging
import os
import queue
import re
import threading
from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Body,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    Security,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.routing import APIRoute
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .. import __version__
from ..chem.materialise import build_molecules
from ..core.basis import check_basis_covers, check_method_basis_covers
from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.calculation import ResolvedCalculation, resolve
from ..core.defaults import QMMM_DEFAULTS
from ..core.edit_history import EditHistory
from ..core.engine_features import refusal as engine_refusal
from ..core.errors import InputError, SettingError
from ..core.ids import ID_PATTERN, is_plain_id
from ..core.inputfile import (
    JobInput,
    parse_job_input,
    prepare_payload,
    qmmm_payload,
    refuse_roles,
    script_payload,
)
from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.nmr_step import check_nmr_basis_covers
from ..core.periodic import PeriodicJob
from ..core.periodic_labels import labels as periodic_labels
from ..core.periodic_methods import periodic_citations, periodic_methods_paragraph
from ..core.periodic_result import PeriodicResult
from ..core.prepare import PrepareJob
from ..core.prepare_result import PreparationResult
from ..core.protein import ProteinSystem
from ..core.qmmm import (
    QmmmRequest,
    boundary_bonds,
    check_setup,
    metal_note,
    movable_atoms,
    open_shell_metal_note,
)
from ..core.qmmm_job import QmmmFile, QmmmJob, prepare_qmmm_job
from ..core.qmmm_result import QmmmResult, final_system
from ..core.result import Result, is_stub, read_result
from ..core.script import ScriptJob, resolve_script
from ..core.script_result import ScriptResult, read_job_result
from ..core.spectrum import UvVisDisplay
from ..core.ts_settings import check_scan_atoms
from ..core.validation_status import result_notes
from ..editor.errors import EditorError
from ..editor.sessions import SessionNotFound, SessionsFull
from ..executors.base import EngineUnavailable, SubmissionFailed
from ..executors.local import LocalDockerExecutor
from ..executors.release_images import cached_release_record
from ..jobs.approval import (
    ApprovalLimits,
    approval_reasons,
    held_reasons,
    job_reasons,
    submission_reasons,
)
from ..jobs.manager import InvalidOperation, NewJob, StateConflict, SubmissionRequest
from ..jobs.model import ACTIVE_STATES
from ..jobs.statemachine import CorruptJobHistory
from ..jobs.targets import (
    AutomationConfig,
    TargetConfig,
    TargetsFileError,
    build_executor,
    load_targets,
    save_targets,
)
from ..remote.automation import (
    KEY_NAME,
    authorized_keys_line,
    fingerprint,
    generate_automation_key,
    guard_outdated_message,
    guard_path,
    public_key_line,
)
from ..remote.commands import GUARD_VERSION, JOB_SCRIPT
from ..remote.environment import SetupRunning, environment_path, made_by_uv, used_module
from ..remote.images import (
    BuildNotRunning,
    BuildRunning,
    build_state,
    image_variant,
    target_variant,
)
from ..remote.loginflow import device_login_url
from ..remote.runner_files import ensure_runner
from ..saved_script import script_refusal
from ..service.audit import record_change
from ..service.auth import TooManyCodes, UnsafeTokenFile, health_proof
from ..service.home import default_projects_folder, default_projects_root
from ..service.notify import KeyringUnavailable
from ..service.policy import agent_approval_state, script_jobs_state
from ..service.settings import Settings, SettingsError
from ..storage.annotations import RecordTooLarge, StaleRecord, UvVisAnnotationStore
from ..storage.base import CorruptRecord, NotFound, ProjectExists, StorageFull
from ..storage.paper import NothingToDownload, PaperTooLarge
from ..storage.records import (
    ElasticConstantsInfo,
    EquationOfStateInfo,
    JobSetRecord,
    StrainMember,
    VolumeMember,
)
from ..structio.crystals import ElasticConstantsPlan, EquationOfStatePlan, periodic_plan
from .context import ApiContext
from .events import stream
from .models import (
    MAX_ACTOR_CHARS,
    MAX_BODY_BYTES,
    MAX_ID_CHARS,
    MAX_JOB_ID_FILTER,
    MAX_NAME_CHARS,
    MAX_TARGET_NAME_CHARS,
    AnyResultOut,
    ApproveIn,
    AuthAnswerIn,
    AuthPromptOut,
    AutomationCheckOut,
    AutomationGuardOut,
    AutomationKeyIn,
    AutomationSetupOut,
    BrowserCodeOut,
    ConnectionOut,
    EnabledIn,
    EnvironmentOut,
    EnvironmentSetupOut,
    ErrorOut,
    EventMessage,
    HealthOut,
    HostKeyOut,
    Id,
    ImageBuildIn,
    ImageStateOut,
    JobOut,
    JobPage,
    JobScriptOut,
    JobState,
    MoveIn,
    PasswordIn,
    PeriodicResultOut,
    PreparationResultOut,
    PriorityIn,
    ProgressData,
    ProjectIn,
    ProjectOut,
    ProjectPatch,
    PromptFieldOut,
    QmmmCheckIn,
    QmmmCheckOut,
    QmmmResultOut,
    RebuildOut,
    RegisterIn,
    RemoteFactsOut,
    RerunIn,
    RescheduleIn,
    ResultOut,
    ScriptResultOut,
    ScriptSwitchesOut,
    ServiceOut,
    SetOut,
    SetPage,
    SettingsPatch,
    StopOut,
    SubmissionIn,
    SubmissionOut,
    TargetOut,
    TargetPatch,
    job_out,
    job_outs,
    project_out,
    view_progress,
)
from .pages import router as pages_router
from .security import (
    ACTOR_HEADER,
    ACTOR_PATTERN,
    SESSION_COOKIE,
    SESSION_KEY_HEADER,
    Caller,
    LocalOnlyMiddleware,
    browser_caller,
    caller,
)
from .summary import result_summary
from .webapp import router as webapp_router

log = logging.getLogger("qchem_workbench.api")

DESCRIPTION = f"""\
The local API of the workbench service. It listens on 127.0.0.1 only and accepts only the \
Host values `127.0.0.1:<port>` and `localhost:<port>`.

Every route except `GET /api/v1/health` needs a credential: the command line sends the \
service's token as `Authorization: Bearer <token>`, and the browser sends the `{SESSION_COOKIE}` \
session cookie together with the `{SESSION_KEY_HEADER}` header, which it gets by redeeming a \
one-time code from `qcw open`. The credential \
decides the route recorded with every change: the token gives `cli` and a browser session gives \
`interface`. The optional `{ACTOR_HEADER}` header names the caller, such as an agent, and is \
recorded with every change. A browser request that changes something must carry an Origin \
header of this service's own address.

Request bodies are limited to {MAX_BODY_BYTES} bytes; a larger body is refused with 413 before \
any field is read. Each request model also declares the limits of its fields.

Every error response is a JSON document `{{"detail": "<message>"}}` (the ErrorOut schema).
"""

_ERRORS = {
    400: "The Host header is not this service's own address, or the actor header is not "
         "printable text of at most 100 characters.",
    401: "The request carries no valid credential.",
    403: "The request is refused: a browser change without this service's Origin, or an "
         "operation the credential may not perform.",
    404: "A project, job, job set, target or editor session named in the request does not "
         "exist.",
    409: "The operation is not possible in the current state, or the project already exists.",
    413: f"The request body is larger than {MAX_BODY_BYTES} bytes, or a record to save holds "
         "more than the service keeps (the message says which).",
    422: "The request, its job input, a structure or a setting is not valid.",
    500: "The service failed: a record or settings file it wrote cannot be read back, or an "
         "unexpected error occurred. The message names the file when a stored file is at "
         "fault; the service log has the details.",
    503: "The service is not ready, its settings file cannot be used, the engine is "
         "unavailable, or every editor session slot is in use.",
    507: "The storage holding the project is full.",
}


BROWSER_ONLY_REFUSAL = (
    "Only a browser session can perform this operation: the command line's token is refused, "
    "and so is a browser change without this service's Origin. Spec section 4: jobs above the "
    "approval limits wait for the researcher's approval in the workbench window.")


def errors(*codes: int, validates: bool = True) -> dict[int | str, dict[str, Any]]:
    """The declared error responses of a route. Every route with a credential returns 400, 401,
    413, 500 and 503: 413 because the service refuses a large body before it routes the
    request, whatever the route. A route with a query parameter, a body, or a handler that can
    refuse its input also returns 422; a route without (validates=False) never does. A route
    that changes something adds 403."""
    base = {400, 401, 413, 500, 503} | ({422} if validates else set())
    return {code: {"model": ErrorOut, "description": _ERRORS[code]}
            for code in sorted(base | set(codes))}


class ServiceNotReady(Exception):
    """The service has no job manager or storage yet, or is rebuilding its search index."""

    def __init__(self, message: str = "service not ready"):
        super().__init__(message)


# Routes that answer while the search index is rebuilt: they read no index.
_DURING_REBUILD = {"/api/v1/service", "/api/v1/service/stop"}


def _ctx(request: Request) -> ApiContext:
    """The ApiContext, or 503 when the app has none or is rebuilding its index."""
    ctx = request.app.state.ctx
    if ctx is None:
        raise ServiceNotReady()
    if ctx.rebuilding_index and request.url.path not in _DURING_REBUILD:
        raise ServiceNotReady("the workbench service is rebuilding the job index after an "
                              "unclean stop; it answers when the rebuild ends")
    return ctx


SESSION_KEY_DESCRIPTION = (
    "The session key that goes with the session cookie; a browser session needs both, and a "
    "cookie alone is refused with 401. The sign-in page keeps the key in sessionStorage.")
TOKEN = HTTPBearer(auto_error=False, scheme_name="token", description=(
    "The service's token, read from the workbench's data folder. The command line uses it, and "
    "its route is cli."))
SESSION = APIKeyCookie(name=SESSION_COOKIE, auto_error=False, scheme_name="browserSession",
                       description=("A browser session, from redeeming a one-time code at "
                                    "/auth/browser. The request must also carry the "
                                    f"{SESSION_KEY_HEADER} header with the session key that "
                                    "the sign-in page received; a cookie alone is refused. Its "
                                    "route is interface."))


def _caller(request: Request, ctx: Annotated[ApiContext, Depends(_ctx)],
            token: Annotated[HTTPAuthorizationCredentials | None, Security(TOKEN)],
            session: Annotated[str | None, Security(SESSION)],
            key: Annotated[str | None, Header(
                alias=SESSION_KEY_HEADER, description=SESSION_KEY_DESCRIPTION)] = None,
            actor: Annotated[str | None, Header(
                alias=ACTOR_HEADER, json_schema_extra={"maxLength": MAX_ACTOR_CHARS,
                                                       "pattern": ACTOR_PATTERN},
                description="The caller's actor label, recorded with every change: 1 to 100 "
                            "printable ASCII characters, or 400.")] = None) -> Caller:
    """The request's Caller (api/security.py). The parameters declare the credentials and the
    actor header in the contract; security.caller reads them from the request."""
    return caller(request)


def _browser_caller(request: Request, ctx: Annotated[ApiContext, Depends(_ctx)],
                    session: Annotated[str | None, Security(SESSION)],
                    key: Annotated[str | None, Header(
                        alias=SESSION_KEY_HEADER, description=SESSION_KEY_DESCRIPTION)] = None,
                    actor: Annotated[str | None, Header(
                        alias=ACTOR_HEADER, json_schema_extra={"maxLength": MAX_ACTOR_CHARS,
                                                       "pattern": ACTOR_PATTERN},
                        description="The caller's actor label, recorded with every change: "
                                    "1 to 100 printable ASCII characters, or 400.")] = None,
                    ) -> Any:
    """The request's Caller when it carries a browser session (api/security.py), and 403 for the
    token. The parameters declare in the contract that only the browser session is accepted."""
    return browser_caller(caller(request))


def browser_errors(*codes: int, validates: bool = True) -> dict[int | str, dict[str, Any]]:
    """The declared error responses of a route that only a browser session may call."""
    responses = errors(403, *codes, validates=validates)
    responses[403] = {"model": ErrorOut, "description": BROWSER_ONLY_REFUSAL}
    return responses


Ctx = Annotated[ApiContext, Depends(_ctx)]
Who = Annotated[Caller, Depends(_caller)]
Browser = Annotated[Caller, Depends(_browser_caller)]  # a Caller with scope "browser"

router = APIRouter(prefix="/api/v1")


class EventStreamResponse(StreamingResponse):
    media_type = "text/event-stream"


# Helpers ------------------------------------------------------------------------------------

def _checked_id(value: str, what: str) -> str:
    """A job or job-set ID from a path. IDs follow one rule in paths and bodies (core/ids.py);
    a path ID of another form names no job or set, so it is 404."""
    if not is_plain_id(value):
        raise NotFound(f"no {what} has the identifier {value!r}")
    return value


def _invalid(exc: ValidationError) -> InputError:
    """A model built from request values refused them: the request's error, 422."""
    return InputError(_validation_text(exc.errors()))


def _aware(when: datetime | None) -> datetime | None:
    if when is not None and when.utcoffset() is None:
        raise InputError(f"the start time {when.isoformat()} has no time zone; give one, such "
                         "as 2026-11-25T20:00:00-07:00 or 2026-11-26T03:00:00Z")
    return when


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "project"


def _absolute(text: str, what: str) -> Path:
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise InputError(f"the {what} {text!r} is not an absolute path; the service does not "
                         "share the caller's working folder, so give the full path")
    return path


def _job(ctx: ApiContext, job_id: str) -> JobOut:
    return job_out(ctx.manager.view(_checked_id(job_id, "job")), ctx.storage)


def _set_out(ctx: ApiContext, record: JobSetRecord,
             project_paths: dict[str, Path] | None = None,
             project_names: dict[str, str] | None = None) -> SetOut:
    """A set with its jobs in the order the submission listed them."""
    views = {v.spec.job_id: v for v in ctx.manager.views(set_id=record.set_id)}
    paths = project_paths if project_paths is not None else ctx.storage.project_paths()
    names = project_names if project_names is not None else ctx.storage.project_names()
    jobs = [job_out(views[j], ctx.storage, paths, names, {record.set_id: record.name})
            for j in record.job_ids if j in views]
    kinds = {j.kind for j in jobs}
    kind = ("script" if "script" in kinds else "qmmm" if "qmmm" in kinds
            else "periodic" if "periodic" in kinds
            else "prepare-protein" if "prepare-protein" in kinds else "calculation")
    return SetOut(set_id=record.set_id, project_id=record.project_id, name=record.name,
                  created_at=record.created_at, route=record.route, actor=record.actor,
                  kind=kind, set_kind=record.kind, jobs=jobs)


def _set(ctx: ApiContext, set_id: str) -> SetOut:
    return _set_out(ctx, ctx.storage.job_set(_checked_id(set_id, "job set")))


def _target_config(ctx: ApiContext, name: str) -> TargetConfig:
    config = ctx.manager.targets.get(name)
    if config is None:
        raise NotFound(f"there is no compute target named {name!r}; the configured targets "
                       f"are {', '.join(sorted(ctx.manager.targets))}")
    return config


def _connection_out(ctx: ApiContext, config: TargetConfig) -> ConnectionOut | None:
    """A remote target's connection state, without any prompt's text: the command line reads
    this too, and only GET /auth/prompts, which a browser session alone may call, shows the
    prompts (spec section 4)."""
    if config.remote is None or ctx.remote is None:
        return None
    hub = ctx.remote.hub
    snap = hub.snapshot(config.name)
    facts = snap.facts
    return ConnectionOut(
        interactive=snap.interactive, automation=snap.automation, summary=snap.summary,
        message=snap.message, connected_since=snap.connected_since, last_error=snap.last_error,
        automation_error=snap.automation_error, last_checked_at=snap.last_checked_at,
        next_check_at=snap.next_check_at, waiting_prompts=snap.waiting_prompts,
        login_pod=snap.login_pod,
        automation_check=(None if snap.automation_check is None
                          else AutomationCheckOut(**dataclasses.asdict(snap.automation_check))),
        facts=None if facts is None else RemoteFactsOut(user=facts.user, cpus=facts.cpus,
                                                        tools=sorted(facts.tools),
                                                        gpus=list(facts.gpus),
                                                        arch=facts.arch,
                                                        registry_reachable=facts.registry_reachable),
        host_key_fingerprints=hub.hostkeys.fingerprints(config.remote.host,
                                                        config.remote.port))


# What a remote target with the stub engine reports as its engine image: its jobs run no image,
# whatever its image setting says.
STAND_IN_IMAGE_MESSAGE = ("This target runs the stand-in engine, so it needs no engine image. "
                          "Its jobs get labelled stand-in results; no calculation is run.")


def _image_out(ctx: ApiContext, config: TargetConfig) -> ImageStateOut | None:
    if config.remote is None or ctx.remote is None:
        return None
    if config.engine == "stub":
        return ImageStateOut(state="stand_in", reference=None, digest=None,
                             message=STAND_IN_IMAGE_MESSAGE, updated_at=None, build_job=None)
    hub = ctx.remote.hub
    state = build_state(hub, config.name)
    choice = target_variant(config, hub.facts(config.name), cached_release_record())
    return ImageStateOut(state=state.state, reference=state.reference, digest=state.digest,
                         message=state.message, updated_at=state.updated_at,
                         build_job=state.build_job,
                         variant=None if choice is None else choice.variant,
                         variant_note=None if choice is None else choice.note,
                         built_variant=(image_variant(hub, config.name, state.digest)
                                        if state.digest else None))


def _environment_out(ctx: ApiContext, config: TargetConfig) -> EnvironmentOut | None:
    remote = config.remote
    if (remote is None or remote.runtime != "cluster" or config.engine != "real"
            or ctx.remote is None or ctx.remote.environments is None):
        return None
    service = ctx.remote.environments
    current = service.status(config.name)
    shared = used_module(config)
    facts, plan, run = current.facts, current.plan, service.run_state(config.name)
    return EnvironmentOut(
        state=current.state, message=current.message,
        checked_at=facts.checked_at if facts else None, home=facts.home if facts else None,
        environment=((facts.environment if facts and facts.loaded_module == shared else None)
                     if shared else environment_path(config, facts.home if facts else None)),
        engine_modules=list(facts.engine_modules) if facts else [],
        module_system=facts.module_system if facts else None,
        python_modules=list(facts.python_modules) if facts else [],
        wheelhouse=facts.wheelhouse if facts else False,
        python_version=facts.python_version if facts else None,
        packages=dict(facts.packages) if facts else {},
        made_with=(("uv" if made_by_uv(facts) else "cluster")
                   if facts and facts.python_base and remote.environment is None
                   and facts.loaded_module is None else None),
        machine=facts.machine if facts else None,
        reaches_github=facts.reaches_github if facts else None,
        reaches_pypi=facts.reaches_pypi if facts else None,
        setup_commands=list(plan.commands) if plan else [],
        setup_modules=list(plan.modules) if plan else [],
        setup_problem=plan.problem if plan else None,
        limits=list(current.limits),
        setup=EnvironmentSetupOut(state=run.state, commands=list(run.commands),
                                  output=list(run.output), started_at=run.started_at,
                                  finished_at=run.finished_at, exit_status=run.exit_status,
                                  message=run.message))


def _target_out(ctx: ApiContext, name: str) -> TargetOut:
    config = _target_config(ctx, name)
    state = ctx.manager.target_status(name)
    rows = ctx.storage.jobs(target=name, states=[JobState.QUEUED, *ACTIVE_STATES])
    return TargetOut(name=name, config=config, available=state.available,
                     unavailable_reason=state.unavailable_reason, checked_at=state.checked_at,
                     checking=state.checking,
                     running=sum(1 for _, st in rows if st.state in ACTIVE_STATES),
                     queued=sum(1 for _, st in rows if st.state == JobState.QUEUED),
                     connection=_connection_out(ctx, config), image=_image_out(ctx, config),
                     automation_guard=_guard_out(ctx, config),
                     environment=_environment_out(ctx, config))


def _guard_out(ctx: ApiContext, config: TargetConfig) -> AutomationGuardOut | None:
    remote = config.remote
    installed = (ctx.remote.hub.guard_installed_version(config.name)
                 if remote is not None and ctx.remote is not None else None)
    if installed is None:
        return None
    host = remote.automation.host if remote.automation is not None else remote.host
    return AutomationGuardOut(installed_version=installed, required_version=GUARD_VERSION,
                              outdated=True,
                              message=guard_outdated_message(config.name, host, installed))


def _remote_target(ctx: ApiContext, name: str):
    """The settings and the hub of a remote target: 404 for an unknown name, 409 for a local
    target, and 503 when the service has no remote services."""
    config = _target_config(ctx, name)
    if config.remote is None:
        raise InvalidOperation(f"target {name} runs on this computer; it has no connection")
    if ctx.remote is None:
        raise EngineUnavailable("remote targets are not available in this service")
    return config, ctx.remote.hub


def job_locating_changes(old: TargetConfig, new: TargetConfig) -> list[str]:
    """The changed settings that decide where a target's jobs and their files are: the host
    and login that reach them, the folder that holds them, the runtime that runs them, the
    engine whose output the workbench collects, and the automation host's user, whose squeue
    must list them. A change of any of them while jobs are open loses those jobs' results."""
    changed = []
    if old.engine != new.engine:
        changed.append("engine")
    if old.remote is None or new.remote is None:
        return changed
    for field in ("host", "port", "username", "remote_root", "runtime"):
        if getattr(old.remote, field) != getattr(new.remote, field):
            changed.append(f"remote.{field}")
    auto = new.remote.automation
    old_auto = old.remote.automation
    if auto is not None and (auto.username or new.remote.username) != (
            (old_auto.username if old_auto else None) or old.remote.username):
        changed.append("remote.automation.username")
    return changed


def _store_target(ctx: ApiContext, config: TargetConfig) -> bool:
    """Use config as the target's settings in the manager and the hub, and save it to
    targets.json when the file lists the target. A target added for this run only, such as
    the demonstration target, is changed for this run only. Returns whether it was saved.
    A change of the settings that locate the target's jobs is refused with 409 while it has
    open jobs (job_locating_changes). The caller holds ctx.targets_lock, so two changes never
    lose one of them."""
    current = _target_config(ctx, config.name)
    saved = load_targets(ctx.home.targets)
    ctx.manager.set_target(config, moving=job_locating_changes(current, config))
    if config.name in saved:
        try:
            save_targets(ctx.home.targets, {**saved, config.name: config})
        except BaseException:
            ctx.manager.set_target(current)  # the running settings match the file
            raise
    if config.remote is not None and ctx.remote is not None:
        ctx.remote.hub.set_config(config)
    return config.name in saved


def _remove_target_data(ctx: ApiContext, name: str, *, strict: bool = False) -> None:
    """Delete a removed target's folder in the data folder (ConnectionHub.remove_data). After a
    removal a failure is logged and the next target of that name clears the folder; before a
    creation (strict) it refuses the creation. The log names the folder and the error, never
    a file's content, so the automation key never reaches it."""
    try:
        ctx.remote.hub.remove_data(name)
    except OSError as exc:
        where = ctx.remote.hub.targets_dir / name
        if strict:
            raise InvalidOperation(f"the folder {where} of an earlier target named {name} could "
                                   f"not be deleted ({exc.strerror or type(exc).__name__}); "
                                   "delete it, then add the target again") from None
        log.warning("the folder %s of removed target %s could not be deleted (%s); it is "
                    "deleted when a target of that name is added again", where, name,
                    exc.strerror or type(exc).__name__)


def _prompt_out(prompt) -> AuthPromptOut:
    host_key = prompt.host_key
    return AuthPromptOut(
        prompt_id=prompt.prompt_id, target=prompt.target, kind=prompt.kind, name=prompt.name,
        instructions=prompt.instructions,
        fields=[PromptFieldOut(text=f.text, echo=f.echo) for f in prompt.fields],
        host_key=None if host_key is None else HostKeyOut(
            host=host_key.host, port=host_key.port, algorithm=host_key.algorithm,
            fingerprint=host_key.fingerprint),
        device_url=device_login_url("\n".join([prompt.name, prompt.instructions,
                                                *(f.text for f in prompt.fields)])),
        requested_by=prompt.requested_by, created_at=prompt.created_at,
        expires_at=prompt.expires_at)


def _automation_out(ctx: ApiContext, name: str, *, guard_installed: bool) -> AutomationSetupOut:
    remote = _target_config(ctx, name).remote
    auto = remote.automation
    key = Path(auto.identity_file)
    public = public_key_line(key)
    return AutomationSetupOut(
        key_path=str(key), public_key=public, fingerprint=fingerprint(key),
        authorized_keys_line=authorized_keys_line(public, root=remote.remote_root,
                                                  user=auto.username or remote.username,
                                                  source_addresses=auto.source_addresses),
        guard_path=guard_path(remote.remote_root), guard_installed=guard_installed,
        guard_version=GUARD_VERSION if guard_installed else None)


def _refuse_unsupported(ctx: ApiContext, config: TargetConfig,
                        calculation: ResolvedCalculation) -> None:
    """Refuse a calculation that the target's own software cannot run, by the package versions
    of its last environment check (core/engine_features.py), so the New job form and the
    command line say why at once. A target not checked yet is left to the runner's check."""
    remote = config.remote
    if (remote is None or remote.runtime != "cluster" or config.engine != "real"
            or ctx.remote is None or ctx.remote.environments is None):
        return
    facts = ctx.remote.environments.facts(config.name)
    if facts is None or not facts.packages:
        return
    reason = engine_refusal(calculation, facts.packages)
    if reason is not None:
        raise InputError(f"Target {config.name} cannot run this calculation: {reason}")


def _submit(ctx: ApiContext, who: Caller, *, project_id: str,
            calculation: ResolvedCalculation | None, molecules: Sequence[Molecule | None],
            target: str, not_before: datetime | None = None, after: Sequence[str] = (),
            priority: int = 0, set_name: str | None = None, rerun_of: str | None = None,
            edits: Sequence[EditHistory | None] = (), names: Sequence[str] = (),
            script: ScriptJob | None = None,
            script_inputs: Mapping[str, bytes] | None = None,
            qmmm_jobs: Sequence[QmmmJob] = (),
            prepare_jobs: Sequence[PrepareJob] = (),
            periodic: Sequence[PeriodicJob] = (),
            nmr_set: Any = None, reaction_set: Any = None,
            equation_of_state: EquationOfStateInfo | None = None,
            elastic_constants: ElasticConstantsInfo | None = None,
            calculations: Sequence[ResolvedCalculation] = ()) -> SubmissionOut:
    """edits: each molecule's history in the 3D editor, in molecule order, or none. names: each
    job's name, in molecule order; by default the molecule's name. A script submission gives
    `script` and its input files in place of a calculation, and the job manager applies the
    script rules (approval and the switch) to it, so a re-run gets them again. nmr_set: the
    candidates and conformers of an NMR set, one member per molecule (storage/records.py,
    NmrSetInfo). reaction_set: the roles of a reaction set's members, one per molecule, and
    calculations: each molecule's own calculation, in molecule order. equation_of_state: the
    volume of each of the periodic jobs, in order. elastic_constants: the strain of each, in the
    same way."""
    config = _target_config(ctx, target)
    if (qmmm_jobs or prepare_jobs or periodic) and (config.kind == "stub"
                                                    or config.engine == "stub"):
        raise InvalidOperation(f"the target {target} runs the stub engine, which writes no "
                               "stand-in QM/MM, preparation or periodic results; choose another "
                               "target")
    for calc in ([calculation] if calculation is not None else []) + list(calculations):
        _refuse_unsupported(ctx, config, calc)
    histories = list(edits) + [None] * (len(molecules) - len(edits))
    limits = ctx.settings.load().approval
    # What the atom limit counts: each job's molecule, or its crystal.
    sized = [p.structure for p in periodic] or molecules
    approval_reasons(who.route, sized, target, limits)  # refuses an unknown route
    held = who.route != "interface"

    def name(i: int, molecule: Molecule | None) -> str:
        if i < len(names):
            return names[i]
        if molecule is None:  # the one job of a script without a molecule
            return script.name.removesuffix(".py") if script is not None else "job"
        return molecule.name or f"molecule-{i + 1}"

    try:
        views = ctx.manager.submit(SubmissionRequest(
            project_id=project_id, calculation=calculation,
            molecules=tuple(NewJob(name=name(i, m), molecule=m,
                                   approval_reasons=(job_reasons(sized[i], target, limits)
                                                     if held else ()),
                                   edit=histories[i],
                                   qmmm=qmmm_jobs[i] if qmmm_jobs else None,
                                   prepare=prepare_jobs[i] if prepare_jobs else None,
                                   periodic=periodic[i] if periodic else None,
                                   calculation=calculations[i] if calculations else None)
                            for i, m in enumerate(molecules)),
            route=who.route, target=target, actor=who.actor, set_name=set_name,
            not_before=_aware(not_before), priority=priority, after=tuple(after),
            submission_reasons=submission_reasons(len(molecules), limits) if held else (),
            rerun_of=rerun_of, script=script, script_inputs=dict(script_inputs or {}),
            nmr_set=nmr_set, reaction_set=reaction_set,
            equation_of_state=equation_of_state, elastic_constants=elastic_constants))
    except ValidationError as exc:  # a job record built from the request's values
        raise _invalid(exc) from exc
    waiting = [v for v in views if v.status.approval == "pending"]
    return SubmissionOut(jobs=job_outs(views, ctx.storage), set_id=views[0].spec.set_id,
                         submission_id=views[0].spec.submission_id,
                         approval_required=bool(waiting),
                         waiting_job_ids=[v.spec.job_id for v in waiting],
                         approval_reasons=list(held_reasons(v.spec for v in waiting)))


# Service ------------------------------------------------------------------------------------

NONCE_PATTERN = r"^[0-9a-f]{32,128}$"


@router.get("/health", response_model=HealthOut,
            responses={400: {"model": ErrorOut,
                             "description": "The Host header is not this service's own address."},
                       413: {"model": ErrorOut, "description": _ERRORS[413]},
                       422: {"model": ErrorOut, "description": "The nonce is not 32 to 128 "
                                                               "hexadecimal digits."}})
def health(request: Request,
           nonce: Annotated[str | None, Query(pattern=NONCE_PATTERN, description=(
               "A fresh random value from the caller, 32 to 128 hexadecimal digits; the "
               "answer then carries proof."))] = None) -> HealthOut:
    """Answers without a credential. With a nonce, the answer proves that this service holds
    the data folder's token, without revealing it (service/auth.py, health_proof)."""
    ctx = request.app.state.ctx
    if ctx is None:
        return HealthOut(status="ok", version=__version__, instance="")
    proof = (health_proof(ctx.credentials.token, nonce, ctx.info.instance, ctx.info.port)
             if nonce is not None else None)
    return HealthOut(status="ok", version=__version__, instance=ctx.info.instance, proof=proof)


@router.get("/service", response_model=ServiceOut, responses=errors(validates=False))
def service_status(ctx: Ctx, who: Who) -> ServiceOut:
    info = ctx.info
    return ServiceOut(version=info.version, pid=info.pid, port=info.port, url=info.url,
                      started_at=info.started_at, code_dir=info.code_dir,
                      reconciled=ctx.manager.reconciled,
                      sleep=ctx.inhibitor.status(), notifications=ctx.notifier.status(),
                      storage_problem=ctx.manager.storage_problem,
                      rebuilding_index=ctx.rebuilding_index,
                      unavailable_targets=ctx.manager.unavailable_targets(),
                      default_projects_folder=str(default_projects_folder()),
                      scripts=_script_switches(ctx))


def _script_switches(ctx: ApiContext) -> ScriptSwitchesOut:
    settings = ctx.settings.load()
    return ScriptSwitchesOut(script_jobs=script_jobs_state(settings, ctx.policy),
                             agent_script_approval=agent_approval_state(settings, ctx.policy),
                             policy_problem=ctx.policy_problem)


@router.post("/service/stop", response_model=StopOut, status_code=202,
             responses=errors(403, validates=False))
def service_stop(ctx: Ctx, who: Who) -> StopOut:
    ctx.shutdown()
    return StopOut(stopping=True)


BROWSER_CODE_WITH_ACTOR = ("A request with an actor label cannot sign a browser in, because the "
                           "workbench window is the researcher's own. Run qcw open without an "
                           "actor label (unset QCW_ACTOR).")


@router.post("/auth/browser-code", response_model=BrowserCodeOut,
             responses=errors(403, 409, 507))
def browser_code(ctx: Ctx, who: Who,
                 next_path: Annotated[str, Query(alias="next", max_length=2048,
                                                 pattern=r"^/([^/\\].*)?$")] = "/",
                 ) -> BrowserCodeOut:
    """Write a one-time sign-in page for the browser and return its path. 403 for a request
    with an actor label, because a browser session is the researcher's own: an agent that
    holds the token never signs a browser in. A session keeps the actor label of the session
    that asked for its code (SessionGrant), so a label is never lost on the way."""
    if who.actor is not None:
        raise HTTPException(403, BROWSER_CODE_WITH_ACTOR)
    try:
        code = ctx.credentials.issue_code(issued_by_actor=who.session_issued_by_actor)
    except TooManyCodes as error:
        raise HTTPException(409, str(error)) from None
    try:
        return BrowserCodeOut(path=str(ctx.sign_in_files.write(code, next_path)))
    except UnsafeTokenFile as error:  # the sign-in folder is loose or not the user's own
        raise HTTPException(409, str(error)) from None


# Projects -----------------------------------------------------------------------------------

@router.get("/projects", response_model=list[ProjectOut], responses=errors(validates=False))
def list_projects(ctx: Ctx, who: Who) -> list[ProjectOut]:
    return [project_out(p, ctx.storage) for p in ctx.storage.projects()]


@router.post("/projects", response_model=ProjectOut, status_code=201,
             responses=errors(403, 409, 413, 507))
def create_project(body: ProjectIn, ctx: Ctx, who: Who) -> ProjectOut:
    if body.path is not None:
        path = _absolute(body.path, "project folder")
    else:
        root = ctx.settings.load().projects_root
        base = _absolute(root, "projects root") if root else default_projects_root()
        path = base / _slug(body.name)
    try:
        info = ctx.storage.create_project(body.name, path, route=who.route, actor=who.actor)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise StorageFull(f"the disk that holds {path} is full ({exc.strerror}); free some "
                              "space and create the project again") from exc
        raise InputError(f"the project folder {path} cannot be created: "
                         f"{exc.strerror or exc}") from exc
    out = project_out(info, ctx.storage)
    ctx.bus.publish("project", out.model_dump(mode="json"))
    return out


@router.post("/projects/register", response_model=ProjectOut,
             responses=errors(403, 404, 409, 413, 507))
def register_project(body: RegisterIn, ctx: Ctx, who: Who) -> ProjectOut:
    path = _absolute(body.path, "project folder")
    try:
        info = ctx.storage.register_project(path)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise StorageFull(f"the disk that holds the workbench's data folder is full "
                              f"({exc.strerror}); free some space and register again") from exc
        raise InputError(f"the project folder {path} cannot be read: "
                         f"{exc.strerror or exc}") from exc
    except ValidationError as exc:
        raise InputError(f"{path} holds a project.json that is not a valid project record "
                         f"({exc.error_count()} errors)") from exc
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="project-register",
                  data={"project_id": info.record.project_id, "path": str(info.path)})
    out = project_out(info, ctx.storage)
    ctx.bus.publish("project", out.model_dump(mode="json"))
    return out


@router.get("/projects/{project}", response_model=ProjectOut,
            responses=errors(404, validates=False))
def show_project(project: str, ctx: Ctx, who: Who) -> ProjectOut:
    return project_out(ctx.storage.find_project(project), ctx.storage)


@router.patch("/projects/{project}", response_model=ProjectOut,
              responses=errors(403, 404, 409, 413, 507))
def rename_project(project: str, body: ProjectPatch, ctx: Ctx, who: Who) -> ProjectOut:
    """Rename a project. The name is written to the project's record and to the index; the
    project's folder keeps its name. 409 when another project has the name, in any letter
    case, and 404 when the project's folder cannot be found."""
    before = ctx.storage.find_project(project)
    try:
        info = ctx.storage.rename_project(before.record.project_id, body.name)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise StorageFull(f"the disk that holds {before.path} is full ({exc.strerror}); free "
                              "some space and rename the project again") from exc
        raise InputError(f"the project's record in {before.path} cannot be written: "
                         f"{exc.strerror or exc}") from exc
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="project-rename",
                  data={"project_id": info.record.project_id, "from": before.record.name,
                        "to": info.record.name})
    out = project_out(info, ctx.storage)
    ctx.bus.publish("project", out.model_dump(mode="json"))
    return out


# Jobs ---------------------------------------------------------------------------------------

@router.post("/submissions", response_model=SubmissionOut, status_code=201,
             responses=errors(403, 404, 409, 413, 507))
def submit(body: SubmissionIn, ctx: Ctx, who: Who) -> SubmissionOut:
    project = ctx.storage.find_project(body.project)
    # Without a base folder, the input's xyz_file entries are matched only against the files
    # sent with it: the service never opens a file that a caller names.
    job = parse_job_input(body.input_toml, Path("the job input"), files=body.files,
                          script_files=body.script_files)
    if job.script is not None:
        return _submit_script(ctx, who, body, project.record.project_id, job)
    if job.qmmm is not None:
        return _submit_qmmm(ctx, who, body, project.record.project_id, job)
    if job.periodic is not None:
        jobs, plan = periodic_plan(job, body.device)
        default_name = eos = elastic = None
        if plan is not None:
            crystal = jobs[0].structure.name.rsplit(",", 1)[0]
        if isinstance(plan, EquationOfStatePlan):
            default_name = f"{crystal} equation of state"
            eos = EquationOfStateInfo(settings=plan.settings, members=tuple(
                VolumeMember(job_id="", volume_fraction=f) for f in plan.fractions))
        elif isinstance(plan, ElasticConstantsPlan):
            default_name = f"{crystal} elastic constants"
            elastic = ElasticConstantsInfo(
                settings=plan.settings, symmetry=plan.symmetry, members=tuple(
                    StrainMember(job_id="", component=c, strain=e) for c, e in plan.strains))
        elif (magnetism := jobs[0].resolved.magnetism) is not None and magnetism.order is not None:
            crystal = jobs[0].structure.name.removesuffix(f", {magnetism.order}")
            default_name = f"{crystal} magnetic orders"
        elif jobs[0].role is not None:
            slab = jobs[0].structure.name.removesuffix(" with adsorbate")
            default_name = f"{slab} adsorption"
        return _submit(ctx, who, project_id=project.record.project_id, calculation=None,
                       molecules=[None] * len(jobs), target=body.target,
                       not_before=body.not_before, after=body.after, priority=body.priority,
                       set_name=body.set_name or default_name, periodic=jobs,
                       equation_of_state=eos, elastic_constants=elastic,
                       names=[p.structure.name or p.structure.reduced_formula for p in jobs])
    if job.prepare is not None:
        data = prepare_payload(job)
        record = PrepareJob(request=job.prepare,
                            structure=QmmmFile.of(job.prepare.structure, data))
        name = job.prepare.structure.rsplit(".", 1)[0]
        return _submit(ctx, who, project_id=project.record.project_id, calculation=None,
                       molecules=[None], target=body.target, not_before=body.not_before,
                       after=body.after, priority=body.priority, set_name=body.set_name,
                       names=[f"prepare {name}"], script_inputs={job.prepare.structure: data},
                       prepare_jobs=[record])
    if body.script_files:
        raise InputError("script_files are sent only with a job input that has a [script], "
                         "[qmmm], [prepare] or [periodic] table, and this one has [calculation]")
    refuse_roles(job)
    request = job.calculation
    if body.device is not None:
        request = request.model_copy(update={"device": body.device})
    calculation = resolve(request)
    molecules = build_molecules(job)
    method = calculation.value("method")
    problems = []
    for molecule in molecules:
        try:
            if METHODS[method].basis_fixed:
                check_method_basis_covers(method, molecule.elements)
            else:
                check_basis_covers(calculation.value("basis"), molecule.elements)
            if calculation.scan is not None:
                check_scan_atoms(molecule, calculation.scan)
            if calculation.nmr is not None:
                check_nmr_basis_covers(calculation.nmr, molecule.elements)
        except SettingError as exc:
            problems.append(f"molecule {molecule.name!r}: {exc}")
    if problems:
        raise SettingError("; ".join(problems))
    return _submit(ctx, who, project_id=project.record.project_id, calculation=calculation,
                   molecules=molecules, target=body.target, not_before=body.not_before,
                   after=body.after, priority=body.priority, set_name=body.set_name,
                   edits=[m.edit_history() for m in job.molecules])


def _submit_script(ctx: ApiContext, who: Caller, body: SubmissionIn, project_id: str,
                   job: JobInput) -> SubmissionOut:
    """Submit the [script] table of a job input: the script and its inputs from the body's
    script_files, one job per molecule, or one job without a molecule when it names none."""
    request = job.script
    if body.device is not None:
        if body.device not in ("cpu", "gpu"):
            raise InputError(f"a script job runs on cpu or gpu, so the device {body.device} "
                             "does not apply to it")
        request = request.model_copy(update={"device": body.device})
    text, inputs = script_payload(job)
    script = resolve_script(request, text, inputs)
    molecules: list[Molecule | None] = list(build_molecules(job)) or [None]
    return _submit(ctx, who, project_id=project_id, calculation=None, molecules=molecules,
                   target=body.target, not_before=body.not_before, after=body.after,
                   priority=body.priority, set_name=body.set_name,
                   edits=[m.edit_history() for m in job.molecules], script=script,
                   script_inputs=inputs)


def _submit_qmmm(ctx: ApiContext, who: Caller, body: SubmissionIn, project_id: str,
                 job: JobInput) -> SubmissionOut:
    """Submit the [qmmm] table of a job input: one QM/MM job per setup, all on the one system
    (and topology) that the body's script_files carry, each setup checked as the job would
    check it (core/qmmm_job.py)."""
    request = QmmmRequest.model_validate(job.qmmm.model_dump(
        exclude={"setup", "system", "topology"}))
    if body.device is not None:
        request = request.model_copy(update={"device": body.device})
    setups, system_data, topology = qmmm_payload(job)
    jobs, files, calculation = [], {}, None
    for name, setup in setups:
        resolved, record, _, files = prepare_qmmm_job(system_data, setup, request, topology,
                                                      source=name)
        calculation = resolved.calculation
        jobs.append(record)
    names = [name.removesuffix(".json").removesuffix(".qmmm") for name, _ in setups]
    return _submit(ctx, who, project_id=project_id, calculation=calculation,
                   molecules=[None] * len(jobs), target=body.target,
                   not_before=body.not_before, after=body.after, priority=body.priority,
                   set_name=body.set_name, names=names, script_inputs=files, qmmm_jobs=jobs)


@router.post("/qmmm/check", response_model=QmmmCheckOut, responses=errors(403))
def qmmm_check(body: QmmmCheckIn, ctx: Ctx, who: Who) -> QmmmCheckOut:
    """Check a QM/MM setup on its protein system as a QM/MM job would, so the 3D editor can show
    every problem while the researcher selects. The request changes nothing."""
    radius = (body.movable_radius_angstrom if body.movable_radius_angstrom is not None
              else QMMM_DEFAULTS["movable_radius_angstrom"].value)
    problems = check_setup(body.system, body.setup, movable_radius=radius)
    in_range = all(0 <= i < len(body.system.atoms) for i in body.setup.quantum_atoms)
    quantum = set(body.setup.quantum_atoms)
    return QmmmCheckOut(
        problems=problems,
        metal_note=metal_note(body.system, body.setup),
        open_shell_note=open_shell_metal_note(body.system, body.setup),
        boundary_bonds=[(q, m) for q, m, _ in boundary_bonds(body.system, quantum)]
        if in_range else [],
        movable_atoms=movable_atoms(body.system, body.setup, radius) if in_range else [])


@router.get("/jobs", response_model=JobPage, responses=errors(404))
def list_jobs(ctx: Ctx, who: Who,
              project: Annotated[str | None, Query(max_length=MAX_NAME_CHARS)] = None,
              state: Annotated[list[JobState] | None, Query()] = None,
              set_id: Annotated[str | None, Query(max_length=MAX_ID_CHARS,
                                                  pattern=ID_PATTERN)] = None,
              target: Annotated[str | None, Query(max_length=MAX_TARGET_NAME_CHARS)] = None,
              limit: Annotated[int, Query(ge=1, le=1000)] = 200,
              offset: Annotated[int, Query(ge=0)] = 0,
              order: Annotated[Literal["newest", "queue"], Query(description=(
                  "newest (the default): by created_at, latest first; jobs submitted together "
                  "(the same created_at) in the order the submission listed them; then by "
                  "job_id. queue: the order in which the scheduler takes queued jobs: higher "
                  "priority first, then lower position, then earlier created_at, then "
                  "job_id."))] = "newest",
              q: Annotated[str | None, Query(min_length=1, max_length=MAX_NAME_CHARS,
                                             description=(
                  "Only jobs whose name, molecule name, molecular formula, script name or job "
                  "ID contains this text, ignoring case. % and _ match themselves."))] = None,
              job_id: Annotated[list[Id] | None, Query(max_length=MAX_JOB_ID_FILTER,
                                                       description=(
                  "Only these jobs; repeat the parameter for each, at most 100. A command that "
                  "waits on many jobs reads them this way, a batch at a time."))] = None,
              ) -> JobPage:
    """One page of the jobs that match the filters, in the order that order names. total
    counts every matching job, across all pages."""
    project_id = ctx.storage.find_project(project).record.project_id if project else None
    filters = {"project_id": project_id, "states": state, "set_id": set_id, "target": target,
               "q": q, "job_ids": job_id}
    if order == "queue":
        views = ctx.manager.queue_views(**filters, limit=limit, offset=offset)
    else:
        views = ctx.manager.views(**filters, limit=limit, offset=offset, newest_first=True)
    return JobPage(items=job_outs(views, ctx.storage), total=ctx.storage.job_count(**filters),
                   limit=limit, offset=offset)


@router.get("/jobs/{job_id}", response_model=JobOut, responses=errors(404, validates=False))
def show_job(job_id: str, ctx: Ctx, who: Who) -> JobOut:
    return _job(ctx, job_id)


@router.get("/jobs/{job_id}/result", response_model=AnyResultOut,
            responses=errors(404, 409, validates=False))
def job_result(job_id: str, ctx: Ctx, who: Who
               ) -> (ResultOut | ScriptResultOut | QmmmResultOut | PreparationResultOut
                     | PeriodicResultOut):
    """A finished job's result, by its kind. A calculation's result (kind calculation) comes
    with its summary, and its provenance carries the molecule's history in the 3D editor from
    the job's record (provenance.edit), which the result file does not hold. A script job's
    result (kind script) carries the trust label "Computed by your script". A QM/MM job's result
    has kind qmmm, and a crystal's or slab's has kind periodic, with its labels. 409 before the
    job has finished."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    notes = [u.note for u in spec.unvalidated_notes()]
    if spec.prepare is not None:
        prepared = _read_finished(ctx, job_id, read_job_result)
        if not isinstance(prepared, PreparationResult):
            raise InvalidOperation(f"the result file of job {job_id} is not a preparation result")
        return PreparationResultOut(job_id=job_id, unvalidated_notes=notes, result=prepared)
    if spec.periodic is not None:
        periodic = finished_periodic_result(ctx, job_id)
        done = periodic.status == "completed"
        return PeriodicResultOut(
            job_id=job_id, unvalidated_notes=notes, labels=periodic_labels(periodic),
            methods_paragraph=periodic_methods_paragraph(periodic) if done else None,
            citations=[dataclasses.asdict(c) for c in periodic_citations(periodic)]
            if done else [], result=periodic)
    if spec.qmmm is not None:
        qmmm_result = _read_finished(ctx, job_id, read_job_result)
        if not isinstance(qmmm_result, QmmmResult):
            raise InvalidOperation(f"the result file of job {job_id} is not a QM/MM result, and "
                                   "the job ran QM/MM")
        notes = list(dict.fromkeys([*notes, *qmmm_result.warnings]))
        return QmmmResultOut(job_id=job_id, unvalidated_notes=notes, result=qmmm_result)
    if spec.script is not None:
        script_result = finished_script_result(ctx, job_id)
        return ScriptResultOut(job_id=job_id, unvalidated_notes=result_notes(notes,
                                                                              script_result),
                               stand_in=is_stub(script_result), result=script_result)
    from .nmr import nmr_display  # api/nmr.py imports this module

    result = finished_result(ctx, job_id)
    notes = result_notes(notes, result)
    return ResultOut(job_id=job_id,
                     summary=result_summary(result, uv_vis_display(ctx, job_id), notes,
                                            nmr_display=nmr_display(ctx, result)),
                     script_refusal=script_refusal(spec.name, spec.molecule, result),
                     result=result)


@router.get("/jobs/{job_id}/system", response_model=ProteinSystem,
            responses=errors(404, 409, validates=False))
def job_system(job_id: str, ctx: Ctx, who: Who) -> ProteinSystem:
    """The protein system a finished job made: the prepared system of a preparation job, or a
    QM/MM job's system with its movable atoms at their final coordinates. 409 for other jobs, a
    job that has not finished, or a failed one."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    if spec.prepare is None and spec.qmmm is None:
        raise InvalidOperation(f"job {job_id} is not a preparation or QM/MM job, so it has no "
                               "protein system")
    result = _read_finished(ctx, job_id, read_job_result)
    if result.status != "completed":
        raise InvalidOperation(f"job {job_id} failed, so it has no system")
    folder = ctx.storage.bundle_dir(job_id)
    if spec.prepare is not None:
        return ProteinSystem.model_validate_json(
            (folder / OUTPUT_DIR / "system.json").read_bytes())
    return final_system(ProteinSystem.model_validate_json(
        ctx.storage.script_inputs(job_id)["system.json"]), result)


def uv_vis_display(ctx: ApiContext, job_id: str) -> UvVisDisplay:
    """The broadening width and shift saved with the job, or the defaults when none are saved.
    A record that cannot be read gives the defaults, which the methods paragraph and every export
    then state, and the service log says why, so the result can still be read."""
    try:
        saved = UvVisAnnotationStore(ctx.storage.job_path(job_id)).load()
    except CorruptRecord as exc:
        log.warning("job %s uses the default UV-Vis broadening, because its saved UV-Vis data "
                    "cannot be read: %s", job_id, exc)
        return UvVisDisplay()
    return saved.display if saved is not None else UvVisDisplay()


def with_job_record(ctx: ApiContext, job_id: str, result: Result) -> Result:
    """The result as the service serves and exports it: the result file's content, with the
    molecule's history in the 3D editor from the job's record added to its provenance. The
    engine never writes that history, and the result file is not rewritten."""
    edit = ctx.storage.spec(job_id).edit
    if edit is None:
        return result
    return result.model_copy(update={"provenance": result.provenance.model_copy(
        update={"edit": edit})})


def finished_result(ctx: ApiContext, job_id: str) -> Result:
    """The result of a finished job, as with_job_record serves it; 404 for an unknown job, 409
    when it has not finished or its result file cannot be read."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    if spec.script is not None:
        raise InvalidOperation(f"job {job_id} ran the script {spec.script.name}, and this route "
                               "serves only the result of a calculation")
    return with_job_record(ctx, job_id, _read_finished(ctx, job_id, read_result))


def finished_periodic_result(ctx: ApiContext, job_id: str) -> PeriodicResult:
    """The result of a finished periodic job; 404 for an unknown job, 409 for another kind of
    job, a job that has not finished, or a result file that cannot be read."""
    if ctx.storage.spec(_checked_id(job_id, "job")).periodic is None:
        raise InvalidOperation(f"job {job_id} is not a periodic job, so it has no crystal")
    result = _read_finished(ctx, job_id, read_job_result)
    if not isinstance(result, PeriodicResult):
        raise InvalidOperation(f"the result file of job {job_id} is not a periodic result")
    return result


def finished_script_result(ctx: ApiContext, job_id: str) -> ScriptResult:
    """The result of a finished script job; 404 for an unknown job, 409 for a calculation, a
    job that has not finished, or a result file that cannot be read."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    if spec.script is None:
        raise InvalidOperation(f"job {job_id} ran a calculation, and this route serves only "
                               "the result of a script job")
    result = _read_finished(ctx, job_id, read_job_result)
    if not isinstance(result, ScriptResult):
        raise InvalidOperation(f"the result file of job {job_id} holds a calculation's result, "
                               "and the job ran a script")
    return result


def _read_finished(ctx: ApiContext, job_id: str, read: Any) -> Any:
    """The result file of a finished job, read with `read`; 409 when the job has not finished
    or the file cannot be read."""
    status = ctx.storage.status(job_id)
    if status.state != JobState.FINISHED:
        raise InvalidOperation(f"job {job_id} has no result (it is {status.state})")
    path = ctx.storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE
    try:
        return read(path)
    except (OSError, ValueError) as exc:  # removed or edited after the job settled
        raise InvalidOperation(f"the result file of job {job_id} cannot be read ({path}: "
                               f"{type(exc).__name__}: {exc})") from exc


@router.post("/jobs/{job_id}/cancel", response_model=JobOut,
             responses=errors(403, 404, 409, 507, validates=False))
def cancel_job(job_id: str, ctx: Ctx, who: Who) -> JobOut:
    view = ctx.manager.cancel(_checked_id(job_id, "job"), route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/priority", response_model=JobOut,
             responses=errors(403, 404, 409, 413, 507))
def set_priority(job_id: str, body: PriorityIn, ctx: Ctx, who: Who) -> JobOut:
    view = ctx.manager.set_priority(_checked_id(job_id, "job"), body.priority,
                                    route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/move", response_model=JobOut,
             responses=errors(403, 404, 409, 413, 507))
def move_job(job_id: str, body: MoveIn, ctx: Ctx, who: Who) -> JobOut:
    if sum(x is not None for x in (body.before, body.after, body.to)) != 1:
        raise InputError("give exactly one of before, after or to")
    view = ctx.manager.move(_checked_id(job_id, "job"), before=body.before, after=body.after,
                            to=body.to, route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/reschedule", response_model=JobOut,
             responses=errors(403, 404, 409, 413, 507))
def reschedule_job(job_id: str, body: RescheduleIn, ctx: Ctx, who: Who) -> JobOut:
    view = ctx.manager.reschedule(_checked_id(job_id, "job"), _aware(body.not_before),
                                  route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/rerun", response_model=SubmissionOut, status_code=201,
             responses=errors(403, 404, 409, 413, 507))
def rerun_job(job_id: str, body: RerunIn, ctx: Ctx, who: Who) -> SubmissionOut:
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    if spec.script is not None:
        # The same script and inputs, under the script rules that hold now: an agent's re-run
        # waits for approval, and none is accepted while script jobs are switched off.
        try:
            inputs = ctx.storage.script_inputs(job_id)
        except ValueError as exc:
            raise InvalidOperation(f"job {job_id} cannot run again: {exc}") from exc
        return _submit(ctx, who, project_id=spec.project_id, calculation=None,
                       molecules=[spec.molecule], names=[spec.name],
                       target=body.target or spec.target, rerun_of=job_id, edits=[spec.edit],
                       script=spec.script, script_inputs=inputs)
    if spec.qmmm is not None or spec.prepare is not None:
        # The same setup, system and topology, or the same structure, from the job folder.
        try:
            inputs = ctx.storage.script_inputs(job_id)
        except ValueError as exc:
            raise InvalidOperation(f"job {job_id} cannot run again: {exc}") from exc
        return _submit(ctx, who, project_id=spec.project_id, calculation=spec.calculation,
                       molecules=[None], names=[spec.name], target=body.target or spec.target,
                       rerun_of=job_id, script_inputs=inputs,
                       qmmm_jobs=[spec.qmmm] if spec.qmmm else (),
                       prepare_jobs=[spec.prepare] if spec.prepare else ())
    if spec.periodic is not None:
        return _submit(ctx, who, project_id=spec.project_id, calculation=None,
                       molecules=[None], names=[spec.name], target=body.target or spec.target,
                       rerun_of=job_id, periodic=[spec.periodic])
    molecule = spec.molecule.model_copy(update={"name": spec.name})
    return _submit(ctx, who, project_id=spec.project_id, calculation=spec.calculation,
                   molecules=[molecule], target=body.target or spec.target, rerun_of=job_id,
                   edits=[spec.edit])


@router.get("/jobs/{job_id}/job-script", response_model=JobScriptOut,
            responses=errors(404, validates=False))
def remote_job_script(job_id: str, ctx: Ctx, who: Who) -> JobScriptOut:
    """The batch script (Slurm) or launch script (SSH workstation) the workbench wrote for a
    remote job, as it was sent. 404 for a job that has not been sent to a remote target, and
    for a job sent before the workbench kept its script."""
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    path = ctx.storage.bundle_dir(spec.job_id) / JOB_SCRIPT
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise NotFound(f"job {job_id} has no job script; only jobs sent to an SSH or Slurm "
                       "target have one") from None
    return JobScriptOut(job_id=spec.job_id, text=text)


# Job sets -----------------------------------------------------------------------------------

@router.get("/sets", response_model=SetPage, responses=errors(404))
def list_sets(ctx: Ctx, who: Who,
              project: Annotated[str, Query(min_length=1, max_length=MAX_NAME_CHARS)],
              limit: Annotated[int, Query(ge=1, le=200)] = 50,
              offset: Annotated[int, Query(ge=0)] = 0) -> SetPage:
    """One page of the project's job sets, newest first: by created_at, latest first, then by
    set_id in descending order. Each set lists its jobs in the order of their submission.
    total counts every set of the project."""
    project_id = ctx.storage.find_project(project).record.project_id
    records = ctx.storage.sets(project_id, newest_first=True, limit=limit, offset=offset)
    paths = ctx.storage.project_paths()
    names = ctx.storage.project_names()
    return SetPage(items=[_set_out(ctx, r, paths, names) for r in records],
                   total=ctx.storage.set_count(project_id), limit=limit, offset=offset)


@router.get("/sets/{set_id}", response_model=SetOut, responses=errors(404, validates=False))
def show_set(set_id: str, ctx: Ctx, who: Who) -> SetOut:
    """A job set with its jobs in the order of their submission."""
    return _set(ctx, set_id)


@router.post("/sets/{set_id}/cancel", response_model=SetOut,
             responses=errors(403, 404, 409, 507, validates=False))
def cancel_set(set_id: str, ctx: Ctx, who: Who) -> SetOut:
    ctx.manager.cancel_set(_checked_id(set_id, "job set"), route=who.route, actor=who.actor)
    return _set(ctx, set_id)


@router.post("/sets/{set_id}/reschedule", response_model=SetOut,
             responses=errors(403, 404, 409, 413, 507))
def reschedule_set(set_id: str, body: RescheduleIn, ctx: Ctx, who: Who) -> SetOut:
    ctx.manager.reschedule_set(_checked_id(set_id, "job set"), _aware(body.not_before),
                               route=who.route, actor=who.actor)
    return _set(ctx, set_id)


# Targets and settings -----------------------------------------------------------------------

@router.get("/targets", response_model=list[TargetOut], responses=errors(validates=False))
def list_targets(ctx: Ctx, who: Who) -> list[TargetOut]:
    """Every target as last known, answered at once. A target whose last check is older than
    30 seconds is checked again on the scheduler's next pass (checking is true until then), and
    a "target" event on GET /events carries the new state."""
    ctx.manager.request_probe()
    return [_target_out(ctx, name) for name in sorted(ctx.manager.targets)]


@router.patch("/targets/{name}", response_model=TargetOut,
              responses=errors(403, 404, 413, 507))
def patch_target(name: str, body: TargetPatch, ctx: Ctx, who: Who) -> TargetOut:
    """Change a target's settings. For an SSH or Slurm target, engine and remote (its whole
    remote settings) can change too; the kind cannot. A change of the host, user, key or
    automation host closes the target's connections, and jobs keep running there."""
    if "remote" in body.model_fields_set:
        _refuse_actor(who, "change a target's remote settings")
    changes = body.model_dump(exclude_unset=True, exclude={"clear"})
    # One change at a time: targets.json is read, changed and saved under the lock, so two
    # concurrent changes never lose one of them.
    with ctx.targets_lock:
        current = _target_config(ctx, name)
        try:
            config = TargetConfig.model_validate(
                {**current.model_dump(), **changes, **dict.fromkeys(body.clear)})
        except ValidationError as exc:
            raise _invalid(exc) from exc
        if config.remote is not None and ctx.remote is None:
            raise EngineUnavailable("remote targets are not available in this service")
        saved = _store_target(ctx, config)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name,
                        **body.model_dump(mode="json", exclude_unset=True, exclude={"clear"}),
                        "clear": list(body.clear), "saved": saved})
    return _target_out(ctx, name)


@router.post("/targets", response_model=TargetOut, status_code=201,
             responses=errors(403, 409, 413, 507))
def create_target(body: TargetConfig, ctx: Ctx, who: Who) -> TargetOut:
    """Add a compute target and save it to targets.json. A new Slurm target is also added to
    the approval limits' targets_requiring_approval: spec section 4 names cluster jobs as a
    reason for approval, and adding a target only tightens the limits, so any credential may
    do it. 503 when the service has no remote services for an SSH or Slurm target."""
    if body.kind in ("ssh", "slurm") and ctx.remote is None:
        raise EngineUnavailable("remote targets are not available in this service")
    with ctx.targets_lock:
        add_target(ctx, who, body)
    return _target_out(ctx, body.name)


def add_target(ctx: ApiContext, who: Caller, body: TargetConfig, *, keep_login: bool = False
               ) -> None:
    """Add a target to the manager, targets.json and, for a Slurm target, the approval limits,
    and record it. keep_login: the hub holds an open login of this name from a cluster setup
    (api/cluster_setups.py), which the target takes over and a failure leaves open. The
    caller holds ctx.targets_lock."""
    if body.name in ctx.manager.targets:
        raise InvalidOperation(f"a target named {body.name!r} already exists")
    if ctx.remote is not None and ctx.remote.setups is not None and (
            body.name in ctx.remote.setups):
        # The name's login belongs to the setup, so only accepting the setup hands it over.
        raise InvalidOperation(f"a cluster named {body.name!r} is being set up; accept or "
                               "cancel that setup first")
    if body.remote is not None and not keep_login:
        # A folder left by an earlier target of this name (its removal could not delete
        # it) holds that target's key and image records; the new target starts clean.
        _remove_target_data(ctx, body.name, strict=True)
    executor = build_executor(body, ctx.settings.load().engine_image,
                              hub=ctx.remote.hub if ctx.remote else None,
                              bundle_dir_of=ctx.storage.bundle_dir)
    # The target, its line in targets.json and, for a Slurm target, its place in the
    # approval limits are added together: a failure of any step undoes the others.
    existed = ctx.home.targets.exists()
    previous = load_targets(ctx.home.targets)
    added = False
    try:
        save_targets(ctx.home.targets, {**previous, body.name: body})
        ctx.manager.add_target(body, executor)
        added = True
        if body.kind == "slurm":
            limits = ctx.settings.load().approval
            if body.name not in limits.targets_requiring_approval:
                ctx.settings.update(approval=limits.model_copy(update={
                    "targets_requiring_approval": (*limits.targets_requiring_approval,
                                                   body.name)}))
    except BaseException:
        if added:
            ctx.manager.remove_target(body.name)
        try:
            if existed:
                save_targets(ctx.home.targets, previous)
            else:
                ctx.home.targets.unlink(missing_ok=True)
        except OSError:
            log.exception("targets.json could not be put back after a failed creation")
        if ctx.remote is not None and body.remote is not None and not keep_login:
            ctx.remote.hub.remove(body.name)
        raise
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": body.name, "created": body.model_dump(mode="json")})


@router.delete("/targets/{name}", status_code=204,
               responses=errors(403, 404, 409, 507, validates=False))
def delete_target(name: str, ctx: Ctx, who: Who) -> Response:
    """Remove a target. Refused (409) for the local target, for a target with queued or
    running jobs, and while its engine image is uploading or building. Its SSH sessions close,
    and its folder in the data folder (automation key, image records) is deleted, so a target
    created later with the same name starts clean."""
    with ctx.targets_lock:
        config = _target_config(ctx, name)
        if name == "local":
            raise InvalidOperation("the local target cannot be removed")
        if config.remote is not None and ctx.remote is not None:
            state = build_state(ctx.remote.hub, name).state
            if state in ("uploading", "building"):
                raise InvalidOperation(f"the engine image of target {name} is {state}; cancel "
                                       f"the build first with: qcw targets image cancel {name}")
        ctx.manager.remove_target(name)
        saved = load_targets(ctx.home.targets)
        if name in saved:
            save_targets(ctx.home.targets, {n: c for n, c in saved.items() if n != name})
        if ctx.remote is not None:
            ctx.remote.hub.remove(name)
            _remove_target_data(ctx, name)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "removed": True})
    return Response(status_code=204)


def _refuse_actor(who: Caller, what: str) -> None:
    """Refuse a request with an actor label for an operation that sets up or uses the
    researcher's remote access (Plan 3 review, round 2): an agent may run jobs, but it never
    changes how the workbench reaches a cluster."""
    if who.actor is not None:
        raise HTTPException(403, f"A request with an actor label cannot {what}. Do this from "
                                 "the workbench window or the command line without an actor "
                                 "label.")


CONNECT_WITH_ACTOR = ("A request with an actor label cannot start a login, because a login may "
                      "put a password or Duo prompt in front of the researcher. Connect from the "
                      "workbench window or the command line without an actor label.")
CHECK_WITH_ACTOR = ("A request with an actor label cannot check the automation host, because "
                    "the check may ask the researcher in the workbench window to trust the "
                    "host's key. Check it from the workbench window or the command line "
                    "without an actor label.")


@router.post("/targets/{name}/connect", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, validates=False))
def connect_target(name: str, ctx: Ctx, who: Who) -> TargetOut:
    """Open the target's interactive login in the background. Its prompts wait in the
    workbench window (GET /auth/prompts) and as a desktop notification. Refused with 403 for
    a request with an actor label, so an agent never puts a login prompt in front of the
    researcher (controller decision, 2026-11-25)."""
    if who.actor is not None:
        raise HTTPException(403, CONNECT_WITH_ACTOR)
    _, hub = _remote_target(ctx, name)
    hub.connect(name, requested_by=who.route)
    return _target_out(ctx, name)


@router.post("/targets/{name}/disconnect", response_model=TargetOut,
             responses=errors(403, 404, 409, validates=False))
def disconnect_target(name: str, ctx: Ctx, who: Who) -> TargetOut:
    """Close the target's sessions and cancel its waiting prompts. Jobs keep running there."""
    _, hub = _remote_target(ctx, name)
    hub.disconnect(name)
    return _target_out(ctx, name)


@router.get("/auth/prompts", response_model=list[AuthPromptOut],
            responses=browser_errors(validates=False))
def list_prompts(ctx: Ctx, who: Browser) -> list[AuthPromptOut]:
    """The login prompts that wait for the researcher's answer, oldest first. Browser session
    only (spec section 4: login prompts appear only in the workbench window)."""
    if ctx.remote is None:
        return []
    return [_prompt_out(p) for p in ctx.remote.hub.broker.pending()]


PROMPT_GONE = "this login prompt was answered, cancelled or has expired"


@router.post("/auth/prompts/{prompt_id}/answer", status_code=204,
             responses=browser_errors(404, 413))
def answer_prompt(prompt_id: str, body: AuthAnswerIn, ctx: Ctx, who: Browser) -> Response:
    """Answer one login prompt. The answers go straight to the waiting login; they are never
    stored, logged, recorded in the change log or sent back. 422 for the wrong number of
    answers, or a host-key prompt without accept_host_key. Browser session only."""
    broker = ctx.remote.hub.broker if ctx.remote is not None else None
    if broker is None or not is_plain_id(prompt_id):
        raise NotFound(PROMPT_GONE)
    try:
        prompt = broker.get(prompt_id)
        if prompt.kind == "host_key":
            if body.accept_host_key is None or body.responses:
                raise InputError("a host-key prompt is answered with accept_host_key alone")
            broker.answer_host_key(prompt_id, body.accept_host_key)
        else:
            if body.accept_host_key is not None:
                raise InputError("only a host-key prompt takes accept_host_key")
            broker.respond(prompt_id, [r.get_secret_value() for r in body.responses])
    except KeyError:
        raise NotFound(PROMPT_GONE) from None
    except ValueError as exc:  # the broker's message names counts and kinds, never an answer
        raise InputError(str(exc)) from None
    return Response(status_code=204)


@router.post("/auth/prompts/{prompt_id}/cancel", status_code=204,
             responses=browser_errors(404, validates=False))
def cancel_prompt(prompt_id: str, ctx: Ctx, who: Browser) -> Response:
    """Cancel one login prompt, which ends that login. Browser session only."""
    if ctx.remote is None or not is_plain_id(prompt_id):
        raise NotFound(PROMPT_GONE)
    try:
        ctx.remote.hub.broker.cancel(prompt_id, "you cancelled the login in the workbench "
                                                "window")
    except KeyError:
        raise NotFound(PROMPT_GONE) from None
    return Response(status_code=204)


@router.delete("/targets/{name}/host-key", response_model=TargetOut,
               responses=browser_errors(404, 409, 507, validates=False))
def forget_host_key(name: str, ctx: Ctx, who: Browser) -> TargetOut:
    """Remove the trusted host keys of the target's login host and automation host from the
    workbench's known_hosts, so the next login asks again. Browser session only: trusting or
    removing a host key is the researcher's decision."""
    config, hub = _remote_target(ctx, name)
    hub.hostkeys.forget(config.remote.host, config.remote.port)
    if config.remote.automation is not None:
        auto = config.remote.automation
        hub.hostkeys.forget(auto.host, auto.port)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="host_key",
                  data={"name": name, "forgotten": True})
    return _target_out(ctx, name)


@router.post("/targets/{name}/automation/key", response_model=AutomationSetupOut,
             responses=errors(403, 404, 409, 413, 507))
def automation_key(name: str, body: AutomationKeyIn, ctx: Ctx, who: Who) -> AutomationSetupOut:
    """Generate the restricted automation key (or keep the one there is, unless regenerate),
    set the target's automation host, and give the authorized_keys line to install on the
    cluster. 409 for a target that is not a Slurm target, and 403 for a request with an actor
    label. The new settings are checked before any key changes, and a regenerated key replaces
    the old one only once it is written, so a refused request never leaves the target without
    its key."""
    _refuse_actor(who, "create or replace the automation key")
    with ctx.targets_lock:
        config, hub = _remote_target(ctx, name)
        if config.kind != "slurm":
            raise InvalidOperation("only a Slurm target can have an automation host")
        key = hub.target_dir(name) / KEY_NAME
        try:
            automation = AutomationConfig(
                host=body.host, port=body.port, username=body.username,
                identity_file=str(key), source_addresses=tuple(body.source_addresses),
                address_family=body.address_family)
            updated = TargetConfig.model_validate({
                **config.model_dump(),
                "remote": {**config.remote.model_dump(), "automation": automation.model_dump()}})
        except ValidationError as exc:
            raise _invalid(exc) from exc
        if body.regenerate or not key.exists():
            fresh = key.with_name(KEY_NAME + ".new")
            fresh.unlink(missing_ok=True)
            generate_automation_key(fresh)
            os.replace(fresh, key)
        _store_target(ctx, updated)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "automation": automation.model_dump(mode="json"),
                        "regenerated": body.regenerate})
    return _automation_out(ctx, name, guard_installed=False)


@router.post("/targets/{name}/automation/guard", response_model=AutomationSetupOut,
             responses=errors(403, 404, 409, 507, validates=False))
def automation_guard(name: str, ctx: Ctx, who: Who) -> AutomationSetupOut:
    """Install qcw-remote-guard in <remote_root>/bin over the interactive login. 409 without
    an automation host, and 503 while the interactive login is closed."""
    config, hub = _remote_target(ctx, name)
    if config.remote.automation is None:
        raise InvalidOperation(f"target {name} has no automation host; create its key first")
    hub.install_guard(name)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "guard_installed": True})
    return _automation_out(ctx, name, guard_installed=True)


@router.post("/targets/{name}/automation/check", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, validates=False))
def automation_check(name: str, ctx: Ctx, who: Who) -> TargetOut:
    """Check the automation host in the background: trust its key in the workbench window if
    it is new, then log in with the restricted key and run one squeue. Refused with 403 for a
    request with an actor label, because the check may put a host-key prompt in front of the
    researcher."""
    if who.actor is not None:
        raise HTTPException(403, CHECK_WITH_ACTOR)
    config, hub = _remote_target(ctx, name)
    if config.remote.automation is None:
        raise InvalidOperation(f"target {name} has no automation host; create its key first")
    hub.check_automation(name, requested_by=who.route)
    return _target_out(ctx, name)


def _cluster_target(ctx: ApiContext, name: str):
    """A target with runtime cluster and the real engine: 409 for any other target."""
    config, hub = _remote_target(ctx, name)
    if config.remote.runtime != "cluster" or config.engine != "real":
        raise InvalidOperation(f"target {name} does not run the cluster's own software "
                               "(runtime cluster)")
    if ctx.remote.environments is None:
        raise EngineUnavailable("remote targets are not available in this service")
    return config, hub


@router.post("/targets/{name}/environment/check", response_model=TargetOut,
             responses=errors(403, 404, 409, validates=False))
def check_target_environment(name: str, ctx: Ctx, who: Who) -> TargetOut:
    """Check the cluster's Python and PySCF again over the interactive login: the module
    system, the python modules, the site's wheel collection and the target's environment with
    its package versions (remote/environment.py). It waits for the check, which takes a few
    seconds. 503 while the login is closed; 409 for a target without runtime cluster."""
    _refuse_actor(who, "check a target's environment over the researcher's login")
    _cluster_target(ctx, name)
    try:
        facts = ctx.remote.environments.check(name)
    except RuntimeError as exc:
        raise EngineUnavailable(str(exc)) from None
    if facts.home:
        try:
            ensure_runner(ctx.remote.hub, name, facts.home)
        except SubmissionFailed as exc:
            raise EngineUnavailable(str(exc)) from None
    ctx.manager.request_target_check(name)
    return _target_out(ctx, name)


@router.post("/targets/{name}/environment/setup", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, validates=False))
def setup_target_environment(name: str, ctx: Ctx, who: Who) -> TargetOut:
    """Run the proposed setup commands (environment.setup_commands) over the interactive login
    in the background; environment.setup.output grows as they print, and a "target" event
    follows each change. Afterwards the target's modules are the ones the setup loaded, and
    its environment is ~/quachem/env. 409 when a setup of the target is running, when the
    target names its own environment, or when no commands can be proposed; 403 for a request
    with an actor label; 503 while the login is closed."""
    _refuse_actor(who, "install software in the researcher's home folder")
    config, _ = _cluster_target(ctx, name)
    if config.remote.environment is not None:
        raise InvalidOperation(f"target {name} uses its own environment "
                               f"{config.remote.environment}; the workbench sets up only "
                               "~/quachem/env")
    try:
        ctx.remote.environments.start_setup(name)
    except (SetupRunning, ValueError) as exc:
        raise InvalidOperation(str(exc)) from None
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "environment_setup": True})
    return _target_out(ctx, name)


@router.post("/targets/{name}/image", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, 413, 507))
def build_image(name: str, body: ImageBuildIn, ctx: Ctx, who: Who) -> TargetOut:
    """Put the local engine image on the target in the background, over the interactive login
    only: image.state follows the upload and the build. 409 for a local target, a target that
    runs the stub engine, or while a build of its image is uploading or building. Starting
    again after a failed or cancelled build is how a build is retried. 403 for a request with
    an actor label. It holds the targets lock while it starts, as DELETE does, so a build never
    starts on a target that is being removed."""
    _refuse_actor(who, "put an engine image on a target")
    with ctx.targets_lock:
        config, _ = _remote_target(ctx, name)
        if config.engine == "stub":
            raise InvalidOperation(f"target {name} runs the stub engine, which needs no image")
        image = body.image or ctx.settings.load().engine_image
        try:
            ctx.remote.images.start(name, image, variant=body.variant)
        except BuildRunning as exc:
            raise InvalidOperation(str(exc)) from None
        except ValueError as exc:  # the engine_image setting is not a plain reference
            raise InputError(str(exc)) from None
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "image_build": image, "variant": body.variant})
    return _target_out(ctx, name)


@router.post("/targets/{name}/image/cancel", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, 507, validates=False))
def cancel_image_build(name: str, ctx: Ctx, who: Who) -> TargetOut:
    """Cancel the build of the target's engine image: during the upload the upload stops; on
    a cluster the build's Slurm job is cancelled over the interactive login (503 while that
    login is closed); on a workstation, where the build runs detached, the workbench stops
    waiting for it. 409 when no build is uploading or building."""
    _remote_target(ctx, name)
    try:
        ctx.remote.images.cancel(name)
    except BuildNotRunning as exc:
        raise InvalidOperation(str(exc)) from None
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "image_build_cancelled": True})
    return _target_out(ctx, name)


@router.get("/settings", response_model=Settings, responses=errors(validates=False))
def show_settings(ctx: Ctx, who: Who) -> Settings:
    return ctx.settings.load()


@router.patch("/settings", response_model=Settings, responses=errors(403, 413, 507))
def patch_settings(body: SettingsPatch, ctx: Ctx, who: Who) -> Settings:
    changes = {key: getattr(body, key) for key in body.model_fields_set}
    if changes.get("projects_root") is not None:
        _absolute(changes["projects_root"], "projects root")
    try:
        settings = ctx.settings.update(**changes)
    except ValidationError as exc:
        raise _invalid(exc) from exc
    if "engine_image" in changes:  # the next job started on a Docker target uses the new image
        for executor in ctx.manager.executors.values():
            if isinstance(executor, LocalDockerExecutor):
                executor.image = settings.engine_image
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="settings",
                  data=body.model_dump(mode="json", exclude_unset=True))
    return settings


@router.put("/settings/email-password", status_code=204,
            responses=errors(403, 409, 413, 507))
def set_email_password(body: PasswordIn, ctx: Ctx, who: Who) -> Response:
    """Store the SMTP password in the operating system's keyring. It is never written to the
    settings file, the logs or the change log. 409 when email notifications are not set up, 503
    when the system keyring cannot store it, and 507 when the change log cannot be written, in
    which case the keyring keeps the password it held before."""
    email = ctx.settings.load().notifications.email
    if email is None:
        raise InvalidOperation("email notifications are not set up; set them up with "
                               "qcw settings email first")
    # The change is logged after the keyring accepts the password; when the log cannot be
    # written (a full disk is 507), the keyring entry is put back as it was.
    ctx.notifier.store_password(
        email.username, body.password,
        then=lambda: record_change(ctx.home.changes, route=who.route, actor=who.actor,
                                   kind="email-password", data={"username": email.username}))
    return Response(status_code=204)


# Approvals (Plan 2b Task 7) ----------------------------------------------------------------

@router.get("/approvals", response_model=list[JobOut], responses=errors(validates=False))
def list_approvals(ctx: Ctx, who: Who) -> list[JobOut]:
    """The queued jobs that wait for the researcher's approval, newest first: by created_at,
    latest first; jobs submitted together in the order the submission listed them; then by
    job_id. Any credential may list them."""
    views = ctx.manager.views(states=[JobState.QUEUED], newest_first=True)
    # A job with a cancel request cannot be approved (JobManager.approve), so it is not listed.
    return job_outs([v for v in views if v.status.approval == "pending"
                     and not v.status.cancel_requested], ctx.storage)


AGENT_APPROVAL_OFF_REFUSED = (
    "Only the researcher, in the workbench window and without an actor label, can turn off the "
    "approval of scripts that agents submit; run qcw open to open the window. Any credential "
    "can turn it on.")
AGENT_APPROVAL_FORCED = ("The administrator of this computer requires the approval of scripts "
                         "that agents submit, so it cannot be turned off.")


def _check_agent_approval_off(ctx: ApiContext, who: Caller) -> None:
    """Refuse to turn the approval of agent scripts off for any request but the researcher's
    own in the workbench window: 403 for the token, for a request with an actor label and for a
    session signed in through a labelled request, so an agent-labelled request never turns off
    the approval of scripts, and 409 while the policy file
    requires the approval."""
    if (who.scope != "browser" or who.actor is not None
            or who.session_issued_by_actor is not None):
        raise HTTPException(403, AGENT_APPROVAL_OFF_REFUSED)
    if ctx.policy.agent_script_approval:
        raise StateConflict(AGENT_APPROVAL_FORCED, "agent_script_approval_forced_by_policy")


def _set_agent_approval(ctx: ApiContext, who: Caller, enabled: bool) -> None:
    ctx.settings.update(agent_script_approval=enabled)
    record_change(ctx.home.changes, route=who.route, actor=who.actor,
                  kind="agent-script-approval", data={"enabled": enabled})


def _stop_asking(ctx: ApiContext, who: Caller, body: ApproveIn | None):
    """The change an approval makes with stop_asking_for_agent_scripts, checked before the job
    is approved; None without it. The manager runs it under its lock after it finds the job
    waiting, so a refused or failed change approves nothing (JobManager.approve)."""
    if body is None or not body.stop_asking_for_agent_scripts:
        return None
    _check_agent_approval_off(ctx, who)
    return lambda: _set_agent_approval(ctx, who, False)


APPROVE_BODY = Body(description=(
    "Optional. stop_asking_for_agent_scripts true also turns the approval of scripts that agents "
    "submit off."))


@router.post("/approvals/{job_id}/approve", response_model=JobOut,
             responses=browser_errors(404, 409, 507))
def approve_job(job_id: str, ctx: Ctx, who: Browser,
                body: Annotated[ApproveIn | None, APPROVE_BODY] = None) -> JobOut:
    """Approve a job that waits for approval. Browser session only. With
    stop_asking_for_agent_scripts the approval of agent scripts is turned off as well, or the
    request is refused and nothing is approved (403 with an actor label, 409 while the policy
    file requires the approval)."""
    job_id = _checked_id(job_id, "job")
    view = ctx.manager.approve(job_id, route=who.route, actor=who.actor,
                               before=_stop_asking(ctx, who, body))
    return job_out(view, ctx.storage)


@router.post("/approvals/submissions/{submission_id}/approve", response_model=list[JobOut],
             responses=browser_errors(404, 409, 507))
def approve_submission(submission_id: str, ctx: Ctx, who: Browser,
                       body: Annotated[ApproveIn | None, APPROVE_BODY] = None) -> list[JobOut]:
    """Approve every job of one submission that still waits for approval, and return them in
    submission order. 404 when no job of the submission waits. Browser session only.
    stop_asking_for_agent_scripts works as on POST /approvals/{job_id}/approve."""
    submission_id = _checked_id(submission_id, "submission")
    views = ctx.manager.approve_submission(submission_id, route=who.route, actor=who.actor,
                                           before=_stop_asking(ctx, who, body))
    return job_outs(views, ctx.storage)


SCRIPT_JOBS_ON_REFUSED = ("Only the researcher, in the workbench window, can switch script "
                          "jobs on; run qcw open to open the window. Any credential can switch "
                          "them off.")
SCRIPT_JOBS_OFF_BY_POLICY = ("The administrator of this computer switched script jobs off, so "
                             "they cannot be switched on.")


@router.put("/settings/script-jobs", response_model=ScriptSwitchesOut,
            responses=errors(403, 409, 413, 507))
def set_script_jobs(body: EnabledIn, ctx: Ctx, who: Who) -> ScriptSwitchesOut:
    """Switch script jobs on or off. Any credential may switch them off. Only a browser session
    may switch them on (403 otherwise), and not while the administrator's policy file switches
    them off (409, script_jobs_off_by_policy). While they are off, a script submission is
    refused and a queued script job waits; a running one continues."""
    if body.enabled:
        if who.scope != "browser":
            raise HTTPException(403, SCRIPT_JOBS_ON_REFUSED)
        if not ctx.policy.script_jobs:
            raise StateConflict(SCRIPT_JOBS_OFF_BY_POLICY, "script_jobs_off_by_policy")
    ctx.settings.update(script_jobs=body.enabled)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="script-jobs",
                  data={"enabled": body.enabled})
    return _script_switches(ctx)


@router.put("/settings/agent-script-approval", response_model=ScriptSwitchesOut,
            responses=errors(403, 409, 413, 507))
def set_agent_script_approval(body: EnabledIn, ctx: Ctx, who: Who) -> ScriptSwitchesOut:
    """Turn the approval of scripts that agents submit on or off. Any credential may turn it
    on. Only a browser session without an actor label may turn it off (403 otherwise), and not
    while the administrator's policy file requires it (409,
    agent_script_approval_forced_by_policy)."""
    if not body.enabled:
        _check_agent_approval_off(ctx, who)
    _set_agent_approval(ctx, who, body.enabled)
    return _script_switches(ctx)


@router.post("/submissions/{submission_id}/cancel-waiting", response_model=list[JobOut],
             responses=errors(403, 404, 507, validates=False))
def cancel_waiting(submission_id: str, ctx: Ctx, who: Who) -> list[JobOut]:
    """Cancel the jobs of one submission that still wait for the researcher's approval, and
    return them in submission order; an empty list when none waits any more. A job that was
    approved, that is queued after its approval or that runs is left alone. qcw run
    --no-approval-wait uses it. 404 when no job came with the submission."""
    views = ctx.manager.cancel_waiting(_checked_id(submission_id, "submission"),
                                       route=who.route, actor=who.actor)
    return job_outs(views, ctx.storage)


@router.post("/approvals/{job_id}/reject", response_model=JobOut,
             responses=browser_errors(404, 409, 507, validates=False))
def reject_job(job_id: str, ctx: Ctx, who: Browser) -> JobOut:
    """Reject a job that waits for approval, which cancels it. Browser session only."""
    view = ctx.manager.reject(_checked_id(job_id, "job"), route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.put("/settings/approval", response_model=Settings,
             responses=browser_errors(413, 507))
def set_approval_limits(body: ApprovalLimits, ctx: Ctx, who: Browser) -> Settings:
    """Replace the approval limits for command-line submissions. Browser session only."""
    try:
        settings = ctx.settings.update(approval=body)
    except ValidationError as exc:
        raise _invalid(exc) from exc
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="approval-limits",
                  data=body.model_dump(mode="json"))
    return settings


# Index and live updates ---------------------------------------------------------------------

@router.post("/index/rebuild", response_model=RebuildOut,
             responses=errors(403, 507, validates=False))
def rebuild_index(ctx: Ctx, who: Who) -> RebuildOut:
    report = ctx.storage.rebuild_index()
    return RebuildOut(projects=report.projects, jobs=report.jobs, sets=report.sets,
                      problems=list(report.problems))


@router.get("/events", response_class=EventStreamResponse, responses={
    200: {"model": EventMessage,
          "description": "Job and target changes as Server-Sent Events. Each message is "
                         "described by the EventMessage schema."},
    **errors()})
async def events(request: Request, ctx: Ctx, who: Who,
                 last_event_id: Annotated[str | None, Header(max_length=100)] = None,
                 max_events: Annotated[int | None, Query(ge=1)] = None) -> StreamingResponse:
    """Job and target changes as Server-Sent Events: each job event's data is a JobOut, and
    each target event's data is a TargetOut, sent when a target's availability, connection,
    login prompts, polling or engine image changes. A cluster-setup event does the same for a
    cluster that is being set up. Both carry the number of waiting prompts, never their
    text."""
    return EventStreamResponse(
        stream(ctx.bus, last_event_id, is_disconnected=request.is_disconnected,
               max_events=max_events),
        headers={"Cache-Control": "no-store"})


# The application ----------------------------------------------------------------------------

def _validation_text(errors: Sequence[Any]) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'value'}: {e['msg']}"
                     for e in errors)


class BodyLimitMiddleware:
    """Refuse a request body larger than max_bytes with 413, by its Content-Length when it has
    one and by counting the bytes received otherwise. A body found too large while it streams
    is answered with 413 at once; the application then sees a disconnect, and anything it sends
    afterwards is dropped."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    def _refusal(self) -> JSONResponse:
        return JSONResponse({"detail": f"the request body is larger than {self.max_bytes} "
                                       "bytes"}, status_code=413)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        length = dict(scope.get("headers", [])).get(b"content-length")
        if length is not None and (not length.isdigit() or int(length) > self.max_bytes):
            await self._refusal()(scope, receive, send)
            return
        received = 0
        started = refused = False

        async def counting_receive() -> Message:
            nonlocal received, refused
            if refused:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes and not started:
                    refused = True
                    await self._refusal()(scope, receive, send)
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if refused:
                return
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not refused:
                raise


# Each error that the service's layers raise, with its HTTP status (the contract's errors) and,
# for a 503 or 507, the reason that tells its causes apart (ErrorOut.reason).
_STATUS: tuple[tuple[type[Exception], int, str | None], ...] = (
    (NotFound, 404, None), (InvalidOperation, 409, None), (ProjectExists, 409, None),
    (InputError, 422, None), (SettingError, 422, None), (SessionNotFound, 404, None),
    (EditorError, 422, None), (RecordTooLarge, 413, None), (StaleRecord, 409, None),
    (CorruptRecord, 500, None), (PaperTooLarge, 409, None), (NothingToDownload, 409, None),
    (CorruptJobHistory, 500, None), (TargetsFileError, 500, None),
    (SettingsError, 503, "settings_unusable"), (KeyringUnavailable, 503, "keyring_unavailable"),
    (EngineUnavailable, 503, "engine_unavailable"), (StorageFull, 507, "storage_full"),
    (SessionsFull, 503, "editor_sessions_full"))


def _error(detail: str, status: int, reason: str | None = None) -> JSONResponse:
    body = {"detail": detail} if reason is None else {"detail": detail, "reason": reason}
    return JSONResponse(body, status_code=status)


def _add_error_handlers(app: FastAPI) -> None:
    async def not_ready(request, exc):
        return _error(str(exc), 503, "not_ready")
    app.add_exception_handler(ServiceNotReady, not_ready)

    async def invalid_request(request, exc: RequestValidationError):
        return JSONResponse({"detail": _validation_text(exc.errors())}, status_code=422)
    app.add_exception_handler(RequestValidationError, invalid_request)

    for exc_type, status, reason in _STATUS:
        async def handle(request, exc, status=status, reason=reason):
            if status >= 500:
                log.error("%s %s: %s", request.method, request.url.path, exc)
            if isinstance(exc, StateConflict):
                reason = exc.reason
            return _error(str(exc), status, reason)
        app.add_exception_handler(exc_type, handle)

    # A file the service reads or writes failed: a full disk is 507, anything else is the
    # service's own failure (500), with the file named. Handlers catch the OSErrors that a
    # caller's request causes, such as a project folder that cannot be created, and answer
    # them as the request's error first.
    async def file_failed(request, exc: OSError):
        where = f" {exc.filename}" if exc.filename else ""
        if exc.errno == errno.ENOSPC:
            return _error(f"the disk that holds{where} is full ({exc.strerror}); free some "
                          "space and try again", 507, "storage_full")
        log.exception("%s %s failed", request.method, request.url.path)
        return JSONResponse({"detail": f"the service could not read or write{where}: "
                                       f"{exc.strerror or exc}"}, status_code=500)
    app.add_exception_handler(OSError, file_failed)

    # Any other failure, including a model the service could not build from what it stored,
    # is the service's own (500), never the caller's.
    async def failed(request, exc: Exception):
        log.error("%s %s failed", request.method, request.url.path, exc_info=exc)
        return JSONResponse({"detail": f"the service failed while handling this request "
                                       f"({type(exc).__name__}: {exc}); see the service log"},
                            status_code=500)
    app.add_exception_handler(Exception, failed)


def publish_jobs(ctx: ApiContext) -> None:
    """Send every job and target change, and each new progress reading, to the event bus. The
    job manager calls its listeners after it releases its lock, from the thread that made the
    change."""
    ctx.manager.job_listeners.append(
        lambda view: ctx.bus.publish("job", job_out(view, ctx.storage).model_dump(mode="json")))
    def publish_target(name: str) -> None:
        if name in ctx.manager.targets:  # a removed target has nothing to show
            ctx.bus.publish("target", _target_out(ctx, name).model_dump(mode="json"))
    ctx.manager.target_listeners.append(publish_target)
    def publish_progress(view) -> None:
        progress = view_progress(view)
        if progress is not None:
            ctx.bus.publish("progress", ProgressData(job_id=view.spec.job_id,
                                                     progress=progress).model_dump(mode="json"))
    ctx.manager.progress_listeners.append(publish_progress)


class TargetEvents:
    """Publishes an "event: target" message whenever a remote target's connection, prompts,
    polling or engine image changes, and "event: cluster-setup" for a cluster that is being set
    up, and sends a desktop notification when a new login prompt
    appears.

    The hub and the prompt broker call notify() from the SSH loop thread, often while a session
    holds its state, and the image provisioner calls it from its build thread. notify() only
    puts the target's name on a queue and returns: building the TargetOut reads the job manager,
    whose lock a scheduler pass may hold while it waits on that same loop thread, so the work
    runs on this class's own thread (review of Plan 3 Tasks 7 to 9, 2026-11-25). The thread
    starts with the first notification."""

    def __init__(self, ctx: ApiContext):
        self.ctx = ctx
        self._queue: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._alerted: set[str] = set()
        self._thread = threading.Thread(target=self._run, daemon=True, name="qcw-targets")
        self._start_lock = threading.Lock()
        self._stopped = False

    def notify(self, name: str) -> None:
        if self._stopped:
            return
        self._queue.put(name)
        if self._thread.ident is None:
            with self._start_lock:
                if self._thread.ident is None and not self._stopped:
                    self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        with self._start_lock:
            self._stopped = True
            started = self._thread.ident is not None
        if started:
            self._queue.put(None)
            self._thread.join(timeout)

    def _run(self) -> None:
        while (name := self._queue.get()) is not None:
            pending = {name}
            while True:  # one message per target for a burst of notifications
                try:
                    more = self._queue.get_nowait()
                except queue.Empty:
                    break
                if more is None:
                    self._publish(pending)
                    return
                pending.add(more)
            self._publish(pending)

    def _publish(self, names: set[str]) -> None:
        for name in sorted(names):
            try:
                remote = self.ctx.remote
                if name in self.ctx.manager.targets:
                    self.ctx.bus.publish("target", _target_out(self.ctx, name).model_dump(
                        mode="json"))
                elif remote is not None and remote.setups is not None and name in remote.setups:
                    from .cluster_setups import setup_out  # that module imports this one

                    self.ctx.bus.publish("cluster-setup", setup_out(self.ctx, name).model_dump(
                        mode="json"))
                else:
                    continue
                self._alert(name)
            except Exception:
                log.exception("the change of target %s could not be published", name)

    def _alert(self, name: str) -> None:
        remote = self.ctx.remote
        if remote is None:
            return
        prompts = remote.hub.broker.pending(name)
        new = [p for p in prompts if p.prompt_id not in self._alerted]
        # Forget prompts that no longer wait, so the set stays small.
        waiting = {p.prompt_id for p in remote.hub.broker.pending()}
        self._alerted &= waiting
        alert = getattr(self.ctx.notifier, "alert", None)
        if not new or alert is None:
            return
        self._alerted.update(p.prompt_id for p in new)
        host = remote.hub.config(name).remote.host
        # The notification names the target and its host, never the prompt's text.
        alert(f"Login needed for {name}",
              f"The workbench window asks for your answer to log in to {host}.")


def check_environment_after_login(ctx: ApiContext, name: str) -> None:
    """After a login to a target with runtime "cluster", check its environment and copy the
    runner there, in a thread of their own (the hub calls its listeners from its loop)."""
    config = ctx.manager.targets.get(name)
    if (config is None or config.remote is None or config.remote.runtime != "cluster"
            or config.engine != "real"):
        return

    def check() -> None:
        try:
            facts = ctx.remote.environments.check(name)
            if facts.home:
                ensure_runner(ctx.remote.hub, name, facts.home)
        except Exception as exc:  # the target's environment state shows the last check
            log.warning("the environment of target %s could not be checked: %s", name, exc)
        ctx.manager.request_target_check(name)

    threading.Thread(target=check, daemon=True, name=f"qcw-env-check-{name}").start()


def start_target_events(ctx: ApiContext) -> TargetEvents:
    """Publish the target events of ctx's remote services (see TargetEvents)."""
    events = TargetEvents(ctx)
    if ctx.remote is not None:
        ctx.remote.hub.listeners.append(events.notify)
        ctx.remote.hub.connected_listeners.append(ctx.manager.request_target_check)
        if ctx.remote.environments is not None:
            ctx.remote.hub.connected_listeners.append(
                lambda name: check_environment_after_login(ctx, name))
        ctx.remote.images.listeners.append(events.notify)
    ctx.target_events = events
    return events


def _event_stream_contract(document: dict[str, Any]) -> None:
    """FastAPI lists every response of a streaming route under the stream's media type. The
    event stream's 200 is text/event-stream described by EventMessage; its errors are JSON."""
    responses = document["paths"]["/api/v1/events"]["get"]["responses"]
    for code, response in responses.items():
        schema = response["content"].pop(EventStreamResponse.media_type)["schema"]
        if code == "200":
            response["content"][EventStreamResponse.media_type] = {
                "schema": {"$ref": schema["$ref"]}}
        else:
            response["content"]["application/json"] = {"schema": schema}


def _api_routes(routes) -> Iterator[APIRoute]:
    """Every APIRoute, including those of included routers."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        included = getattr(route, "original_router", None)
        if included is not None:
            yield from _api_routes(included.routes)


def _drop_unreachable_validation(app: FastAPI, document: dict[str, Any]) -> None:
    """FastAPI declares 422 for every route with a parameter, including the optional actor
    and session headers, which never fail validation. A route declared with
    errors(validates=False) has no input that can be refused, so its 422 is removed."""
    for route in _api_routes(app.routes):
        if 422 not in route.responses:
            for method in route.methods:
                operation = document["paths"].get(route.path_format, {}).get(method.lower())
                if operation is not None:
                    operation["responses"].pop("422", None)
    # Their schemas go too once no route refers to them: every declared 422 is ErrorOut.
    if '"#/components/schemas/HTTPValidationError"' not in str(document["paths"]).replace(
            "'", '"'):
        for name in ("HTTPValidationError", "ValidationError"):
            document.get("components", {}).get("schemas", {}).pop(name, None)


def _published_openapi(app: FastAPI) -> None:
    build = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            document = build()
            _event_stream_contract(document)
            _drop_unreachable_validation(app, document)
        return app.openapi_schema

    app.openapi = openapi


def create_app(ctx: ApiContext | None) -> FastAPI:
    """The API application. With ctx=None it serves only to build the OpenAPI document, and
    every route except /health answers 503."""
    app = FastAPI(title="Quachem Workbench local API", version=__version__,
                  description=DESCRIPTION, openapi_url="/api/v1/openapi.json", docs_url=None,
                  redoc_url=None,
                  # Each operation's ID is its handler's name, which generated clients use.
                  generate_unique_id_function=lambda route: route.name)
    app.state.ctx = ctx
    app.add_middleware(BodyLimitMiddleware, max_bytes=MAX_BODY_BYTES)
    if ctx is not None:
        # Added last, so it runs first: a request with another Host or Origin is refused
        # before its body is read.
        app.add_middleware(LocalOnlyMiddleware, port=ctx.info.port)
    _add_error_handlers(app)
    from .editor import router as editor_router  # imported here: api/editor.py imports this

    app.include_router(router)
    app.include_router(editor_router)
    app.include_router(pages_router)
    from .admin import add_handlers as add_admin_handlers
    from .admin import router as admin_router
    from .cluster_setups import router as cluster_setups_router
    from .molecules import add_handlers as add_molecule_handlers
    from .molecules import router as molecules_router
    from .nmr import router as nmr_router
    from .periodic import router as periodic_router
    from .reactions import router as reactions_router
    from .results import router as results_router
    from .scripts import router as scripts_router
    from .sets import router as sets_router
    from .ts import router as ts_router

    add_molecule_handlers(app)
    add_admin_handlers(app)
    app.include_router(molecules_router)
    app.include_router(sets_router)
    app.include_router(results_router)
    app.include_router(ts_router)
    app.include_router(cluster_setups_router)
    app.include_router(reactions_router)
    app.include_router(nmr_router)
    app.include_router(periodic_router)
    app.include_router(scripts_router)
    app.include_router(admin_router)
    app.include_router(webapp_router)
    _published_openapi(app)
    return app
