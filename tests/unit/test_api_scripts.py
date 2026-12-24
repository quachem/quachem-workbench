"""The HTTP API for script jobs: submission with the script and its inputs as base64 text, a
re-run under the script rules, the script result with its trust label, the output files and
their download, and the script itself."""

import base64
import hashlib
import os

import pytest
from conftest import WATER_XYZ
from helpers import script_result

from qchem_workbench.core.bundle import OUTPUT_DIR
from qchem_workbench.core.script_result import OutputFile

AGENT_REASON = "a script submitted by 'claude-code' always needs your approval"
CUSTOM_NOTE = "Your own scripts are unvalidated. Please check your work."


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def script_body(project, name="run.py", *, text="print(1)\n", inputs=None, molecules=0,
                **fields):
    """A POST /submissions body for the script `name` holding `text`, with `inputs` (name ->
    bytes) and `molecules` water molecules from water.xyz."""
    inputs = dict(inputs or {})
    toml = f'[script]\nfile = "{name}"\n'
    if inputs:
        toml += "inputs = [" + ", ".join(f'"{n}"' for n in inputs) + "]\n"
    toml += "".join(f'[[molecule]]\nname = "water-{i + 1}"\nxyz_file = "water.xyz"\n'
                    for i in range(molecules))
    body = {"project": project, "input_toml": toml,
            "script_files": {name: _b64(text.encode()), **{n: _b64(d) for n, d in inputs.items()}},
            **fields}
    if molecules:
        body["files"] = {"water.xyz": WATER_XYZ}
    return body


def _post(env, body, actor=None):
    return env.client.post("/api/v1/submissions", json=body, headers=env.auth(actor))


def _get(env, path):
    return env.client.get(f"/api/v1{path}", headers=env.auth())


def _submit(env, **options) -> str:
    r = _post(env, script_body(env.project_id, **options))
    assert r.status_code == 201, r.text
    return r.json()["jobs"][0]["job_id"]


def _finish(env, job_id, result=None, files=None, log=b"started\nfinished\n"):
    """Run the job and finish it with `result` (script_result by default), first writing
    `files` (path -> bytes) into output/files and `log` as output/script.log."""
    env.tick()
    out = env.executor.bundles[job_id] / OUTPUT_DIR
    (out / "files").mkdir(parents=True, exist_ok=True)
    for path, data in (files if files is not None else {"out.txt": b"abc"}).items():
        (out / "files" / path).parent.mkdir(parents=True, exist_ok=True)
        (out / "files" / path).write_bytes(data)
    if log is not None:
        (out / "script.log").write_bytes(log)
    env.executor.finish(job_id, result or script_result())
    env.tick()
    assert env.ctx.storage.status(job_id).state == "finished"
    return out


@pytest.fixture
def finished_script_job(api_env):
    job_id = _submit(api_env)
    _finish(api_env, job_id)
    return job_id


# Submission ----------------------------------------------------------------------------------

def test_a_script_job_is_submitted_with_its_inputs_as_base64(api_env):
    job_id = _submit(api_env, inputs={"a.csv": b"1,2\n"})
    script = _get(api_env, f"/jobs/{job_id}/script").json()
    assert script["inputs"] == [{"name": "a.csv", "bytes": 4,
                                 "sha256": hashlib.sha256(b"1,2\n").hexdigest()}]
    assert (script["name"], script["text"], script["sha256"], script["device"],
            script["time_limit_minutes"]) == (
        "run.py", "print(1)\n", hashlib.sha256(b"print(1)\n").hexdigest(), "cpu", 1440)
    assert api_env.ctx.storage.script_inputs(job_id) == {"a.csv": b"1,2\n"}


def test_a_script_job_without_a_molecule_is_one_job_named_after_its_script(api_env):
    r = _post(api_env, script_body(api_env.project_id, "scan.py"))
    job = r.json()["jobs"][0]
    assert (len(r.json()["jobs"]), job["name"], job["kind"], r.json()["set_id"]) == (
        1, "scan", "script", None)


def test_a_script_job_with_two_molecules_becomes_a_set_of_two_jobs(api_env):
    sub = _post(api_env, script_body(api_env.project_id, molecules=2)).json()
    assert ([j["name"] for j in sub["jobs"]], sub["set_id"] is not None) == (
        ["water-1", "water-2"], True)


