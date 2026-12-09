"""Script jobs on the command line: the result, the output files and the script of a script
job, read through the HTTP API."""

import json

from conftest import script_request
from helpers import script_result
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.core.bundle import OUTPUT_DIR

runner = CliRunner()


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
