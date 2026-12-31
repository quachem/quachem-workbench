"""Routes for setting up a cluster from its address (docs/decisions.md, "Setting up a cluster
from its address"): start a setup and its login, read what the workbench found and proposes, try
the short test job, and accept the settings as a new target.

A request with an actor label can read a setup, its proposal and its test script. Every route
that uses the researcher's login or ends the setup refuses it."""

from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import ValidationError

from ..core.errors import InputError
from ..executors.base import EngineUnavailable
from ..jobs.manager import InvalidOperation
from ..jobs.targets import TargetConfig
from ..remote.cluster_setup import (
    CHECK_LIST,
    ClusterSetupService,
    ScriptChanged,
    SetupBusy,
    SetupTest,
)
from ..remote.proposal import DEFAULT_CPUS, ChoiceNeeded, ClusterSettings, Proposal
from ..service.audit import record_change
from ..storage.base import NotFound
from .app import (
    CONNECT_WITH_ACTOR,
    Ctx,
    Who,
    _connection_out,
    _invalid,
    _refuse_actor,
    _remove_target_data,
    _target_out,
    add_target,
    check_environment_after_login,
    errors,
)
from .context import ApiContext
from .models import (
    ClusterSetupIn,
    ClusterSetupOut,
    ClusterTestIn,
    ClusterTestOut,
    ClusterTestScriptOut,
    SettingAlternativeOut,
    SettingOptionOut,
    SettingOut,
    SetupCheckOut,
    SetupProposalOut,
    TargetOut,
)

router = APIRouter(prefix="/api/v1")


def _service(ctx: ApiContext) -> ClusterSetupService:
    if ctx.remote is None or ctx.remote.setups is None:
        raise EngineUnavailable("remote targets are not available in this service")
    return ctx.remote.setups


def _known(ctx: ApiContext, name: str) -> ClusterSetupService:
    service = _service(ctx)
    if name not in service:
        raise NotFound(f"there is no cluster setup named {name!r}")
    return service


def _proposal_out(proposal: Proposal) -> SetupProposalOut:
    return SetupProposalOut(
        settings=[SettingOut(key=s.key, label=s.label, value=s.value, reason=s.reason,
                             needs_choice=s.needs_choice,
                             options=[SettingOptionOut(value=o.value, label=o.label,
                                                       also=dict(o.also)) for o in s.options])
                  for s in proposal.settings],
        missing=list(proposal.missing), notes=list(proposal.notes))


def _test_out(test: SetupTest, next_check_at) -> ClusterTestOut:
    other = test.alternative
    return ClusterTestOut(
        state=test.state, message=test.message, slurm_id=test.slurm_id,
        slurm_message=test.slurm_message,
        alternative=None if other is None else SettingAlternativeOut(
            text=other.text, changes=dict(other.changes)),
        findings=list(test.findings), missing=list(test.missing),
        submitted_at=test.submitted_at, next_check_at=next_check_at)


def setup_out(ctx: ApiContext, name: str) -> ClusterSetupOut:
    service = _known(ctx, name)
    shot = service.snapshot(name)
    checks = []
    for key, label, optional in CHECK_LIST:
        result = shot.checks.get(key)
        if shot.running and shot.current == key:
            state = "running"
        else:
            state = result.state if result is not None else "waiting"
        done = result is not None and state != "running"
        checks.append(SetupCheckOut(id=key, label=label, optional=optional, state=state,
                                    source=result.source if done else None,
                                    reason=result.reason if done else ""))
    ready = shot.checked_at is not None and not shot.running
    remote = shot.config.remote
    return ClusterSetupOut(
        name=name, host=remote.host, portal_url=remote.portal_url, port=remote.port,
        username=remote.username,
        connection=_connection_out(ctx, shot.config), checking=shot.running,
        checked_at=shot.checked_at, checks=checks,
        proposal=_proposal_out(service.proposal(name)) if ready else None,
        test=_test_out(shot.test, shot.next_test_check),
        report=service.report(name) if ready else None)


