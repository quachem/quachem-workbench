"""The command line's two modes (cli/interaction.py). A command runs in non-interactive mode, and
never asks a question, when an actor label is set, when --no-input or QCW_NO_INPUT is given, when
the output is JSON, or when standard input or standard output is not an interactive console.
The console checks run for real in child processes."""

import os
import subprocess
import sys

import pytest
import typer
from typer.testing import CliRunner

from qchem_workbench.cli import interaction
from qchem_workbench.cli.common import ActorOption

# Prints what the real checks report for the child's own standard input and output.
PROBE = ("from qchem_workbench.cli import interaction\n"
         "print(interaction.stdin_is_terminal(), interaction.stdout_is_terminal(), "
         "interaction.interactive())\n")
# Writes the real decision for the child's own console to the file argv[1].
CONSOLE_PROBE = ("import sys\n"
                 "from qchem_workbench.cli import interaction\n"
                 "with open(sys.argv[1], 'w') as out:\n"
                 "    print(interaction.interactive(), interaction.is_terminal(out), file=out)\n")


def _env(**extra) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("QCW_ACTOR", "QCW_NO_INPUT")}
    return {**env, **extra}


def _probe(stdin, **env) -> str:
    return subprocess.run([sys.executable, "-c", PROBE], stdin=stdin, capture_output=True,
                          text=True, timeout=60, check=True, env=_env(**env)).stdout.strip()


def _in_a_new_console(tmp_path, **env) -> str:
    report = tmp_path / "report.txt"
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0  # SW_HIDE: the console gets no visible window
    subprocess.run([sys.executable, "-c", CONSOLE_PROBE, str(report)], env=_env(**env),
                   creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup,
                   timeout=60, check=True)
    return report.read_text().strip()


def _under_a_pseudo_terminal(**env) -> str:
    import pty

    leader, follower = pty.openpty()
    try:
        both = subprocess.run([sys.executable, "-c", PROBE], stdin=follower, stdout=follower,
                              timeout=60, env=_env(**env))
        assert both.returncode == 0
        return os.read(leader, 1024).decode().strip()
    finally:
        os.close(leader)
        os.close(follower)


@pytest.fixture
def at_a_console(monkeypatch):
    """Standard input and standard output are consoles, and no label or flag is set."""
    monkeypatch.setattr(interaction, "stdin_is_terminal", lambda: True)
    monkeypatch.setattr(interaction, "stdout_is_terminal", lambda: True)
    monkeypatch.delenv("QCW_ACTOR", raising=False)
    monkeypatch.delenv("QCW_NO_INPUT", raising=False)
    interaction._given.update(no_input=False, actor=None, outer_actor=None)
    yield
    interaction._given.update(no_input=False, actor=None, outer_actor=None)


# The consoles, for real -----------------------------------------------------------------------

def test_standard_input_from_the_null_device_is_no_terminal():
    # On Windows, isatty() is True for NUL, because NUL is a character device.
    assert _probe(subprocess.DEVNULL) == "False False False"


def test_standard_input_from_a_pipe_is_no_terminal():
    assert _probe(subprocess.PIPE) == "False False False"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")
def test_a_new_console_on_standard_input_and_output_is_a_terminal(tmp_path):
    # The console counts; a file opened in the same process does not.
    assert _in_a_new_console(tmp_path) == "True False"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")
def test_a_console_attached_child_with_qcw_actor_set_runs_in_non_interactive_mode(tmp_path):
    assert _in_a_new_console(tmp_path, QCW_ACTOR="claude-code") == "False False"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")
def test_a_console_attached_child_with_qcw_no_input_set_runs_in_non_interactive_mode(tmp_path):
    assert _in_a_new_console(tmp_path, QCW_NO_INPUT="1") == "False False"


@pytest.mark.skipif(sys.platform == "win32", reason="pseudo-terminals are POSIX")
def test_a_pseudo_terminal_on_standard_input_and_output_is_a_terminal():
    assert _under_a_pseudo_terminal() == "True True True"


@pytest.mark.skipif(sys.platform == "win32", reason="pseudo-terminals are POSIX")
def test_an_agent_under_a_pseudo_terminal_with_qcw_actor_set_runs_in_non_interactive_mode():
    assert _under_a_pseudo_terminal(QCW_ACTOR="claude-code") == "True True False"


