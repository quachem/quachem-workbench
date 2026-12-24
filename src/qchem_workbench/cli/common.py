"""What every qcw command shares: exit codes, --json output, errors, paging and the service
client."""

import errno
import json
import os
import re
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path, PureWindowsPath
from typing import Annotated, Any, NoReturn

import typer

from ..api.security import ACTOR_PATTERN
from ..core.calculation import DEVICES
from ..service.home import resolve_home
from .client import (
    ApiError,
    ServiceClient,
    ServiceNotRunning,
    ServiceTimeout,
    ServiceUnavailable,
    connect,
)
from .interaction import record_no_input, resolve_actor

EXIT_OK, EXIT_INTERNAL, EXIT_INPUT, EXIT_FAILED, EXIT_ENGINE = 0, 1, 2, 3, 4
EXIT_SERVICE, EXIT_TIMEOUT, EXIT_STORAGE_FULL, EXIT_SETUP = 5, 6, 7, 8
EXIT_APPROVAL = 9
EXIT_INTERRUPTED = 130
EXIT_HELP = ("Exit codes: 0 success, 1 internal error (please report), 2 input or usage error, "
             "3 a job failed, 4 engine unavailable, 5 workbench service unavailable, 6 timed "
             "out, 7 a disk is full, 8 the settings file or the system keyring needs "
             "attention, 9 the jobs wait for the researcher's approval in the workbench "
             "window, 130 interrupted.")
# Exit codes by cause. A 503 or 507 names its cause in ErrorOut.reason, so an unusable
# settings file or a missing keyring never reads as an unavailable engine. 500 is the service's
# own failure (a stored file at fault); it keeps EXIT_INTERNAL, as does any status not listed.
STATUS_EXIT = {400: EXIT_INPUT, 401: EXIT_SERVICE, 403: EXIT_INPUT, 404: EXIT_INPUT,
               409: EXIT_INPUT, 413: EXIT_INPUT, 422: EXIT_INPUT, 503: EXIT_SERVICE,
               507: EXIT_STORAGE_FULL}
REASON_EXIT = {"not_ready": EXIT_SERVICE, "engine_unavailable": EXIT_ENGINE,
               "settings_unusable": EXIT_SETUP, "keyring_unavailable": EXIT_SETUP,
               "storage_full": EXIT_STORAGE_FULL, "editor_sessions_full": EXIT_SERVICE}


def exit_code(error: ApiError) -> int:
    return REASON_EXIT.get(error.reason or "", STATUS_EXIT.get(error.status, EXIT_INTERNAL))

# The --device choices come from the resolver's own list, so the two cannot drift apart.
DeviceChoice = StrEnum("DeviceChoice", {d.upper(): d for d in DEVICES})
JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document (its schema "
                                                         "is listed by qcw schemas)")]
ACTOR_HELP = ("Label for who made this request, for example an agent's name (also QCW_ACTOR). "
              "Every command accepts it, before or after the command's name. An --actor after "
              "the name wins over one before it (qcw --actor x open), and either wins over "
              "QCW_ACTOR. A job or edit records the label, and a job with an actor label never "
              "uses a cluster's automation host; it starts and is checked only while the "
              "researcher's own login is open. With a label set, no command asks a question. "
              "Agents should set it.")
NO_INPUT_HELP = ("Run in non-interactive mode: no command asks a question (also "
                 "QCW_NO_INPUT=1). Every command accepts it, before or after the command's "
                 "name, for example qcw --no-input start or qcw start --no-input")
ActorOption = Annotated[str | None, typer.Option(
    "--actor", envvar="QCW_ACTOR", callback=resolve_actor, help=ACTOR_HELP)]
NoInputOption = Annotated[bool, typer.Option(
    "--no-input", callback=record_no_input, help=NO_INPUT_HELP)]


def _shared(actor: ActorOption = None, no_input: NoInputOption = False) -> None:
    """Only its options are used: shared_options() takes them from it."""


def shared_options() -> list:
    """The --actor and --no-input options that main.QcwGroup gives every command and group
    which lacks them, built once from the same definitions a command declares. They pass no
    value to the command's function (expose_value is false); their callbacks record what was
    given for the mode decision (cli/interaction.py)."""
    import typer.main

    shared = typer.Typer(add_completion=False)
    shared.command()(_shared)
    params = list(typer.main.get_command(shared).params)
    for param in params:
        param.expose_value = False
    return params
LimitOption = Annotated[int, typer.Option("--limit", min=1, help="Show at most this many")]
OffsetOption = Annotated[int, typer.Option("--offset", min=0, help="Skip this many first")]
AllOption = Annotated[bool, typer.Option("--all", help="Show every one, fetching page after "
                                                       "page; --limit and --offset are ignored")]


def error_document(message: str, code: int, **extra) -> dict:
    return {"schema": "qcw.error.v1", "error": message, "code": code, **extra}


