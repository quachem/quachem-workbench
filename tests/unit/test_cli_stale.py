"""The terminal check behind the restart question (cli/stale.py), run for real in child
processes: the question is asked only when standard input and standard output are both an
interactive terminal (on Windows, a console)."""

import subprocess
import sys

import pytest

# Prints what the real checks report for the child's own standard input and output.
PROBE = ("from qchem_workbench.cli import stale\n"
         "print(stale.stdin_is_terminal(), stale.stdout_is_terminal(), stale.can_ask())\n")


def _probe(stdin) -> str:
    return subprocess.run([sys.executable, "-c", PROBE], stdin=stdin, capture_output=True,
                          text=True, timeout=60, check=True).stdout.strip()


def test_standard_input_from_the_null_device_is_no_terminal():
    # On Windows, isatty() is True for NUL, because NUL is a character device.
    assert _probe(subprocess.DEVNULL) == "False False False"


def test_standard_input_from_a_pipe_is_no_terminal():
    assert _probe(subprocess.PIPE) == "False False False"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")
def test_a_new_console_on_standard_input_and_output_is_a_terminal(tmp_path):
    report = tmp_path / "report.txt"
    script = ("import sys\n"
              "from qchem_workbench.cli import stale\n"
              "with open(sys.argv[1], 'w') as out:\n"
              "    print(stale.can_ask(), stale.is_terminal(out), file=out)\n")
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0  # SW_HIDE: the console gets no visible window
    subprocess.run([sys.executable, "-c", script, str(report)],
                   creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup,
                   timeout=60, check=True)
    # The console counts; a file opened in the same process does not.
    assert report.read_text().strip() == "True False"


@pytest.mark.skipif(sys.platform == "win32", reason="pseudo-terminals are POSIX")
def test_a_pseudo_terminal_on_standard_input_and_output_is_a_terminal():
    import os
    import pty

    leader, follower = pty.openpty()
    try:
        both = subprocess.run([sys.executable, "-c", PROBE], stdin=follower, stdout=follower,
                              timeout=60)
        assert both.returncode == 0
        assert os.read(leader, 1024).decode().strip() == "True True True"
    finally:
        os.close(leader)
        os.close(follower)


@pytest.mark.skipif(sys.platform == "win32", reason="pseudo-terminals are POSIX")
def test_a_pseudo_terminal_on_standard_input_with_output_to_a_pipe_cannot_be_asked():
    import os
    import pty

    leader, follower = pty.openpty()
    try:
        assert _probe(follower) == "True False False"
    finally:
        os.close(leader)
        os.close(follower)
