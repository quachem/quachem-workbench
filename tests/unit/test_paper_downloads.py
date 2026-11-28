"""The temporary file of a ZIP for a paper is closed, and so deleted, in every way its download
can end (api/downloads.py, storage/paper.py; docs/decisions.md, "The download for a paper
(provisional)")."""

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
