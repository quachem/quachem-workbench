"""The qcw command line.

Every command accepts --json and then prints exactly one JSON document on stdout; `qcw schemas`
lists the schema of each (qcw.<thing>.v1), and docs/schemas/ publishes them. Exit codes are the
same for every command:
  0    success; every job completed
  1    internal error, please report
  2    input or usage error
  3    a job failed
  4    the engine is unavailable
  5    the workbench service is unavailable
  6    a wait timed out
  7    a disk is full (the service answered 507)
  8    the settings file or the system keyring needs attention
  130  interrupted (SIGINT, SIGTERM, or SIGBREAK on Windows)
An error is printed as qcw.error.v1 {"schema", "error", "code"}, where "code" equals the exit
code; an unexpected exception also carries "reason": "internal_error". The same applies to usage
errors such as a missing argument or an unknown option.

The command line has an interactive and a non-interactive mode, with the same commands, options
and JSON output (cli/interaction.py). A command runs in non-interactive mode when an actor label
is set (QCW_ACTOR or --actor), when --no-input is given or QCW_NO_INPUT is true, when the output
is JSON, or when standard input or standard output is not an interactive console. It then never
asks a question: it uses the safe default or stops with a message that names the option to pass.
Only in interactive mode, with a person at a console, may a command ask before a consequential
action, as qcw start and qcw open do before they restart a service whose code comes from another
folder (cli/stale.py). Every command accepts --actor and --no-input, before or after its name
(QcwGroup).
"""

import json
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from typer.core import TyperGroup
from typer.exceptions import Abort

from .. import DEFAULT_IMAGE, ENGINE_VERSION, __version__
from ..core.calculation import DEVICES
from ..core.defaults import DEFAULTS
from ..core.gpu import cuda_version_text, gpu_is_usable, launch_mode, no_gpu_reason
from ..core.methods import METHODS
from ..core.minimum import not_minimum_label
from ..core.processes import hidden_window_options
from ..core.setting_names import setting_label, uv_vis_setting_label
from ..executors.arch import choose_variant, normalise_arch
from ..executors.base import EngineUnavailable
from ..executors.local import LocalDockerExecutor
from ..executors.release_images import (
    PULLED_FORMAT,
    VARIANTS,
    ReleaseRecordError,
    check_pulled,
    check_record,
    download_record,
    find_image,
)
from . import (
    admin_cmds,
    common,
    edit_cmds,
    interaction,
    job_cmds,
    molecule_cmds,
    periodic_cmds,
    portal_cmds,
    project_cmds,
    qmmm_cmds,
    script_cmds,
    service_cmds,
    start_cmd,
)
from .client import ApiError, ServiceUnavailable
from .common import (
    EXIT_APPROVAL,
    EXIT_ENGINE,
    EXIT_FAILED,
    EXIT_HELP,
    EXIT_INPUT,
    EXIT_INTERNAL,
    EXIT_INTERRUPTED,
    EXIT_OK,
    EXIT_TIMEOUT,
    ActorOption,
    DeviceChoice,
)
from .common import error_document as _error_document
from .common import fail as _fail
from .documents import document

REPO_ROOT = Path(__file__).resolve().parents[3]