@router.get("/cluster-setups", response_model=list[ClusterSetupOut],
            responses=errors(validates=False))
def list_cluster_setups(ctx: Ctx, who: Who) -> list[ClusterSetupOut]:
    """The clusters that are being set up. They are kept in memory until they are accepted or
    cancelled, or the service stops."""
    if ctx.remote is None or ctx.remote.setups is None:
        return []
    return [setup_out(ctx, name) for name in ctx.remote.setups.names()]


@router.post("/cluster-setups", response_model=ClusterSetupOut, status_code=201,
             responses=errors(403, 409, 413))
def start_cluster_setup(body: ClusterSetupIn, ctx: Ctx, who: Who) -> ClusterSetupOut:
    """Start to set up a Slurm cluster from its address, and open its login in the background.
    The login's prompts wait in the workbench window (GET /auth/prompts). After the sign-in the
    workbench runs read-only commands on the login node and proposes settings. A setup takes no
    jobs. 409 when a target or another setup has the name."""
    if who.actor is not None:
        raise HTTPException(403, CONNECT_WITH_ACTOR)
    service = _service(ctx)
    # The folder and the CPUs are replaced by what the researcher accepts; nothing uses them
    # before.
    login = body.model_dump(exclude={"name"})
    if body.portal_url is not None:
        login |= {"connection": "portal", "host": urlsplit(body.portal_url).hostname}
    try:
        config = TargetConfig.model_validate({
            "name": body.name, "kind": "slurm", "cpus_per_job": DEFAULT_CPUS,
            "remote": {**login, "runtime": "cluster",
                       "remote_root": f"/home/{body.username}/qcw", "slurm": {}}})
    except ValidationError as exc:
        raise _invalid(exc) from exc
    with ctx.targets_lock:
        if body.name in ctx.manager.targets:
            raise InvalidOperation(f"a target named {body.name!r} already exists")
        if body.name in service:
            raise InvalidOperation(f"a cluster named {body.name!r} is already being set up")
        _remove_target_data(ctx, body.name, strict=True)
        service.create(config)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="cluster_setup",
                  data={"name": body.name, "started": body.model_dump(mode="json")})
    ctx.remote.hub.connect(body.name, requested_by=who.route)
    return setup_out(ctx, body.name)


@router.get("/cluster-setups/{name}", response_model=ClusterSetupOut,
            responses=errors(404, validates=False))
def show_cluster_setup(name: str, ctx: Ctx, who: Who) -> ClusterSetupOut:
    """A cluster setup: its login, its checks, the proposed settings and the test job."""
    return setup_out(ctx, name)


@router.delete("/cluster-setups/{name}", status_code=204,
               responses=errors(403, 404, 507, validates=False))
def cancel_cluster_setup(name: str, ctx: Ctx, who: Who) -> Response:
    """End a cluster setup and close its login. A test job that Slurm holds ends by itself."""
    _refuse_actor(who, "cancel a cluster setup")
    with ctx.targets_lock:
        _known(ctx, name).remove(name)
        _remove_target_data(ctx, name)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="cluster_setup",
                  data={"name": name, "cancelled": True})
    return Response(status_code=204)


@router.post("/cluster-setups/{name}/connect", response_model=ClusterSetupOut, status_code=202,
             responses=errors(403, 404, validates=False))
def connect_cluster_setup(name: str, ctx: Ctx, who: Who) -> ClusterSetupOut:
    """Open the setup's login again, for example after a refused password. The checks run again
    when it opens."""
    if who.actor is not None:
        raise HTTPException(403, CONNECT_WITH_ACTOR)
    _known(ctx, name)
    ctx.remote.hub.connect(name, requested_by=who.route)
    return setup_out(ctx, name)


@router.post("/cluster-setups/{name}/check", response_model=ClusterSetupOut, status_code=202,
             responses=errors(403, 404, 409, validates=False))
