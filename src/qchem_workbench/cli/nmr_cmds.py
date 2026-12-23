"""The NMR commands: a job's shifts and measured shifts, its shift exports and TMS reference, and
NMR sets of candidates and conformers."""

from pathlib import Path
from typing import Annotated, Literal

import typer

from . import common
from .common import EXIT_INPUT, ActorOption, JsonOption, api, emit, fail
from .documents import document
from .job_cmds import _url, jobs_app, read_input, sets_app

Nucleus = Literal["H", "C"]
NUCLEUS_NAME = {"H": "1H", "C": "13C"}


def parse_measured(line: str, *, atoms_allowed: bool = True) -> dict:
    """One --set value: a shift in ppm, then optional 1-based atom numbers separated by commas,
    then an optional label: "2.09 5,6,7 CH3", "7.26" or "77.2 CDCl3"."""
    parts = line.split()
    if not parts:
        raise ValueError("a measured shift needs a value in ppm")
    try:
        value = float(parts[0])
    except ValueError:
        raise ValueError(f"{parts[0]!r} is not a shift in ppm") from None
    atoms: list[int] = []
    rest = parts[1:]
    if rest and all(p.strip().isdigit() for p in rest[0].split(",") if p.strip()):
        atoms = [int(p) - 1 for p in rest[0].split(",") if p.strip()]
        if any(a < 0 for a in atoms):
            raise ValueError("atom numbers start at 1")
        rest = rest[1:]
        if atoms and not atoms_allowed:
            raise ValueError("atom numbers differ between candidates, so measured shifts for a "
                             "set cannot name atoms")
    return {"value_ppm": value, "atoms": atoms, "label": " ".join(rest)}


def _shift_text(value) -> str:
    return "—" if value is None else f"{value:.2f}"


def _shift_lines(data: dict, nuclei: list[str]) -> list[str]:
    lines = []
    for nucleus in nuclei:
        groups = [g for g in data["groups"] if g["element"] == nucleus]
        if not groups:
            continue
        conv = data["conversions"].get(nucleus)
        how = f"converted with {conv['kind']}" if conv else "shieldings only"
        lines.append(f"  {NUCLEUS_NAME[nucleus]} ({how})")
        lines.append(f"    {'group':<8}{'atoms':<16}{'count':>6}{'shielding':>12}{'shift':>10}")
        groups.sort(key=lambda g: -(g["shift_ppm"] if g["shift_ppm"] is not None else -1e9))
        for g in groups:
            atoms = ",".join(str(a + 1) for a in g["atoms"])
            lines.append(f"    {g['key']:<8}{atoms:<16}{g['count']:>6}"
                         f"{g['shielding_ppm']:>12.2f}{_shift_text(g['shift_ppm']):>10}")
        match = (data.get("match") or {}).get(nucleus)
        if match:
            lines.append(f"    Measured against computed (computed minus measured; "
                         f"MAE {_shift_text(match['mae_ppm'])} ppm, largest "
                         f"{_shift_text(match['max_abs_ppm'])} ppm):")
            for p in match["pairs"]:
                lines.append(f"      {p['value_ppm']:.2f} {p['label']}".rstrip()
                             + (f" -> {p['group']} {p['computed_ppm']:.2f} "
                                f"({p['difference_ppm']:+.2f}, {p['how']})" if p["group"]
                                else " (unpaired)"))
            lines.append(f"    {match['note']}")
    lines += [f"  {n}" for n in data["notes"]]
    lines += [f"  warning: {w}" for w in data["warnings"]]
    return lines


@jobs_app.command("nmr-shifts", help="Print a finished job's computed 1H and 13C shifts per "
                  "group of equivalent atoms, with the conversion that produced them (TMS at "
                  "the same level or a regression), the saved measured shifts paired with them, "
                  "and other nuclei's shieldings. Example: qcw jobs nmr-shifts ID --nucleus C")
