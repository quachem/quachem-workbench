"""After an unclean stop: when the index is trusted to be clean, what the scheduler thread
does after a rebuild, how commands wait for a service that is not ready, and what status
shows."""

import json

import httpx
import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import common
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import ServiceClient, ServiceTimeout
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import Ticker, build_service, index_trusted, rebuild_if_needed
from qchem_workbench.storage.folders import FolderStorage

NOT_READY = {"detail": "the workbench service is rebuilding the job index after an unclean "
                       "stop; it answers when the rebuild ends", "reason": "not_ready"}


class Quiet:
    def set_active(self, active, reason):
        pass

    def release(self):
        pass

    def status(self):
        return "quiet"


def _unclean_service(tmp_path, job_spec):
    home = Home(tmp_path / "home")
    home.ensure()
    store = FolderStorage(home.index, home.registry)
    project = store.create_project("P", tmp_path / "p", route="cli")
    store.create_jobs([job_spec(project_id=project.record.project_id)])
    store.mark_clean(False)
    store.close()
    return build_service(home, executors={}, inhibitor=Quiet(),
                         signin_folder=tmp_path / "signin")


def test_a_stop_never_marks_the_index_clean_after_a_failed_rebuild(tmp_path, job_spec,
                                                                   monkeypatch):
    ctx = _unclean_service(tmp_path, job_spec)
    try:
        assert index_trusted(ctx, None) is False  # the rebuild has not run yet

        def broken():
            raise RuntimeError("disk read failed")
        monkeypatch.setattr(ctx.storage, "rebuild_index", broken)
        with pytest.raises(RuntimeError):
            rebuild_if_needed(ctx)
        assert (ctx.rebuild_failed, ctx.rebuilding_index) == (True, False)
        assert index_trusted(ctx, None) is False
    finally:
        ctx.storage.close()


def test_a_stop_never_marks_a_stale_index_clean(tmp_path, job_spec):
    ctx = _unclean_service(tmp_path, job_spec)
    try:
        rebuild_if_needed(ctx)
        assert index_trusted(ctx, None) is True
        ctx.storage.index_stale = True  # an index write failed after the rebuild
        assert index_trusted(ctx, None) is False
    finally:
        ctx.storage.close()


def test_the_scheduler_skips_reconciliation_when_a_stop_came_during_the_rebuild():
    calls = []

    class Manager:
        reconciled = False

        def reconcile_at_startup(self):
            calls.append("reconcile")

        def active(self):
            return False

        def tick(self):
            calls.append("tick")

    ticker = Ticker(Manager(), Quiet(), 0.01, prepare=lambda: ticker.stop())
    ticker.run()
    assert calls == []


def _not_ready_client():
    def handler(request):
        return httpx.Response(503, json=NOT_READY)
    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:1")
    return ServiceClient(http)


def test_a_wait_for_a_service_that_is_not_ready_ends_at_the_commands_timeout(monkeypatch):
    import time

    client = _not_ready_client()
    client.deadline = time.monotonic()  # the --timeout has passed
    with pytest.raises(ServiceTimeout) as raised:
        client.get("/jobs")
    assert str(raised.value) == ("stopped waiting at the command's --timeout; the workbench "
                                 "service is rebuilding the job index after an unclean stop")


def test_qcw_jobs_wait_exits_6_when_its_timeout_passes_while_the_index_rebuilds(monkeypatch):
    monkeypatch.setattr(common, "CLIENT_FACTORY",
                        lambda actor, autostart=True, demo=False: _not_ready_client())
    result = CliRunner().invoke(cli.app, ["jobs", "wait", "j-1", "--timeout", "0", "--json"])
    assert result.exit_code == 6
    assert json.loads(result.stdout) == {
        "schema": "qcw.error.v1", "code": 6,
        "error": "stopped waiting at the command's --timeout; the workbench service is "
                 "rebuilding the job index after an unclean stop"}


def test_service_status_says_that_the_job_index_is_being_rebuilt(cli_client):
    cli_client.ctx.rebuilding_index = True
    result = CliRunner().invoke(cli.app, ["service", "status"])
    assert "  rebuilding the job index after an unclean stop; job commands wait until it " \
           "ends\n" in result.stdout
    body = json.loads(CliRunner().invoke(cli.app, ["service", "start", "--json"]).stdout)
    assert body["service"]["rebuilding_index"] is True
