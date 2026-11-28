"""qcw start and qcw open notice a running service whose code differs from theirs.

A service keeps running the code it loaded when it started. When that code's folder has been
deleted (a removed worktree, for example) or belongs to another install of the same version,
connect()'s version check passes, yet the service and the command line disagree, and sign-in
can break. The service records its code folder (GET /service, code_dir), and these commands
compare it with their own (client.code_mismatch).

After the message they ask whether to restart the service when standard input is a terminal.
This is the one question any qcw command asks; without a terminal (a shortcut, a script, an
agent) they print the restart command and carry on with the running service, so nothing ever
waits for input that cannot come.
"""

import sys
from collections.abc import Callable
from pathlib import Path

import typer

from .client import CODE_DIR, code_mismatch

RESTART_QUESTION = "Restart the service with this install's code?"
RESTART_HINT = "Restart it with: qcw service restart"


def stdin_is_terminal() -> bool:
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):  # no standard input, or a closed one
        return False


def ask_at_terminal(question: str) -> bool:
    """The researcher's yes or no to question, asked as "question [y/N]". False without a
    terminal on standard input, where nobody can answer."""
    if not stdin_is_terminal():
        return False
    return typer.confirm(question, default=False)


def offer_restart(service: dict, echo: Callable[[str], None], restart: Callable[[], None], *,
                  assume_yes: bool = False, ask: bool = True, here: Path = CODE_DIR) -> bool:
    """When service (GET /service's answer) runs other code than this command line, say so and
    offer to restart it. True when restart ran. With assume_yes the restart runs without the
    question; with ask false (JSON output) the command only prints the restart command."""
    message = code_mismatch(service, here)
    if message is None:
        return False
    echo(message)
    if not assume_yes and not (ask and stdin_is_terminal()):
        echo(RESTART_HINT)
        return False
    if not assume_yes and not ask_at_terminal(RESTART_QUESTION):
        return False
    restart()
    return True
