"""Waiting on many jobs costs a bounded number of requests: the event stream where the client
can hold it open, otherwise one listing per poll for every 100 jobs, and never one request per
job."""

import contextlib
import json
import re
import threading
import time

from conftest import WATER_XYZ

from qchem_workbench.cli import job_cmds
from qchem_workbench.cli.client import ServiceClient, connect, parse_events
from qchem_workbench.executors.stub import StubExecutor
from qchem_workbench.jobs.approval import ApprovalLimits
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import read_service_file, run_service
from qchem_workbench.service.settings import SettingsStore

PER_JOB = re.compile(r"^/jobs/[^/]+$")


def _job(job_id, state, history=1):
    return {"job_id": job_id, "state": state, "holds": [], "history": [{}] * history}


class FakeService:
    """A client for a service whose jobs finish after `polls` listings, or, with events, whose
    event stream reports each job finished. It records every request."""

    def __init__(self, n, polls=3, events=False):
        self.ids = [f"job-{i:03d}" for i in range(n)]
        self.polls, self.listings = polls, 0
        self.requests = []
        self.streams = events
        self.jobs = {i: _job(i, "queued") for i in self.ids}

    def get(self, path, **params):
        self.requests.append((path, params))
        assert path == "/jobs", path
        self.listings += 1
        if not self.streams and self.listings > (self.polls - 1) * 3:  # from the last poll
            self.jobs = {i: _job(i, "finished", 3) for i in self.ids}
        wanted = params["job_id"]
        return {"items": [self.jobs[i] for i in wanted], "total": len(wanted),
                "limit": params["limit"], "offset": 0}

    @contextlib.contextmanager
    def open_events(self):
        service = self

        class Response:
            status_code = 200

            def iter_lines(self):
                while not service.listings:  # the first listing comes after the stream opens
                    time.sleep(0.01)
                yield ": keep-alive"
                yield ""
                for job_id in service.ids:
                    yield "event: job"
                    yield "data: " + json.dumps(_job(job_id, "finished", 3))
                    yield ""
                time.sleep(60)  # the stream stays open until the waiter closes it

            def close(self):
                pass
        yield Response()


def test_parse_events_reads_job_and_target_messages_and_skips_keep_alives():
    lines = ["id: e:1", "event: job", 'data: {"job_id": "a"}', "", ": keep-alive", "",
             "event: target", 'data: {"name": "local"}', "", "event: resync", "data: {}", ""]
    assert list(parse_events(lines)) == [("job", {"job_id": "a"}),
                                         ("target", {"name": "local"}), ("resync", {})]


def test_waiting_on_300_jobs_without_the_event_stream_sends_three_listings_per_poll(
        monkeypatch):
    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    service = FakeService(300, polls=4)
    jobs, outcome = job_cmds.wait_for(service, service.ids, timeout=30)
    assert outcome == "done" and [j["job_id"] for j in jobs] == service.ids
    assert [len(p["job_id"]) for _, p in service.requests] == [100, 100, 100] * 4


def test_waiting_on_300_jobs_on_the_event_stream_sends_only_the_first_three_listings():
    service = FakeService(300, events=True)
    jobs, outcome = job_cmds.wait_for(service, service.ids, timeout=30)
    assert outcome == "done" and {j["state"] for j in jobs} == {"finished"}
    assert [len(p["job_id"]) for _, p in service.requests] == [100, 100, 100]


def test_an_event_older_than_the_listing_does_not_replace_it():
    current = _job("a", "finished", 3)
    assert job_cmds._newer(_job("a", "running", 2), current) is False
    assert job_cmds._newer(_job("a", "finished", 3), current) is True


class CountingClient(ServiceClient):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.requests = []

    def request(self, method, path, **kwargs):
        self.requests.append((method, path, dict(kwargs.get("params") or {})))
        return super().request(method, path, **kwargs)


class _Quiet:
    def status(self):
        return "quiet"

    def set_active(self, active, reason):
        pass

    def release(self):
        pass

    def send(self, notice):
        pass

    def close(self):
        pass


def _input(n):
    molecules = "".join(f'[[molecule]]\nname = "water-{i + 1}"\nxyz_file = "water.xyz"\n'
                        for i in range(n))
    return ('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
            'device = "cpu"\n' + molecules)


