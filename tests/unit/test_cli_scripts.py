"""Script jobs on the command line: the result, the output files and the script of a script
job, read through the HTTP API."""

import json
from pathlib import Path

import jsonschema
import pytest
from conftest import point_cli_at, script_request, ticking
from helpers import script_result
from typer.testing import CliRunner

from qchem_workbench.cli import job_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.core.bundle import OUTPUT_DIR

REPO = Path(__file__).parents[2]
EXAMPLE = REPO / "examples" / "script-single-point" / "job.toml"
SCHEMAS = REPO / "docs" / "schemas"
runner = CliRunner()


def _valid(document: dict) -> dict:
    """The document, after checking it against its published schema."""
    schema = json.loads((SCHEMAS / f"{document['schema']}.json").read_text(encoding="utf-8"))
    jsonschema.validate(document, schema)
    return document


def _finished(env, files=None) -> str:
    [view] = env.ctx.manager.submit(script_request(env.project_id, "run.py", "print(1)\n"))
    job_id = view.spec.job_id
    env.tick()
    out = env.executor.bundles[job_id] / OUTPUT_DIR
    (out / "files").mkdir(parents=True)
    (out / "files" / "out.txt").write_bytes(b"abc")
    (out / "script.log").write_bytes(b"done\n")
    env.executor.finish(job_id, script_result())
    env.tick()
    return job_id


