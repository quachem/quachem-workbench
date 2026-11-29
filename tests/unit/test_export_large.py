"""A 200 MB project exported through a real HTTP server with a slow compressor: the command line
does not time out, the response starts at once, and memory stays bounded. Everything runs in this
process, so the memory figure covers the service's side too."""

import dataclasses
import io
import os
import socket
import threading
import time
import tracemalloc
import zipfile
from pathlib import Path

import httpx
import pytest
import uvicorn

from qchem_workbench.api.app import create_app
from qchem_workbench.cli.client import DOWNLOAD_TIMEOUT, ServiceClient, ServiceUnavailable

MEGABYTES = 200
SLOW_SECONDS = 0.01  # per 1 MiB chunk handed to the compressor
STALL_SECONDS = 2.5  # one pause in the middle, longer than the client's read timeout below
CLIENT_READ_TIMEOUT = 0.5


@pytest.fixture
def server(api_env, monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    api_env.ctx.info = dataclasses.replace(api_env.ctx.info, port=port)
    app = create_app(api_env.ctx)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="off")
    uv = uvicorn.Server(config)
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not uv.started and time.time() < deadline:
        time.sleep(0.05)
    assert uv.started
    yield api_env, port
    uv.should_exit = True
    thread.join(timeout=10)
    # A test's archive writer must end with its test. A writer left running would call the next
    # test's patched zipfile write, and could take a failure or a stall that test meant for its own.
    assert _until(lambda: not _writers(), seconds=30), "an archive writer outlived its test"


def _big_project(api_env):
    folder = api_env.ctx.storage.find_project(api_env.project_id).path
    output = folder / "jobs" / "job-1" / "bundle" / "output"
    output.mkdir(parents=True)
    (folder / "jobs" / "job-1" / "job.json").write_text("{}")
    block = bytes(1024 * 1024)
    for n in range(4):
        with (output / f"engine-{n}.out").open("wb") as fh:
            for _ in range(MEGABYTES // 4):
                fh.write(block)
    return folder


def _slow_compressor(monkeypatch):
    real = zipfile._ZipWriteFile.write
    calls = {"n": 0}

    def slow(self, data):
        calls["n"] += 1
        time.sleep(STALL_SECONDS if calls["n"] == MEGABYTES // 2 else SLOW_SECONDS)
        return real(self, data)

    monkeypatch.setattr(zipfile._ZipWriteFile, "write", slow)
    return calls


def test_a_200_mb_export_with_a_slow_compressor_does_not_time_out_and_keeps_memory_bounded(
        server, monkeypatch, tmp_path):
    api_env, port = server
    _big_project(api_env)
    calls = _slow_compressor(monkeypatch)
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=api_env.auth(),
                        timeout=CLIENT_READ_TIMEOUT, trust_env=False)
    client = ServiceClient(http)
    part = tmp_path / "project.zip.part"
    tracemalloc.start()
    started = time.monotonic()

    class Sink:
        def __init__(self):
            self.file = part.open("wb")

        def write(self, chunk):
            self.file.write(chunk)

    sink = Sink()
    try:
        headers = client.download(f"/projects/{api_env.project_id}/archive", sink)
    finally:
        sink.file.close()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    assert calls["n"] >= MEGABYTES  # the slow compressor was used for the whole 200 MB
    assert headers["x-qcw-archive-files"] == "6" and headers["x-qcw-archive-skipped"] == "0"
    assert "content-length" not in headers
    assert peak < 64 * 1024 * 1024, f"peak {peak / 2**20:.1f} MiB"
    archive = zipfile.ZipFile(part)
    assert archive.testzip() is None
    assert sum(i.file_size for i in archive.infolist()) >= MEGABYTES * 1024 * 1024
    # the stall of 2.5 s was longer than the client's own read timeout, which the download ignores
    assert time.monotonic() - started > STALL_SECONDS
    assert DOWNLOAD_TIMEOUT.read is None and DOWNLOAD_TIMEOUT.connect == 10.0


def test_the_response_starts_at_once_while_the_archive_is_still_being_written(server, monkeypatch):
    api_env, port = server
    _big_project(api_env)
    real = zipfile._ZipWriteFile.write
    calls = {"n": 0}
    blocked, release = threading.Event(), threading.Event()

    def block_on_the_third_chunk(self, data):
        calls["n"] += 1
        if calls["n"] == 3:
            blocked.set()
            release.wait(30)  # the compressor is stuck here until the test lets it go
        return real(self, data)

    monkeypatch.setattr(zipfile._ZipWriteFile, "write", block_on_the_third_chunk)
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=api_env.auth(),
                        timeout=30, trust_env=False)
    try:
        with http.stream("GET", f"/api/v1/projects/{api_env.project_id}/archive") as response:
            # The status and headers are here although the compressor has not passed its third
            # chunk, so the response does not wait for the archive to be written.
            assert response.status_code == 200
            assert response.headers["x-qcw-archive-files"] == "6"
            assert blocked.wait(10) and calls["n"] == 3
    finally:
        release.set()


