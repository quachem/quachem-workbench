import json

from helpers import plain_text, scan_result, ts_result
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli

runner = CliRunner()


def _finished(env, result) -> str:
    job_id = env.submit(1)["jobs"][0]["job_id"]
    env.tick()
    env.executor.finish(job_id, result)
    env.tick()
    return job_id


def test_jobs_ts_prints_the_saddle_point_its_imaginary_frequency_and_the_irc_ends(cli_client):
    job_id = _finished(cli_client, ts_result(irc=True))
    out = plain_text(runner.invoke(cli.app, ["jobs", "ts", job_id]).stdout)
    assert "first-order saddle point (a transition state)" in out
    assert "Imaginary frequency: 1199.7i cm⁻¹" in out
    assert "forward end: CHN, -169.1 kJ/mol, bonds only at this end: 2-3" in out
    assert "backward end: CHN, -210.0 kJ/mol, bonds only at this end: 1-3" in out
    assert "not part of a reaction set" in out


def test_jobs_ts_json_is_the_ts_document(cli_client):
    job_id = _finished(cli_client, ts_result())
    body = json.loads(runner.invoke(cli.app, ["jobs", "ts", job_id, "--json"]).stdout)
    assert body["schema"] == "qcw.ts.v1" and body["ts"]["irc"] is None


def test_jobs_scan_guess_writes_the_guess_point_as_xyz(cli_client, tmp_path):
    job_id = _finished(cli_client, scan_result(energies=(-76.0, -75.99, -76.01), guess_point=1))
    out = tmp_path / "guess.xyz"
    result = runner.invoke(cli.app, ["jobs", "scan-guess", job_id, "--out", str(out)])
    assert result.exit_code == 0, result.stdout
    assert out.read_text(encoding="utf-8").splitlines()[:2] == ["3", "scan point 2"]


def test_jobs_scan_guess_refuses_a_point_that_did_not_converge(cli_client):
    job_id = _finished(cli_client, scan_result(energies=(-76.0, None, -76.01)))
    result = runner.invoke(cli.app, ["jobs", "scan-guess", job_id, "--point", "2", "--json"])
    assert result.exit_code == 2
    assert "Point 2 of the scan did not converge" in json.loads(result.stdout)["error"]