def use_utf8_output(streams=None) -> None:
    """Write stdout and stderr as UTF-8, replacing what cannot be encoded. On Windows, Python
    writes a pipe or a redirected file in the ANSI code page (cp1252), so a UTF-8 terminal
    such as Git Bash or Windows Terminal shows Å and ° as replacement characters, and a
    character outside cp1252 stops the command with UnicodeEncodeError. A console that Python
    writes directly (PEP 528) is already UTF-8 and is left as it is. This is the behaviour of
    Python's UTF-8 mode, which PEP 686 makes the default from Python 3.15 (docs/decisions.md,
    "The service and the command line")."""
    for stream in streams if streams is not None else (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if reconfigure is not None and encoding != "utf8":
            reconfigure(encoding="utf-8", errors="replace")


def add_shared_options(command, shared: list) -> None:
    """Give command, and every command and group under it, the shared --actor and --no-input
    options (common.shared_options) that it does not declare itself."""
    names = {name for param in command.params for name in getattr(param, "opts", ())}
    command.params.extend(p for p in shared if not names & set(p.opts))
    for sub in getattr(command, "commands", {}).values():
        add_shared_options(sub, shared)


class QcwGroup(TyperGroup):
    """Turns usage errors and unexpected exceptions into qcw.error.v1 under --json, and gives
    every command the shared --actor and --no-input options."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        add_shared_options(self, common.shared_options())

    def main(self, args=None, prog_name=None, complete_var=None, standalone_mode=True,
             **extra):
        use_utf8_output()
        argv = list(sys.argv[1:] if args is None else args)
        as_json = "--json" in argv
        try:
            return self._main(args, prog_name, complete_var, standalone_mode, as_json, **extra)
        finally:
            interaction.clear_given()  # the next command, in a test's CliRunner, starts afresh

    def _main(self, args, prog_name, complete_var, standalone_mode, as_json, **extra):
        try:
            if not as_json:
                return super().main(args=args, prog_name=prog_name, complete_var=complete_var,
                                    standalone_mode=standalone_mode, **extra)
            rv = super().main(args=args, prog_name=prog_name, complete_var=complete_var,
                              standalone_mode=False, **extra)
            if not standalone_mode:
                return rv
            sys.exit(rv if isinstance(rv, int) else EXIT_OK)
        except typer.TyperException as exc:  # usage errors, only reached with --json
            code = getattr(exc, "exit_code", EXIT_INPUT)
            message = exc.format_message() if hasattr(exc, "format_message") else str(exc)
            typer.echo(json.dumps(_error_document(message, code)))
            sys.exit(code)
        except Abort:
            if as_json:
                typer.echo(json.dumps(_error_document("Interrupted.", EXIT_INTERRUPTED)))
            sys.exit(EXIT_INTERRUPTED)
        except Exception as exc:
            traceback.print_exc()
            if as_json:
                typer.echo(json.dumps(_error_document(
                    f"Unexpected internal error ({type(exc).__name__}: {exc}). "
                    "Please report it with the traceback printed on stderr.",
                    EXIT_INTERNAL, reason="internal_error")))
            else:
                typer.echo(f"error: unexpected internal error ({type(exc).__name__}: {exc}). "
                           "Please report it with the traceback above.", err=True)
            sys.exit(EXIT_INTERNAL)


MODES_HELP = ("A command never asks a question when an actor label is set (QCW_ACTOR or "
              "--actor), when --no-input is given or QCW_NO_INPUT=1 is set, when the output is "
              "JSON, or when standard input or standard output is not an interactive console. "
              "It then uses the safe default or stops with an error that names the option to "
              "pass. Only a person at a console is asked, and only before a consequential "
              "action.")
app = typer.Typer(cls=QcwGroup, no_args_is_help=True, add_completion=False,
                  help="Quachem Workbench: run quantum-chemistry jobs. "
                  + MODES_HELP + " " + EXIT_HELP)


def _print_version(wanted: bool) -> None:
    if wanted:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def _root(version: Annotated[bool, typer.Option(
        "--version", callback=_print_version, is_eager=True,
        help="Print the workbench's version and exit.")] = False) -> None:
    pass



engine_app = typer.Typer(no_args_is_help=True, help="Build and inspect the engine image.")
app.add_typer(engine_app, name="engine")
start_cmd.register(app)
service_cmds.register(app)
project_cmds.register(app)
molecule_cmds.register(app)
job_cmds.register(app)
# Adds the NMR commands to jobs and sets, and the reaction-set commands to sets.
from . import nmr_cmds, reaction_cmds  # noqa: E402,F401

admin_cmds.register(app)
edit_cmds.register(app)
script_cmds.register(app)
qmmm_cmds.register(app)
periodic_cmds.register(app)
portal_cmds.register(app)


def make_executor(image: str):
    return LocalDockerExecutor(image)


def _interrupt_signals() -> list[int]:
    """SIGTERM everywhere, and SIGBREAK on Windows, where CTRL_BREAK_EVENT is the signal a
    parent can send to a child in its own process group."""
    signals = [signal.SIGTERM]
    if hasattr(signal, "SIGBREAK"):
        signals.append(signal.SIGBREAK)
    return signals


@contextmanager
def _signals_as_interrupt() -> Iterator[None]:
    """Let SIGTERM (and SIGBREAK on Windows) stop a run the same way Ctrl-C does, so its
    unfinished jobs are cancelled. The previous handlers are restored when the block ends."""
    def handler(signum, frame):
        raise KeyboardInterrupt

    previous: dict[int, object] = {}
    try:
        for signum in _interrupt_signals():
            previous[signum] = signal.signal(signum, handler)
    except ValueError:  # not the main thread
        pass
    try:
        yield
    finally:
        for signum, old in previous.items():
            signal.signal(signum, old)


def _cancel_submission(client, sub: dict, ids: list[str]) -> None:
    """Cancel a submission's jobs. A set is cancelled with one request; a submission of one
    molecule has no set."""
    cancels = ([f"/sets/{sub['set_id']}/cancel"] if sub["set_id"] is not None
               else [f"/jobs/{job_id}/cancel" for job_id in ids])
    for path in cancels:
        try:
            client.post(path)
        except (ApiError, ServiceUnavailable):
            pass  # the job ended meanwhile, or the service went away; its state is read next


def _cancel_waiting(client, sub: dict, as_json: bool) -> tuple[str, int] | None:
    """For --no-approval-wait: cancel the submission's jobs that still wait for the researcher's
    approval. The service cancels only those, so a job approved in the meantime keeps its place.
    When every job of the submission was cancelled the command ends here with exit 2; otherwise
    it names the cancelled jobs, and the run waits for the others and exits 2 at the end."""
    cancelled = common.api(as_json, lambda: client.post(
        f"/submissions/{sub['submission_id']}/cancel-waiting"))
    if not cancelled:
        return None
    reasons = "; ".join(dict.fromkeys(r for j in cancelled
                                      for r in (*j["submission_reasons"], *j["approval_reasons"])))
    if len(cancelled) == len(sub["jobs"]):
        _fail(f"the jobs need the researcher's approval ({reasons}) and were cancelled because "
              "of --no-approval-wait", EXIT_INPUT, as_json)
    names = ", ".join(j["name"] for j in cancelled)
    verb = "needs" if len(cancelled) == 1 else "need"
    message = (f"{len(cancelled)} of the {len(sub['jobs'])} jobs ({names}) {verb} the "
               f"researcher's approval ({reasons}) and {'was' if len(cancelled) == 1 else 'were'} "
               "cancelled because of --no-approval-wait")
    typer.echo(f"qcw: {message}; the other jobs run as usual", err=True)
    return (f"{message}.", EXIT_INPUT)


@app.command(help=(
    "Submit every molecule in INPUT_FILE through the workbench service, wait for the jobs and "
    "print their results. Jobs go to the project in --out (created and registered when new) or "
    "to --project. Each job gets a new folder, so an earlier result is never overwritten. "
    "Jobs above the approval limits, and every script an agent submits, wait for the "
    "researcher's approval in the workbench window. In non-interactive mode (an actor label, "
    "--no-input, --json, or no console) the command stops with exit code 9 once every "
    "unfinished job waits for approval, saying how to check the jobs, which stay queued; "
    "--wait-for-approval keeps waiting instead. With --no-approval-wait the jobs that wait are "
    "cancelled, the others run, and the command exits 2. "
    "A job input with a \\[script] table runs your own PySCF script, and the end of the run "
    "prints the energies and values it reported, labelled \"Computed by your script\". "
    "With --target stub, on a service started with qcw service start --demo, the jobs get "
    "labelled stand-in results and no calculation is run. "
    "Example: qcw run examples/water-opt-freq.toml --out results --json"))
def run(
    input_file: Annotated[Path, typer.Argument(help="TOML job input, for example "
                                               "examples/water-opt-freq.toml")],
    out: Annotated[Path, typer.Option(help="Project folder for the jobs")] = Path("results"),
    project: Annotated[str | None, typer.Option(help="Project name or ID, instead of "
                                                     "--out")] = None,
    device: Annotated[DeviceChoice | None, typer.Option(help="Where to run: " + ", ".join(DEVICES))
                      ] = None,
    target: Annotated[str, typer.Option(help="Compute target, for example local, or stub when "
                                             "the service runs with --demo")] = "local",
    timeout: Annotated[float | None, typer.Option(help="Stop waiting after this many seconds; "
                                                       "the jobs stay queued")] = None,
    no_approval_wait: Annotated[bool, typer.Option(
        "--no-approval-wait", help="Cancel the jobs that need the researcher's approval and "
        "exit 2 instead of waiting for them, for unattended runs")] = False,
    wait_for_approval: job_cmds.WaitForApprovalOption = False,
    actor: ActorOption = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON (schema qcw.run.v1)")] = False,
) -> None:
    if no_approval_wait and wait_for_approval:
        _fail("give --no-approval-wait or --wait-for-approval, not both", EXIT_INPUT, as_json)
    text, files, script_files = job_cmds.read_input(input_file, as_json,
                                                    device.value if device else None)
    client = common.service(actor, as_json)
    stop_for_approval = job_cmds.stops_for_approval(wait_for_approval, as_json)
    if timeout is not None:  # also bounds a wait for a service that is not ready
        client.deadline = time.monotonic() + timeout
    project_ref = project or common.api(as_json,
                                        lambda: job_cmds.project_for_folder(client, out))
    body = {"project": project_ref, "input_toml": text, "files": files, "target": target,
            "device": device.value if device else None}
    if script_files:  # the service reads the script and its inputs from the request
        body["script_files"] = script_files
    sub = common.api(as_json, lambda: client.post("/submissions", body))
    ids = [job["job_id"] for job in sub["jobs"]]
    if not as_json:
        typer.echo(f"qcw: submitted {len(ids)} job(s) to target {target}; waiting for them to "
                   "finish", err=True)
        for line in job_cmds.size_warnings(sub["jobs"]):
            typer.echo(f"qcw: {line}", err=True)
    error: tuple[str, int] | None = None
    if sub["waiting_job_ids"] and no_approval_wait:
        error = _cancel_waiting(client, sub, as_json)
    elif sub["waiting_job_ids"] and not stop_for_approval:
        text = job_cmds.waiting_text(sub) or ""
        typer.echo(f"qcw: {text[:1].lower()}{text[1:]}", err=True)
    with _signals_as_interrupt():
        try:
            jobs, outcome = common.api(as_json, lambda: job_cmds.wait_for(
                client, ids, timeout=timeout, stop_when_unavailable=True,
                stop_when_awaiting_approval=stop_for_approval))
        except KeyboardInterrupt:
            outcome, jobs = "interrupted", []
    unavailable = sorted({h["message"] for job in jobs for h in job["holds"]
                          if h["code"] == "target_unavailable"})
    if outcome in ("interrupted", "engine_unavailable"):
        _cancel_submission(client, sub, ids)
        found = common.api(as_json, lambda: job_cmds.fetch_jobs(client, ids))
        jobs = [found[j] for j in ids]
    entries = [job_cmds.run_entry(client, job) for job in jobs]
    approval = None
    reason = None
    if outcome == "awaiting_approval":
        approval = job_cmds.approval_wait(client, jobs)
        error, reason = (approval["message"], EXIT_APPROVAL), "awaiting_approval"
    elif outcome == "interrupted":
        error = ("Interrupted; the unfinished jobs were cancelled.", EXIT_INTERRUPTED)
    elif outcome == "engine_unavailable":
        error = (f"The engine is unavailable ({'; '.join(unavailable)}); the jobs were "
                 "cancelled.", EXIT_ENGINE)
    elif outcome == "timeout":
        error = (f"Stopped waiting after {timeout:g} s; the unfinished jobs stay queued.",
                 EXIT_TIMEOUT)
    if outcome == "engine_unavailable" and not any(e["status"] in ("completed", "failed")
                                                   for e in entries):
        _fail(error[0], error[1], as_json)
    if as_json:
        doc: dict = {"jobs": entries, "approval": approval}
        if error is not None:
            doc["error"] = _error_document(*error, **({"reason": reason} if reason else {}))
        typer.echo(json.dumps(document("qcw.run.v1", **doc), indent=2))
    else:
        for entry in entries:
            typer.echo(f"{entry['molecule']} in {entry['directory']}")
            _print_job(entry)
        if error is not None:
            typer.echo(f"error: {error[0]}", err=True)
        calculations = [e for e in entries if e.get("kind", "calculation") == "calculation"]
        if calculations:
            plain = ", ".join(setting_label(k)
                              for k in calculations[0]["provisional_defaults"])
            typer.echo("All results are gas-phase values. Provisional defaults, pending a "
                       f"chemist's review: {plain}.")
    if error is not None:
        raise typer.Exit(error[1])
    raise typer.Exit(EXIT_FAILED if any(e["status"] != "completed" for e in entries)
                     else EXIT_OK)


def _print_ground_state(entry: dict, label: str) -> None:
    line = f"  {label}: E = {entry['energy_hartree']:.10f} hartree"
    if entry["is_minimum"] is False:
        line += "  " + not_minimum_label(entry["imaginary_count"], entry.get("task"),
                                         entry.get("not_minimum_cause"))
    typer.echo(line)
    if entry.get("stand_in"):
        typer.echo("  STAND-IN VALUES from the stub engine: no calculation was run, so they "
                   "must not be reported as results")
    thermo = entry.get("thermochemistry")
    if thermo:
        typer.echo(
            f"  thermochemistry at {thermo['temperature_k']:.10g} K and "
            f"{thermo['pressure_pa']:.10g} Pa (point group {thermo['point_group']}, symmetry "
            f"number {thermo['symmetry_number']}):")
        rows = (("zero-point energy (a correction to E)", thermo["zpe_hartree"]),
                ("enthalpy H (absolute, includes E)", thermo["enthalpy_hartree"]),
                ("Gibbs energy G (absolute, includes E)", thermo["gibbs_hartree"]))
        for name, value in rows:
            typer.echo(f"    {name:<38} {value:.10f} hartree")
    for warning in entry["warnings"]:
        typer.echo(f"  warning: {warning}")


def _print_script_entry(entry: dict) -> None:
    """A finished script job's end-of-run lines: the trust label, how the script ended, the
    energies and values it reported by label, and its files."""
    script = entry["script"]
    typer.echo(f"  {script['trust_label']}: {script['name']}")
    if entry.get("stand_in"):
        typer.echo("  STAND-IN VALUES from the stub engine: no script was run, so they must "
                   "not be reported as results")
    if entry["status"] == "completed":
        typer.echo("  completed (exit code 0)")
    else:
        failure = entry["failure"]
        code = "" if script["exit_code"] is None else f", exit code {script['exit_code']}"
        typer.echo(f"  failed ({failure['reason']}{code}): {failure['message']}")
    reported = script["reported"]
    for energy in reported["energies"]:
        method = f" ({energy['method']})" if energy.get("method") else ""
        typer.echo(f"  {energy['label']}: E = {energy['energy_hartree']:.10f} hartree{method}")
    for structure in reported["structures"]:
        typer.echo(f"  structure {structure['label']}: {len(structure['elements'])} atoms")
    for value in reported["values"]:
        unit = f" {value['unit']}" if value.get("unit") else ""
        typer.echo(f"  {value['label']}: {value['value']}{unit}")
    if script["files"]:
        typer.echo(f"  {len(script['files'])} output file(s); copy them with qcw jobs files "
                   f"{entry['job_id']}")
    for warning in entry["warnings"]:
        typer.echo(f"  warning: {warning}")


def _print_job(entry: dict) -> None:
    if entry.get("script") is not None:
        _print_script_entry(entry)
        return
    if entry.get("summary_lines"):
        for line in entry["summary_lines"]:
            typer.echo(f"  {line}")
        return
    if entry["status"] == "completed":
        _print_ground_state(entry, "completed")
        return
    # Result forbids a failed result without a failure (core/result.py, Result._consistent),
    # but an entry built from other paths can lack one, so the detail is optional here.
    failure = entry.get("failure") or {"reason": entry["status"],
                                       "message": "no failure detail was recorded"}
    typer.echo(f"  {entry['status']} ({failure['reason']}): {failure['message']}")
    for suggestion in failure.get("suggestions", []):
        typer.echo(f"    - {suggestion}")
    # A failed UV-Vis step keeps the finished ground-state task's results (Result.
    # keeps_ground_state); they are printed after the failure, which stays the job's status.
    if entry.get("ground_state_kept"):
        typer.echo("  the ground-state calculation finished and its results are kept:")
        _print_ground_state(entry, "ground state")


TS_DEVICES = ("Transition-state searches (task = \"ts\") and relaxed scans (task = \"scan\") use "
              "each method's gradients and Hessians, so they run on the devices listed above, as "
              "optimisations and frequencies do. The GPU search is not yet compared with the CPU "
              "(tests/engine/test_engine_ts_gpu.py).")


@app.command(help="List the offered methods, the UV-Vis and NMR methods and the ones each step "
             "refuses with the reason, the chemistry defaults with their sources, and the "
             "solvents a UV-Vis step can name.")
def methods(as_json: Annotated[bool, typer.Option("--json", help="Print JSON (schema "
                                                  "qcw.methods.v1)")] = False) -> None:
    from ..core.methods import NMR_METHODS, NMR_REFUSED, UV_VIS_METHODS, UV_VIS_REFUSED
    from ..core.nmr_step import NMR_DEFAULTS
    from ..core.solvents import all_solvents
    from ..core.uvvis import uv_vis_defaults

    data = {
        "schema": "qcw.methods.v1",
        "methods": [{"name": m.name, "display": m.display, "default_basis": m.default_basis,
                     "gpu_enabled": m.gpu_enabled, "cpu_gradients": m.cpu_gradients,
                     "notes": m.notes, "source": m.source}
                    for m in METHODS.values()],
        "defaults": {k: asdict(d) | {"label": setting_label(k)} for k, d in DEFAULTS.items()},
        "uv_vis_methods": [{"name": m.name, "display": m.display,
                            "default_basis": m.default_basis, "basis_fixed": m.basis_fixed,
                            "gpu_enabled": m.gpu_enabled, "pcm_gpu_enabled": m.pcm_gpu_enabled,
                            "notes": m.notes, "source": m.source}
                           for m in UV_VIS_METHODS.values()],
        "uv_vis_refused": [{"name": k, "display": METHODS[k].display, "reason": reason}
                           for k, reason in UV_VIS_REFUSED.items()],
        "uv_vis_defaults": {k: asdict(d) | {"label": uv_vis_setting_label(k)}
                            for k, d in uv_vis_defaults().items()},
        "nmr_methods": [{"name": m.name, "display": m.display,
                         "default_basis": m.default_basis,
                         "gpu_enabled": m.gpu_supported and m.gpu_enabled, "notes": m.notes,
                         "source": m.source, "gpu_source": m.gpu_source}
                        for m in NMR_METHODS.values()],
        "nmr_refused": [{"name": k, "display": METHODS[k].display, "reason": reason}
                        for k, reason in NMR_REFUSED.items()],
        "nmr_defaults": {k: asdict(d) for k, d in NMR_DEFAULTS.items()},
        "solvents": [asdict(s) for s in all_solvents()],
    }
    if as_json:
        typer.echo(json.dumps(data, indent=2))
        return
    for m in data["methods"]:
        if not m["gpu_enabled"]:
            devices = "CPU only"
        elif not m["cpu_gradients"]:
            devices = "GPU (CPU single points only)"
        else:
            devices = "GPU and CPU"
        typer.echo(f"{m['name']:<12} {m['display']:<14} {devices}")
        typer.echo(f"    {m['notes']}")
    typer.echo("")
    typer.echo(TS_DEVICES)
    typer.echo("")
    typer.echo("UV-Vis methods ([calculation.uv_vis] method):")
    for m in data["uv_vis_methods"]:
        if not m["gpu_enabled"]:
            devices = "CPU only"
        elif not m["pcm_gpu_enabled"]:
            devices = "GPU and CPU (CPU only with a solvent)"
        else:
            devices = "GPU and CPU, with or without a solvent"
        typer.echo(f"{m['name']:<12} {m['display']:<14} {devices}")
        typer.echo(f"    {m['notes']}")
    typer.echo("")
    typer.echo("Methods the UV-Vis step refuses:")
    for r in data["uv_vis_refused"]:
        typer.echo(f"{r['name']:<12} {r['display']:<14} {r['reason']}")
    typer.echo("")
    typer.echo("NMR methods ([calculation.nmr] method):")
    for m in data["nmr_methods"]:
        devices = "GPU and CPU" if m["gpu_enabled"] else "CPU only"
        typer.echo(f"{m['name']:<12} {m['display']:<14} {devices}")
        typer.echo(f"    {m['notes']}")
    typer.echo("")
    typer.echo("Methods the NMR step refuses:")
    for r in data["nmr_refused"]:
        typer.echo(f"{r['name']:<12} {r['display']:<14} {r['reason']}")
    typer.echo("")
    typer.echo(f"{len(data['solvents'])} solvents can be named for a UV-Vis step; qcw methods "
               "--json lists them with their dielectric constants.")


VariantChoiceOption = StrEnum("VariantChoiceOption", {v.upper().replace("-", "_"): v
                                                      for v in VARIANTS})


def _docker_text(args: list[str], as_json: bool, failure: str) -> str:
    """Run a short Docker command and return its output; a missing Docker or a failed command
    stops qcw with exit code 4, the failure text naming what went wrong."""
    try:
        proc = subprocess.run(["docker", *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", **hidden_window_options())
    except FileNotFoundError:
        _fail("Docker was not found. Install Docker Desktop and retry.", EXIT_ENGINE, as_json)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        _fail(f"{failure}: {detail or f'exit code {proc.returncode}'}", EXIT_ENGINE, as_json)
    return (proc.stdout or "").strip()


def _stream_docker(command: list[str], as_json: bool) -> None:
    """Run docker pull or docker build with its output on stderr, so that stdout keeps only
    the command's own result. A build that fails names the step it stopped at."""
    action = command[1]
    step = "starting the build" if action == "build" else None
    try:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        _fail("Docker was not found. Install Docker Desktop and retry.", EXIT_ENGINE, as_json)
    try:
        for line in proc.stdout:
            typer.echo(line.rstrip("\n"), err=True)
            if action == "build" and re.match(r"#\d+ \[", line):
                step = line.strip()
        code = proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        _fail(f"The engine {'build' if action == 'build' else 'download'} was interrupted.",
              EXIT_INTERRUPTED, as_json)
    if code != 0:
        _fail(f"docker {action} failed with exit code {code}"
              + (f" at step: {step}" if step else ""), EXIT_ENGINE, as_json)


def _pull_engine(record: dict, arch: str, variant: str, tag: str, as_json: bool) -> str:
    """Pull the image of `variant` for `arch` by the manifest digest that the release record
    gives, check its image ID and architecture against the record, and tag it `tag`. Returns
    the pull reference."""
    try:
        image = find_image(record, arch, variant)
    except ReleaseRecordError as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)
    reference = image.pull_reference
    typer.echo(f"downloading the {variant} image for {arch}: {image.tag_reference} "
               f"({image.manifest_digest})", err=True)
    _stream_docker(["docker", "pull", "--platform", image.platform, reference], as_json)
    pulled = _docker_text(["image", "inspect", "--format", PULLED_FORMAT, reference], as_json,
                          f"docker image inspect {reference} failed")
    try:
        check_pulled(image, pulled, tag)
    except ReleaseRecordError as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)
    _docker_text(["tag", reference, tag], as_json, f"docker tag {tag} failed")
    return reference


