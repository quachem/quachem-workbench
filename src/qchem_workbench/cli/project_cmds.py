"""qcw project ...: create, register, list and show projects."""

import errno
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import typer

from . import common
from .common import EXIT_HELP, ActorOption, JsonOption, api, emit
from .documents import document

project_app = typer.Typer(no_args_is_help=True, help="Create and list projects. " + EXIT_HELP)


def _print_project(p: dict) -> None:
    missing = "" if p["available"] else "  (folder missing; register its new path)"
    typer.echo(f"{p['name']}  {p['project_id']}  {p['path']}{missing}")


@project_app.command("create", help="Create a project folder and register it. Without --path "
                     "the folder goes under ~/qchem-workbench. Example: qcw project create "
                     "Tautomers --json")
def create(name: Annotated[str, typer.Argument(help="Project name, unique in any letter case")],
           path: Annotated[Path | None, typer.Option(help="Folder for the project")] = None,
           actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    body = {"name": name, "path": str(path.resolve()) if path else None}
    project = api(as_json, lambda: client.post("/projects", body))
    emit(document("qcw.project.v1", project=project), as_json, lambda: _print_project(project))


@project_app.command("register", help="Register an existing project folder, for example after "
                     "moving it. Example: qcw project register D:/projects/tautomers")
def register_folder(path: Annotated[Path, typer.Argument(help="The project folder")],
                    actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    project = api(as_json, lambda: client.post("/projects/register",
                                               {"path": str(path.resolve())}))
    emit(document("qcw.project.v1", project=project), as_json, lambda: _print_project(project))


@project_app.command("list", help="List registered projects. Example: qcw project list --json")
def list_projects(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    projects = api(as_json, lambda: client.get("/projects"))
    emit(document("qcw.projects.v1", projects=projects), as_json,
         lambda: [_print_project(p) for p in projects])


@project_app.command("show", help="Show one project by name or ID. Example: qcw project show "
                     "Tautomers")
def show(project: Annotated[str, typer.Argument(help="Project name or ID")],
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(f"/projects/{quote(project, safe='')}"))
    emit(document("qcw.project.v1", project=body), as_json, lambda: _print_project(body))


@project_app.command("rename", help="Change a project's name. The project's folder keeps its "
                     "name. Exits 2 when another project has the name. Example: qcw project "
                     "rename Tautomers \"Tautomers, round 2\"")
def rename(project: Annotated[str, typer.Argument(help="Project name or ID")],
           new_name: Annotated[str, typer.Argument(help="The new name")],
           actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    before = api(as_json, lambda: client.get(f"/projects/{quote(project, safe='')}"))
    body = api(as_json, lambda: client.patch(
        f"/projects/{quote(before['project_id'], safe='')}", {"name": new_name}))
    emit(document("qcw.project.v1", project=body), as_json,
         lambda: typer.echo(f"project {before['name']} is now named {body['name']}"))


@project_app.command("export", help="Write a project as one ZIP archive: its records, results and "
                     "raw output, with METHODS.md holding each result's methods paragraph and "
                     "references. The token and sign-in files are never included. Example: qcw "
                     "project export Tautomers --out tautomers.zip")
def export(project: Annotated[str, typer.Argument(help="Project name or ID")],
           out: Annotated[Path, typer.Option(help="The ZIP file to write")],
           force: Annotated[bool, typer.Option("--force", help="Replace the file if it exists")
                            ] = False,
           as_json: JsonOption = False) -> None:
    out = out.resolve()
    if out.exists() and not force:
        common.fail(f"{out} exists; give --force to replace it", common.EXIT_INPUT, as_json)
    if not out.parent.is_dir():
        common.fail(f"the folder {out.parent} does not exist", common.EXIT_INPUT, as_json)
    client = common.service(None, as_json)
    partial = out.with_name(out.name + ".part")
    try:
        with partial.open("wb") as sink:
            headers = api(as_json, lambda: client.download(
                f"/projects/{quote(project, safe='')}/archive", sink))
        size = partial.stat().st_size
        partial.replace(out)
    except (typer.Exit, KeyboardInterrupt):
        # The service refused or stopped part way, or the researcher pressed Ctrl+C: no short file.
        partial.unlink(missing_ok=True)
        raise
    except OSError as exc:
        partial.unlink(missing_ok=True)
        common.fail(f"could not write {out}: {exc.strerror or exc}",
                    common.EXIT_STORAGE_FULL if exc.errno == errno.ENOSPC else common.EXIT_INPUT,
                    as_json)
    files = int(headers.get("x-qcw-archive-files", "0"))
    skipped = int(headers.get("x-qcw-archive-skipped", "0"))

    def text() -> None:
        typer.echo(f"wrote {out} ({size} bytes, {files} files)")
        if skipped:
            typer.echo(f"note: {skipped} file{'s' if skipped != 1 else ''} left out because "
                       "they are not plain files, are hard-linked under a second name or were "
                       "swapped for another file while the archive was planned; METHODS.md in "
                       "the archive lists them")

    emit(document("qcw.export.v1", project=project, path=str(out), bytes=size, files=files,
                  skipped=skipped), as_json, text)


def register(app: typer.Typer) -> None:
    app.add_typer(project_app, name="project")
