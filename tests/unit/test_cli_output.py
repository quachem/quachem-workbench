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


def _planar_ammonia(completed_result, frequencies, gradient):
    """The water fixture's result with planar ammonia's frequency pattern: the umbrella mode
    imaginary at 844.91i cm⁻¹."""
    from qchem_workbench.core.result import Vibrations
    vib = Vibrations(frequencies_cm1=frequencies, ir_intensities_km_mol=[1.0] * len(frequencies),
                     residual_gradient=gradient)
    return completed_result.model_copy(update={"vibrations": vib, "thermochemistry": None})


def test_the_result_text_names_one_imaginary_frequency(completed_result, make_gradient,
                                                       stationary_rows, capsys):
    from qchem_workbench.api.summary import result_summary
    from qchem_workbench.cli.main import _print_job
    result = _planar_ammonia(completed_result, [-844.91, 1627.0, 3460.0],
                             make_gradient(stationary_rows))
    _print_job(result_summary(result))
    out = capsys.readouterr().out
    assert "NOT A MINIMUM: 1 imaginary frequency (845i cm⁻¹)" in out


def test_the_result_text_names_the_residual_gradient_when_it_is_the_cause(
        completed_result, make_gradient, non_stationary_rows, capsys):
    from qchem_workbench.api.summary import result_summary
    from qchem_workbench.cli.main import _print_job
    result = _planar_ammonia(completed_result, [1022.0, 1627.0, 3460.0],
                             make_gradient(non_stationary_rows))
    _print_job(result_summary(result))
    assert ("NOT A MINIMUM: the residual gradient is above the optimiser's thresholds"
            in capsys.readouterr().out)
