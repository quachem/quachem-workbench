"""Whether a qcw command runs in interactive or non-interactive mode.

The command line has two modes with the same commands, options and JSON output. A command runs
in non-interactive mode when any of these holds:

- an actor label is set, with QCW_ACTOR or --actor (the agent guide tells agents to set one);
- `qcw --no-input` is given, or QCW_NO_INPUT holds a true value (1, true, yes, on, y or t, in
  any case);
- the output is JSON (--json);
- standard input or standard output is not an interactive console (on Windows a console, which
  GetConsoleMode reports, and elsewhere a tty).

In non-interactive mode no command asks a question: it uses the safe default, or it stops with
a message that names the option to pass. When none of the conditions holds, a person is at a
console, and a command may ask before a consequential action. Every question goes through
ask(), and ask() is the only code in the command line that reads standard input, so the
decision in non_interactive_reason() covers every question.
"""

import os
import sys
from typing import TextIO

import typer

NO_INPUT_ENV = "QCW_NO_INPUT"
ACTOR_ENV = "QCW_ACTOR"
TRUE_VALUES = frozenset({"1", "true", "yes", "on", "y", "t"})

# What the running command was given. main.QcwGroup.main clears it when each command ends, the
# root callback sets no_input from --no-input, and the --actor option's callback sets actor.
_given: dict = {"no_input": False, "actor": None}


def clear_given() -> None:
    _given.update(no_input=False, actor=None)


def record_no_input(value: bool) -> None:
    _given["no_input"] = bool(value)


def record_actor(value: str | None) -> str | None:
    """The --actor option's callback: it records the label for the mode decision and returns
    the value unchanged."""
    _given["actor"] = value or None
    return value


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
    """Whether stream is an interactive console: on Windows a console, elsewhere a tty."""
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


def no_input_requested() -> bool:
    """Whether `qcw --no-input` was given or QCW_NO_INPUT holds a true value."""
    return (_given["no_input"]
            or os.environ.get(NO_INPUT_ENV, "").strip().lower() in TRUE_VALUES)


def non_interactive_reason(*, actor: str | None = None, as_json: bool = False) -> str | None:
    """Why the running command is in non-interactive mode, or None in interactive mode. actor
    is the command's --actor value and as_json its --json, for a command that has them; the
    --actor option also records its value, and QCW_ACTOR is read from the environment, so a
    command without --actor still sees an agent's label."""
    if actor or _given["actor"] or os.environ.get(ACTOR_ENV):
        return "an actor label is set (QCW_ACTOR or --actor)"
    if no_input_requested():
        return "--no-input or QCW_NO_INPUT is set"
    if as_json:
        return "the output is JSON (--json)"
    if not stdin_is_terminal():
        return "standard input is not an interactive console"
    if not stdout_is_terminal():
        return "standard output is not an interactive console"
    return None


def interactive(*, actor: str | None = None, as_json: bool = False) -> bool:
    """Whether a person at a console runs the command, so that it may ask a question."""
    return non_interactive_reason(actor=actor, as_json=as_json) is None


def ask(question: str, *, actor: str | None = None, as_json: bool = False) -> bool | None:
    """The researcher's yes or no to question, asked as "question [y/N]: " in interactive mode.
    None in non-interactive mode, where the question is never printed, and when standard input
    ends before an answer. Ctrl+C exits with code 130."""
    if not interactive(actor=actor, as_json=as_json):
        return None
    while True:
        typer.echo(f"{question} [y/N]: ", nl=False)
        try:
            answer = input().strip().lower()
        except EOFError:
            typer.echo("")
            return None
        except KeyboardInterrupt:
            from .common import EXIT_INTERRUPTED  # common imports this module

            typer.echo("")
            raise typer.Exit(EXIT_INTERRUPTED) from None
        if answer in ("", "n", "no"):
            return False
        if answer in ("y", "yes"):
            return True
