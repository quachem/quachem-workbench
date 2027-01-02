"""Where the workbench offers a finished job as a PySCF script: the route, the result's
script_refusal, the command line and the download for a paper."""

import ast
import io
import json
import zipfile

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli

runner = CliRunner()


def _get(env, path):
    return env.client.get(f"/api/v1{path}", headers=env.auth())


def finish(env, result, job_id=None) -> str:
    """Submit a water job, finish it with `result` and return its ID."""
    job_id = job_id or env.submit(1)["jobs"][0]["job_id"]
    env.tick()
    env.executor.finish(job_id, result)
    env.tick()
    return job_id


@pytest.fixture
def failed_result(completed_result):
    from qchem_workbench.core.result import Failure

    return completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None, "dipole_debye": None,
        "dipole_origin": None, "orbitals": None, "ground_state_complete": False,
        "failure": Failure(reason="scf_not_converged", message="No.")})


def test_the_script_route_gives_a_finished_calculation_as_a_generated_script(api_env,
                                                                             completed_result):
    job_id = finish(api_env, completed_result)
    out = _get(api_env, f"/jobs/{job_id}/script").json()
    assert (out["origin"], out["name"], out["device"], out["inputs"]) == (
        "generated", "water-1-opt-freq.py", "cpu", [])
    assert "The job \"water-1\" of Quachem Workbench" in out["text"]
    ast.parse(out["text"])


def test_the_result_of_a_job_with_a_script_has_no_refusal(api_env, completed_result):
    job_id = finish(api_env, completed_result)
    assert _get(api_env, f"/jobs/{job_id}/result").json()["script_refusal"] is None


def test_a_failed_job_gives_the_reason_in_place_of_a_script(api_env, failed_result):
    job_id = finish(api_env, failed_result)
    reason = "the job did not complete, so it has no numbers for a script to repeat"
    answer = _get(api_env, f"/jobs/{job_id}/script")
    assert (answer.status_code, answer.json()["detail"]) == (
        409, f"the workbench cannot save job {job_id} as a script: {reason}")
    assert _get(api_env, f"/jobs/{job_id}/result").json()["script_refusal"] == reason


def test_a_job_that_has_not_finished_has_no_script(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    assert _get(api_env, f"/jobs/{job_id}/script").status_code == 409


def test_a_generated_script_runs_as_a_new_script_job(api_env, completed_result):
    from test_api_scripts import script_body

    job_id = finish(api_env, completed_result)
    saved = _get(api_env, f"/jobs/{job_id}/script").json()
    body = script_body(api_env.project_id, name=saved["name"], text=saved["text"])
    answer = api_env.client.post("/api/v1/submissions", json=body, headers=api_env.auth())
    assert answer.status_code == 201, answer.text
    new = answer.json()["jobs"][0]["job_id"]
    out = _get(api_env, f"/jobs/{new}/script").json()
    assert (out["origin"], out["text"]) == ("submitted", saved["text"])


def test_the_download_for_a_paper_holds_the_script_and_describes_it(api_env, completed_result):
    job_id = finish(api_env, completed_result)
    archive = zipfile.ZipFile(io.BytesIO(_get(api_env, f"/jobs/{job_id}/paper").content))
    script = _get(api_env, f"/jobs/{job_id}/script").json()["text"]
    assert archive.read("water-1-opt-freq.py").decode() == script
    assert "water-1-opt-freq.py: the plain PySCF script" in archive.read("README.txt").decode()


def test_qcw_jobs_script_writes_the_script_and_refuses_to_replace_a_file(
        cli_client, completed_result, tmp_path):
    job_id = finish(cli_client, completed_result)
    target = tmp_path / "run.py"
    args = ["jobs", "script", job_id, "--out", str(target)]
    first = runner.invoke(cli.app, [*args, "--json"])
    body = json.loads(first.stdout)
    assert (first.exit_code, body["path"], body["script"]["origin"]) == (
        0, str(target.resolve()), "generated")
    assert target.read_text(encoding="utf-8") == body["script"]["text"]
    second = runner.invoke(cli.app, args)
    assert second.exit_code == 2 and "--force" in second.output
    assert runner.invoke(cli.app, [*args, "--force"]).exit_code == 0


def test_qcw_jobs_script_names_the_reason_for_a_failed_job(cli_client, failed_result):
    job_id = finish(cli_client, failed_result)
    result = runner.invoke(cli.app, ["jobs", "script", job_id, "--json"])
    assert result.exit_code != 0 and "did not complete" in json.loads(result.stdout)["error"]


def test_a_job_of_the_second_order_solver_gives_the_reason_in_place_of_a_script(api_env,
                                                                                completed_result):
    from qchem_workbench.core.result import ScfAttempt, ScfFallback

    attempt = ScfAttempt(start="fresh_guess", converged=True, energy_hartree=-76.4, stable=True,
                         instabilities_followed=0)
    job_id = finish(api_env, completed_result.model_copy(update={
        "scf_fallback": ScfFallback(first_solver_cycles=100, attempts=(attempt,))}))
    assert "second-order solver" in _get(api_env, f"/jobs/{job_id}/result").json()[
        "script_refusal"]