def fail(message: str, code: int, as_json: bool) -> NoReturn:
    if as_json:
        typer.echo(json.dumps(error_document(message, code)))
    else:
        typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def emit(document: dict, as_json: bool, text: Callable[[], None]) -> None:
    if as_json:
        typer.echo(json.dumps(document, indent=2))
    else:
        text()


def default_client(actor: str | None, autostart: bool = True, demo: bool = False
                   ) -> ServiceClient:
    return connect(resolve_home(), actor, autostart=autostart, demo=demo)


# Every command reaches the service through this factory, so a test can point it elsewhere.
CLIENT_FACTORY: Callable[..., ServiceClient] = default_client


def service(actor: str | None, as_json: bool, autostart: bool = True,
            demo: bool = False, none_if_stopped: bool = False) -> ServiceClient | None:
    """A client for the service. With none_if_stopped, a command that never starts the service
    gets None when no service runs; a service of another version still ends the command."""
    actor = actor or None  # an empty QCW_ACTOR sets no label
    if actor is not None and re.fullmatch(ACTOR_PATTERN, actor) is None:
        fail("--actor (or QCW_ACTOR) must be 1 to 100 printable ASCII characters, such as "
             "claude-code", EXIT_INPUT, as_json)
    try:
        return CLIENT_FACTORY(actor, autostart, demo=demo)
    except ServiceUnavailable as exc:
        if none_if_stopped and isinstance(exc, ServiceNotRunning):
            return None
        fail(str(exc), EXIT_SERVICE, as_json)


def api(as_json: bool, call: Callable[[], Any]) -> Any:
    try:
        return call()
    except ServiceTimeout as exc:
        fail(str(exc), EXIT_TIMEOUT, as_json)
    except ServiceUnavailable as exc:
        fail(str(exc), EXIT_SERVICE, as_json)
    except ApiError as exc:
        fail(exc.message, exit_code(exc), as_json)


def fetch_page(client: ServiceClient, path: str, as_json: bool, *, limit: int, offset: int,
               every: bool, page_size: int, **params) -> tuple[list[dict], int, int]:
    """Items of a paged listing (JobPage or SetPage) as (items, total, offset). With every, the
    pages are fetched page_size at a time from the first until total items are in hand or a
    page comes back empty, and offset is 0. Otherwise one page of at most limit items is
    fetched, starting offset items in; a limit above page_size fetches several pages."""
    start = 0 if every else offset
    wanted = None if every else limit
    items: list[dict] = []
    total = 0
    while wanted is None or len(items) < wanted:
        size = page_size if wanted is None else min(page_size, wanted - len(items))
        page = api(as_json, lambda size=size: client.get(
            path, limit=size, offset=start + len(items), **params))
        total = page["total"]
        items.extend(page["items"])
        if not page["items"] or start + len(items) >= total:
            break
    return items, total, start


def count_line(shown: int, total: int, offset: int, noun: str) -> str:
    """'3 of 12 jobs' or, for a later page, '3 of 12 jobs, from number 6'."""
    text = f"{shown} of {total} {noun}"
    if offset and shown:
        text += f", from number {offset + 1}"
    return text


def folder_path(path: Path, as_json: bool, *, windows: bool = os.name == "nt") -> Path:
    r"""The absolute form of a folder the researcher typed. On Windows a path such as
    /qcw/projects has a root but no drive, and resolve() would silently place it on the
    current drive (C:\qcw\projects); it is refused with the drive-letter form to use."""
    if windows:
        win = PureWindowsPath(str(path))
        if win.root and not win.drive:
            fail(f"{path} names no drive, so it would be created at the top of the current "
                 f"drive; give the full path, for example C:{win}", EXIT_INPUT, as_json)
    return path.resolve()


def write_download(client, path: str, out: Path, force: bool, as_json: bool):
    """Write the ZIP the service sends for `path` to `out`, through a .part file so that a
    refusal, a stop part way or Ctrl+C leaves no short file. Returns the size in bytes and the
    response headers."""
    out = out.resolve()
    if out.exists() and not force:
        fail(f"{out} exists; give --force to replace it", EXIT_INPUT, as_json)
    if not out.parent.is_dir():
        fail(f"the folder {out.parent} does not exist", EXIT_INPUT, as_json)
    partial = out.with_name(out.name + ".part")
    try:
        with partial.open("wb") as sink:
            headers = api(as_json, lambda: client.download(path, sink))
        size = partial.stat().st_size
        partial.replace(out)
    except (typer.Exit, KeyboardInterrupt):
        partial.unlink(missing_ok=True)
        raise
    except OSError as exc:
        partial.unlink(missing_ok=True)
        fail(f"could not write {out}: {exc.strerror or exc}",
             EXIT_STORAGE_FULL if exc.errno == errno.ENOSPC else EXIT_INPUT, as_json)
    return size, headers
