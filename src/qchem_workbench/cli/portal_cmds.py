"""qcw portal: does the workbench work with a cluster's Open OnDemand website, and sharing the
description of a version it did not know."""

import asyncio
import webbrowser
from datetime import date
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode

import typer

from .. import __version__
from . import interaction
from .common import EXIT_FAILED, EXIT_INPUT, ActorOption, JsonOption, emit, fail
from .discover_cmds import ACTOR_REFUSED
from .documents import document

portal_app = typer.Typer(no_args_is_help=True, help="Check that the workbench works with a "
                         "cluster's Open OnDemand website, and share a new version's "
                         "description.")
NEW_FILE = "https://github.com/quachem/quachem-workbench/new/main"
FOLDER = "src/qchem_workbench/remote/portals"


@portal_app.command("check", help="Sign in to a cluster's Open OnDemand website in a browser "
                    "window and try every step that a job needs. It submits no job and deletes "
                    "its own small file. Exits 3 when a step fails. Does not run with an actor "
                    "label. Example: qcw portal check https://ondemand.example.edu --save "
                    "ondemand.toml")
def check(url: Annotated[str, typer.Argument(help="The website's address")],
          description: Annotated[Path | None, typer.Option(
              "--description", exists=True, dir_okay=False, help="Your own description of the "
              "website's version, in place of the workbench's")] = None,
          save: Annotated[Path | None, typer.Option("--save", dir_okay=False, help="Write the "
                          "description that was used to this new file, to correct it or to share "
                          "it with qcw portal share")] = None,
          actor: ActorOption = None, as_json: JsonOption = False) -> None:
    from ..remote.portal_check import check_portal
    from ..remote.portal_session import PortalSession
    from ..remote.portals import Checked, origin_of, write_description
    from ..remote.session import Endpoint

    if actor:
        fail(ACTOR_REFUSED, EXIT_INPUT, as_json)
    if save is not None and save.exists():
        fail(f"{save} exists already; give a new file name", EXIT_INPUT, as_json)
    try:
        host = origin_of(url).split("://", 1)[1]
    except ValueError as exc:
        fail(str(exc), EXIT_INPUT, as_json)
    session = PortalSession("check", Endpoint(host=host, port=443, username=""), url,
                            own_description=str(description) if description else None)

    def say(text: str) -> None:
        if not as_json:
            typer.echo(text)

    say("Sign in in the browser window that opens.")
    found = asyncio.run(check_portal(session, on_step=lambda s: say(
        f"{'passed' if s.passed else 'FAILED'}: {s.name}" + (
            f"\n  {s.note}" if s.note and not s.passed else ""))))
    used = session.browser.description
    if save is not None and used is not None:
        if found.passed and found.version:
            series = ".".join(found.version.split(".")[:2])
            used = used.model_copy(update={"versions": (series,), "checked": Checked(
                on=date.today(), version=found.version, quachem=__version__)})
        else:
            used = used.model_copy(update={"checked": None})
        save.write_text(write_description(used), encoding="utf-8", newline="\n")

    def lines() -> None:
        version = found.version or "of a version the workbench could not read"
        if found.passed and found.known_version:
            typer.echo(f"The workbench works with this portal, Open OnDemand {version}.")
        elif found.passed:
            typer.echo(f"The workbench works with this portal. Open OnDemand {version} is not in "
                       "its list yet. To add it for everyone, save the description with --save "
                       "and send it with qcw portal share.")
        elif found.version is None:
            typer.echo("The check stopped before it could read the portal's version.")
        else:
            typer.echo(f"The workbench cannot use this portal, Open OnDemand {version}. If its "
                       "pages have changed, correct the description that --save writes and try "
                       "it with --description.")
        if save is not None and used is not None:
            typer.echo(f"Wrote {save}.")
    emit(document("qcw.portal-check.v1", version=found.version, passed=found.passed,
                  known_version=found.known_version,
                  steps=[{"name": s.name, "passed": s.passed, "note": s.note}
                         for s in found.steps]), as_json, lines)
    if not found.passed:
        raise typer.Exit(EXIT_FAILED)


@portal_app.command("share", help="Offer a description that qcw portal check --save wrote to "
                    "Quachem's other users. Shows the file, and once you agree opens GitHub with "
                    "it filled in, where you send it as a pull request. Nothing is sent before "
                    "that. Example: qcw portal share ondemand.toml")
def share(file: Annotated[Path, typer.Argument(exists=True, dir_okay=False,
                                               help="The description")],
          yes: Annotated[bool, typer.Option("--yes", help="Open GitHub without the question")
                         ] = False,
          actor: ActorOption = None) -> None:
    from ..remote.portals import read_description, write_description

    if actor:
        fail("this command does not run with an actor label, because it publishes under the "
             "researcher's GitHub account", EXIT_INPUT, False)
    try:
        described = read_description(file.read_text(encoding="utf-8"))
    except ValueError as exc:
        fail(f"{file} is not a portal description: {exc}", EXIT_INPUT, False)
    checked = described.checked
    if checked is None:
        fail("this description has not passed a check. Run qcw portal check with --description "
             f"{file} and --save, then share the file that it writes", EXIT_INPUT, False)
    # Written again from its values, so the researcher's own comments are never published.
    text = write_description(described)
    typer.echo(text)
    if not yes and not interaction.ask("Open GitHub with this file?", actor=actor):
        typer.echo("Nothing was sent.")
        return
    series = ".".join(checked.version.split(".")[:2])
    address = f"{NEW_FILE}?" + urlencode({
        "filename": f"{FOLDER}/ondemand-{series}.toml", "value": text,
        "message": f"Describe Open OnDemand {checked.version}"})
    if not webbrowser.open(address):
        typer.echo(f"Open this address in a browser:\n{address}")


def register(app: typer.Typer) -> None:
    app.add_typer(portal_app, name="portal")