def check_cluster_setup(name: str, ctx: Ctx, who: Who) -> ClusterSetupOut:
    """Run the read-only checks again over the login, in the background. 409 while they run,
    and 503 while the login is closed."""
    _refuse_actor(who, "run commands over the researcher's login")
    try:
        _known(ctx, name).start_checks(name)
    except SetupBusy as exc:
        raise InvalidOperation(str(exc)) from None
    return setup_out(ctx, name)


@router.post("/cluster-setups/{name}/proposal", response_model=SetupProposalOut,
             responses=errors(403, 404, 409, 413))
def propose_cluster_settings(name: str, body: ClusterSettings, ctx: Ctx, who: Who
                             ) -> SetupProposalOut:
    """The proposal when some settings are chosen: the time limit, size and GPUs follow the
    chosen account and partition. It changes nothing and sends nothing to the cluster."""
    service = _known(ctx, name)
    _checked(service, name)
    return _proposal_out(service.proposal(name, body))


def _checked(service: ClusterSetupService, name: str) -> None:
    shot = service.snapshot(name)
    if shot.checked_at is None or shot.running:
        raise InvalidOperation(f"the workbench has not finished looking at {name}")


def _choices(call):
    """call(), with a setting that needs a choice as the request's error (422)."""
    try:
        return call()
    except ChoiceNeeded as exc:
        raise InputError(str(exc)) from None


@router.post("/cluster-setups/{name}/test-script", response_model=ClusterTestScriptOut,
             responses=errors(403, 404, 409, 413))
def cluster_test_script(name: str, body: ClusterSettings, ctx: Ctx, who: Who
                        ) -> ClusterTestScriptOut:
    """The short test job's script for these settings. It submits nothing. 422 while a setting
    needs a choice."""
    service = _known(ctx, name)
    _checked(service, name)
    preview = _choices(lambda: service.preview(name, body))
    return ClusterTestScriptOut(script=preview.script, sha256=preview.sha256,
                                folder=preview.folder)


@router.post("/cluster-setups/{name}/test", response_model=ClusterSetupOut, status_code=202,
             responses=errors(403, 404, 409, 413))
def submit_cluster_test(name: str, body: ClusterTestIn, ctx: Ctx, who: Who) -> ClusterSetupOut:
    """Submit the short test job that was shown. script_sha256 is the sha256 of the script from
    test-script; 409 when these settings give another script, and while a test job is under
    way. Slurm's refusal is in test, with the next settings to try."""
    _refuse_actor(who, "submit a cluster's test job")
    service = _known(ctx, name)
    _checked(service, name)
    try:
        _choices(lambda: service.start_test(name, body.settings, body.script_sha256))
    except (SetupBusy, ScriptChanged) as exc:
        raise InvalidOperation(str(exc)) from None
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="cluster_setup",
                  data={"name": name, "test_job": service.snapshot(name).test.slurm_id,
                        "script_sha256": body.script_sha256})
    return setup_out(ctx, name)


@router.post("/cluster-setups/{name}/accept", response_model=TargetOut, status_code=201,
             responses=errors(403, 404, 409, 413, 507))
def accept_cluster_setup(name: str, body: ClusterSettings, ctx: Ctx, who: Who) -> TargetOut:
    """Make the setup a Slurm target with the proposed settings and the changes in the body. The
    login stays open for the target. 422 while a setting needs a choice."""
    _refuse_actor(who, "add a cluster from its setup")
    with ctx.targets_lock:
        service = _known(ctx, name)
        _checked(service, name)
        config = _choices(lambda: service.target_config(name, body))
        setup = service.get(name)
        service.release(name)
        try:
            add_target(ctx, who, config, keep_login=True)
        except BaseException:
            if name not in ctx.manager.targets:
                service.restore(setup)
            raise
    check_environment_after_login(ctx, name)
    return _target_out(ctx, name)
