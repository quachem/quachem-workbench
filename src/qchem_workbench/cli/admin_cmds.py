"""qcw targets, settings, approvals, index, open, guide and schemas."""

import json
import os
import time
import webbrowser
from importlib import resources
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import typer

from .. import DEFAULT_IMAGE
from ..jobs.targets import DEFAULT_MEM_PER_JOB, DELAYED_HANDOVER_CAVEATS
from ..service.settings import ALL_NOTICES
from . import common
from .common import (
    EXIT_ENGINE,
    EXIT_INPUT,
    EXIT_SERVICE,
    EXIT_SETUP,
    EXIT_TIMEOUT,
    ActorOption,
    JsonOption,
    api,
    emit,
    fail,
)
from .discover_cmds import discover_app
from .documents import document, json_schemas, write_schemas

targets_app = typer.Typer(no_args_is_help=True, help="Show and change compute targets.")
settings_app = typer.Typer(no_args_is_help=True, help="Show and change settings. Approval limits "
                           "change only in the workbench window (qcw open).")
approvals_app = typer.Typer(no_args_is_help=True, help="List jobs that wait for approval; only "
                            "the workbench window approves them.")
index_app = typer.Typer(no_args_is_help=True, help="The search index.")


# The words `qcw targets show` prints for an image state whose API value is not a plain word.
IMAGE_STATE_WORDS = {"stand_in": "stand-in"}

def target_state(t: dict) -> str:
    """Whether a target can be reached, as the service last learned it. The service answers at
    once from its last check, so the state can be unknown (never checked yet) and a new check
    can be under way."""
    if t["available"] is None:
        state = "not checked yet"
    elif t["available"]:
        state = "reachable"
    else:
        state = f"cannot be reached: {t['unavailable_reason']}"
    if t["checked_at"]:
        state += f" (checked {t['checked_at']})"
    if t["checking"]:
        state += "; checking now"
    return state


def _print_target(t: dict) -> None:
    c = t["config"]
    windows = ", ".join(c["run_windows"]) or "any time"
    cpus = f"{c['cpus_per_job']} CPU threads per job" if c["cpus_per_job"] else "CPUs shared"
    slurm = ((c.get("remote") or {}).get("slurm") or {})
    if c["gpu_devices"] is not None:
        gpus = ", ".join(c["gpu_devices"])
    elif slurm and not slurm.get("gpus_per_job"):
        gpus = "none"  # a Slurm job asks for no GPU, so a job on this target runs on CPUs
    else:
        gpus = "every GPU"
    if c.get("jobs_per_gpu", 1) > 1:
        gpus += f", {c['jobs_per_gpu']} jobs per GPU"
    typer.echo(f"{t['name']} ({c['kind']}): {target_state(t)}")
    gpu_memory = (f"{c['gpu_memory_gb']:g} GB of GPU memory per job"
                  if c.get("gpu_memory_gb") else "GPU memory per job by default")
    typer.echo(f"  {t['running']} running, {t['queued']} queued; at most {c['max_concurrent']} "
               f"at once; {cpus}; GPUs: {gpus}; {gpu_memory}; starts {windows}; holds new jobs "
               f"below {c['min_free_disk_mb']} MB free")
    connection = t.get("connection")
    if connection:
        # The prompts themselves appear only in the workbench window (spec section 4); the
        # command line shows how many wait.
        typer.echo(f"  {connection['summary'].replace('_', ' ')}: {connection['message']}")
        waiting = connection["waiting_prompts"]
        if waiting:
            noun = "1 login prompt waits" if waiting == 1 else f"{waiting} login prompts wait"
            typer.echo(f"  {noun} for your answer in the workbench window (qcw open)")
        if connection["last_checked_at"]:
            typer.echo(f"  jobs last checked {connection['last_checked_at']}")
        if connection["last_error"]:
            typer.echo(f"  last error: {connection['last_error']}")
        check = connection.get("automation_check")
        if check:
            host = ((c.get("remote") or {}).get("automation") or {}).get("host", "")
            if check["finished_at"] is None:
                outcome = f"under way since {check['started_at']}"
            elif check["ok"]:
                outcome = f"the automation host {host} answered ({check['finished_at']})"
            else:
                outcome = f"the automation host {host} did not answer: {check['error']}"
            typer.echo(f"  last check of the automation host: {outcome}")
    # A target that runs the cluster's own software needs no engine image.
    environment = t.get("environment")
    if t.get("image") and not environment:
        state = IMAGE_STATE_WORDS.get(t["image"]["state"], t["image"]["state"])
        typer.echo(f"  engine image {state}: {t['image']['message']}")
        facts = (connection or {}).get("facts") or {}
        if facts.get("arch") or t["image"].get("variant"):
            variant = t["image"].get("variant") or "chosen once the target is checked"
            typer.echo(f"  architecture {facts.get('arch') or 'not checked yet'}; image "
                       f"variant {variant}")
        if t["image"].get("variant_note"):
            typer.echo(f"  {t['image']['variant_note']}")
    if environment:
        typer.echo(f"  cluster software: {environment['message']}")
        for limit in environment.get("limits", []):
            typer.echo(f"  limit: {limit}")
        if environment["state"] == "not_set_up":
            typer.echo(f"  set it up with: qcw targets setup-env {t['name']}")
    if slurm and not slurm.get("mem_per_job"):
        typer.echo(f"  warning: jobs ask Slurm for no memory, so each gets the cluster's "
                   f"default, which can be as little as 500 MB. Set it with: qcw targets set "
                   f"{t['name']} --mem {DEFAULT_MEM_PER_JOB}")
    guard = t.get("automation_guard")
    if guard:
        typer.echo(f"  automation guard version {guard['installed_version']} is outdated "
                   f"(version {guard['required_version']} needed): {guard['message']}")


@targets_app.command("list", help="List compute targets with their last known state. The list "
                     "comes back at once: a target not checked yet is shown as such, and one "
                     "being checked says so. Example: qcw targets list --json")
