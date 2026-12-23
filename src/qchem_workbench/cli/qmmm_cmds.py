"""qcw qmmm: check a QM/MM setup on its protein system as a QM/MM job would."""

import json
from pathlib import Path
from typing import Annotated

import typer

from . import common
from .common import EXIT_FAILED, EXIT_INPUT, JsonOption, api, emit, fail
from .documents import document

qmmm_app = typer.Typer(no_args_is_help=True, help="Check QM/MM setups.")


@qmmm_app.command("check", help="Check a QM/MM setup on its protein system as a QM/MM job "
                  "would, and print every problem. Exits 3 when the setup has a problem.")
def check(system: Annotated[Path, typer.Argument(help="The ProteinSystem JSON file.")],
          setup: Annotated[Path, typer.Argument(help="The QmmmSetup JSON file.")],
          movable_radius: Annotated[float | None, typer.Option(
              "--movable-radius", help="The movable radius in Å; by default the QM/MM "
              "default.")] = None,
          as_json: JsonOption = False) -> None:
    try:
        body = {"system": json.loads(system.read_text(encoding="utf-8")),
                "setup": json.loads(setup.read_text(encoding="utf-8")),
                "movable_radius_angstrom": movable_radius}
    except (OSError, ValueError) as exc:
        fail(f"cannot read the system or setup file: {exc}", EXIT_INPUT, as_json)
    client = common.service(None, as_json)
    out = api(as_json, lambda: client.post("/qmmm/check", body))

    def text() -> None:
        for problem in out["problems"]:
            typer.echo(f"problem: {problem}")
        if not out["problems"]:
            typer.echo(f"The setup can run: {len(out['boundary_bonds'])} cut bonds, "
                       f"{len(out['movable_atoms'])} movable atoms.")
        if out["metal_note"]:
            typer.echo(out["metal_note"])
        if out.get("open_shell_note"):
            typer.echo(f"warning: {out['open_shell_note']}")

    emit(document("qcw.qmmm-check.v1", **out), as_json, text)
    if out["problems"]:
        raise typer.Exit(EXIT_FAILED)


def register(app: typer.Typer) -> None:
    app.add_typer(qmmm_app, name="qmmm")
