import pytest
import typer

from qchem_workbench.cli import job_cmds


def test_a_script_job_file_is_read_with_its_script_and_inputs_as_base64(tmp_path):
    (tmp_path / "run.py").write_bytes(b"print(1)\n")
    (tmp_path / "a.csv").write_bytes(b"1\n")
    path = tmp_path / "job.toml"
    path.write_text('[script]\nfile = "run.py"\ninputs = ["a.csv"]\n', encoding="utf-8")
    text, files, script_files = job_cmds.read_input(path, as_json=True)
    assert (files, script_files) == ({}, {"run.py": "cHJpbnQoMSkK", "a.csv": "MQo="})


def test_a_calculation_job_file_is_read_with_no_script_files(tmp_path):
    path = tmp_path / "job.toml"
    path.write_text('[calculation]\ntask = "single-point"\n'
                    '[[molecule]]\nname = "w"\nsmiles = "O"\n', encoding="utf-8")
    assert job_cmds.read_input(path, as_json=True)[2] == {}


def test_a_script_over_its_limit_is_refused_on_this_computer_with_exit_code_2(tmp_path, capsys):
    (tmp_path / "run.py").write_bytes(b"#" * (256 * 1024 + 1))
    path = tmp_path / "job.toml"
    path.write_text('[script]\nfile = "run.py"\n', encoding="utf-8")
    with pytest.raises(typer.Exit) as exit_info:
        job_cmds.read_input(path, as_json=True)
    assert exit_info.value.exit_code == 2
    assert "262144 bytes" in capsys.readouterr().out
