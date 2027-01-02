"""qcw periodic: check the job file of a crystal or slab before submitting it."""

from pathlib import Path
from typing import Annotated

import typer

from ..core.elastic import VOIGT_NAMES
from ..core.eos_sets import percent_text
from ..core.magnetic_sets import moments_text
from . import common
from .common import EXIT_FAILED, JsonOption, api, emit
from .documents import document

periodic_app = typer.Typer(no_args_is_help=True, help="Check job files for crystals and slabs.")


@periodic_app.command("check", help="Read a job file with a \\[periodic] table as qcw submit "
                      "would, and print each job it gives with its cell and k-mesh. Exits 3 when "
                      "the file is refused. Example: qcw periodic check silicon.toml")
def check(input_file: Annotated[Path, typer.Argument(help="The job file")],
          target: Annotated[str, typer.Option(help="Compare each job's size with the memory "
                                              "this target gives a job")] = "local",
          as_json: JsonOption = False) -> None:
    from .job_cmds import read_input

    text, _, script_files = read_input(input_file, as_json)
    client = common.service(None, as_json)
    out = api(as_json, lambda: client.post("/periodic/check", {
        "input_toml": text, "script_files": script_files, "target": target}))

    def lines() -> None:
        if out["problem"]:
            typer.echo(f"problem: {out['problem']}")
        if plan := out["equation_of_state"]:
            volumes = plan["volume_fractions"]
            typer.echo(f"equation of state: {len(volumes)} volumes from "
                       f"{percent_text(volumes[0])} to {percent_text(volumes[-1])}, all with the "
                       "same k-mesh")
            typer.echo("  atoms " + ("relax" if plan["settings"]["relax_atoms"]["value"]
                                     else "stay in place")
                       + f" at each volume: {plan['settings']['relax_atoms']['source']}")
        if plan := out["elastic_constants"]:
            group, strains = plan["space_group"], plan["strains"]
            components = dict.fromkeys(VOIGT_NAMES[s["component"] - 1] for s in strains)
            sizes = dict.fromkeys(f"{s['strain'] * 100:g}%" for s in strains)
            typer.echo(f"elastic constants: {group['symbol']} ({group['number']}), "
                       f"{plan['crystal_system']}, with {len(plan['independent_constants'])} "
                       f"independent constants: {', '.join(plan['independent_constants'])}")
            typer.echo(f"  {len(strains)} jobs: strains of {', '.join(sizes)} in "
                       f"{', '.join(components)}, all with the same k-mesh")
            hours = sum(job["size"]["single_point_hours"] for job in out["jobs"])
            typer.echo(f"  one single point for each job takes roughly {hours:.1f} hours in all "
                       "on 8 CPU threads, and relaxing the atoms takes several for each")
        for job in out["jobs"]:
            cell = job["lattice"]
            what = "slab" if job["slab"] else "crystal"
            typer.echo(f"{job['name'] or job['reduced_formula']}: {job['task']} of a {what} of "
                       f"{job['atoms']} atoms ({job['formula']})")
            typer.echo(f"  a = {cell['a_angstrom']:.4f}, b = {cell['b_angstrom']:.4f}, c = "
                       f"{cell['c_angstrom']:.4f} Å, volume {cell['volume_angstrom3']:.2f} Å³")
            typer.echo(f"  {job['method_display']}, {' × '.join(map(str, job['kmesh']))} k-mesh"
                       + (" (limited to 12 along a direction)" if job["kmesh_capped"] else ""))
            size = job["size"]
            typer.echo(f"  plane-wave mesh {' × '.join(map(str, size['pw_mesh']))}, set by "
                       f"{size['set_by']}; at least {size['memory_gb']:g} GB on the CPU")
            if size["gpu_pw_mesh"]:
                typer.echo(f"  on a GPU {' × '.join(map(str, size['gpu_pw_mesh']))}")
            if found := job["magnetism"]:
                typer.echo(f"  starting moments: "
                           f"{moments_text(found['elements'], found['atom_moments'])}; "
                           f"total {found['total_moment']:g} Bohr magnetons, "
                           f"{found['total_moment_rule']}")
            if job["band_gap_display"]:
                typer.echo(f"  band-gap step: {job['band_gap_display']}")
            if size["warning"]:
                typer.echo(f"  warning: {size['warning']}")
    emit(document("qcw.periodic-check.v1", **out), as_json, lines)
    if out["problem"]:
        raise typer.Exit(EXIT_FAILED)


def register(app: typer.Typer) -> None:
    app.add_typer(periodic_app, name="periodic")