def _build_engine(arch: str, variant: str, tag: str, jobs: int, as_json: bool) -> None:
    dockerfile = REPO_ROOT / "container" / "engine" / "Dockerfile"
    if not dockerfile.is_file():
        _fail("qcw engine build --from-source needs a source checkout of Quachem Workbench. "
              "Download the published image with: qcw engine build", EXIT_ENGINE, as_json)
    typer.echo(f"building the {variant} image for {arch}", err=True)
    _stream_docker(["docker", "build", "-f", str(dockerfile), "--target", f"engine-{variant}",
                    "-t", tag, "--build-arg", f"BUILD_JOBS={jobs}",
                    "--build-arg", f"ENGINE_VERSION={ENGINE_VERSION}", str(REPO_ROOT)], as_json)


@engine_app.command("build", help="Get the engine image for this computer: download the image "
                    "this release publishes, pulled by digest and checked against the release "
                    "record, or build it from this source checkout with --from-source. The gpu "
                    "image is chosen on a computer with an NVIDIA GPU where one exists for its "
                    "architecture, and the cpu image otherwise. Docker's output goes to stderr.")
def engine_build(
    tag: Annotated[str, typer.Option()] = DEFAULT_IMAGE,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON (schema "
                                          "qcw.engine-build.v1)")] = False,
    variant: Annotated[VariantChoiceOption | None, typer.Option(
        help="The image variant; -full adds the QM/MM and Materials add-ons. Chosen from this "
             "computer's architecture and GPU when not given.")] = None,
    from_source: Annotated[bool, typer.Option("--from-source", help="Build the image from "
                                              "this source checkout instead of downloading "
                                              "it.")] = False,
    jobs: Annotated[int, typer.Option(min=1, help="With --from-source: parallel compile jobs "
                                      "for the stages that compile code. Each job can use "
                                      "several GB of memory, so 2 suits a machine with "
                                      "16 GB.")] = 2,
) -> None:
    server_arch = _docker_text(["version", "--format", "{{.Server.Arch}}"], as_json,
                               "Docker is not running or cannot be reached")
    try:
        arch = normalise_arch(server_arch)
    except ValueError as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)
    setting = variant.value if variant is not None else "auto"
    has_gpu = shutil.which("nvidia-smi") is not None
    if from_source:
        choice = choose_variant(arch, has_gpu, setting)
    else:
        try:
            record = check_record(download_record(__version__), engine_version=ENGINE_VERSION)
        except ReleaseRecordError as exc:
            _fail(str(exc), EXIT_ENGINE, as_json)
        choice = choose_variant(arch, has_gpu, setting, record=record)
    if choice.note:
        typer.echo(choice.note, err=True)
    if from_source:
        _build_engine(arch, choice.variant, tag, jobs, as_json)
        source = "from-source"
    else:
        source = _pull_engine(record, arch, choice.variant, tag, as_json)
    try:
        ref = make_executor(tag).image_reference()
    except EngineUnavailable as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)
    if as_json:
        typer.echo(json.dumps({"schema": "qcw.engine-build.v1", "image": ref.reference,
                               "digest": ref.digest, "source": source, "architecture": arch,
                               "variant": choice.variant}))
    else:
        typer.echo(f"{'built' if from_source else 'downloaded'} {ref.reference} {ref.digest} "
                   f"({choice.variant} image for {arch})")


