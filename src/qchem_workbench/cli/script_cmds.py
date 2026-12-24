"""Commands for script jobs that need no service: the starter templates."""

from pathlib import Path
from typing import Annotated

import typer

from ..script_templates import find_template, list_templates
from .common import EXIT_INPUT, JsonOption, emit, fail
from .documents import document

scripts_app = typer.Typer(no_args_is_help=True,
                          help="Starter templates for script jobs: your own PySCF scripts.")


def _out(template) -> dict:
    return {"id": template.id, "title": template.title, "description": template.description,
            "file_name": template.file_name, "text": template.text,
            "needs_structure": template.needs_structure, "device": template.device}


@scripts_app.command("templates", help="List the starter templates for a script job, or write "
                     "one to a file to start your own script. Each is a PySCF script made from "
                     "a preset; its method and basis set are examples. Example: qcw scripts "
                     "templates --write single-point --out single_point.py")
def templates(write: Annotated[str | None, typer.Option(
                  "--write", help="The ID of the template to write, such as single-point")] = None,
              out: Annotated[Path | None, typer.Option(
                  "--out", help="The file to write; by default the template's file name in the "
                                "current folder")] = None,
              force: Annotated[bool, typer.Option("--force",
                                                  help="Replace the file if it exists")] = False,
              as_json: JsonOption = False) -> None:
    found = list_templates()
    written = None
    if write is not None:
        try:
            template = find_template(write)
        except KeyError as exc:
            fail(str(exc.args[0]), EXIT_INPUT, as_json)
        target = (out or Path(template.file_name)).resolve()
        if target.exists() and not force:
            fail(f"{target} exists; give --force to replace it", EXIT_INPUT, as_json)
        try:
            target.write_text(template.text, encoding="utf-8", newline="\n")
        except OSError as exc:
            fail(f"could not write {target}: {exc.strerror or exc}", EXIT_INPUT, as_json)
        written = str(target)
    elif out is not None:
        fail("--out needs --write, which names the template to write", EXIT_INPUT, as_json)

    def text() -> None:
        if written is not None:
            typer.echo(f"wrote {written}")
            return
        for t in found:
            needs = "needs a structure" if t.needs_structure else "no structure needed"
            typer.echo(f"{t.id:<14} {t.title} ({t.device}, {needs}): {t.description}")
    emit(document("qcw.templates.v1", templates=[_out(t) for t in found], written=written),
         as_json, text)


def register(app: typer.Typer) -> None:
    app.add_typer(scripts_app, name="scripts")