def test_device_auto_is_refused_for_a_script(api_env):
    r = _post(api_env, script_body(api_env.project_id, device="auto"))
    assert r.status_code == 422 and "cpu or gpu" in r.json()["detail"]


def test_the_device_in_the_body_overrides_the_script_tables_device(api_env):
    r = _post(api_env, script_body(api_env.project_id, device="gpu"))
    assert r.json()["jobs"][0]["script"]["device"] == "gpu"


def test_a_script_file_that_is_not_base64_is_refused_with_422(api_env):
    body = script_body(api_env.project_id)
    body["script_files"]["run.py"] = "print(1)"
    r = _post(api_env, body)
    assert r.status_code == 422 and "base64" in r.json()["detail"]


def test_a_script_file_name_with_a_folder_is_refused_with_422(api_env):
    body = script_body(api_env.project_id)
    body["script_files"]["../run.py"] = _b64(b"x")
    assert _post(api_env, body).status_code == 422


def test_more_than_21_script_files_are_refused_with_422(api_env):
    body = script_body(api_env.project_id)
    body["script_files"].update({f"f{i}.txt": _b64(b"x") for i in range(21)})
    assert _post(api_env, body).status_code == 422


def test_a_script_file_the_script_table_does_not_name_is_refused_with_422(api_env):
    body = script_body(api_env.project_id)
    body["script_files"]["extra.txt"] = _b64(b"x")
    r = _post(api_env, body)
    assert r.status_code == 422 and "extra.txt" in r.json()["detail"]


def test_script_files_sent_with_a_calculation_are_refused_with_422(api_env, water_input):
    body = {"project": api_env.project_id, "input_toml": water_input,
            "files": {"water.xyz": WATER_XYZ}, "script_files": {"run.py": _b64(b"x")}}
    r = _post(api_env, body)
    assert r.status_code == 422 and "script_files" in r.json()["detail"]


def test_a_script_submitted_while_script_jobs_are_off_is_refused_with_409(api_env):
    api_env.ctx.settings.update(script_jobs=False)
    r = _post(api_env, script_body(api_env.project_id))
    assert (r.status_code, r.json()["reason"]) == (409, "script_jobs_off")
    assert api_env.ctx.storage.job_count() == 0


def test_an_agent_labelled_script_submission_waits_for_approval(api_env):
    r = _post(api_env, script_body(api_env.project_id), actor="claude-code")
    body = r.json()
    assert (r.status_code, body["approval_required"], body["approval_reasons"]) == (
        201, True, [AGENT_REASON])
    assert body["waiting_job_ids"] == [body["jobs"][0]["job_id"]]
    api_env.tick()
    assert api_env.executor.submitted == []


# Re-run --------------------------------------------------------------------------------------

def _rerun(env, job_id, actor=None):
    return env.client.post(f"/api/v1/jobs/{job_id}/rerun", json={}, headers=env.auth(actor))


def test_rerunning_a_script_job_submits_the_same_script_and_inputs(api_env):
    job_id = _submit(api_env, inputs={"a.csv": b"1,2\n"})
    r = _rerun(api_env, job_id)
    new = r.json()["jobs"][0]["job_id"]
    spec = api_env.ctx.storage.spec(new)
    assert (r.status_code, spec.rerun_of, spec.script, spec.name) == (
        201, job_id, api_env.ctx.storage.spec(job_id).script, "run")
    assert api_env.ctx.storage.script_inputs(new) == {"a.csv": b"1,2\n"}


def test_rerunning_a_script_job_keeps_its_molecule(api_env):
    job_id = _post(api_env, script_body(api_env.project_id, molecules=1)).json()["jobs"][0][
        "job_id"]
    new = _rerun(api_env, job_id).json()["jobs"][0]["job_id"]
    spec, original = api_env.ctx.storage.spec(new), api_env.ctx.storage.spec(job_id)
    assert (spec.name, spec.molecule) == ("water-1", original.molecule)


def test_an_agent_labelled_rerun_of_a_script_waits_for_approval(api_env):
    job_id = _submit(api_env)  # submitted without a label, so it needed no approval
    r = _rerun(api_env, job_id, actor="claude-code")
    body = r.json()
    assert (r.status_code, body["approval_required"], body["approval_reasons"]) == (
        201, True, [AGENT_REASON])


def test_a_rerun_of_a_script_while_script_jobs_are_off_is_refused_with_409(api_env):
    job_id = _submit(api_env)
    api_env.ctx.settings.update(script_jobs=False)
    r = _rerun(api_env, job_id)
    assert (r.status_code, r.json()["reason"]) == (409, "script_jobs_off")


