"""qcw start and qcw open notice a running service whose code differs from theirs.

A service keeps running the code it loaded when it started. When that code's folder has been
deleted (a removed worktree, for example) or belongs to another install of the same version,
connect()'s version check passes, yet the service and the command line disagree, and sign-in
can break. The service records its code folder (GET /service, code_dir), and these commands
compare it with their own (client.code_mismatch).

After the message, and after what a stop would do to the service's pending jobs, they ask
whether to restart the service when they run in interactive mode (cli/interaction.py), that is,
when a person at a console runs them. In non-interactive mode (an actor label, --no-input or
QCW_NO_INPUT, --json, or no console on standard input or standard output) they print the
restart commands, one of which names --restart-if-stale, and carry on with the running service
with exit code 0. An answer that cannot be read (end of input) counts as no, and Ctrl+C at the
question exits 130.
"""

from collections.abc import Callable
from pathlib import Path

from . import client as client_module
from . import interaction
from .client import code_mismatch

RESTART_QUESTION = "Restart the service with this install's code?"
RESTART_HINT = "Restart it with: qcw service restart"
RESTART_IF_STALE_HINT = ("qcw start --restart-if-stale restarts it without asking and runs "
                         "this install's service in the terminal.")


def offer_restart(service: dict, echo: Callable[[str], None], restart: Callable[[], None], *,
                  warning: Callable[[], str | None] = lambda: None, assume_yes: bool = False,
                  as_json: bool = False, actor: str | None = None,
                  here: Path | None = None) -> bool:
    """When service (GET /service's answer) runs other code than this command line, say so,
    print warning() (what a stop does to the pending jobs), and offer to restart it. True when
    restart ran. With assume_yes the restart runs without the question. In non-interactive mode
    (interaction.non_interactive_reason, given the command's as_json and actor), and when no
    answer can be read, the command prints the restart commands and keeps the running
    service."""
    message = code_mismatch(service, here if here is not None else client_module.CODE_DIR)
    if message is None:
        return False
    echo(message)
    if (effect := warning()) is not None:
        echo(effect)
    if not assume_yes:
        answer = interaction.ask(RESTART_QUESTION, actor=actor, as_json=as_json)
        if answer is None:
            echo(RESTART_HINT)
            echo(RESTART_IF_STALE_HINT)
            return False
        if not answer:
            return False
    restart()
    return True
