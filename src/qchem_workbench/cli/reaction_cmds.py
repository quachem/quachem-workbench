"""The reaction-set commands: submit a reactant, a transition-state guess and a product from one
job file, assemble a set from finished jobs, and print a set's barrier table."""

import tomllib
from pathlib import Path
from typing import Annotated, Literal

import typer

from ..core.units import KCAL_TO_KJ
from . import common
from .common import EXIT_INPUT, ActorOption, JsonOption, api, emit, fail
from .documents import document
from .job_cmds import _print_set, _print_submission, _url, sets_app

ROLE_TASK = {"reactant": "opt-freq", "product": "opt-freq", "reactant-complex": "opt-freq",
             "product-complex": "opt-freq", "ts": "ts"}


def _read(job_file: Path, as_json: bool) -> tuple[str, dict, dict[str, str]]:
    """The job file's text, its parsed data and the XYZ files its molecules name."""
    try:
        text = job_file.read_text(encoding="utf-8")
        data = tomllib.loads(text)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        fail(f"{job_file}: {exc}", EXIT_INPUT, as_json)
    files = {}
    for molecule in data.get("molecule") or []:
        name = molecule.get("xyz_file") if isinstance(molecule, dict) else None
        if name:
            try:
                files[name] = (job_file.parent / name).read_text(encoding="utf-8")
            except OSError as exc:
                fail(f"{job_file}: cannot read {name}: {exc}", EXIT_INPUT, as_json)
    return text, data, files


@sets_app.command("reaction-submit", help="Submit a reaction set from one job file whose "
                  "\\[calculation] has no task and whose molecules each have a role (reactant, "
                  "product, ts, reactant-complex or product-complex): the reactants and products "
                  "run as opt-freq and the transition-state guess as ts. --dry-run lists the "
                  "roles without submitting. Example: qcw sets reaction-submit "
                  "examples/ts-hcn-isomerisation.toml --project Reactions")
def reaction_submit(job_file: Annotated[Path, typer.Argument(help="Job file")],
                    project: Annotated[str, typer.Option("--project",
                                                         help="Project name or ID")],
                    name: Annotated[str | None, typer.Option(
                        "--name", help="The set's name; the file's name by default")] = None,
                    target: Annotated[str, typer.Option("--target",
                                                        help="Compute target")] = "local",
                    dry_run: Annotated[bool, typer.Option(
                        "--dry-run", help="List each molecule's role and task")] = False,
                    actor: ActorOption = None, as_json: JsonOption = False) -> None:
    text, data, files = _read(job_file, as_json)
    if dry_run:
        rows = [{"name": m.get("name"), "role": m.get("role"),
                 "task": ROLE_TASK.get(m.get("role"))} for m in data.get("molecule") or []]
        emit(document("qcw.reaction-plan.v1", molecules=rows), as_json, lambda: [
            typer.echo(f"{r['name']}: {r['role'] or 'no role'}, runs as {r['task'] or '-'}")
            for r in rows])
        return
    client = common.service(actor, as_json)
    sub = api(as_json, lambda: client.post(_url("sets", "reaction"), {
        "project": project, "name": name or job_file.stem, "input_toml": text,
        "files": files, "target": target}))
    emit(document("qcw.submit.v1", **sub), as_json, lambda: _print_submission(sub))


@sets_app.command("reaction-create", help="Assemble a reaction set from jobs that have finished, "
                  "without running them again: one transition state, one or more reactants and, "
                  "if you have them, products and complexes. Repeat --reactant or --product with "
                  "the same job to count it twice. The jobs need the same method, basis set and "
                  "grid. Example: qcw sets reaction-create --project Reactions --name \"HCN to "
                  "HNC\" --reactant JOB --ts JOB --product JOB")
def reaction_create(project: Annotated[str, typer.Option("--project",
                                                         help="Project name or ID")],
                    name: Annotated[str, typer.Option("--name", help="The set's name")],
                    ts: Annotated[str, typer.Option("--ts", help="Job ID of the transition "
                                                                 "state")],
                    reactant: Annotated[list[str], typer.Option(
                        "--reactant", help="Job ID of a reactant; repeatable")],
                    product: Annotated[list[str] | None, typer.Option(
                        "--product", help="Job ID of a product; repeatable")] = None,
                    reactant_complex: Annotated[str | None, typer.Option(
                        "--reactant-complex", help="Job ID of the reactant complex")] = None,
                    product_complex: Annotated[str | None, typer.Option(
                        "--product-complex", help="Job ID of the product complex")] = None,
                    actor: ActorOption = None, as_json: JsonOption = False) -> None:
    members = [{"job_id": job, "role": role, "count": jobs.count(job)}
               for role, jobs in (("reactant", reactant), ("ts", [ts]),
                                  ("product", product or []),
                                  ("reactant-complex", [reactant_complex]),
                                  ("product-complex", [product_complex]))
               for job in dict.fromkeys(jobs) if job is not None]
    client = common.service(actor, as_json)
    body = api(as_json, lambda: client.post(_url("sets", "reaction", "from-jobs"), {
        "project": project, "name": name, "members": members}))
    emit(document("qcw.set.v1", set=body), as_json, lambda: _print_set(body))


