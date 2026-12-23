"""qcw edit ...: edit structures with the 3D editor's command language through the service, so
the command line, local agents and the editor window share one parser and one set of edits
(spec section 4, "Use by local agents")."""

import errno
from pathlib import Path
from typing import Annotated

import typer

from . import common
from .client import ApiError, ServiceUnavailable
from .common import (
    EXIT_INPUT,
    EXIT_STORAGE_FULL,
    ActorOption,
    JsonOption,
    api,
    emit,
    fail,
)
from .documents import document

edit_app = typer.Typer(no_args_is_help=True, help=(
    "Edit structures with the 3D editor's command language: the same commands, selections "
    "and log as the editor window."))

FileArgument = Annotated[Path, typer.Argument(
    exists=True, dir_okay=False,
    help="The structure to edit: an .xyz, .sdf, .mol, .pdb, .cif, .mmcif, .vasp or .extxyz "
         "file, a POSCAR or CONTCAR, or a molecule record in .json")]
FORMATS = ("xyz", "json", "sdf", "pdb", "mmcif", "cif", "poscar", "extxyz", "qmmm")


def _read(path: Path, what: str, as_json: bool) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        fail(f"cannot read the {what} {path}: {exc}", EXIT_INPUT, as_json)


def _script_lines(text: str) -> list[str]:
    lines = (line.strip() for line in text.splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def _write_outputs(export: dict, out: Path | None, log_out: Path | None,
                   as_json: bool) -> list[str]:
    """Write the structure file (XYZ, or the text of the chosen format in export["file"]) and
    the log. A full disk exits 7; any other failure to write a file is the caller's path, which
    exits 2."""
    if out is not None and export.get("file") is None and export["xyz"] is None:
        fail("the active structure has no atoms, so there is no XYZ file to write", EXIT_INPUT,
             as_json)
    written = []
    for path, text in ((out, export.get("file") or export["xyz"]), (log_out, export["log"])):
        if path is None:
            continue
        try:
            path.write_text(text, encoding="utf-8", newline="\n")
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                fail(f"the disk that holds {path} is full ({exc.strerror}); free some space and "
                     "run the edit again", EXIT_STORAGE_FULL, as_json)
            fail(f"cannot write {path}: {exc.strerror or exc}", EXIT_INPUT, as_json)
        written.append(str(path))
    return written


def _print_result(doc: dict) -> None:
    for entry in doc["lines"]:
        typer.echo(f"> {entry['line']}")
        if not entry["ok"]:
            typer.echo(f"error: {entry['error']}")
        elif entry["message"]:
            typer.echo(entry["message"])
    active = doc["structures"][doc["active"]]
    typer.echo(f"{len(active['elements'])} atoms, charge {active['charge']}, "
               f"{active['content_hash']}")
    for issue in active["v1_issues"]:
        typer.echo(f"not ready for a calculation: {issue}")
    for path in doc["written"]:
        typer.echo(f"wrote {path}")
    if doc["error"]:
        typer.echo(f"error: {doc['error']}", err=True)


@edit_app.command("run", help=(
    "Open a structure file, run command lines on it in order, and print the result. Each "
    "--command is one line of the editor's language; --script reads one line per row (rows "
    "starting with # are comments); --replay runs a saved editor log first, which must start "
    "from this structure with its charge (--charge gives it). The run stops at the first line "
    "that fails and exits 2 without writing files. Window commands (tool, bind, keys, and the "
    "view and display commands) are refused, because the command line has no window. Example: "
    "qcw edit run water.xyz -c \"distance 1, 2, 0.96\" -c \"angle 2, 1, 3, 104.5\" "
    "--out water-edited.xyz --json. With --format, --out is written as PDB, mmCIF, CIF, POSCAR, "
    "extended XYZ, SDF or the molecule record: qcw edit run si.cif -c \"supercell 2 2 2\" "
    "--out POSCAR --format poscar"))
def run(file: FileArgument,
        commands: Annotated[list[str] | None, typer.Option(
            "--command", "-c", help="One command line; repeat for more")] = None,
        script: Annotated[Path | None, typer.Option(
            exists=True, dir_okay=False, help="A file of command lines, one per row")] = None,
        replay: Annotated[Path | None, typer.Option(
            exists=True, dir_okay=False, help="An editor log to replay first")] = None,
        charge: Annotated[int | None, typer.Option(
            help="The structure's charge; without it, a molecule record's charge or an SDF "
                 "or MOL file's formal charges give it, and an XYZ file has charge 0")] = None,
        out: Annotated[Path | None, typer.Option(
            help="Write the active structure here, as XYZ unless --format says otherwise")] = None,
        out_format: Annotated[str, typer.Option(
            "--format", help="The format of --out: " + ", ".join(FORMATS))] = "xyz",
        log_out: Annotated[Path | None, typer.Option(
            "--log-out", help="Write the command log here")] = None,
        actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if out_format not in FORMATS:
        fail(f"--format must be one of {', '.join(FORMATS)}", EXIT_INPUT, as_json)
    # Every file is read before the service is asked, so a bad path changes nothing.
    text = _read(file, "structure file", as_json)
    lines = list(commands or []) + (_script_lines(_read(script, "script", as_json))
                                    if script else [])
    log_text = _read(replay, "editor log", as_json) if replay is not None else None
    client = common.service(actor, as_json)
    opened = {"name": file.name, "text": text}
    if charge is not None:
        opened["charge"] = charge
    state = api(as_json, lambda: client.post("/editor/sessions", {"file": opened}))
    session = f"/editor/sessions/{state['session_id']}"
    results, error = [], None
    try:
        if log_text is not None:
            replayed = api(as_json, lambda: client.post(f"{session}/replay", {"log": log_text}))
            if not replayed["ok"]:
                error = f"{replay.name}: {replayed['error']}"
        for line in lines if error is None else []:
            r = api(as_json, lambda line=line: client.post(f"{session}/commands",
                                                           {"line": line, "source": "script"}))
            results.append({"line": r["line"], "ok": r["ok"], "message": r["message"],
                            "error": r["error"]})
            if not r["ok"]:
                error = f'"{r["line"]}": {r["error"]}'
                break
        export = api(as_json, lambda: client.get(f"{session}/export"))
        if error is None and out is not None and out_format != "xyz":
            written_file = api(as_json, lambda: client.get(f"{session}/file", format=out_format))
            export = {**export, "file": written_file["text"]}
    finally:
        # The session would also end after a day unused, or as the 33rd opens.
        try:
            client.request("DELETE", session)
        except (ApiError, ServiceUnavailable):
            pass
    written = _write_outputs(export, out, log_out, as_json) if error is None else []
    doc = document("qcw.edit.v1", structures=export["structures"], active=export["active"],
                   molecule=export["molecule"], log=export["log"], lines=results,
                   written=written, error=error)
    emit(doc, as_json, lambda: _print_result(doc))
    if error is not None:
        raise typer.Exit(EXIT_INPUT)


@edit_app.command("commands", help="List the editor's commands with their aliases, usage and an "
                  "example, and the selection keywords. Example: qcw edit commands --json")
def list_commands(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    vocabulary = api(as_json, lambda: client.get("/editor/vocabulary"))
    doc = document("qcw.edit-commands.v1", commands=vocabulary["commands"],
                   selection_keywords=vocabulary["selection_keywords"])

    def text() -> None:
        for c in doc["commands"]:
            aliases = f" ({', '.join(c['aliases'])})" if c["aliases"] else ""
            typer.echo(f"{c['usage']}{aliases}: {c['summary']}")

    emit(doc, as_json, text)


@edit_app.command("fetch", help=(
    "Download an entry of the RCSB Protein Data Bank as mmCIF by its PDB ID, such as 1L2Y, "
    "and write it to a file that qcw edit run opens. Only the ID is sent, and the download is "
    "refused while lookups are turned off in the settings. Example: qcw edit fetch 1L2Y "
    "--out 1l2y.cif"))
def fetch(pdb_id: Annotated[str, typer.Argument(help="The PDB ID, such as 1L2Y")],
          out: Annotated[Path | None, typer.Option(
              help="Where to write the mmCIF file; without it, <ID>.cif in this folder")] = None,
          actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    fetched = api(as_json, lambda: client.get("/editor/fetch", pdb_id=pdb_id))
    path = out or Path(fetched["file_name"])
    written = _write_outputs({"file": fetched["text"], "xyz": None, "log": ""}, path, None, as_json)
    doc = document("qcw.fetch.v1", file_name=fetched["file_name"], written=written)
    emit(doc, as_json, lambda: typer.echo(f"wrote {path}"))


def register(app: typer.Typer) -> None:
    app.add_typer(edit_app, name="edit")