# The result ----------------------------------------------------------------------------------

def test_a_script_result_carries_the_trust_label(api_env, finished_script_job):
    out = _get(api_env, f"/jobs/{finished_script_job}/result").json()
    assert (out["kind"], out["trust_label"], out["job_id"]) == (
        "script", "Computed by your script", finished_script_job)
    assert out["result"]["reported"]["energies"][0]["energy_hartree"] == -76.0


def test_a_script_result_carries_the_jobs_unvalidated_notes(api_env, finished_script_job):
    out = _get(api_env, f"/jobs/{finished_script_job}/result").json()
    assert out["unvalidated_notes"] == [CUSTOM_NOTE]


def test_a_calculation_result_has_the_kind_calculation(api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    assert _get(api_env, f"/jobs/{job_id}/result").json()["kind"] == "calculation"


def test_a_script_job_that_has_not_ended_has_no_result(api_env):
    job_id = _submit(api_env)
    assert _get(api_env, f"/jobs/{job_id}/result").status_code == 409


# Output files --------------------------------------------------------------------------------

def test_the_file_list_names_each_output_file_and_the_log(api_env, finished_script_job):
    out = _get(api_env, f"/jobs/{finished_script_job}/files").json()
    log = b"started\nfinished\n"
    assert out["files"] == [
        {"path": "out.txt", "bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()},
        {"path": "script.log", "bytes": len(log), "sha256": hashlib.sha256(log).hexdigest()}]
    assert (out["trust_label"], out["unvalidated_notes"]) == (
        "Computed by your script", [CUSTOM_NOTE])


def test_the_file_list_of_a_job_that_has_not_ended_is_refused_with_409(api_env):
    job_id = _submit(api_env)
    assert _get(api_env, f"/jobs/{job_id}/files").status_code == 409


def test_the_file_list_of_a_calculation_job_is_refused_with_409(api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    r = _get(api_env, f"/jobs/{job_id}/files")
    assert r.status_code == 409 and "script" in r.json()["detail"]


def test_an_output_file_downloads_with_its_bytes(api_env, finished_script_job):
    r = _get(api_env, f"/jobs/{finished_script_job}/files/out.txt")
    assert (r.status_code, r.content) == (200, b"abc")
    assert r.headers["content-disposition"] == 'attachment; filename="out.txt"'


def test_the_script_log_downloads_with_its_bytes(api_env, finished_script_job):
    r = _get(api_env, f"/jobs/{finished_script_job}/files/script.log")
    assert (r.status_code, r.content) == (200, b"started\nfinished\n")


def test_an_output_file_in_a_subfolder_downloads_by_its_relative_path(api_env):
    job_id = _submit(api_env)
    data = b"1,2\n"
    files = (OutputFile(path="plots/scan.csv", bytes=4, sha256=hashlib.sha256(data).hexdigest()),)
    _finish(api_env, job_id, script_result(files=files), files={"plots/scan.csv": data})
    r = _get(api_env, f"/jobs/{job_id}/files/plots/scan.csv")
    assert (r.status_code, r.content) == (200, data)
    assert r.headers["content-disposition"] == 'attachment; filename="scan.csv"'


@pytest.mark.parametrize("name", [
    "..%2Fresult.json", "%2E%2E%2Fresult.json", "..%5Cresult.json", "%2Fetc%2Fpasswd",
    "%2E%2E%2F%2E%2E%2Fjob.json", "files%2F..%2F..%2Fresult.json", "result.json",
    "engine.log", "out.txt%00", "OUT.TXT", "C%3A%5CWindows%5Cwin.ini",
    "..%252Fresult.json"])
def test_a_file_the_result_does_not_list_cannot_be_downloaded(api_env, finished_script_job,
                                                               name):
    r = _get(api_env, f"/jobs/{finished_script_job}/files/{name}")
    assert r.status_code == 404
    assert b"result_id" not in r.content


def test_an_absolute_path_cannot_be_downloaded(api_env, finished_script_job):
    r = _get(api_env, f"/jobs/{finished_script_job}/files//etc/passwd")
    assert r.status_code == 404


def _link_or_skip(link, target, directory=False):
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError) as exc:  # Windows without the symlink privilege
        pytest.skip(f"this system cannot make a symbolic link: {exc}")


def test_a_symlink_planted_in_place_of_a_listed_file_is_not_followed(api_env,
                                                                     finished_script_job):
    out = api_env.executor.bundles[finished_script_job] / OUTPUT_DIR
    (out / "files" / "out.txt").unlink()
    _link_or_skip(out / "files" / "out.txt", out / "result.json")
    r = _get(api_env, f"/jobs/{finished_script_job}/files/out.txt")
    assert r.status_code == 409 and b"result_id" not in r.content
    assert "link" in r.json()["detail"]


def test_a_symlinked_folder_in_a_listed_path_is_not_followed(api_env, tmp_path):
    job_id = _submit(api_env)
    data = b"secret"
    files = (OutputFile(path="plots/x.txt", bytes=6, sha256=hashlib.sha256(data).hexdigest()),)
    out = _finish(api_env, job_id, script_result(files=files), files={})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "x.txt").write_bytes(data)
    _link_or_skip(out / "files" / "plots", elsewhere, directory=True)
    r = _get(api_env, f"/jobs/{job_id}/files/plots/x.txt")
    assert r.status_code == 409 and r.content != data


def test_a_symlink_in_place_of_the_script_log_is_not_followed(api_env, finished_script_job):
    out = api_env.executor.bundles[finished_script_job] / OUTPUT_DIR
    (out / "script.log").unlink()
    _link_or_skip(out / "script.log", out / "result.json")
    assert _get(api_env, f"/jobs/{finished_script_job}/files/script.log").status_code == 409
    listed = _get(api_env, f"/jobs/{finished_script_job}/files").json()["files"]
    assert [f["path"] for f in listed] == ["out.txt"]


def test_a_listed_file_changed_after_the_job_ended_is_refused_with_409(api_env,
                                                                       finished_script_job):
    out = api_env.executor.bundles[finished_script_job] / OUTPUT_DIR
    (out / "files" / "out.txt").write_bytes(b"abd")
    r = _get(api_env, f"/jobs/{finished_script_job}/files/out.txt")
    assert r.status_code == 409 and "changed" in r.json()["detail"]


def test_a_listed_file_that_was_removed_is_refused_with_409(api_env, finished_script_job):
    out = api_env.executor.bundles[finished_script_job] / OUTPUT_DIR
    (out / "files" / "out.txt").unlink()
    assert _get(api_env, f"/jobs/{finished_script_job}/files/out.txt").status_code == 409


# The download for a paper ---------------------------------------------------------------------

def test_a_script_jobs_download_for_a_paper_holds_its_script_inputs_files_log_and_readme(api_env):
    import io
    import zipfile

    job_id = _submit(api_env, inputs={"a.csv": b"1,2\n"})
    _finish(api_env, job_id)
    r = _get(api_env, f"/jobs/{job_id}/paper")
    assert r.status_code == 200, r.text
    archive = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(archive.namelist()) == [
        "run/README.txt", "run/files/out.txt", "run/inputs/a.csv", "run/result.json",
        "run/script.log", "run/script/run.py"]
    readme = archive.read("run/README.txt").decode()
    assert "Computed by your script." in readme and f"Warning: {CUSTOM_NOTE}" in readme


def test_a_script_jobs_download_for_a_paper_is_refused_when_a_listed_file_changed(
        api_env, finished_script_job):
    out = api_env.executor.bundles[finished_script_job] / OUTPUT_DIR
    (out / "files" / "out.txt").write_bytes(b"abd")
    r = _get(api_env, f"/jobs/{finished_script_job}/paper")
    assert r.status_code == 409 and "out.txt" in r.json()["detail"]


def test_a_failed_script_job_has_no_download_for_a_paper(api_env):
    from qchem_workbench.core.script_result import ScriptFailure

    job_id = _submit(api_env)
    _finish(api_env, job_id, script_result(status="failed", exit_code=1, failure=ScriptFailure(
        reason="script_exited_with_error", message="the script exited with code 1")))
    assert _get(api_env, f"/jobs/{job_id}/paper").status_code == 409


# The script ----------------------------------------------------------------------------------

def test_a_calculation_that_has_not_finished_has_no_script(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = _get(api_env, f"/jobs/{job_id}/script")
    assert r.status_code == 409 and "has no result" in r.json()["detail"]


def test_the_script_of_an_unknown_job_is_404(api_env):
    assert _get(api_env, "/jobs/nope/script").status_code == 404