def _number(value: float | None, kcal: bool) -> str:
    if value is None:
        return "-"
    return f"{value / KCAL_TO_KJ:.2f}" if kcal else f"{value:.1f}"


def _print_table(t: dict, kcal: bool) -> None:
    unit = "kcal/mol" if kcal else "kJ/mol"
    for m in t["members"]:
        typer.echo(f"{m['role']:<17}{m['name']}  ({m['state']}"
                   + (f", {m['stationary_point']}" if m["stationary_point"] else "") + ")")
    if t["refusal"]:
        typer.echo(t["refusal"])
    for w in t["warnings"]:
        typer.echo(w)
    if t["rows"]:
        typer.echo(f"\n{'':<16}{'forward':>10}{'reverse':>10}{'reaction':>10}  ({unit})")
        for r in t["rows"]:
            typer.echo(f"{r['quantity']:<16}{_number(r['forward_kj'], kcal):>10}"
                       f"{_number(r['reverse_kj'], kcal):>10}{_number(r['reaction_kj'], kcal):>10}")
    for rate in t["rates"]:
        half = f", half-life {rate['half_life_s']:.3g} s" if rate["half_life_s"] else ""
        typer.echo(f"{rate['direction']} rate: {rate['k']:.3g} {rate['unit']}{half}")
    if t["connection"]["text"]:
        typer.echo(t["connection"]["text"])
    for n in t["notes"]:
        typer.echo(n)


@sets_app.command("barrier", help="Print a reaction set's barrier table: the forward, reverse and "
                  "reaction energies, the rates, whether the IRC connects the transition state to "
                  "the reactants and products, and why a barrier cannot be computed. Without "
                  "options it uses the choices saved with the set. Example: qcw sets barrier SET "
                  "--thermo qrrho --standard-state 1M")
def barrier(set_id: Annotated[str, typer.Argument(help="Set ID")],
            thermo: Annotated[Literal["rrho", "qrrho"] | None, typer.Option(
                "--thermo", help="rrho or qrrho Gibbs energies")] = None,
            standard_state: Annotated[Literal["1atm", "1M"] | None, typer.Option(
                "--standard-state", help="1atm or 1M")] = None,
            wigner: Annotated[bool | None, typer.Option(
                "--wigner/--no-wigner", help="Apply the Wigner tunnelling correction")] = None,
            kcal: Annotated[bool, typer.Option("--kcal", help="Print kcal/mol")] = False,
            as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    table = api(as_json, lambda: client.get(
        _url("sets", set_id, "reaction"), thermo=thermo, standard_state=standard_state,
        wigner=None if wigner is None else str(wigner).lower()))
    emit(document("qcw.barrier.v1", set_id=set_id, table=table), as_json,
         lambda: _print_table(table, kcal))


@sets_app.command("reaction-choices", help="Show or save a reaction set's display choices: the "
                  "Gibbs energies (rrho or qrrho), the standard state (1atm or 1M), the Wigner "
                  "correction and the unit, which the set page and qcw sets barrier use. "
                  "Example: qcw sets reaction-choices SET --thermo qrrho --unit kcal")
def reaction_choices(set_id: Annotated[str, typer.Argument(help="Set ID")],
                     thermo: Annotated[Literal["rrho", "qrrho"] | None,
                                       typer.Option("--thermo")] = None,
                     standard_state: Annotated[Literal["1atm", "1M"] | None,
                                               typer.Option("--standard-state")] = None,
                     wigner: Annotated[bool | None, typer.Option("--wigner/--no-wigner")] = None,
                     unit: Annotated[Literal["kj", "kcal"] | None,
                                     typer.Option("--unit")] = None,
                     actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    route = _url("sets", set_id, "reaction-annotations")
    saved = api(as_json, lambda: client.get(route))
    changes = {k: v for k, v in (("thermo", thermo), ("standard_state", standard_state),
                                 ("wigner", wigner), ("unit", unit)) if v is not None}
    if changes:
        body = {k: saved[k] for k in ("thermo", "standard_state", "wigner", "unit")} | changes
        saved = api(as_json, lambda: client.put(route, body))
    emit(document("qcw.reaction-choices.v1", set_id=set_id, choices=saved), as_json,
         lambda: typer.echo(", ".join(f"{k} {saved[k]}" for k in
                                      ("thermo", "standard_state", "wigner", "unit"))))