def list_targets(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    targets = api(as_json, lambda: client.get("/targets"))
    emit(document("qcw.targets.v1", targets=targets), as_json,
         lambda: [_print_target(t) for t in targets])


@targets_app.command("show", help="Show one compute target. Example: qcw targets show local")
def show_target(name: Annotated[str, typer.Argument(help="Target name")],
                as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    targets = api(as_json, lambda: client.get("/targets"))
    target = next((t for t in targets if t["name"] == name), None)
    if target is None:
        names = ", ".join(t["name"] for t in targets)
        fail(f"there is no compute target named {name!r}; the targets are {names}",
             EXIT_INPUT, as_json)
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


@targets_app.command("set", help="Change a compute target. Example: qcw targets set local "
                     "--max-concurrent 2 --window \"mon-fri 20:00-07:00\"")
def set_target(
    name: Annotated[str, typer.Argument(help="Target name")],
    max_concurrent: Annotated[int | None, typer.Option(help="Jobs at once")] = None,
    cpus_per_job: Annotated[int | None, typer.Option(help="CPU threads per job")] = None,
    all_cpus: Annotated[bool, typer.Option("--all-cpus", help="Share every CPU among the jobs "
                                                              "(the default)")] = False,
    gpu_devices: Annotated[str | None, typer.Option(help="GPU indices to use, for example "
                                                         "0,1")] = None,
    all_gpus: Annotated[bool, typer.Option("--all-gpus", help="Use every GPU (the default)")
                        ] = False,
    jobs_per_gpu: Annotated[int | None, typer.Option(help="GPU jobs that share one GPU at "
                                                          "once (1, the default, gives each "
                                                          "its own)")] = None,
    gpu_memory: Annotated[float | None, typer.Option(
        "--gpu-memory", help="GPU memory each GPU job may use, in GB, for example 4. The "
                             "default leaves room for the desktop on the local target")] = None,
    default_gpu_memory: Annotated[bool, typer.Option(
        "--default-gpu-memory", help="Return to the default GPU memory per job")] = False,
    window: Annotated[list[str] | None, typer.Option("--window", help="A run window such as "
                      "'mon-fri 20:00-07:00'; repeat for several")] = None,
    no_windows: Annotated[bool, typer.Option("--no-windows", help="Allow starts at any time")
                          ] = False,
    min_free_disk_mb: Annotated[int | None, typer.Option(help="Hold new jobs below this much "
                                                              "free disk")] = None,
    engine: Annotated[str | None, typer.Option(help="For a remote target: real, or stub for "
                                                    "the stand-in engine")] = None,
    mem: Annotated[str | None, typer.Option("--mem", help="For a Slurm target: sbatch --mem, "
                                            "the memory each job asks for, for example 16G")
                   ] = None,
    no_mem: Annotated[bool, typer.Option("--no-mem", help="For a Slurm target: ask for no "
                                         "memory, so each job gets the cluster's default")
                      ] = False,
    remote_file: Annotated[Path | None, typer.Option(
        "--remote-file", help="A JSON file with the whole remote settings of an SSH or Slurm "
                              "target, as qcw targets show --json prints them under "
                              "config.remote")] = None,
    runtime: Annotated[str | None, typer.Option(
        "--runtime", help="For a remote target: cluster (the host's own Python and PySCF), "
                          "apptainer, enroot (Slurm) or docker (SSH workstation)")] = None,
    module: Annotated[list[str] | None, typer.Option(
        "--module", help="For a remote target: a module to load before each job, replacing "
                         "the list; repeat for several")] = None,
    no_modules: Annotated[bool, typer.Option("--no-modules", help="Load no modules")] = False,
    environment: Annotated[str | None, typer.Option(
        "--environment", help="With runtime cluster: your own venv or conda environment, an "
                              "absolute path on the host")] = None,
    managed_environment: Annotated[bool, typer.Option(
        "--managed-environment", help="With runtime cluster: use ~/quachem/env, which qcw "
                                      "targets setup-env makes")] = False,
    environment_kind: Annotated[str | None, typer.Option(
        "--environment-kind", help="venv or conda, the kind of --environment")] = None,
    setup: Annotated[str | None, typer.Option(
        "--setup", help="With runtime cluster: where Python and PySCF come from. module loads "
                        "the module that the cluster's operators installed for every user. "
                        "The others say how qcw targets setup-env makes ~/quachem/env: "
                        "cluster uses the cluster's python module and packages; uv installs "
                        "uv, its own Python and the engine image's locked packages from the "
                        "internet")] = None,
    engine_module: Annotated[str | None, typer.Option(
        "--engine-module", help="With --setup module: the module's name; default: the newest "
                                "quachem-engine module that the last check found")] = None,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    if setup not in (None, "cluster", "uv", "module"):
        fail("--setup is cluster, uv or module", EXIT_INPUT, as_json)
    if engine_module is not None and setup != "module":
        fail("--engine-module goes with --setup module", EXIT_INPUT, as_json)
    if module and no_modules:
        fail("give --module or --no-modules, not both", EXIT_INPUT, as_json)
    if environment is not None and managed_environment:
        fail("give --environment or --managed-environment, not both", EXIT_INPUT, as_json)
    if environment_kind not in (None, "venv", "conda"):
        fail("--environment-kind is venv or conda", EXIT_INPUT, as_json)
    remote_changes: dict = {}
    if runtime is not None:
        remote_changes["runtime"] = runtime
    if module or no_modules:
        remote_changes["modules"] = module or []
    if environment is not None or managed_environment:
        remote_changes["environment"] = environment
    if environment_kind is not None:
        remote_changes["environment_kind"] = environment_kind
    if setup is not None:
        remote_changes["setup"] = setup
    if engine_module is not None:
        remote_changes["engine_module"] = engine_module
    if cpus_per_job is not None and all_cpus:
        fail("give --cpus-per-job or --all-cpus, not both", EXIT_INPUT, as_json)
    if gpu_devices is not None and all_gpus:
        fail("give --gpu-devices or --all-gpus, not both", EXIT_INPUT, as_json)
    if gpu_memory is not None and default_gpu_memory:
        fail("give --gpu-memory or --default-gpu-memory, not both", EXIT_INPUT, as_json)
    if window and no_windows:
        fail("give --window or --no-windows, not both", EXIT_INPUT, as_json)
    if mem is not None and no_mem:
        fail("give --mem or --no-mem, not both", EXIT_INPUT, as_json)
    if (mem is not None or no_mem or remote_changes) and remote_file is not None:
        fail("give --remote-file alone, or the remote options (--mem, --runtime, --module, "
             "--environment, --setup), not both", EXIT_INPUT, as_json)
    body: dict = {"clear": []}
    if max_concurrent is not None:
        body["max_concurrent"] = max_concurrent
    if cpus_per_job is not None:
        body["cpus_per_job"] = cpus_per_job
    if all_cpus:
        body["clear"].append("cpus_per_job")
    if gpu_devices is not None:
        body["gpu_devices"] = [d.strip() for d in gpu_devices.split(",") if d.strip()]
    if all_gpus:
        body["clear"].append("gpu_devices")
    if jobs_per_gpu is not None:
        body["jobs_per_gpu"] = jobs_per_gpu
    if gpu_memory is not None:
        body["gpu_memory_gb"] = gpu_memory
    if default_gpu_memory:
        body["clear"].append("gpu_memory_gb")
    if window:
        body["run_windows"] = window
    if no_windows:
        body["run_windows"] = []
    if min_free_disk_mb is not None:
        body["min_free_disk_mb"] = min_free_disk_mb
    if engine is not None:
        if engine not in ("real", "stub"):
            fail("--engine is real or stub", EXIT_INPUT, as_json)
        body["engine"] = engine
    if remote_file is not None:
        try:
            body["remote"] = json.loads(remote_file.read_text(encoding="utf-8"))
        except OSError as exc:
            fail(f"the remote settings file {remote_file} cannot be read: "
                 f"{exc.strerror or exc}", EXIT_INPUT, as_json)
        except ValueError as exc:
            fail(f"the remote settings file {remote_file} is not a JSON document ({exc})",
                 EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    if mem is not None or no_mem:
        body["remote"] = _remote_with_mem(client, name, None if no_mem else mem, as_json)
    if remote_changes:
        remote = body.get("remote") or _remote_of(client, name, as_json)
        if setup == "module" and engine_module is None:
            remote_changes["engine_module"] = _newest_engine_module(client, name, as_json)
        body["remote"] = {**remote, **remote_changes}
    if body == {"clear": []}:
        fail("give at least one setting to change; qcw targets set --help lists them",
             EXIT_INPUT, as_json)
    target = api(as_json, lambda: client.patch(f"/targets/{quote(name, safe='')}", body))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


def _newest_engine_module(client, name: str, as_json: bool) -> str:
    """The newest quachem-engine module the target's last check found."""
    environment = _find(client, name, as_json).get("environment") or {}
    found = environment.get("engine_modules")
    if not found:
        fail(f"the last check of {name} found no quachem-engine module; check again with qcw "
             f"targets check-env {name}, or name the module with --engine-module", EXIT_INPUT,
             as_json)
    return found[-1]


def _remote_of(client, name: str, as_json: bool) -> dict:
    """The target's current remote settings; only an SSH or Slurm target has them."""
    targets = api(as_json, lambda: client.get("/targets"))
    target = next((t for t in targets if t["name"] == name), None)
    remote = (target or {}).get("config", {}).get("remote")
    if not remote:
        fail(f"the remote options are for an SSH or Slurm target, and {name!r} is not one",
             EXIT_INPUT, as_json)
    return remote


def _remote_with_mem(client, name: str, mem: str | None, as_json: bool) -> dict:
    """The target's remote settings with mem_per_job changed; only a Slurm target has it."""
    targets = api(as_json, lambda: client.get("/targets"))
    target = next((t for t in targets if t["name"] == name), None)
    remote = (target or {}).get("config", {}).get("remote") or {}
    if not remote.get("slurm"):
        fail(f"--mem and --no-mem are for a Slurm target, and {name!r} is not one",
             EXIT_INPUT, as_json)
    return {**remote, "slurm": {**remote["slurm"], "mem_per_job": mem}}


def _print_settings(s: dict) -> None:
    n = s["notifications"]
    typer.echo(f"engine image: {s['engine_image']}")
    typer.echo(f"projects root: {s['projects_root'] or 'the default (~/qchem-workbench)'}")
    typer.echo(f"service port: {s['port'] or 'chosen at the first start'}")
    typer.echo(f"starts automatically: {s['start_mode']}")
    typer.echo("molecule name lookup (sends the typed name to PubChem): "
               f"{'on' if s['name_lookup'] else 'off'}")
    typer.echo(f"desktop notifications: {'on' if n['desktop'] else 'off'}")
    email = n["email"]
    typer.echo("email notifications: " + (
        f"to {email['to_address']} through {email['smtp_host']}:{email['smtp_port']}"
        if email else "off"))
    typer.echo(f"notified events: {', '.join(n['kinds']) or 'none'}")
    limits = ", ".join(f"{k} {', '.join(v) if isinstance(v, list) else v}"
                       for k, v in s["approval"].items() if v not in (None, []))
    typer.echo(f"approval limits for command-line submissions: {limits or 'none'} "
               "(changed in the workbench window)")
    typer.echo(f"script jobs: {'on' if s.get('script_jobs', True) else 'off'} (switched on only "
               "in the workbench window)")
    typer.echo("scripts that agents submit wait for approval: "
               f"{'yes' if s.get('agent_script_approval', True) else 'no'} (turned off only in "
               "the workbench window; the administrator's policy file can require it)")


@settings_app.command("show", help="Show the settings. Example: qcw settings show --json")
def show_settings(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    settings = api(as_json, lambda: client.get("/settings"))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


@settings_app.command("set", help="Change settings. Example: qcw settings set --engine-image "
                      + DEFAULT_IMAGE)
def set_settings(
    engine_image: Annotated[str | None, typer.Option(help="Engine image tag")] = None,
    projects_root: Annotated[Path | None, typer.Option(help="Folder for new projects")] = None,
    port: Annotated[int | None, typer.Option(help="Service port, used from the next "
                                                  "start")] = None,
    desktop: Annotated[str | None, typer.Option("--desktop",
                                                help="Desktop notifications: on or off")] = None,
    notify: Annotated[list[str] | None, typer.Option("--notify", help="An event to be notified "
                      "of: " + ", ".join(ALL_NOTICES) + "; repeat for several. The list "
                      "replaces the current one")] = None,
    notify_none: Annotated[bool, typer.Option("--notify-none", help="Be notified of no "
                                                                    "event")] = False,
    name_lookup: Annotated[str | None, typer.Option(
        "--name-lookup", help="Molecule name lookup: on or off. On sends the name typed in the "
        "interface (or given to qcw molecule lookup) to PubChem (NCBI) over HTTPS; off keeps "
        "every name on this computer")] = None,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    if desktop is not None and desktop not in ("on", "off"):
        fail("--desktop must be on or off", EXIT_INPUT, as_json)
    if name_lookup is not None and name_lookup not in ("on", "off"):
        fail("--name-lookup must be on or off", EXIT_INPUT, as_json)
    if notify and notify_none:
        fail("give --notify or --notify-none, not both", EXIT_INPUT, as_json)
    unknown = [k for k in notify or [] if k not in ALL_NOTICES]
    if unknown:
        fail(f"--notify must be one of {', '.join(ALL_NOTICES)}, not {', '.join(unknown)}",
             EXIT_INPUT, as_json)
    # This command never starts the service: with none running it writes the settings file
    # itself, and the next start reads it.
    client = common.service(actor, as_json, autostart=False, none_if_stopped=True)
    body: dict = {}
    if engine_image is not None:
        body["engine_image"] = engine_image
    if projects_root is not None:
        body["projects_root"] = str(common.folder_path(projects_root, as_json))
    if port is not None:
        body["port"] = port
    if name_lookup is not None:
        body["name_lookup"] = name_lookup == "on"
    if desktop is not None or notify or notify_none:
        if client is None:
            current = _stored_settings(as_json).notifications.model_dump(mode="json")
        else:
            current = api(as_json, lambda: client.get("/settings"))["notifications"]
        changed = dict(current)
        if desktop is not None:
            changed["desktop"] = desktop == "on"
        if notify or notify_none:
            changed["kinds"] = list(dict.fromkeys(notify or []))
        body["notifications"] = changed
    if not body:
        fail("give at least one setting to change; qcw settings set --help lists them",
             EXIT_INPUT, as_json)
    if client is None:
        settings = _write_settings(body, actor, as_json)
    else:
        settings = api(as_json, lambda: client.patch("/settings", body))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


def _stored_settings(as_json: bool):
    from ..service.home import resolve_home
    from ..service.settings import SettingsError, SettingsStore

    try:
        return SettingsStore(resolve_home().settings).load()
    except SettingsError as exc:
        fail(str(exc), EXIT_SETUP, as_json)


def _write_settings(body: dict, actor: str | None, as_json: bool) -> dict:
    """Save the changes to the settings file when no service runs, with the validation and the
    change-log entry the service's PATCH /settings would give them."""
    from pydantic import ValidationError

    from ..api.models import SettingsPatch
    from ..service.audit import record_change
    from ..service.home import resolve_home
    from ..service.lock import InstanceLock
    from ..service.settings import SettingsError, SettingsStore

    home = resolve_home()
    try:
        patch = SettingsPatch.model_validate(body)
    except ValidationError as exc:
        fail("; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()),
             EXIT_INPUT, as_json)
    home.ensure()
    # The service lock is held for the write, so a service that starts now waits for it and
    # then reads the new settings; a service that started since the check holds it already.
    lock = InstanceLock(home.lock)
    if not lock.acquire():
        fail("the workbench service started while the setting was being saved; run the "
             "command again", EXIT_SERVICE, as_json)
    try:
        settings = SettingsStore(home.settings).update(**body)
        record_change(home.changes, route="cli", actor=actor, kind="settings",
                      data=patch.model_dump(mode="json", exclude_unset=True))
    except SettingsError as exc:
        fail(str(exc), EXIT_SETUP, as_json)
    finally:
        lock.release()
    return settings.model_dump(mode="json")


@settings_app.command("email", help="Send notifications by email as well. Store the password "
                      "with qcw settings email-password. Example: qcw settings email --smtp-host "
                      "smtp.example.org --username me@example.org --from-address me@example.org "
                      "--to-address me@example.org")
def set_email(
    smtp_host: Annotated[str, typer.Option(help="SMTP server")],
    username: Annotated[str, typer.Option(help="SMTP user name")],
    from_address: Annotated[str, typer.Option(help="Sender address")],
    to_address: Annotated[str, typer.Option(help="Recipient address")],
    smtp_port: Annotated[int, typer.Option(help="SMTP port")] = 587,
    security: Annotated[str, typer.Option(help="starttls or ssl")] = "starttls",
    include_names: Annotated[bool, typer.Option("--include-names/--no-include-names",
                             help="Name molecules and job sets in emails. Off by default: "
                                  "some institutions restrict sending unpublished compound "
                                  "names by email, so check your institution's rules first")
                             ] = False,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    if security not in ("starttls", "ssl"):
        fail("--security must be starttls or ssl", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    current = api(as_json, lambda: client.get("/settings"))["notifications"]
    email = {"smtp_host": smtp_host, "smtp_port": smtp_port, "security": security,
             "username": username, "from_address": from_address, "to_address": to_address,
             "include_names": include_names}
    settings = api(as_json, lambda: client.patch("/settings",
                                                 {"notifications": {**current, "email": email}}))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


@settings_app.command("email-off", help="Stop sending email. Example: qcw settings email-off")
def email_off(actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    current = api(as_json, lambda: client.get("/settings"))["notifications"]
    settings = api(as_json, lambda: client.patch("/settings",
                                                 {"notifications": {**current, "email": None}}))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


AGENT_APPROVAL_OFF_HERE = (
    "only the workbench window can turn off the approval of scripts that agents submit; open it "
    "with qcw open and turn it off in Settings")


SCRIPT_JOBS_ON_HERE = ("only the workbench window can switch script jobs on; open it with qcw "
                       "open and switch them on in Settings")


@settings_app.command("script-jobs", help="Switch script jobs off: script submissions are "
                      "refused and queued script jobs wait. Only the workbench window switches "
                      "them on. Example: qcw settings script-jobs off")
def script_jobs(
    state: Annotated[str, typer.Argument(help="off (on is refused here: only the workbench "
                                              "window switches script jobs on)")],
    actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if state not in ("on", "off"):
        fail(f"expected on or off, not {state!r}", EXIT_INPUT, as_json)
    if state == "on":
        fail(SCRIPT_JOBS_ON_HERE, EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    api(as_json, lambda: client.put("/settings/script-jobs", {"enabled": False}))
    settings = api(as_json, lambda: client.get("/settings"))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: typer.echo("script jobs are switched off"))


@settings_app.command("agent-script-approval", help="Turn on the approval of scripts that "
                      "agents submit, so each waits for the researcher. Only the workbench "
                      "window turns it off. Example: qcw settings agent-script-approval on")
def agent_script_approval(
    state: Annotated[str, typer.Argument(help="on (off is refused here: only the workbench "
                                              "window turns it off)")],
    actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if state not in ("on", "off"):
        fail(f"expected on or off, not {state!r}", EXIT_INPUT, as_json)
    if state == "off":
        fail(AGENT_APPROVAL_OFF_HERE, EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    api(as_json, lambda: client.put("/settings/agent-script-approval", {"enabled": True}))
    settings = api(as_json, lambda: client.get("/settings"))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: typer.echo("scripts that agents submit wait for your approval"))


@settings_app.command("email-password", help="Store the SMTP password in the operating system's "
                      "keyring, read from an environment variable so that it never appears on "
                      "the command line. Example: qcw settings email-password --from-env "
                      "QCW_SMTP_PASSWORD")
def email_password(from_env: Annotated[str, typer.Option("--from-env", help="Name of the "
                   "environment variable that holds the password")],
                   actor: ActorOption = None, as_json: JsonOption = False) -> None:
    password = os.environ.get(from_env)
    if not password:
        fail(f"the environment variable {from_env} is not set", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    api(as_json, lambda: client.put("/settings/email-password", {"password": password}))
    settings = api(as_json, lambda: client.get("/settings"))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: typer.echo("the SMTP password is stored in the keyring"))


@approvals_app.command("list", help="List jobs that wait for the researcher's approval. Only the "
                       "workbench window can approve or reject them. Example: qcw approvals list "
                       "--json")
def list_approvals(as_json: JsonOption = False) -> None:
    from .job_cmds import job_line

    client = common.service(None, as_json)
    jobs = api(as_json, lambda: client.get("/approvals"))
    url = api(as_json, lambda: client.get("/service"))["url"]
    where = f"the workbench window: run qcw open, or open {url}/approvals"

    def text() -> None:
        for job in jobs:
            typer.echo(job_line(job))
        typer.echo(f"{len(jobs)} job(s) wait for approval in {where}")
    emit(document("qcw.approvals.v1", jobs=jobs, approve_in=where), as_json, text)


@index_app.command("rebuild", help="Rebuild the search index from the project folders. No data "
                   "is lost; the folders hold every record. Example: qcw index rebuild")
def rebuild(actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    body = api(as_json, lambda: client.post("/index/rebuild"))

    def text() -> None:
        typer.echo(f"{body['projects']} projects, {body['jobs']} jobs, {body['sets']} sets; "
                   f"{len(body['problems'])} problems")
        for problem in body["problems"]:
            typer.echo(f"  {problem}")
    emit(document("qcw.index-rebuild.v1", **body), as_json, text)


def signed_in_url(client, next_page: str = "/") -> str:
    """The file URL of a one-time sign-in page for the browser. The service writes the page,
    which only the researcher can read, with the one-time code inside it. The browser's command
    line and this command's output carry only the page's file URL, never the code. Raises the
    client's errors."""
    path = client.post(f"/auth/browser-code?next={quote(next_page)}")["path"]
    return Path(path).as_uri()


def open_in_browser(url: str) -> bool:
    """Open url in the researcher's default browser. False when no browser could be opened."""
    return bool(webbrowser.open(url))


NO_BROWSER = ("no browser could be opened; run qcw open --print-url and open the printed file "
              "in a browser on this computer")


def open_window(
    next_page: Annotated[str, typer.Option("--page", help="The page to open after signing in, "
                                                          "for example /#/approvals")
                         ] = "/",
    print_url: Annotated[bool, typer.Option("--print-url", help="Print the sign-in page's file "
                         "URL instead of opening a browser, for a browser started another way")
                         ] = False,
    actor: ActorOption = None,
    as_json: JsonOption = False,
) -> None:
    # A service that is not running is started in the background through the same path as
    # qcw service start (client.connect). A running service whose code comes from another
    # folder is offered a restart (cli/stale.py); the question is asked only in interactive
    # mode (cli/interaction.py), so a shortcut, a script or an agent can run this command.
    from .service_cmds import restart_in_background, stop_warning
    from .stale import offer_restart

    # The actor label goes with the request for the sign-in code, so the service refuses an
    # agent's request (POST /auth/browser-code): the window is the researcher's own.
    client = common.service(actor, as_json)
    started = bool(getattr(client, "started", False))
    if not started:
        service = api(as_json, lambda: client.get("/service"))
        restarted: list = []

        def restart() -> None:
            restarted.append(restart_in_background(client, as_json))

        if offer_restart(service, lambda line: typer.echo(line, err=as_json), restart,
                         warning=lambda: stop_warning(client), as_json=as_json):
            client, started = restarted[0], True
    if started and not as_json:
        where = api(as_json, lambda: client.get("/service"))["url"]
        typer.echo(f"started the workbench service in the background at {where}")
    url = api(as_json, lambda: signed_in_url(client, next_page))
    opened = False if print_url else open_in_browser(url)
    if not print_url and not opened:
        fail(NO_BROWSER, EXIT_INPUT, as_json)
    emit(document("qcw.open.v1", opened=opened, url=url if print_url else None,
                  started_service=started), as_json,
         lambda: typer.echo(url if print_url else "opened the workbench window"))


def guide(as_json: JsonOption = False) -> None:
    text = resources.files(__package__).joinpath("guide.md").read_text(encoding="utf-8")
    emit(document("qcw.guide.v1", text=text), as_json, lambda: typer.echo(text))


def schemas(name: Annotated[str | None, typer.Argument(help="One schema, for example "
                                                            "qcw.run.v1")] = None,
            write: Annotated[Path | None, typer.Option(help="Write every schema to this "
                                                            "folder")] = None,
            as_json: JsonOption = False) -> None:
    every = json_schemas()
    if name is not None and name not in every:
        fail(f"no schema is named {name}; qcw schemas lists them", EXIT_INPUT, as_json)
    if write is not None:
        write_schemas(write)
    if name is not None:
        every = {name: every[name]}
    emit(document("qcw.schemas.v1", schemas=every), as_json,
         lambda: [typer.echo(n) for n in every])


# Remote targets (Plan 3, Task 14) ------------------------------------------------------------

automation_app = typer.Typer(no_args_is_help=True, help="Set up a Slurm target's automation "
                             "host, for jobs without an actor label while your own login is "
                             "closed.")
image_app = typer.Typer(no_args_is_help=True, help="Put the engine image on a remote target "
                        "over your login.")

# How often `qcw targets connect --wait` asks the service about the login; the service answers
# from its own state and never asks the host.
CONNECT_POLL_SECONDS = 0.5
CONNECT_WITH_ACTOR = ("qcw targets connect does not run with an actor label: a login may put a "
                      "password or Duo prompt in front of the researcher. Run it without "
                      "QCW_ACTOR or --actor.")
CHECK_WITH_ACTOR = ("qcw targets automation check does not run with an actor label: the check "
                    "may ask the researcher in the workbench window to trust the automation "
                    "host's key. Run it without QCW_ACTOR or --actor.")

HostOption = Annotated[str, typer.Option("--host", help="Host name or address")]
UserOption = Annotated[str, typer.Option("--user", help="Your user name on the host")]
RootOption = Annotated[str, typer.Option("--root", help="The workbench's folder on the host, "
                                                        "an absolute path such as "
                                                        "/home/you/scratch/qcw")]
PortOption = Annotated[int, typer.Option(help="SSH port")]
KeyOption = Annotated[str | None, typer.Option("--key", help="Private key file for the login")]
NoAgentOption = Annotated[bool, typer.Option("--no-agent", help="Do not use the SSH agent")]
NoSshConfigOption = Annotated[bool, typer.Option("--no-ssh-config",
                                                 help="Do not read ~/.ssh/config")]
StubOption = Annotated[bool, typer.Option("--stub", help="Run the stand-in engine, which needs "
                                                         "no image (demonstrations)")]
ImageVariantOption = Annotated[str, typer.Option(
    "--image-variant", help="The engine image: auto (chosen from the host's architecture and "
                            "GPUs), cpu, gpu, or cpu-full or gpu-full with the QM/MM and "
                            "Materials add-ons")]
IMAGE_VARIANTS = ("auto", "cpu", "gpu", "cpu-full", "gpu-full")
AutoReconnectOption = Annotated[bool, typer.Option(
    "--auto-reconnect", help="Reconnect by itself after a drop. Only for hosts that allow a "
                             "login with the key alone: an automatic attempt never answers a "
                             "password or Duo prompt")]


def _refuse_actor(actor: str | None, message: str, as_json: bool) -> None:
    """An agent must never put a login or host-key prompt in front of the researcher
    (controller decision, 2026-11-25); the service refuses such a request too."""
    if actor:
        fail(message, EXIT_INPUT, as_json)


def _remote(host, port, user, root, key, no_agent, no_ssh_config, modules, image,
            auto_reconnect, poll_seconds=None, runtime="apptainer", slurm=None,
            image_variant="auto", environment=None, environment_kind="venv") -> dict:
    remote = {"host": host, "port": port, "username": user, "remote_root": root,
              "identity_file": key, "use_agent": not no_agent,
              "use_ssh_config": not no_ssh_config, "modules": modules or [], "image": image,
              "image_variant": image_variant,
              "auto_reconnect": auto_reconnect, "runtime": runtime, "slurm": slurm,
              "environment": environment, "environment_kind": environment_kind}
    if poll_seconds is not None:
        remote["poll_seconds"] = poll_seconds
        remote["max_poll_seconds"] = max(poll_seconds, 600.0)
    return remote


def _created(actor: str | None, as_json: bool, body: dict) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post("/targets", body))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


EnvironmentOption = Annotated[str | None, typer.Option(
    "--environment", help="With --runtime cluster: an absolute path of a venv or conda "
                          "environment that holds PySCF on the host; default: the one "
                          "qcw targets setup-env makes in ~/quachem/env")]
EnvironmentKindOption = Annotated[str, typer.Option(
    "--environment-kind", help="venv or conda, the kind of --environment")]


@targets_app.command("add-slurm", help="Add a Slurm cluster reached over SSH. By default its "
                     "jobs run with the cluster's own Python and PySCF modules (--runtime "
                     "cluster; set up the environment with qcw targets setup-env). The engine "
                     "image is optional: --runtime apptainer, or enroot for Pyxis. Jobs from "
                     "the command line on it wait for your approval in the workbench window. "
                     "Example: qcw targets add-slurm hpc --host hpc.example.org --user clg_x "
                     "--root /home/clg_x/scratch/qcw --partition compute")
def add_slurm(
    name: Annotated[str, typer.Argument(help="Target name: lower-case letters, digits, - and _")],
    host: HostOption, user: UserOption, root: RootOption,
    port: PortOption = 22, key: KeyOption = None, no_agent: NoAgentOption = False,
    no_ssh_config: NoSshConfigOption = False,
    cpus_per_job: Annotated[int, typer.Option(help="CPUs each job asks Slurm for")] = 8,
    max_concurrent: Annotated[int, typer.Option(help="Jobs at once")] = 4,
    partition: Annotated[str | None, typer.Option(help="Slurm partition")] = None,
    account: Annotated[str | None, typer.Option(help="Slurm account")] = None,
    time_limit: Annotated[str, typer.Option(help="sbatch --time, for example 24:00:00 or "
                                                 "2-00:00:00 (provisional default)")
                          ] = "24:00:00",
    mem: Annotated[str, typer.Option("--mem", help="sbatch --mem, the memory each job asks "
                                     "for (provisional default)")] = DEFAULT_MEM_PER_JOB,
    no_mem: Annotated[bool, typer.Option("--no-mem", help="Ask for no memory, so each job gets "
                                         "the cluster's default, which can be very small")
                      ] = False,
    gpus: Annotated[int, typer.Option("--gpus", help="GPUs each GPU job asks for")] = 0,
    gpu_type: Annotated[str | None, typer.Option(help="GPU type for --gres, for example "
                                                      "a100")] = None,
    runtime: Annotated[str, typer.Option(help="cluster (the cluster's own Python and PySCF "
                                              "modules), apptainer, or enroot for a cluster "
                                              "that runs containers with Pyxis (srun "
                                              "--container-image)")] = "cluster",
    environment: EnvironmentOption = None, environment_kind: EnvironmentKindOption = "venv",
    module: Annotated[list[str] | None, typer.Option("--module", help="A module to load before "
                                                     "the job runs; repeat for several")] = None,
    mail: Annotated[str | None, typer.Option("--mail", help="Send Slurm's own email notices to "
                                                            "this address")] = None,
    mail_type: Annotated[list[str] | None, typer.Option(
        "--mail-type", help="BEGIN, END, FAIL, REQUEUE or ALL; repeat for several (default END "
                            "and FAIL)")] = None,
    directive: Annotated[list[str] | None, typer.Option(
        "--directive", help="An extra #SBATCH option such as --qos=normal; repeat for "
                            "several")] = None,
    image: Annotated[str | None, typer.Option(help="An absolute SIF path (apptainer) or .sqsh "
                                                   "path (enroot) on the cluster; default: the "
                                                   "one qcw targets image build makes")] = None,
    stub: StubOption = False, auto_reconnect: AutoReconnectOption = False,
    image_variant: ImageVariantOption = "auto",
    poll_seconds: Annotated[float | None, typer.Option(help="Seconds between checks of the "
                                                            "jobs, at least 120")] = None,
    delayed_handover: Annotated[str, typer.Option(
        "--delayed-handover", help="How a job with a later start time reaches Slurm. early (the "
        "default): " + DELAYED_HANDOVER_CAVEATS["early"] + " at-start: "
        + DELAYED_HANDOVER_CAVEATS["at_start"])] = "early",
    as_json: JsonOption = False, actor: ActorOption = None,
) -> None:
    if delayed_handover not in ("early", "at-start"):
        fail("--delayed-handover is early or at-start", EXIT_INPUT, as_json)
    if runtime not in ("cluster", "apptainer", "enroot"):
        fail("--runtime is cluster, apptainer or enroot", EXIT_INPUT, as_json)
    if environment_kind not in ("venv", "conda"):
        fail("--environment-kind is venv or conda", EXIT_INPUT, as_json)
    if image_variant not in IMAGE_VARIANTS:
        fail("--image-variant is auto, cpu, gpu, cpu-full or gpu-full", EXIT_INPUT, as_json)
    slurm = {"partition": partition, "account": account, "time_limit": time_limit,
             "mem_per_job": None if no_mem else mem, "gpus_per_job": gpus, "gpu_type": gpu_type,
             "extra_directives": directive or [],
             "delayed_handover": delayed_handover.replace("-", "_"),
             "mail": {"user": mail, "types": mail_type or ["END", "FAIL"]} if mail else None}
    body = {"name": name, "kind": "slurm", "engine": "stub" if stub else "real",
            "cpus_per_job": cpus_per_job, "max_concurrent": max_concurrent,
            "remote": _remote(host, port, user, root, key, no_agent, no_ssh_config, module,
                              image, auto_reconnect, poll_seconds, runtime=runtime,
                              slurm=slurm, image_variant=image_variant,
                              environment=environment, environment_kind=environment_kind)}
    _created(actor, as_json, body)


@targets_app.command("add-ssh", help="Add a Linux workstation reached over SSH, whose jobs run "
                     "the engine with Docker or Apptainer, or with the workstation's own Python "
                     "and PySCF (--runtime cluster). Example: qcw targets add-ssh ws "
                     "--host ws.example.org --user alex --root /home/alex/qcw --runtime docker")
def add_ssh(
    name: Annotated[str, typer.Argument(help="Target name: lower-case letters, digits, - and _")],
    host: HostOption, user: UserOption, root: RootOption,
    runtime: Annotated[str, typer.Option(help="docker, apptainer, or cluster (the "
                                              "workstation's own Python and PySCF)")
                       ] = "docker",
    environment: EnvironmentOption = None, environment_kind: EnvironmentKindOption = "venv",
    image: Annotated[str | None, typer.Option(help="The image on the workstation: a Docker "
                                                   "reference or an absolute SIF path")] = None,
    port: PortOption = 22, key: KeyOption = None, no_agent: NoAgentOption = False,
    no_ssh_config: NoSshConfigOption = False,
    module: Annotated[list[str] | None, typer.Option("--module", help="A module to load; repeat "
                                                     "for several")] = None,
    max_concurrent: Annotated[int, typer.Option(help="Jobs at once")] = 1,
    stub: StubOption = False, auto_reconnect: AutoReconnectOption = False,
    image_variant: ImageVariantOption = "auto",
    as_json: JsonOption = False, actor: ActorOption = None,
) -> None:
    if runtime not in ("docker", "apptainer", "cluster"):
        fail("--runtime is docker, apptainer or cluster", EXIT_INPUT, as_json)
    if environment_kind not in ("venv", "conda"):
        fail("--environment-kind is venv or conda", EXIT_INPUT, as_json)
    if image_variant not in IMAGE_VARIANTS:
        fail("--image-variant is auto, cpu, gpu, cpu-full or gpu-full", EXIT_INPUT, as_json)
    body = {"name": name, "kind": "ssh", "engine": "stub" if stub else "real",
            "max_concurrent": max_concurrent,
            "remote": _remote(host, port, user, root, key, no_agent, no_ssh_config, module,
                              image, auto_reconnect, runtime=runtime,
                              image_variant=image_variant, environment=environment,
                              environment_kind=environment_kind)}
    _created(actor, as_json, body)


@targets_app.command("remove", help="Remove a target that has no queued or running jobs, with "
                     "its automation key and image records. Jobs it ran keep their results. "
                     "Example: qcw targets remove hpc")
def remove_target(name: Annotated[str, typer.Argument(help="Target name")],
                  as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    api(as_json, lambda: client.delete(f"/targets/{quote(name, safe='')}"))
    emit(document("qcw.target-removed.v1", name=name), as_json,
         lambda: typer.echo(f"Removed target {name}."))


def _find(client, name: str, as_json: bool) -> dict:
    targets = api(as_json, lambda: client.get("/targets"))
    target = next((t for t in targets if t["name"] == name), None)
    if target is None:
        fail(f"there is no compute target named {name!r}", EXIT_INPUT, as_json)
    return target


@targets_app.command("connect", help="Log in to a remote target. Any password, Duo or host-key "
                     "prompt appears in the workbench window and as a desktop notification, "
                     "never here; this command shows only how many prompts wait. Does not run "
                     "with an actor label. Example: qcw targets connect hpc --wait 300")
def connect_target(name: Annotated[str, typer.Argument(help="Target name")],
                   wait: Annotated[float, typer.Option(min=0, help="Seconds to wait for the "
                                                       "login to end; 0 returns at once")] = 0,
                   as_json: JsonOption = False, actor: ActorOption = None) -> None:
    _refuse_actor(actor, CONNECT_WITH_ACTOR, as_json)
    client = common.service(None, as_json)
    path = f"/targets/{quote(name, safe='')}"
    target = api(as_json, lambda: client.post(f"{path}/connect"))
    deadline = time.monotonic() + wait
    told = 0
    while wait and target["connection"]["summary"] in ("connecting", "waiting_for_you",
                                                        "waiting_for_capacity"):
        waiting = target["connection"]["waiting_prompts"]
        if waiting > told and not as_json:
            typer.echo(_prompts_line(waiting, name), err=True)
        told = max(told, waiting)
        if time.monotonic() >= deadline:
            what = (_prompts_line(waiting, name) if waiting
                    else f"the login to {name} has not finished")
            fail(f"{what}; stopped waiting after {wait:g} s. The login goes on; run qcw "
                 f"targets show {name} to follow it", EXIT_TIMEOUT, as_json)
        time.sleep(CONNECT_POLL_SECONDS)
        target = _find(client, name, as_json)
    connection = target["connection"]
    if wait and connection["summary"] == "disconnected":
        reason = connection["last_error"] or connection["message"]
        fail(f"the login to {name} did not succeed: {reason}", EXIT_ENGINE, as_json)
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


def _prompts_line(count: int, name: str) -> str:
    if count == 1:
        return f"1 login prompt for {name} waits for your answer in the workbench window"
    return f"{count} login prompts for {name} wait for your answer in the workbench window"


@targets_app.command("disconnect", help="Close the login to a remote target and cancel its "
                     "waiting prompts. Jobs keep running there. Example: qcw targets disconnect "
                     "hpc")
def disconnect_target(name: Annotated[str, typer.Argument(help="Target name")],
                      as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{quote(name, safe='')}/disconnect"))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


def _print_automation(a: dict) -> None:
    typer.echo(f"Key: {a['key_path']} ({a['fingerprint']})")
    typer.echo("Add this line to ~/.ssh/authorized_keys on the cluster, as your site's "
               "automation page describes:")
    typer.echo(a["authorized_keys_line"])
    if a["guard_installed"]:
        typer.echo(f"The command whitelist, guard version {a['guard_version']}, is installed at "
                   f"{a['guard_path']}.")
    else:
        typer.echo(f"Then install the command whitelist with: qcw targets automation guard "
                   f"<target> (it goes to {a['guard_path']}).")


@automation_app.command("key", help="Create the automation key (or keep the one there is) and "
                        "print its restricted authorized_keys line. Example: qcw targets "
                        "automation key hpc --host robot.hpc.example.org --source "
                        "203.0.113.*")
def automation_key(
    name: Annotated[str, typer.Argument(help="Target name")],
    host: Annotated[str, typer.Option("--host", help="The automation host")],
    source: Annotated[list[str], typer.Option("--source", help="Your fixed public address or "
                                              "range for from=; repeat for several")],
    port: PortOption = 22,
    user: Annotated[str | None, typer.Option("--user", help="User name there, if it differs "
                                                            "from the login's")] = None,
    ipv4: Annotated[bool, typer.Option("--ipv4", help="Connect over IPv4 only")] = False,
    ipv6: Annotated[bool, typer.Option("--ipv6", help="Connect over IPv6 only")] = False,
    regenerate: Annotated[bool, typer.Option("--regenerate", help="Replace the key with a new "
                                                                  "one")] = False,
    as_json: JsonOption = False, actor: ActorOption = None,
) -> None:
    if ipv4 and ipv6:
        fail("choose --ipv4 or --ipv6, not both", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    body = {"host": host, "port": port, "username": user, "source_addresses": source,
            "address_family": "ipv4" if ipv4 else "ipv6" if ipv6 else "any",
            "regenerate": regenerate}
    out = api(as_json, lambda: client.post(f"/targets/{quote(name, safe='')}/automation/key",
                                           body))
    emit(document("qcw.automation.v1", automation=out), as_json, lambda: _print_automation(out))


@automation_app.command("guard", help="Install the command whitelist qcw-remote-guard on the "
                        "cluster over your interactive login. Example: qcw targets automation "
                        "guard hpc")
def automation_guard(name: Annotated[str, typer.Argument(help="Target name")],
                     as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    out = api(as_json, lambda: client.post(f"/targets/{quote(name, safe='')}/automation/guard"))
    emit(document("qcw.automation.v1", automation=out), as_json, lambda: _print_automation(out))


@automation_app.command("check", help="Check the automation host: trust its key in the "
                        "workbench window if it is new, then log in with the restricted key. "
                        "Does not run with an actor label. Example: qcw targets automation "
                        "check hpc")
def automation_check(name: Annotated[str, typer.Argument(help="Target name")],
                     as_json: JsonOption = False, actor: ActorOption = None) -> None:
    _refuse_actor(actor, CHECK_WITH_ACTOR, as_json)
    client = common.service(None, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{quote(name, safe='')}/automation/"
                                              "check"))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


@image_app.command("build", help="Put the engine image on a remote target over your login, "
                   "in the background; qcw targets show follows it. The target downloads the "
                   "published image for its architecture from GHCR where it can; otherwise the "
                   "local image is uploaded. On a cluster the build (apptainer, or mksquashfs "
                   "for enroot) runs as a Slurm job. Example: qcw targets image build hpc")
def image_build(name: Annotated[str, typer.Argument(help="Target name")],
                image: Annotated[str | None, typer.Option(
                    help="Local engine image to upload when the target cannot download the "
                         "published one; default: the `engine_image` setting")] = None,
                variant: Annotated[str, typer.Option(
                    help="The image variant: auto (the target's image_variant setting, or "
                         "chosen from its architecture and GPUs), cpu, gpu, or cpu-full or "
                         "gpu-full with the QM/MM and Materials add-ons")] = "auto",
                as_json: JsonOption = False, actor: ActorOption = None) -> None:
    if variant not in IMAGE_VARIANTS:
        fail("--variant is auto, cpu, gpu, cpu-full or gpu-full", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{quote(name, safe='')}/image",
                                              {"image": image, "variant": variant}))
    emit(document("qcw.target.v1", target=target), as_json,
         lambda: typer.echo(target["image"]["message"]))


@image_app.command("cancel", help="Cancel the engine image build of a remote target: the "
                   "upload stops, or the cluster's build job is cancelled. Build again with "
                   "qcw targets image build. Example: qcw targets image cancel hpc")
def image_cancel(name: Annotated[str, typer.Argument(help="Target name")],
                 as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{quote(name, safe='')}/image/cancel"))
    emit(document("qcw.target.v1", target=target), as_json,
         lambda: typer.echo(target["image"]["message"]))


# The cluster's own software (runtime cluster) --------------------------------------------

# The developer's wording for the setup offer, which the targets page shows too.
SETUP_QUESTION = ("Quachem would like to launch these modules in your home folder on the "
                  "cluster. Do you want that? You can also run them manually.")
SETUP_POLL_SECONDS = 2.0


def _environment(target: dict, as_json: bool) -> dict:
    environment = target.get("environment")
    if environment is None:
        fail(f"target {target['name']} does not run the cluster's own software; add it with "
             "--runtime cluster, or change it with qcw targets set", EXIT_INPUT, as_json)
    return environment


@targets_app.command("check-env", help="Check the cluster's Python and PySCF on a target with "
                     "runtime cluster, over your login: the modules, the site's wheel "
                     "collection and the environment's package versions. It also copies the "
                     "workbench's runner there when it is missing. Example: qcw targets "
                     "check-env hpc")
def check_env(name: Annotated[str, typer.Argument(help="Target name")],
              as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(
        f"/targets/{quote(name, safe='')}/environment/check"))
    emit(document("qcw.target.v1", target=target), as_json,
         lambda: _print_target(target))


@targets_app.command("setup-env", help="Set up ~/quachem/env on a target with runtime cluster. "
                     "With the target's setup cluster (the default), the commands load the "
                     "newest python module, make a venv and install PySCF and the packages the "
                     "runner needs, from the site's wheel collection where there is one. With "
                     "setup uv, they install uv, its own Python and the engine image's locked "
                     "packages from the internet. --show prints the commands to run yourself "
                     "instead. Example: qcw targets setup-env hpc --with uv --show")
def setup_env(name: Annotated[str, typer.Argument(help="Target name")],
              show: Annotated[bool, typer.Option("--show", help="Print the commands and run "
                                                 "nothing")] = False,
              yes: Annotated[bool, typer.Option("--yes", help="Run the commands without "
                                                "asking")] = False,
              with_: Annotated[str | None, typer.Option(
                  "--with", help="cluster or uv: save this as the target's setup first, as qcw "
                                 "targets set --setup does")] = None,
              as_json: JsonOption = False, actor: ActorOption = None) -> None:
    from .interaction import ask

    if with_ not in (None, "cluster", "uv"):
        fail("--with is cluster or uv", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    target = _find(client, name, as_json)
    _environment(target, as_json)
    remote = target["config"]["remote"]
    if with_ is not None and remote.get("setup") != with_:
        target = api(as_json, lambda: client.patch(
            f"/targets/{quote(name, safe='')}",
            {"clear": [], "remote": {**remote, "setup": with_}}))
    environment = _environment(target, as_json)
    remote = target["config"]["remote"]
    if remote["setup"] == "module" and remote["environment"] is None:
        fail(f"target {name} loads the cluster's module {remote['engine_module']}, so there is "
             "nothing to set up. Check it with qcw targets check-env", EXIT_INPUT, as_json)
    if environment["setup_problem"]:
        fail(environment["setup_problem"], EXIT_SETUP, as_json)
    commands = environment["setup_commands"]
    if not commands:
        fail(f"target {name} has its own environment; the workbench sets up only "
             "~/quachem/env. Check it with qcw targets check-env", EXIT_INPUT, as_json)
    host = target["config"]["remote"]["host"]
    user = target["config"]["remote"]["username"]
    if show:
        emit(document("qcw.target.v1", target=target), as_json, lambda: [
            typer.echo(f"Run these commands in a terminal on the cluster (ssh {user}@{host}), "
                       f"then check with: qcw targets check-env {name}"), typer.echo(""),
            *[typer.echo(c) for c in commands]])
        return
    if not yes:
        typer.echo(SETUP_QUESTION)
        typer.echo("")
        for command in commands:
            typer.echo(f"  {command}")
        typer.echo("")
        answer = ask("Run them now over your login?", actor=actor, as_json=as_json)
        if answer is None:
            fail("qcw targets setup-env runs commands on the cluster; pass --yes to run them, "
                 "or --show to print them", EXIT_INPUT, as_json)
        if not answer:
            typer.echo(f"Nothing was run. Print the commands with: qcw targets setup-env "
                       f"{name} --show")
            return
    target = api(as_json, lambda: client.post(
        f"/targets/{quote(name, safe='')}/environment/setup"))
    shown = 0
    while True:
        setup = target["environment"]["setup"]
        if not as_json:
            for line in setup["output"][shown:]:
                typer.echo(line)
            shown = len(setup["output"])
        if setup["state"] != "running":
            break
        time.sleep(SETUP_POLL_SECONDS)
        target = _find(client, name, as_json)
    if setup["state"] == "failed":
        fail(setup["message"], EXIT_ENGINE, as_json)
    emit(document("qcw.target.v1", target=target), as_json,
         lambda: typer.echo(setup["message"]))


targets_app.add_typer(automation_app, name="automation")
targets_app.add_typer(image_app, name="image")
targets_app.add_typer(discover_app, name="discover")


def register(app: typer.Typer) -> None:
    app.add_typer(targets_app, name="targets")
    app.add_typer(settings_app, name="settings")
    app.add_typer(approvals_app, name="approvals")
    app.add_typer(index_app, name="index")
    app.command("open", help="Open the workbench window in the browser, signed in, and start "
                "the service in the background first when it is not running. Approvals and "
                "approval limits are changed there. Example: qcw open")(open_window)
    app.command("guide", help="Print the guide for agents and scripts: workflows, --json, exit "
                "codes, approvals and data handling. Example: qcw guide")(guide)
    app.command("schemas", help="List or print the published JSON Schemas of every --json "
                "document and stored record. Example: qcw schemas qcw.run.v1 --json")(schemas)