def nmr_shifts(job_id: Annotated[str, typer.Argument(help="Job ID")],
               nucleus: Annotated[Literal["H", "C", "all"], typer.Option(
                   "--nucleus", help="H, C or all")] = "all",
               reference: Annotated[str | None, typer.Option(
                   "--reference", help="auto, tms, regression or published:<id>; without it, "
                   "the conversion saved with the job")] = None,
               as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = _url("jobs", job_id, "nmr") + (f"?reference={reference}" if reference else "")
    data = api(as_json, lambda: client.get(route))
    nuclei = ["H", "C"] if nucleus == "all" else [nucleus]

    def text() -> None:
        typer.echo(f"{job_id}: {data['level']}")
        for line in _shift_lines(data, nuclei):
            typer.echo(line)
    emit(document("qcw.nmr-shifts.v1", job_id=job_id, shifts=data), as_json, text)


@jobs_app.command("nmr-measured", help="List or save a job's measured NMR shifts, which the job "
                  "page's NMR view shows and saves too. Each --set value is one shift: a value "
                  "in ppm, then optional atom numbers (from 1, separated by commas) and an "
                  "optional label. --set replaces the nucleus's saved shifts. Example: qcw jobs "
                  "nmr-measured ID --nucleus H --set \"2.09 5,6,7 CH3\" --set \"7.26\"")
def nmr_measured(job_id: Annotated[str, typer.Argument(help="Job ID")],
                 nucleus: Annotated[Nucleus, typer.Option("--nucleus", help="H or C")] = "H",
                 set_: Annotated[list[str] | None, typer.Option(
                     "--set", help="A measured shift, such as \"2.09 5,6,7 CH3\"; repeat for "
                     "more")] = None,
                 clear: Annotated[bool, typer.Option(
                     "--clear", help="Remove the nucleus's saved shifts")] = False,
                 reference: Annotated[str | None, typer.Option(
                     "--reference", help="Save this conversion with the job: auto, tms, "
                     "regression or published:<id>")] = None,
                 actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if set_ and clear:
        fail("give --set or --clear, not both", EXIT_INPUT, as_json)
    try:
        entries = [parse_measured(line) for line in set_ or []]
    except ValueError as exc:
        fail(f"--set: {exc}", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    url = _url("jobs", job_id, "nmr-annotations")
    saved = api(as_json, lambda: client.get(url))
    if set_ or clear or reference is not None:
        measured = dict(saved["measured"])
        if set_ or clear:
            measured[nucleus] = entries
        body = {"measured": measured, "merges": saved["merges"], "splits": saved["splits"],
                "reference": reference or saved["reference"],
                "nucleus_view": saved["nucleus_view"], "base_updated_at": saved["updated_at"]}
        saved = api(as_json, lambda: client.put(url, body))

    def text() -> None:
        values = saved["measured"][nucleus]
        if not values:
            typer.echo(f"  No measured {NUCLEUS_NAME[nucleus]} shifts are saved with this job.")
        for v in values:
            atoms = ",".join(str(a + 1) for a in v["atoms"])
            typer.echo(f"  {v['value_ppm']:.2f} {atoms} {v['label']}".rstrip())
        typer.echo(f"  Conversion: {saved['reference']}")
    emit(document("qcw.nmr-annotations.v1", job_id=job_id, annotations=saved), as_json, text)


@jobs_app.command("nmr-export", help="Write a finished job's computed shifts of one nucleus as "
                  "CSV or a JCAMP-DX peak table, with the conversion and groups the NMR view "
                  "uses. Without --out the file is printed. Example: qcw jobs nmr-export ID "
                  "--nucleus C --format jcamp --out shifts.jdx")
def nmr_export(job_id: Annotated[str, typer.Argument(help="Job ID")],
               nucleus: Annotated[Nucleus, typer.Option("--nucleus", help="H or C")],
               fmt: Annotated[Literal["csv", "jcamp"], typer.Option(
                   "--format", help="csv or jcamp")] = "csv",
               out: Annotated[Path | None, typer.Option(
                   "--out", help="The file to write; without it the file is printed")] = None,
               as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = f"{_url('jobs', job_id, 'nmr', 'export')}?nucleus={nucleus}&format={fmt}"
    response = api(as_json, lambda: client.request("GET", route, raw=True))
    text = response.text
    if out is not None:
        out.resolve().write_text(text, encoding="utf-8", newline="\n")
    emit(document("qcw.nmr-export.v1", job_id=job_id, nucleus=nucleus, format=fmt,
                  path=str(out.resolve()) if out else None, text=None if out else text),
         as_json, lambda: typer.echo(f"wrote {out.resolve()}") if out
         else typer.echo(text, nl=False))


@jobs_app.command("nmr-reference", help="Submit a TMS reference job at a finished NMR job's "
                  "level, in the NMR references project, when none is pending or usable, and "
                  "print its job ID. Example: qcw jobs nmr-reference ID")
def nmr_reference(job_id: Annotated[str, typer.Argument(help="Job ID")],
                  actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    data = api(as_json, lambda: client.post(_url("jobs", job_id, "nmr", "reference"), {}))
    emit(document("qcw.nmr-reference.v1", job_id=job_id, **data), as_json,
         lambda: typer.echo(f"TMS reference job: {data['reference_job_id']}"))


# NMR sets -------------------------------------------------------------------------------------

@sets_app.command("nmr-submit", help="Submit an NMR set from a job file with [calculation.nmr]: "
                  "with a conformer search (the default), one job per conformer RDKit keeps for "
                  "each [[molecule]]; without one, each [[molecule]] is a conformer of the "
                  "candidate it names. --dry-run runs the search on this computer and prints the "
                  "conformers without submitting. Example: qcw sets nmr-submit menthol.toml "
                  "--project Terpenes")
def nmr_submit(job_file: Annotated[Path, typer.Argument(help="Job file")],
               project: Annotated[str, typer.Option("--project", help="Project name or ID")],
               name: Annotated[str | None, typer.Option(
                   "--name", help="The set's name; the file's name by default")] = None,
               conformer_search: Annotated[bool, typer.Option(
                   "--conformer-search/--no-conformer-search",
                   help="Search each candidate's conformers with RDKit")] = True,
               energy_window: Annotated[float | None, typer.Option(
                   "--energy-window-kj", help="Keep conformers within this many kJ/mol of the "
                   "lowest (default 25)")] = None,
               max_conformers: Annotated[int | None, typer.Option(
                   "--max-conformers", help="Keep at most this many conformers per candidate "
                   "(default 20)")] = None,
               dry_run: Annotated[bool, typer.Option(
                   "--dry-run", help="Print the conformers without submitting")] = False,
               target: Annotated[str, typer.Option("--target", help="Compute target")] = "local",
               actor: ActorOption = None, as_json: JsonOption = False) -> None:
    from ..chem.conformers import ConformerSettings, search_conformers
    from ..chem.materialise import build_molecules
    from ..core.inputfile import load_job_input

    text_in, files, _ = read_input(job_file, as_json)
    job = load_job_input(job_file)
    if job.calculation is None or job.calculation.nmr is None:
        fail("An NMR set needs a [calculation.nmr] section in its job file.", EXIT_INPUT,
             as_json)
    settings = {k: v for k, v in (("energy_window_kj_mol", energy_window),
                                  ("max_conformers", max_conformers)) if v is not None}
    if dry_run:
        rows = []
        for molecule in build_molecules(job):
            found = search_conformers(molecule, ConformerSettings(**settings))
            rows.append({"candidate": molecule.name, "conformers": [
                {"index": c.index, "relative_energy_kj_mol": c.relative_energy_kj_mol}
                for c in found.conformers], "warnings": list(found.warnings)})

        def dry_text() -> None:
            for row in rows:
                typer.echo(f"{row['candidate']}: {len(row['conformers'])} conformers")
                for c in row["conformers"]:
                    typer.echo(f"  conformer {c['index']}: "
                               f"{c['relative_energy_kj_mol']:.1f} kJ/mol above the lowest")
                for w in row["warnings"]:
                    typer.echo(f"  {w}")
        emit(document("qcw.nmr-conformers.v1", candidates=rows), as_json, dry_text)
        return
    client = common.service(actor, as_json)
    body = {"project": project, "name": name or job_file.stem, "input_toml": text_in,
            "files": files, "conformer_search": conformer_search,
            "conformer_settings": settings or None, "target": target}
    out = api(as_json, lambda: client.post("/api/v1/sets/nmr", body))

    def text() -> None:
        typer.echo(f"NMR set {out['set_id']}: {len(out['jobs'])} jobs")
        for s in out["conformer_searches"]:
            typer.echo(f"  {s['candidate']}: {s['kept']} conformers ({s['found_in_window']} in "
                       f"the window, {s['rotatable_bonds']} rotatable bonds)")
        for j in out["jobs"]:
            typer.echo(f"  {j['job_id']}  {j['name']}")
    emit(document("qcw.nmr-set-submission.v1", submission=out), as_json, text)


@sets_app.command("nmr-shifts", help="Print an NMR set's Boltzmann-averaged shifts per "
                  "candidate, each conformer's weight or why it was left out, and the candidates "
                  "ranked against the set's measured shifts. Example: qcw sets nmr-shifts SET")
def set_nmr_shifts(set_id: Annotated[str, typer.Argument(help="Job set ID")],
                   reference: Annotated[str | None, typer.Option(
                       "--reference", help="auto, tms, regression or published:<id>")] = None,
                   as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    route = _url("sets", set_id, "nmr") + (f"?reference={reference}" if reference else "")
    data = api(as_json, lambda: client.get(route))

    def text() -> None:
        for c in data["candidates"]:
            weights = c["weights_from"] or "no"
            typer.echo(f"{c['name']} ({weights} energies)")
            for r in c["conformers"]:
                why = (f"left out: {r['excluded_reason']}" if r["excluded_reason"]
                       else f"duplicate of {r['duplicate_of']}" if r["duplicate_of"]
                       else f"weight {r['weight']:.3f}" if r["weight"] is not None else "")
                typer.echo(f"  conformer {r['conformer']}: {r['state']} {why}".rstrip())
            if c["shifts"]:
                for line in _shift_lines({**c["shifts"], "match": None}, ["H", "C"]):
                    typer.echo(line)
            for w in c["warnings"]:
                typer.echo(f"  warning: {w}")
        for s in data["ranking"]:
            typer.echo(f"  {NUCLEUS_NAME[s['nucleus']]} {s['name']}: MAE "
                       f"{_shift_text(s['mae_ppm'])} ppm over {s['paired']} shifts")
        for n in data["notes"]:
            typer.echo(n)
    emit(document("qcw.nmr-set.v1", set_id=set_id, average=data), as_json, text)


@sets_app.command("nmr-measured", help="List or save an NMR set's measured shifts, which rank "
                  "its candidates. Shifts for a set name no atoms, because atom numbers differ "
                  "between candidates. Example: qcw sets nmr-measured SET --nucleus C --set 77.2")
def set_nmr_measured(set_id: Annotated[str, typer.Argument(help="Job set ID")],
                     nucleus: Annotated[Nucleus, typer.Option("--nucleus", help="H or C")] = "C",
                     set_: Annotated[list[str] | None, typer.Option(
                         "--set", help="A measured shift in ppm with an optional label; repeat "
                         "for more")] = None,
                     clear: Annotated[bool, typer.Option(
                         "--clear", help="Remove the nucleus's saved shifts")] = False,
                     actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if set_ and clear:
        fail("give --set or --clear, not both", EXIT_INPUT, as_json)
    try:
        entries = [parse_measured(line, atoms_allowed=False) for line in set_ or []]
    except ValueError as exc:
        fail(f"--set: {exc}", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    url = _url("sets", set_id, "nmr-annotations")
    saved = api(as_json, lambda: client.get(url))
    if set_ or clear:
        measured = dict(saved["measured"])
        measured[nucleus] = entries
        saved = api(as_json, lambda: client.put(url, {
            "measured": measured, "reference": saved["reference"],
            "base_updated_at": saved["updated_at"]}))

    def text() -> None:
        values = saved["measured"][nucleus]
        if not values:
            typer.echo(f"  No measured {NUCLEUS_NAME[nucleus]} shifts are saved with this set.")
        for v in values:
            typer.echo(f"  {v['value_ppm']:.2f} {v['label']}".rstrip())
    emit(document("qcw.nmr-set-annotations.v1", set_id=set_id, annotations=saved), as_json,
         text)