def test_a_wait_on_a_running_service_follows_its_event_stream_without_per_job_requests(
        tmp_path):
    home = Home(tmp_path / "home")
    home.ensure()
    home.targets.write_text(json.dumps({"schema_version": 1, "targets": [
        {"name": "stub", "kind": "stub", "max_concurrent": 64, "min_free_disk_mb": 0}]}),
        encoding="utf-8")
    SettingsStore(home.settings).update(approval=ApprovalLimits(max_jobs_per_submission=1000))
    thread = threading.Thread(target=run_service, args=(home,), kwargs={
        "executors": {"stub": StubExecutor(run_seconds=0)}, "inhibitor": _Quiet(),
        "notifier": _Quiet(), "signin_folder": tmp_path / "signin", "tick_seconds": 0.05},
        daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while read_service_file(home) is None and time.monotonic() < deadline:
        time.sleep(0.05)
    real = connect(home, None, autostart=False)
    client = CountingClient(real.http, None, home, streams=True)
    try:
        project = client.post("/projects", {"name": "Many", "path": str(tmp_path / "many")})
        # Held at a start time, so every job is still queued when the wait begins.
        sub = client.post("/submissions", {
            "project": project["project_id"], "input_toml": _input(30),
            "files": {"water.xyz": WATER_XYZ}, "target": "stub",
            "not_before": "2999-01-01T00:00:00+00:00"})
        ids = [j["job_id"] for j in sub["jobs"]]
        client.requests.clear()
        done = {}
        waiter = threading.Thread(target=lambda: done.update(
            result=job_cmds.wait_for(client, ids, timeout=60)))
        waiter.start()
        time.sleep(1.0)  # the waiter is on the stream before the jobs are released
        ServiceClient(real.http).post(f"/sets/{sub['set_id']}/reschedule", {"not_before": None})
        waiter.join(timeout=60)
        jobs, outcome = done["result"]
        assert outcome == "done" and {j["state"] for j in jobs} == {"finished"}
        assert not [r for r in client.requests if PER_JOB.match(r[1])]
        # The first read is one listing; the events carry every change after it.
        assert [r[1] for r in client.requests] == ["/jobs"]
    finally:
        real.http.post("/api/v1/service/stop")
        thread.join(timeout=30)


class RestartingService(FakeService):
    """A service that does not answer the listings numbered in `down` (a restart), and counts
    reconnects."""

    def __init__(self, n, down, **kwargs):
        super().__init__(n, **kwargs)
        self.down, self.calls, self.reconnects = set(down), 0, 0

    def get(self, path, **params):
        self.calls += 1
        if self.calls in self.down:
            from qchem_workbench.cli.client import ServiceUnavailable

            raise ServiceUnavailable("the workbench service did not answer")
        return super().get(path, **params)

    def reconnect(self):
        self.reconnects += 1


def test_a_wait_rides_through_a_service_restart_and_reconnects(monkeypatch):
    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(job_cmds, "RETRY_SECONDS", 0.01)
    service = RestartingService(3, down={2, 3, 4}, polls=2)
    jobs, outcome = job_cmds.wait_for(service, service.ids, timeout=30)
    assert outcome == "done" and service.reconnects == 3


def test_a_wait_gives_up_when_the_service_stays_away(monkeypatch):
    import pytest

    from qchem_workbench.cli.client import ServiceUnavailable

    monkeypatch.setattr(job_cmds, "RETRY_SECONDS", 0.01)
    monkeypatch.setattr(job_cmds, "RIDE_THROUGH_SECONDS", 0.05)
    service = RestartingService(1, down=range(1, 1000))
    with pytest.raises(ServiceUnavailable):
        job_cmds.wait_for(service, service.ids, timeout=30)


def test_a_wait_opens_the_event_stream_again_after_it_breaks(monkeypatch):
    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.05)
    service = FakeService(2, events=True)
    opens = []
    first_open = service.open_events

    @contextlib.contextmanager
    def open_events():
        opens.append(1)
        if len(opens) == 1:  # the first stream breaks at once, as at a restart

            class Broken:
                status_code = 200

                def iter_lines(self):
                    return iter(())

                def close(self):
                    pass
            yield Broken()
        else:
            with first_open() as response:
                yield response
    service.open_events = open_events
    jobs, outcome = job_cmds.wait_for(service, service.ids, timeout=30)
    assert outcome == "done" and len(opens) == 2
