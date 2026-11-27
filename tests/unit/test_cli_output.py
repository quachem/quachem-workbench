"""The command line writes its output as UTF-8 whatever the console's code page."""

import io
import os
import subprocess
import sys

from qchem_workbench.cli.main import use_utf8_output


def test_a_cp1252_stream_is_switched_to_utf8_so_angstrom_and_degree_survive():
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict", newline="\n")
    use_utf8_output([stream])
    stream.write("1.0000 Å, 120.00°, →\n")
    stream.flush()
    assert raw.getvalue() == "1.0000 Å, 120.00°, →\n".encode()


def test_a_utf8_stream_is_left_as_it_is():
    stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="strict")
    use_utf8_output([stream])
    assert (stream.encoding, stream.errors) == ("utf-8", "strict")


def test_qcw_writes_utf8_when_python_would_write_cp1252():
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "COLUMNS": "200"}
    result = subprocess.run([sys.executable, "-m", "qchem_workbench.cli.main", "edit", "run",
                             "Å°→.xyz"], capture_output=True, env=env, timeout=60)
    assert result.returncode == 2
    assert "file 'Å°→.xyz' does not exist" in result.stderr.decode("utf-8")