def _json(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def test_jobs_result_of_a_script_job_gives_the_script_result_document(cli_client):
    job_id = _finished(cli_client)
    code, body = _json("jobs", "result", job_id)
    assert (code, body["schema"], body["kind"], body["trust_label"]) == (
        0, "qcw.script-result.v1", "script", "Computed by your script")
    assert body["result"]["reported"]["energies"][0]["energy_hartree"] == -76.0


def test_jobs_result_of_a_script_job_prints_the_trust_label_and_reported_energy(cli_client):
    job_id = _finished(cli_client)
    text = runner.invoke(cli.app, ["jobs", "result", job_id]).stdout
    assert "Computed by your script" in text
    assert "energy SCF energy: -76.00000000 hartree (HF/STO-3G)" in text
    assert "file out.txt (3 bytes)" in text


def test_jobs_files_copies_each_output_file_and_the_log(cli_client, tmp_path):
    job_id = _finished(cli_client)
    code, body = _json("jobs", "files", job_id, "--out", str(tmp_path / "got"))
    assert (code, body["schema"]) == (0, "qcw.files.v1")
    assert sorted(p.name for p in (tmp_path / "got").iterdir()) == ["out.txt", "script.log"]
    assert (tmp_path / "got" / "out.txt").read_bytes() == b"abc"


def test_jobs_files_refuses_to_replace_a_file_without_force(cli_client, tmp_path):
    job_id = _finished(cli_client)
    (tmp_path / "got").mkdir()
    (tmp_path / "got" / "out.txt").write_bytes(b"mine")
    code, _ = _json("jobs", "files", job_id, "--out", str(tmp_path / "got"))
    assert code != 0 and (tmp_path / "got" / "out.txt").read_bytes() == b"mine"
    code, _ = _json("jobs", "files", job_id, "--out", str(tmp_path / "got"), "--force")
    assert code == 0 and (tmp_path / "got" / "out.txt").read_bytes() == b"abc"


def test_jobs_script_prints_the_script_text(cli_client):
    [view] = cli_client.ctx.manager.submit(script_request(cli_client.project_id, "run.py",
                                                          "print(1)\n"))
    result = runner.invoke(cli.app, ["jobs", "script", view.spec.job_id])
    assert (result.exit_code, result.stdout) == (0, "print(1)\n")
    code, body = _json("jobs", "script", view.spec.job_id)
    assert (body["schema"], body["script"]["name"]) == ("qcw.script.v1", "run.py")


def test_jobs_result_and_files_of_a_script_job_validate_against_their_schemas(cli_client,
                                                                             tmp_path):
    job_id = _finished(cli_client)
    _valid(_json("jobs", "result", job_id)[1])
    code, files = _json("jobs", "files", job_id, "--out", str(tmp_path / "got"))
    assert (_valid(files)["trust_label"], files["unvalidated_notes"]) == (
        "Computed by your script", ["Your own scripts are unvalidated. Please check your work."])


# qcw run with a [script] table ---------------------------------------------------------------

@pytest.fixture
def script_env(cli_client, monkeypatch):
    """cli_client with a scheduler thread, and a FakeExecutor that finishes each job as the
    script run.py would: the file out.txt ("abc"), its log and the result of helpers.
    script_result (one energy "SCF energy" of -76.0 hartree)."""
    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    executor = cli_client.executor

    def finish(job_id):
        out = executor.bundles[job_id] / OUTPUT_DIR
        (out / "files").mkdir(parents=True, exist_ok=True)
        (out / "files" / "out.txt").write_bytes(b"abc")
        (out / "script.log").write_bytes(b"done\n")
        executor.finish(job_id, script_result())
    executor.on_submit = finish
    with ticking(cli_client):
        yield cli_client


def _script_job(tmp_path) -> Path:
    (tmp_path / "run.py").write_bytes(b"print(1)\n")
    (tmp_path / "a.csv").write_bytes(b"1\n")
    path = tmp_path / "job.toml"
    path.write_text('[script]\nfile = "run.py"\ninputs = ["a.csv"]\n', encoding="utf-8")
    return path


def test_qcw_run_of_a_script_job_gives_its_reported_energy_and_files_in_the_run_document(
        script_env, tmp_path):
    code, body = _json("run", str(_script_job(tmp_path)), "--out", str(tmp_path / "results"))
    [entry] = _valid(body)["jobs"]
    assert (code, entry["kind"], entry["status"], entry["phase"]) == (0, "script", "completed",
                                                                      None)
    script = entry["script"]
    assert (script["name"], script["exit_code"], script["trust_label"]) == (
        "run.py", 0, "Computed by your script")
    assert script["reported"]["energies"] == [
        {"label": "SCF energy", "energy_hartree": -76.0, "method": "HF/STO-3G"}]
    assert [f["path"] for f in script["files"]] == ["out.txt"]
    assert entry["warnings"] == ["Your own scripts are unvalidated. Please check your work."]


def test_qcw_run_sends_the_script_and_its_inputs_from_the_job_files_folder(script_env,
                                                                          tmp_path):
    code, body = _json("run", str(_script_job(tmp_path)), "--out", str(tmp_path / "results"))
    code, shown = _json("jobs", "script", body["jobs"][0]["job_id"])
    assert (shown["script"]["text"], [i["name"] for i in shown["script"]["inputs"]]) == (
        "print(1)\n", ["a.csv"])


def test_qcw_run_of_a_script_job_prints_the_energy_by_label_and_the_trust_label(script_env,
                                                                               tmp_path):
    result = runner.invoke(cli.app, ["run", str(_script_job(tmp_path)), "--out",
                                     str(tmp_path / "results")])
    assert result.exit_code == 0, result.output
    assert "Computed by your script: run.py" in result.stdout
    assert "SCF energy: E = -76.0000000000 hartree (HF/STO-3G)" in result.stdout
    assert "gas-phase" not in result.stdout


def test_the_example_script_job_file_reads_its_script_and_structure():
    text, files, script_files = job_cmds.read_input(EXAMPLE, as_json=True)
    assert (files, list(script_files)) == ({}, ["single_point.py"])


# An agent's script job from submission to result, through the real command line --------------

def test_an_agent_script_job_waits_for_approval_then_runs_on_the_stub_target_and_gives_its_result(
        api_env_factory, monkeypatch, tmp_path):
    from qchem_workbench.executors.stub import StubExecutor
    from qchem_workbench.jobs.targets import DEMO_TARGET

    env = api_env_factory(targets={"stub": DEMO_TARGET},
                          executors={"stub": StubExecutor(run_seconds=0)})
    point_cli_at(env, monkeypatch)
    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    with ticking(env):
        code, run = _json("run", str(EXAMPLE), "--out", str(tmp_path / "results"), "--target",
                          "stub", "--actor", "test-agent")
        [entry] = _valid(run)["jobs"]
        job_id = entry["job_id"]
        assert (code, entry["kind"], entry["status"]) == (9, "script", "awaiting_approval")
        assert (run["approval"]["job_ids"], run["approval"]["agent_script_approval"]) == (
            [job_id], "on")
        assert run["approval"]["reasons"] == [
            "a script submitted by 'test-agent' always needs your approval"]
        assert "Scripts that agents submit wait for the researcher's approval" in (
            run["approval"]["message"])
        code, waited = _json("jobs", "wait", job_id, "--actor", "test-agent")
        assert (code, _valid(waited)["approval"]["job_ids"]) == (9, [job_id])
        assert env.ctx.storage.spec(job_id).actor == "test-agent"

        approved = env.browser().post(f"/api/v1/approvals/{job_id}/approve")
        assert approved.status_code == 200, approved.text
        code, waited = _json("jobs", "wait", job_id, "--timeout", "30", "--actor", "test-agent")
        assert (code, waited["jobs"][0]["outcome"]) == (0, "completed")
    code, result = _json("jobs", "result", job_id, "--actor", "test-agent")
    _valid(result)
    assert (code, result["kind"], result["trust_label"], result["stand_in"]) == (
        0, "script", "Computed by your script", True)
    assert result["unvalidated_notes"] == [
        "Your own scripts are unvalidated. Please check your work."]
    assert [e["label"] for e in result["result"]["reported"]["energies"]] == ["Stand-in energy"]
    assert [f["path"] for f in result["result"]["files"]] == ["stand-in.txt"]
    code, files = _json("jobs", "files", job_id, "--out", str(tmp_path / "files"))
    assert (code, sorted(p.name for p in (tmp_path / "files").iterdir())) == (
        0, ["stand-in.txt"])
    _valid(files)