def test_the_same_stall_does_time_out_a_client_that_reads_the_whole_body_at_once(
        server, monkeypatch):
    api_env, port = server
    _big_project(api_env)
    _slow_compressor(monkeypatch)
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=api_env.auth(),
                        timeout=CLIENT_READ_TIMEOUT, trust_env=False)
    with pytest.raises(httpx.ReadTimeout):
        http.get(f"/api/v1/projects/{api_env.project_id}/archive")


def test_an_archive_cut_off_by_the_service_is_an_error_and_leaves_no_short_file(
        server, monkeypatch, tmp_path):
    api_env, port = server
    folder = _big_project(api_env)
    real = zipfile._ZipWriteFile.write
    seen = {"n": 0}

    def break_midway(self, data):
        seen["n"] += 1
        if seen["n"] == 20:
            Path(folder / "jobs" / "job-1" / "bundle" / "output" / "engine-0.out").unlink()
            raise OSError("the disk failed")
        return real(self, data)

    monkeypatch.setattr(zipfile._ZipWriteFile, "write", break_midway)
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=api_env.auth(),
                        trust_env=False)
    client = ServiceClient(http)
    with pytest.raises(ServiceUnavailable, match="stopped sending the file before it was complete"):
        with (tmp_path / "x.part").open("wb") as sink:
            client.download(f"/projects/{api_env.project_id}/archive", sink)


def _random_project(api_env, megabytes=48):
    folder = api_env.ctx.storage.find_project(api_env.project_id).path
    output = folder / "jobs" / "job-1" / "bundle" / "output"
    output.mkdir(parents=True)
    (folder / "jobs" / "job-1" / "job.json").write_text("{}")
    with (output / "engine.out").open("wb") as fh:
        for _ in range(megabytes):
            fh.write(os.urandom(1024 * 1024))  # incompressible, so the archive is as big
    return folder


def _writers():
    return [t for t in threading.enumerate() if t.name == "archive-writer" and t.is_alive()]


def _until(condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


def test_a_browser_that_disconnects_mid_download_frees_the_slots_and_ends_the_writer(server):
    from qchem_workbench.api import molecules

    api_env, port = server
    folder = _random_project(api_env)
    before = sorted(p.name for p in folder.rglob("*"))
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=api_env.auth(),
                        timeout=10, trust_env=False)
    with http.stream("GET", f"/api/v1/projects/{api_env.project_id}/archive") as response:
        assert response.status_code == 200
        first = next(response.iter_raw(chunk_size=64 * 1024))
        assert len(first) > 0
        assert _writers() != [] and str(folder) in molecules._ARCHIVING_PROJECTS
    http.close()  # the browser went away with most of the archive unsent
    assert _until(lambda: not _writers()), "the writer thread is still running"
    assert _until(lambda: molecules._ARCHIVING_PROJECTS == set())
    for _ in range(2):  # both archive slots are free again
        molecules._reserve_archive(f"slot-check-{_}")
    molecules._release_archive("slot-check-0")
    molecules._release_archive("slot-check-1")
    assert sorted(p.name for p in folder.rglob("*")) == before  # nothing was left behind
    again = httpx.get(f"http://127.0.0.1:{port}/api/v1/projects/{api_env.project_id}/archive",
                      headers=api_env.auth(), timeout=60, trust_env=False)
    assert again.status_code == 200
    assert zipfile.ZipFile(io.BytesIO(again.content)).testzip() is None