@engine_app.command("info", help="Show the engine image this version uses, whether it is built, "
                    "and the GPU that the engine container sees, with the launch mode the "
                    "runner would use. The GPU probe runs inside the engine container with no "
                    "network.")
def engine_info(
    image: Annotated[str, typer.Option()] = DEFAULT_IMAGE,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON (schema "
                                          "qcw.engine-info.v1)")] = False,
) -> None:
    executor = make_executor(image)
    try:
        ref = executor.image_reference()
        probe = executor.probe_gpu()
    except EngineUnavailable as exc:
        _fail(str(exc), EXIT_ENGINE, as_json)
    gpu = probe.gpu
    usable = gpu_is_usable(gpu)
    info = {
        "found": gpu is not None,
        **({k: getattr(gpu, k) for k in ("name", "compute_capability", "total_memory_bytes",
                                         "driver_version", "runtime_version",
                                         "concurrent_managed_access")}
           if gpu else dict.fromkeys(("name", "compute_capability", "total_memory_bytes",
                                      "driver_version", "runtime_version",
                                      "concurrent_managed_access"))),
        "usable": usable,
        "reason": None if usable else no_gpu_reason(gpu, probe.reason),
        "launch_mode": launch_mode(gpu, probe.patches) if usable else None,
        "engine_patches": [p.name for p in probe.patches],
        "engine_patch_error": probe.patch_error,
    }
    if as_json:
        typer.echo(json.dumps({"schema": "qcw.engine-info.v1", "image": ref.reference,
                               "digest": ref.digest, "gpu": info}))
        return
    typer.echo(f"{ref.reference} {ref.digest}")
    if gpu is None:
        typer.echo(f"GPU: not usable: {info['reason']}")
        return
    typer.echo(f"GPU: {gpu.name}, compute capability {gpu.compute_capability}, "
               f"{gpu.total_memory_bytes / 2**30:.1f} GiB, CUDA driver "
               f"{cuda_version_text(gpu.driver_version)}, CUDA runtime "
               f"{cuda_version_text(gpu.runtime_version)}")
    if probe.patch_error:
        typer.echo(f"Engine patch record: not usable: {probe.patch_error}")
    if usable:
        if info["launch_mode"] == "synchronous":
            mode = "synchronous kernel launches, because the GPU lacks concurrent managed access"
        elif not gpu.concurrent_managed_access:
            mode = ("normal kernel launches, because the engine's Libxc keeps its data in host "
                    "memory (patch libxc-host-memory)")
        else:
            mode = "normal kernel launches"
        typer.echo(f"GPU usable: yes; GPU jobs use {mode}")
    else:
        typer.echo(f"GPU usable: no: {info['reason']}")


if __name__ == "__main__":
    sys.exit(app())
