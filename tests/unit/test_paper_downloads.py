"""The download for a paper: its temporary file is closed, and so deleted, in every way its
download can end (api/downloads.py, storage/paper.py; docs/decisions.md, "The download for a
paper (provisional)"), and a script job's ZIP holds its script, inputs, structure, listed output
files, log, result and README.txt, never following a link."""

import io
import json

import anyio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from qchem_workbench.api.downloads import DownloadTokens, ZipDownload, zip_response
from qchem_workbench.storage import paper
from qchem_workbench.storage.paper import PaperEntry, PaperTooLarge, paper_zip


@pytest.fixture
def download(completed_result) -> ZipDownload:
    entry = PaperEntry(job_id="job-water", name="water", task="opt-freq", method="r2scan-3c",
                       basis="def2-mtzvpp", result=completed_result)
    return ZipDownload(stem="water-for-paper", archive=paper_zip([entry], set_name=None))


def test_a_served_paper_zip_closes_its_temporary_file(download):
    app = FastAPI()
    app.get("/paper")(lambda: zip_response(download))
    answer = TestClient(app).get("/paper")
    assert (answer.status_code, len(answer.content)) == (200, download.archive.size)
    assert download.archive.file.closed is True


def test_a_paper_zip_whose_client_goes_away_mid_download_closes_its_temporary_file(download):
    response = zip_response(download)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.body":
            raise OSError("the connection was reset")

    async def serve():
        await response({"type": "http", "method": "GET", "path": "/paper", "headers": [],
                        "asgi": {"spec_version": "2.4"}}, receive, send)

    with pytest.raises(ClientDisconnect):
        anyio.run(serve)
    assert download.archive.file.closed is True


def test_the_seventeenth_link_drops_the_oldest_and_closes_its_temporary_file(download):
    tokens = DownloadTokens(limit=16)
    first = tokens.issue("prj-1", download)
    for _ in range(16):
        tokens.issue("prj-1", None)
    assert download.archive.file.closed is True
    assert tokens.take(first) is None


def test_an_expired_link_closes_its_temporary_file_at_the_next_issue(download):
    now = [100.0]
    tokens = DownloadTokens(ttl=60, clock=lambda: now[0])
    tokens.issue("prj-1", download)
    now[0] = 160.0
    assert download.archive.file.closed is False
    tokens.issue("prj-1", None)
    assert download.archive.file.closed is True


def test_an_expired_link_closes_its_temporary_file_at_the_next_take(download):
    now = [100.0]
    tokens = DownloadTokens(ttl=60, clock=lambda: now[0])
    token = tokens.issue("prj-1", download)
    now[0] = 160.0
    assert tokens.take(token) is None
    assert download.archive.file.closed is True


