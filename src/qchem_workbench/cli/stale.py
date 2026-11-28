"""qcw start and qcw open notice a running service whose code differs from theirs.

A service keeps running the code it loaded when it started. When that code's folder has been
deleted (a removed worktree, for example) or belongs to another install of the same version,
connect()'s version check passes, yet the service and the command line disagree, and sign-in
can break. The service records its code folder (GET /service, code_dir), and these commands
compare it with their own (client.code_mismatch).

After the message, and after what a stop would do to the service's pending jobs, they ask
whether to restart the service. This is the one question any qcw command asks, and they ask
it only of a person at an interactive terminal: standard input and standard output must both
be terminals (on Windows, consoles), and the output must be text. A shortcut, a script, an
agent, a redirected output and JSON output get the restart commands instead, and the command
carries on with the running service, so nothing ever waits for input that cannot come. An
answer that cannot be read (end of input) counts as no, and Ctrl+C at the question exits 130.
"""

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

import typer

from . import client as client_module
from .client import code_mismatch
from .common import EXIT_INTERRUPTED

RESTART_QUESTION = "Restart the service with this install's code?"
RESTART_HINT = "Restart it with: qcw service restart"
RESTART_IF_STALE_HINT = ("qcw start --restart-if-stale restarts it without asking and runs "
                         "this install's service in the terminal.")


def _is_console(handle: int) -> bool:
    """Whether a Windows file handle is a console. GetConsoleMode succeeds only for a console,
    so the null device (which isatty() reports as a terminal, because it is a character
    device), a pipe and a file are all refused."""
    import ctypes
    from ctypes import wintypes

    mode = wintypes.DWORD()
    get_console_mode = ctypes.windll.kernel32.GetConsoleMode  # type: ignore[attr-defined]
    get_console_mode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    get_console_mode.restype = wintypes.BOOL
    return bool(get_console_mode(handle, ctypes.byref(mode)))


def is_terminal(stream: TextIO | None) -> bool:
    """Whether stream is an interactive terminal: on Windows a console, elsewhere a tty."""
    try:
        fd = stream.fileno()  # type: ignore[union-attr]
        if sys.platform == "win32":
            import msvcrt

            return _is_console(msvcrt.get_osfhandle(fd))
        return os.isatty(fd)
    except (AttributeError, ValueError, OSError):  # no stream, a closed one, or no descriptor
        return False


def stdin_is_terminal() -> bool:
    return is_terminal(sys.stdin)


def stdout_is_terminal() -> bool:
    return is_terminal(sys.stdout)


def can_ask() -> bool:
    """Whether a person at an interactive terminal can see the question and answer it."""
    return stdin_is_terminal() and stdout_is_terminal()


def ask_at_terminal(question: str) -> bool | None:
    """The researcher's yes or no to question, asked as "question [y/N]: ". None when nobody
    can answer: standard input or standard output is not a terminal, or standard input ends
    before an answer. Ctrl+C exits with code 130."""
    if not can_ask():
        return None
    while True:
        typer.echo(f"{question} [y/N]: ", nl=False)
        try:
            answer = input().strip().lower()
        except EOFError:
            typer.echo("")
            return None
        except KeyboardInterrupt:
            typer.echo("")
            raise typer.Exit(EXIT_INTERRUPTED) from None
        if answer in ("", "n", "no"):
            return False
        if answer in ("y", "yes"):
            return True


def offer_restart(service: dict, echo: Callable[[str], None], restart: Callable[[], None], *,
                  warning: Callable[[], str | None] = lambda: None, assume_yes: bool = False,
                  ask: bool = True, here: Path | None = None) -> bool:
    """When service (GET /service's answer) runs other code than this command line, say so,
    print warning() (what a stop does to the pending jobs), and offer to restart it. True when
    restart ran. With assume_yes the restart runs without the question; with ask false (JSON
    output), without a person at a terminal, or when no answer can be read, the command prints
    the restart commands and keeps the running service."""
    message = code_mismatch(service, here if here is not None else client_module.CODE_DIR)
    if message is None:
        return False
    echo(message)
    if (effect := warning()) is not None:
        echo(effect)
    if not assume_yes:
        answer = ask_at_terminal(RESTART_QUESTION) if ask else None
        if answer is None:
            echo(RESTART_HINT)
            echo(RESTART_IF_STALE_HINT)
            return False
        if not answer:
            return False
    restart()
    return True