@pytest.mark.skipif(sys.platform == "win32", reason="pseudo-terminals are POSIX")
def test_a_pseudo_terminal_on_standard_input_with_output_to_a_pipe_cannot_be_asked():
    import pty

    leader, follower = pty.openpty()
    try:
        assert _probe(follower) == "True False False"
    finally:
        os.close(leader)
        os.close(follower)


# The decision ---------------------------------------------------------------------------------

def test_a_person_at_a_console_with_no_label_or_flag_runs_in_interactive_mode(at_a_console):
    assert interaction.non_interactive_reason() is None


def test_qcw_actor_in_the_environment_selects_non_interactive_mode(at_a_console, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "claude-code")
    assert interaction.non_interactive_reason() == "an actor label is set (QCW_ACTOR or --actor)"


def test_an_empty_qcw_actor_sets_no_label_and_keeps_interactive_mode(at_a_console, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "")
    assert interaction.interactive()


def test_an_actor_passed_by_the_command_selects_non_interactive_mode(at_a_console):
    assert not interaction.interactive(actor="claude-code")


@pytest.mark.parametrize("value", ["1", "true", "True", "YES", "on", "y", "t", " 1 "])
def test_a_true_qcw_no_input_selects_non_interactive_mode(at_a_console, monkeypatch, value):
    monkeypatch.setenv("QCW_NO_INPUT", value)
    assert interaction.non_interactive_reason() == "--no-input or QCW_NO_INPUT is set"


@pytest.mark.parametrize("value", ["", "0", "false", "no", "off", "maybe"])
def test_a_qcw_no_input_without_a_true_value_keeps_interactive_mode(at_a_console, monkeypatch,
                                                                     value):
    monkeypatch.setenv("QCW_NO_INPUT", value)
    assert interaction.interactive()


def test_json_output_selects_non_interactive_mode(at_a_console):
    assert interaction.non_interactive_reason(as_json=True) == "the output is JSON (--json)"


def test_standard_output_that_is_not_a_console_selects_non_interactive_mode(at_a_console,
                                                                           monkeypatch):
    monkeypatch.setattr(interaction, "stdout_is_terminal", lambda: False)
    assert (interaction.non_interactive_reason()
            == "standard output is not an interactive console")


def test_ask_in_non_interactive_mode_returns_none_without_printing_or_reading(
        at_a_console, monkeypatch, capsys):
    monkeypatch.setenv("QCW_NO_INPUT", "1")
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("input() was called"))
    assert interaction.ask("Go on?") is None
    assert capsys.readouterr().out == ""


def test_ask_in_interactive_mode_prints_the_question_and_reads_the_answer(
        at_a_console, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda: "y")
    assert interaction.ask("Go on?") is True
    assert capsys.readouterr().out == "Go on? [y/N]: "


def test_a_command_given_actor_runs_in_non_interactive_mode(at_a_console):
    """The --actor option records its value, so a command that accepts --actor reaches the
    decision without passing the label on."""
    app = typer.Typer()

    @app.command()
    def probe(actor: ActorOption = None) -> None:
        typer.echo(interaction.non_interactive_reason())

    @app.command()
    def other() -> None:
        pass

    result = CliRunner().invoke(app, ["probe", "--actor", "claude-code"])
    assert result.stdout.strip() == "an actor label is set (QCW_ACTOR or --actor)"


def test_qcw_no_input_before_the_command_selects_non_interactive_mode(at_a_console,
                                                                      monkeypatch):
    from qchem_workbench.cli import main as cli

    monkeypatch.setattr(interaction, "clear_given", lambda: None)  # keep what the run recorded
    result = CliRunner().invoke(cli.app, ["--no-input", "schemas", "qcw.run.v1"])
    assert result.exit_code == 0, result.output
    assert interaction.non_interactive_reason() == "--no-input or QCW_NO_INPUT is set"


def test_the_recorded_flag_and_label_are_cleared_when_a_command_ends(at_a_console):
    from qchem_workbench.cli import main as cli

    result = CliRunner().invoke(cli.app, ["--no-input", "schemas", "qcw.run.v1"])
    assert result.exit_code == 0, result.output
    assert interaction.non_interactive_reason() is None