def test_a_paper_zip_that_fails_to_build_closes_its_temporary_file(completed_result,
                                                                    monkeypatch):
    made = []
    real = paper.tempfile.SpooledTemporaryFile

    def spool(*args, **kwargs):
        made.append(real(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(paper.tempfile, "SpooledTemporaryFile", spool)
    monkeypatch.setattr(paper, "MAX_PAPER_BYTES", 100)
    entry = PaperEntry(job_id="job-water", name="water", task="opt-freq", method="r2scan-3c",
                       basis="def2-mtzvpp", result=completed_result)
    with pytest.raises(PaperTooLarge):
        paper_zip([entry], set_name=None)
    assert [f.closed for f in made] == [True]


# A script job's download for a paper ---------------------------------------------------------

CUSTOM_NOTE = "Your own scripts are unvalidated. Please check your work."
SCRIPT_DIGEST = "sha256:" + "a" * 64


def _script_entry(tmp_path, result=None, *, log=b"started\nfinished\n", files=None):
    """A finished script job "scan" that ran run.py with the input a.csv on water and wrote
    out.txt ("abc"), with script_result's record, into tmp_path/output."""
    from helpers import script_result

    from qchem_workbench.storage.paper import ScriptPaperEntry

    output = tmp_path / "output"
    (output / "files").mkdir(parents=True)
    for path, data in (files if files is not None else {"out.txt": b"abc"}).items():
        (output / "files" / path).write_bytes(data)
    if log is not None:
        (output / "script.log").write_bytes(log)
    return ScriptPaperEntry(
        job_id="job-scan", name="scan", result=result or script_result(), script_name="run.py",
        script_text="print(1)\n", inputs=(("a.csv", b"1,2\n"),),
        structure_xyz=b"3\nwater\nO 0 0 0\nH 0 0 1\nH 0 1 0\n", output=output,
        unvalidated=(CUSTOM_NOTE,))


def _zip(entry):
    import zipfile

    from qchem_workbench.storage.paper import script_paper_zip

    archive = script_paper_zip(entry)
    try:
        return zipfile.ZipFile(io.BytesIO(archive.file.read()))
    finally:
        archive.close()


def test_a_script_jobs_paper_zip_holds_its_script_inputs_structure_files_log_and_result(
        tmp_path):
    archive = _zip(_script_entry(tmp_path))
    assert sorted(archive.namelist()) == [
        "scan/README.txt", "scan/files/out.txt", "scan/inputs/a.csv", "scan/result.json",
        "scan/script.log", "scan/script/run.py", "scan/structure.xyz"]
    assert (archive.read("scan/files/out.txt"), archive.read("scan/inputs/a.csv"),
            archive.read("scan/script/run.py")) == (b"abc", b"1,2\n", b"print(1)\n")
    assert json.loads(archive.read("scan/result.json"))["kind"] == "script"


def test_a_script_jobs_paper_readme_carries_the_trust_label_notes_methods_and_docker_line(
        tmp_path):
    readme = _zip(_script_entry(tmp_path)).read("scan/README.txt").decode()
    assert readme.startswith(
        "This archive holds the script job scan for a paper.\n\nComputed by your script. The "
        "workbench checks no method, basis set or number in a script, so these are your "
        f"script's results.\nWarning: {CUSTOM_NOTE}\n")
    assert ("The calculation was run with a researcher-supplied Python script (run.py, SHA-256 "
            "cc42155088fc)") in readme
    assert "1. Q. Sun et al., Recent developments in the PySCF program package" in readme
    assert ('docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e '
            'QCW_SCRIPT_INPUTS=/work/inputs -v "$PWD:/work" -w /work --entrypoint python '
            f"{SCRIPT_DIGEST} script/run.py\n") in readme
    assert (f"{SCRIPT_DIGEST} is the ID of the engine image that ran the job "
            "(qcw-engine:test)") in readme


def test_a_gpu_script_jobs_docker_line_gives_the_gpu_the_launch_mode_and_the_engines_fix(
        tmp_path):
    from helpers import script_result

    ran = script_result().provenance.model_copy(update={
        "device": "gpu", "gpu_mode": "synchronous", "workbench_version": "0.9.0"})
    entry = _script_entry(tmp_path, script_result().model_copy(update={"provenance": ran}))
    readme = _zip(entry).read("scan/README.txt").decode()
    assert ('docker run --rm --network none --gpus all --user "$(id -u):$(id -g)" -e HOME=/tmp '
            '-e QCW_SCRIPT_INPUTS=/work/inputs -e CUDA_LAUNCH_BLOCKING=1 -v "$PWD:/work" '
            f"-w /work --entrypoint python {SCRIPT_DIGEST} -m qchem_workbench.runner.scriptboot "
            "script/run.py\n") in readme


def test_an_output_file_the_result_does_not_list_is_left_out_of_the_paper_zip(tmp_path):
    archive = _zip(_script_entry(tmp_path, files={"out.txt": b"abc", "stray.txt": b"x"}))
    assert "scan/files/stray.txt" not in archive.namelist()


def test_a_listed_output_file_that_changed_stops_the_paper_zip(tmp_path):
    from qchem_workbench.storage.output_files import OutputFileRefused

    with pytest.raises(OutputFileRefused, match="changed") as caught:
        _zip(_script_entry(tmp_path, files={"out.txt": b"abd"}))
    assert caught.value.path == "out.txt"


def test_a_symlink_in_place_of_a_listed_output_file_is_not_followed_by_the_paper_zip(tmp_path):
    import os

    from qchem_workbench.storage.output_files import OutputFileRefused

    entry = _script_entry(tmp_path, files={})
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"abc")  # the size and SHA-256 the result records for out.txt
    try:
        os.symlink(secret, entry.output / "files" / "out.txt")
    except (OSError, NotImplementedError) as exc:  # Windows without the symlink privilege
        pytest.skip(f"this system cannot make a symbolic link: {exc}")
    with pytest.raises(OutputFileRefused, match="link"):
        _zip(entry)


def test_a_paper_zip_without_the_scripts_log_says_so_in_its_readme(tmp_path):
    archive = _zip(_script_entry(tmp_path, log=None))
    assert "scan/script.log" not in archive.namelist()
    assert ("The script's log, script.log, is not in this archive: it is missing."
            in archive.read("scan/README.txt").decode())


def test_a_failed_script_job_has_nothing_to_download_for_a_paper(tmp_path):
    from helpers import script_result

    from qchem_workbench.core.script_result import ScriptFailure
    from qchem_workbench.storage.paper import NothingToDownload

    failed = script_result(status="failed", exit_code=1, failure=ScriptFailure(
        reason="script_exited_with_error", message="the script exited with code 1"))
    with pytest.raises(NothingToDownload):
        _zip(_script_entry(tmp_path, failed))
