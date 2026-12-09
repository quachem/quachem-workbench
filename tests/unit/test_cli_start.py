"""qcw start (the researcher's way into the workbench) and qcw open starting the service."""

import json
import threading
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from qchem_workbench.cli import admin_cmds, start_cmd
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.activity import (
    Follower,
    Pending,
    StopGuard,
    job_lines,
    pending_jobs,
    service_line,
    stop_notice,
    target_lines,
)
from qchem_workbench.cli.client import ServiceClient, connect
from qchem_workbench.service.home import Home

runner = CliRunner()


@pytest.fixture(autouse=True)
def _scratch_home(tmp_path, monkeypatch):
    """qcw start writes its activity log in the data folder: a scratch one here."""
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "qcw-home"))
    # The checkout's own interface bundle is tested in tests/unit/test_interface_build.py.
    monkeypatch.setattr(start_cmd, "serves_checkout_bundle", lambda: False)
T0 = datetime(2026, 11, 26, 12, 0, 0, tzinfo=UTC)
SINCE = T0 - timedelta(minutes=1)


def at(minutes: int, seconds: int = 0) -> str:
    return (T0 + timedelta(minutes=minutes, seconds=seconds)).isoformat()


def job(**overrides) -> dict:
    """A job as GET /events carries it (JobOut), with only the fields the activity lines read
    set to fixture values."""
    base = {"job_id": "j-1", "name": "water", "target": "local", "task": "opt-freq",
            "method": "b3lyp-d3bj", "basis": "def2-svp", "created_at": at(0, 5),
            "state": "queued", "outcome": None, "failure": None, "not_before": None,
            "approval": "not_required", "approval_reasons": [],
            "history": [{"state": "queued", "at": at(0, 5)}]}
    return {**base, **overrides}


def entries(*states_and_minutes) -> list[dict]:
    return [{"state": s, "at": at(m)} for s, m in states_and_minutes]


def target(available, reason=None) -> dict:
    return {"name": "local", "available": available, "unavailable_reason": reason}


def lines_for(previous, current, summary=None):
    return job_lines(previous, current, since=SINCE, now=T0 + timedelta(minutes=1),
                     summary=summary, tz=UTC)


# The activity lines, one test per event -------------------------------------------------------

def test_a_submitted_job_prints_its_name_calculation_and_target():
    assert lines_for(None, job()) == [
        "12:00:05  water: submitted (opt-freq, b3lyp-d3bj/def2-svp) to target local"]


def test_a_job_submitted_with_a_start_time_prints_when_it_is_scheduled_to_start():
    scheduled = job(not_before="2026-11-26T20:00:00+00:00")
    assert lines_for(None, scheduled) == [
        "12:00:05  water: submitted (opt-freq, b3lyp-d3bj/def2-svp) to target local, "
        "scheduled to start at 2026-11-26 20:00"]


def test_a_job_that_waits_for_approval_says_so_with_its_reasons():
    waiting = job(approval="pending", approval_reasons=["the run time may exceed 2 hours"])
    assert lines_for(None, waiting) == [
        "12:00:05  water: submitted (opt-freq, b3lyp-d3bj/def2-svp) to target local",
        "12:00:05  water: waits for your approval in the workbench window (the run time may "
        "exceed 2 hours)"]


def test_an_approved_job_prints_approved():
    before = job(approval="pending")
    assert lines_for(before, job(approval="approved")) == ["12:01:00  water: approved"]


def test_a_rejected_job_prints_rejected_once_and_not_also_cancelled():
    before = job(approval="pending")
    after = job(approval="rejected", state="cancelled",
                history=entries(("queued", 0), ("cancelled", 1)))
    assert lines_for(before, after) == ["12:01:00  water: rejected, so it was cancelled"]


def test_a_started_job_prints_the_target_it_runs_on():
    before = job()
    after = job(state="running", history=entries(("queued", 0), ("submitted", 2),
                                                 ("running", 2)))
    assert lines_for(before, after) == ["12:02:00  water: started on target local"]


def test_a_finished_minimum_prints_its_energy():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="finished", outcome="completed",
                history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    summary = {"status": "completed", "energy_hartree": -76.0266327, "is_minimum": True,
               "imaginary_count": 0, "stand_in": False, "failure": None}
    assert lines_for(before, after, summary) == [
        "12:03:00  water: finished, E = -76.0266327000 hartree"]


def test_a_finished_job_that_is_not_a_minimum_prints_not_a_minimum():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="finished", outcome="completed",
                history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    summary = {"status": "completed", "energy_hartree": -76.0266327, "is_minimum": False,
               "imaginary_count": 1, "stand_in": False, "failure": None}
    assert lines_for(before, after, summary) == [
        "12:03:00  water: finished, E = -76.0266327000 hartree, NOT A MINIMUM: 1 imaginary "
        "frequency"]


def test_a_finished_stand_in_job_says_no_calculation_was_run():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="finished", outcome="completed", target="stub",
                history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    summary = {"status": "completed", "energy_hartree": -1.0, "is_minimum": None,
               "imaginary_count": None, "stand_in": True, "failure": None}
    assert lines_for(before, after, summary) == [
        "12:03:00  water: finished, E = -1.0000000000 hartree, STAND-IN VALUES from the stub "
        "engine (no calculation was run)"]


def test_a_finished_job_whose_calculation_failed_prints_the_first_line_of_the_reason():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="finished", outcome="failed",
                history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    summary = {"status": "failed", "energy_hartree": None, "is_minimum": None,
               "imaginary_count": None, "stand_in": False,
               "failure": {"reason": "scf_not_converged",
                           "message": "The SCF did not converge in 100 cycles.\nLast energies: "
                                      "-76.01, -76.02"}}
    assert lines_for(before, after, summary) == [
        "12:03:00  water: the calculation failed: The SCF did not converge in 100 cycles."]


def test_a_finished_job_whose_gpu_could_not_be_used_says_it_stopped_before_the_calculation():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="finished", outcome="failed",
                history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    summary = {"status": "failed", "energy_hartree": None, "is_minimum": None,
               "imaginary_count": None, "stand_in": False,
               "failure": {"reason": "gpu_unavailable",
                           "message": "The GPU could not be used when the job started, so no "
                                      "calculation ran."}}
    assert lines_for(before, after, summary) == [
        "12:03:00  water: the job stopped before the calculation started, because the GPU "
        "could not be used; running it again usually works"]


def test_a_failed_job_prints_only_the_first_line_of_its_failure():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="failed",
                failure={"reason": "engine_crashed",
                         "message": "the engine container stopped with exit code 137\n"
                                    "Traceback (most recent call last):\n  File ..."},
                history=entries(("queued", 0), ("running", 2), ("failed", 3)))
    assert lines_for(before, after) == [
        "12:03:00  water: failed: the engine container stopped with exit code 137"]


def test_a_cancelled_job_prints_cancelled():
    after = job(state="cancelled", history=entries(("queued", 0), ("cancelled", 3)))
    assert lines_for(job(), after) == ["12:03:00  water: cancelled"]


def test_a_job_that_changed_before_following_began_prints_only_the_changes_after_it():
    old = job(created_at="2026-11-26T09:00:00+00:00",
              history=[{"state": "queued", "at": "2026-11-26T09:00:00+00:00"},
                       {"state": "running", "at": at(2)}],
              state="running")
    assert lines_for(None, old) == ["12:02:00  water: started on target local"]


def test_a_target_checked_for_the_first_time_prints_connected():
    assert target_lines(target(None), target(True), now=T0, tz=UTC) == [
        "12:00:00  target local: connected"]


def test_a_target_that_cannot_be_reached_at_its_first_check_prints_the_reason():
    assert target_lines(target(None), target(False, "Docker Desktop is not running"), now=T0,
                        tz=UTC) == [
        "12:00:00  target local: cannot be reached: Docker Desktop is not running"]


def test_a_target_that_drops_prints_connection_dropped_with_the_reason():
    assert target_lines(target(True), target(False, "Docker Desktop is not running"), now=T0,
                        tz=UTC) == [
        "12:00:00  target local: connection dropped: Docker Desktop is not running"]


def test_a_target_that_comes_back_prints_reconnected():
    assert target_lines(target(False, "Docker Desktop is not running"), target(True), now=T0,
                        tz=UTC) == ["12:00:00  target local: reconnected"]


def test_a_target_event_that_changes_nothing_prints_nothing():
    assert target_lines(target(True), target(True), now=T0, tz=UTC) == []


def test_the_service_stopping_prints_a_line_with_the_time():
    assert service_line("the workbench service has stopped", now=T0, tz=UTC) == (
        "12:00:00  the workbench service has stopped")


def test_the_follower_prints_each_change_of_a_job_once_from_successive_events():
    class Results:
        def get(self, path, **params):
            assert path == "/jobs/j-1/result"
            return {"summary": {"status": "completed", "energy_hartree": -76.5,
                                "is_minimum": True, "imaginary_count": 0, "stand_in": False,
                                "failure": None}}

    printed = []
    follower = Follower(Results(), printed.append, since=SINCE, tz=UTC,
                        now=lambda: T0 + timedelta(minutes=5))
    running = job(state="running", history=entries(("queued", 0), ("running", 2)))
    finished = job(state="finished", outcome="completed",
                   history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    for event in (job(), running, running, finished):
        follower.handle("job", event)
    assert printed == [
        "12:00:05  water: submitted (opt-freq, b3lyp-d3bj/def2-svp) to target local",
        "12:02:00  water: started on target local",
        "12:03:00  water: finished, E = -76.5000000000 hartree"]


def progress(at_seconds, stage="optimisation", step=None, summary=None):
    """A "progress" event's data, with the fields the activity lines read."""
    text = summary or (f"optimisation step {step}: energy -76.0000 hartree" if step
                       else stage)
    return {"job_id": "j-1", "progress": {"stage": stage, "step": step,
                                          "at": at(2, at_seconds), "summary": text}}


def _following_a_running_job(clock):
    printed = []
    follower = Follower(None, printed.append, since=SINCE, tz=UTC, now=lambda: clock[0])
    follower.handle("job", job(state="running", history=entries(("queued", 0), ("running", 2))))
    printed.clear()
    return follower, printed


def test_a_progress_event_prints_the_jobs_name_and_progress_at_the_time_the_engine_reported_it():
    clock = [T0 + timedelta(minutes=2)]
    follower, printed = _following_a_running_job(clock)
    follower.handle("progress", progress(10, step=12, summary=(
        "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; max gradient 3.4e-4")))
    assert printed == ["12:02:10  water: optimisation step 12: energy -154.0731 hartree, down "
                       "2.1e-5; max gradient 3.4e-4"]


def test_optimisation_steps_of_one_job_print_at_most_once_every_30_seconds():
    clock = [T0 + timedelta(minutes=2)]
    follower, printed = _following_a_running_job(clock)
    for seconds, n in ((0, 1), (5, 2), (29, 3), (30, 4), (35, 5), (61, 6)):
        clock[0] = T0 + timedelta(minutes=2, seconds=seconds)
        follower.handle("progress", progress(seconds, step=n))
    assert [line.split(": ", 2)[1] for line in printed] == [
        "optimisation step 1", "optimisation step 4", "optimisation step 6"]


def test_step_1_prints_within_30_seconds_of_the_line_that_starts_the_optimisation():
    clock = [T0 + timedelta(minutes=2)]
    follower, printed = _following_a_running_job(clock)
    follower.handle("progress", progress(0, summary="optimisation: SCF and gradient on the "
                                                    "starting structure"))
    clock[0] += timedelta(seconds=10)
    follower.handle("progress", progress(10, step=1))
    assert [line.split("  ", 1)[1] for line in printed] == [
        "water: optimisation: SCF and gradient on the starting structure",
        "water: optimisation step 1: energy -76.0000 hartree"]


def test_a_new_stage_prints_at_once_even_within_30_seconds_of_the_last_step():
    clock = [T0 + timedelta(minutes=2)]
    follower, printed = _following_a_running_job(clock)
    follower.handle("progress", progress(0, step=7))
    clock[0] += timedelta(seconds=3)
    follower.handle("progress", progress(3, stage="final_scf",
                                         summary="SCF on the optimised structure"))
    clock[0] += timedelta(seconds=3)
    follower.handle("progress", progress(6, stage="hessian", summary="frequencies (Hessian)"))
    assert [line.split("  ", 1)[1] for line in printed] == [
        "water: optimisation step 7: energy -76.0000 hartree",
        "water: SCF on the optimised structure", "water: frequencies (Hessian)"]


def test_a_scripts_progress_messages_print_at_most_once_every_30_seconds():
    clock = [T0 + timedelta(minutes=2)]
    follower, printed = _following_a_running_job(clock)
    for seconds in (0, 5, 10, 30):
        clock[0] = T0 + timedelta(minutes=2, seconds=seconds)
        event = progress(seconds, stage="script", summary=f"running your script: at {seconds}")
        event["progress"]["message"] = f"at {seconds}"
        follower.handle("progress", event)
    assert [line.split("  ", 1)[1] for line in printed] == [
        "water: running your script: at 0", "water: running your script: at 30"]


def test_progress_of_a_job_that_has_ended_prints_nothing():
    clock = [T0 + timedelta(minutes=5)]
    follower, printed = _following_a_running_job(clock)
    follower.handle("job", job(state="cancelled", history=entries(
        ("queued", 0), ("running", 2), ("cancelled", 4))))
    printed.clear()
    follower.handle("progress", progress(50, step=9))
    assert printed == []


def test_the_follower_prints_no_json_for_a_message_it_does_not_know():
    printed = []
    follower = Follower(None, printed.append, since=SINCE, tz=UTC, now=lambda: T0)
    follower.handle("something-new", {"x": 1})
    assert printed == []


# Pending jobs and Ctrl+C ---------------------------------------------------------------------

def test_pending_jobs_counts_running_queued_and_scheduled_jobs_apart():
    jobs = [job(state="running"), job(state="submitted"), job(state="queued"),
            job(state="queued", not_before="2026-11-26T11:00:00+00:00"),
            job(state="queued", not_before="2026-11-26T20:00:00+00:00")]
    assert pending_jobs(jobs, now=T0) == Pending(running=2, queued=2, scheduled=1)


def test_the_stop_notice_is_empty_when_no_job_is_pending():
    assert stop_notice(Pending(0, 0, 0)) is None


class Guarded:
    """A StopGuard with a clock the test moves, and a record of what it printed and stopped."""

    def __init__(self, pending):
        self.printed, self.stops, self.time = [], 0, 100.0
        self.guard = StopGuard(lambda: pending, self.stop, self.printed.append,
                               clock=lambda: self.time, now=lambda: T0, tz=UTC)

    def stop(self):
        self.stops += 1


def test_ctrl_c_with_no_pending_jobs_stops_the_service_at_once():
    g = Guarded(Pending(0, 0, 0))
    g.guard.interrupt()
    assert g.stops == 1
    assert g.printed == ["12:00:00  stopping the workbench service"]


def test_ctrl_c_with_a_running_job_says_it_continues_in_its_container_and_does_not_stop():
    g = Guarded(Pending(running=1, queued=0, scheduled=0))
    g.guard.interrupt()
    assert g.stops == 0
    assert g.printed == [
        "12:00:00  1 job is running. If the service stops now, running jobs continue in their "
        "containers and are checked at the next start. Press Ctrl+C again within 5 seconds "
        "to stop the service; otherwise it keeps running."]


def test_ctrl_c_with_queued_jobs_says_they_wait_until_the_next_start():
    g = Guarded(Pending(running=0, queued=2, scheduled=0))
    g.guard.interrupt()
    assert g.stops == 0
    assert g.printed == [
        "12:00:00  2 jobs are queued. If the service stops now, queued jobs wait until the "
        "next start. Press Ctrl+C again within 5 seconds to stop the service; otherwise it "
        "keeps running."]


def test_ctrl_c_with_scheduled_and_running_jobs_names_both_consequences():
    g = Guarded(Pending(running=1, queued=1, scheduled=3))
    g.guard.interrupt()
    assert g.stops == 0
    assert g.printed == [
        "12:00:00  1 job is running, 1 job is queued and 3 jobs are scheduled. If the service "
        "stops now, running jobs continue in their containers and are checked at the next "
        "start, and queued and scheduled jobs wait until the next start. Press Ctrl+C again "
        "within 5 seconds to stop the service; otherwise it keeps running."]


def test_a_second_ctrl_c_within_five_seconds_stops_the_service():
    g = Guarded(Pending(running=1, queued=0, scheduled=0))
    g.guard.interrupt()
    g.time += 4.9
    g.guard.interrupt()
    assert g.stops == 1
    assert g.printed[-1] == "12:00:00  stopping the workbench service"


def test_a_second_ctrl_c_after_five_seconds_warns_again_and_does_not_stop():
    g = Guarded(Pending(running=1, queued=0, scheduled=0))
    g.guard.interrupt()
    g.time += 5.1
    g.guard.interrupt()
    assert g.stops == 0
    assert len(g.printed) == 2 and g.printed[0] == g.printed[1]


def test_ctrl_c_when_the_jobs_cannot_be_listed_warns_and_waits_for_a_second_ctrl_c():
    printed, stops = [], []

    def unknown():
        raise TimeoutError("the service did not answer within 3 s")

    guard = StopGuard(unknown, lambda: stops.append(1), printed.append, clock=lambda: 1.0,
                      now=lambda: T0, tz=UTC)
    guard.interrupt()
    assert stops == []
    assert printed == [
        "12:00:00  The workbench service could not list its jobs (the service did not answer "
        "within 3 s). If it stops now, running jobs continue in their containers and are "
        "checked at the next start, running jobs on the demonstration target end with the "
        "service and are recorded as failed at the next start, and queued and scheduled jobs "
        "wait until the next start. Press Ctrl+C again within 5 seconds to stop the service; "
        "otherwise it keeps running."]


def test_ctrl_c_before_the_service_answers_is_left_to_the_service_to_stop_at_once():
    guard = StopGuard(lambda: Pending(1, 0, 0), lambda: None, lambda line: None)
    assert guard.on_sigint() is False  # not ready: the service's own handler stops it


# qcw start -----------------------------------------------------------------------------------

def _test_client(env) -> ServiceClient:
    http = TestClient(env.client.app, base_url="http://127.0.0.1:8765", headers=env.auth())
    return ServiceClient(http, None)


def test_qcw_start_with_a_service_already_running_follows_it_and_never_starts_a_second_one(
        api_env, monkeypatch):
    opened, followed = [], []
    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(api_env))
    monkeypatch.setattr(start_cmd, "run_service", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("a second service was started")))
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(start_cmd, "follow_activity",
                        lambda client, echo, **options: followed.append(options))
    result = runner.invoke(cli.app, ["start"])
    assert result.exit_code == 0, result.output
    assert "the workbench service is already running at http://127.0.0.1:8765" in result.stdout
    assert "Ctrl+C stops following and leaves the service running" in result.stdout
    assert len(opened) == 1 and opened[0].startswith("file:")
    assert followed == [{"announce_stop": True}]


def test_ctrl_c_while_following_a_running_service_stops_following_and_leaves_it_running(
        api_env, monkeypatch):
    stopped = []
    api_env.ctx.shutdown = lambda: stopped.append(True)

    def interrupted(client, echo, **options):
        raise KeyboardInterrupt

    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(api_env))
    monkeypatch.setattr(start_cmd, "follow_activity", interrupted)
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert result.stdout.rstrip().endswith(
        "stopped following; the workbench service keeps running at http://127.0.0.1:8765")
    assert stopped == []


def test_qcw_start_with_no_browser_never_opens_the_browser(api_env, monkeypatch):
    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(api_env))
    monkeypatch.setattr(start_cmd, "follow_activity", lambda client, echo, **options: None)
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: (_ for _ in ()).throw(
        AssertionError("a browser was opened")))
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 0, result.output


def _foreground(api_env, monkeypatch, opened):
    """Point qcw start's foreground path at api_env: no service runs, the fake run_service
    returns once the activity thread has followed the service, and the browser is recorded."""
    calls, followed = [], threading.Event()
    monkeypatch.setattr(start_cmd, "running_client", lambda home: None)
    monkeypatch.setattr(start_cmd, "wait_for_service",
                        lambda home, stopping: _test_client(api_env))
    monkeypatch.setattr(start_cmd, "follow_activity",
                        lambda client, echo, **options: followed.set())
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: opened.append(url) or True)

    def run_service(home, **options):
        calls.append(options)
        assert followed.wait(10)
        return 0

    monkeypatch.setattr(start_cmd, "run_service", run_service)
    return calls


def test_qcw_start_runs_the_service_in_this_terminal_with_the_demo_target_and_opens_the_browser(
        api_env, monkeypatch):
    opened = []
    calls = _foreground(api_env, monkeypatch, opened)
    result = runner.invoke(cli.app, ["start", "--demo"])
    assert result.exit_code == 0, result.output
    assert len(calls) == 1 and calls[0]["demo"] is True
    assert callable(calls[0]["on_interrupt"])
    assert "starting the workbench service in this terminal" in result.stdout
    assert "Ctrl+C stops it" in result.stdout
    assert result.stdout.rstrip().endswith("the workbench service has stopped")
    assert len(opened) == 1


def test_qcw_start_in_the_foreground_with_no_browser_never_opens_the_browser(api_env,
                                                                            monkeypatch):
    opened = []
    _foreground(api_env, monkeypatch, opened)
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert opened == []


# qcw open ------------------------------------------------------------------------------------

def test_qcw_open_starts_a_stopped_service_in_the_background_and_says_so(api_env, tmp_path,
                                                                       monkeypatch):
    from qchem_workbench.cli import common
    from qchem_workbench.service.lock import InstanceLock

    home = Home(tmp_path / "data")
    home.ensure()
    started, held = [], []

    def popen(command, **kwargs):
        started.append(command)
        lock = InstanceLock(home.lock)
        assert lock.acquire()
        held.append(lock)
        home.token.write_text("t" * 43)
        home.service_file.write_text(json.dumps({"url": "http://127.0.0.1:1", "port": 1,
                                                 "instance": "i-1"}))

        class StillRunning:
            def poll(self):
                return None
        return StillRunning()

    checks = []

    def healthy(*args):  # still starting at the first check, then answering
        checks.append(args)
        return None if len(checks) == 1 else "0.1.0"

    monkeypatch.setattr("qchem_workbench.cli.client._healthy", healthy)
    monkeypatch.setattr("qchem_workbench.cli.client.__version__", "0.1.0")

    def factory(actor, autostart=True, demo=False):
        client = connect(home, actor, autostart=autostart, demo=demo, popen=popen,
                         sleep=lambda s: None)
        client.http = TestClient(api_env.client.app, base_url="http://127.0.0.1:8765",
                                 headers=api_env.auth())
        return client

    monkeypatch.setattr(common, "CLIENT_FACTORY", factory)
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    try:
        result = runner.invoke(cli.app, ["open"])
        as_json = runner.invoke(cli.app, ["open", "--print-url", "--json"])
    finally:
        held[0].release()
    assert result.exit_code == 0, result.output
    assert started[0][1:4] == ["-m", "qchem_workbench.service", "run"]
    assert result.stdout.splitlines() == [
        "started the workbench service in the background at http://127.0.0.1:8765",
        "opened the workbench window"]
    # The second command found the service that the first one started.
    document = json.loads(as_json.stdout)
    assert document["started_service"] is False and len(started) == 1


def test_qcw_open_of_a_running_service_does_not_say_it_started_one(cli_client, monkeypatch):
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    result = runner.invoke(cli.app, ["open"])
    assert result.exit_code == 0
    assert result.stdout.splitlines() == ["opened the workbench window"]


def test_a_job_that_finished_before_it_was_seen_running_still_prints_started():
    before = job()
    after = job(state="submitted", history=entries(("queued", 0), ("submitted", 2)))
    assert lines_for(before, after) == ["12:02:00  water: started on target local"]


# A running service from another code folder ---------------------------------------------------

def _stale(api_env, tmp_path):
    """Make api_env's service say that it runs the code in another, existing folder."""
    from dataclasses import replace

    other = tmp_path / "other-install" / "src" / "qchem_workbench"
    other.mkdir(parents=True)
    api_env.ctx.info = replace(api_env.ctx.info, code_dir=str(other))
    return other


def _mismatch(other) -> str:
    from qchem_workbench.cli.client import CODE_DIR

    return (f"The running workbench service runs the code in {other}, and this command line "
            f"runs the code in {CODE_DIR}.")


def _restart_fake(monkeypatch):
    stops = []
    monkeypatch.setattr(start_cmd, "stop_stale_service", lambda: stops.append(True))
    return stops


def _attached(api_env, monkeypatch) -> list:
    """Point qcw start at api_env as a service that already runs, and record what it follows."""
    followed = []
    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(api_env))
    monkeypatch.setattr(start_cmd, "follow_activity",
                        lambda client, echo, **options: followed.append(options))
    return followed


def _at_a_terminal(monkeypatch):
    """A person at an interactive console: standard input and standard output are consoles, and
    neither QCW_ACTOR nor QCW_NO_INPUT is set."""
    from qchem_workbench.cli import interaction

    monkeypatch.setattr(interaction, "stdin_is_terminal", lambda: True)
    monkeypatch.setattr(interaction, "stdout_is_terminal", lambda: True)
    monkeypatch.delenv("QCW_ACTOR", raising=False)
    monkeypatch.delenv("QCW_NO_INPUT", raising=False)


QUESTION = "Restart the service with this install's code? [y/N]: "
HINTS = ["Restart it with: qcw service restart",
         "qcw start --restart-if-stale restarts it without asking and runs this install's "
         "service in the terminal."]
ATTACHED = ("the workbench service is already running at http://127.0.0.1:8765, so this command "
            "follows its activity. Ctrl+C stops following and leaves the service running.")
ONE_RUNNING = ("1 job is running. If the service stops now, running jobs continue in their "
               "containers and are checked at the next start.")


def test_qcw_start_prints_the_restart_commands_when_it_cannot_ask(api_env, tmp_path,
                                                                  monkeypatch):
    other = _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    followed = _attached(api_env, monkeypatch)
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), *HINTS, ATTACHED]
    assert stops == [] and followed == [{"announce_stop": True}]


def test_qcw_start_with_its_output_redirected_never_asks_even_with_a_terminal_on_stdin(
        api_env, tmp_path, monkeypatch):
    from qchem_workbench.cli import interaction

    other = _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    followed = _attached(api_env, monkeypatch)
    # qcw start > start.log: standard input is the terminal, and standard output is the
    # CliRunner's buffer, which the real check reports as no terminal.
    monkeypatch.setattr(interaction, "stdin_is_terminal", lambda: True)
    result = runner.invoke(cli.app, ["start", "--no-browser"], input="y\n")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), *HINTS, ATTACHED]
    assert stops == [] and followed == [{"announce_stop": True}]


@pytest.mark.parametrize("args, env", [
    (["start", "--no-browser"], {"QCW_ACTOR": "claude-code"}),
    (["--actor", "claude-code", "start", "--no-browser"], {}),
    (["start", "--no-browser", "--actor", "claude-code"], {}),
    (["--no-input", "start", "--no-browser"], {}),
    (["start", "--no-input", "--no-browser"], {}),
    (["start", "--no-browser"], {"QCW_NO_INPUT": "1"}),
    (["start", "--no-browser"], {"QCW_NO_INPUT": "true"}),
    (["start", "--no-browser"], {"QCW_NO_INPUT": "YES"}),
    (["start", "--no-browser"], {"QCW_NO_INPUT": "on"}),
], ids=["QCW_ACTOR", "qcw --actor start", "qcw start --actor", "qcw --no-input start",
        "qcw start --no-input", "QCW_NO_INPUT=1", "QCW_NO_INPUT=true", "QCW_NO_INPUT=YES",
        "QCW_NO_INPUT=on"])
def test_qcw_start_at_a_console_in_non_interactive_mode_prints_the_restart_commands_and_never_asks(
        api_env, tmp_path, monkeypatch, args, env):
    other = _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    followed = _attached(api_env, monkeypatch)
    _at_a_terminal(monkeypatch)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    result = runner.invoke(cli.app, args, input="y\n")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), *HINTS, ATTACHED]
    assert stops == [] and followed == [{"announce_stop": True}]


@pytest.mark.parametrize("value", ["", "0", "false", "no", "maybe"])
def test_qcw_start_at_a_console_asks_when_qcw_no_input_holds_no_true_value(
        api_env, tmp_path, monkeypatch, value):
    _stale(api_env, tmp_path)
    _restart_fake(monkeypatch)
    _attached(api_env, monkeypatch)
    _at_a_terminal(monkeypatch)
    monkeypatch.setenv("QCW_NO_INPUT", value)
    result = runner.invoke(cli.app, ["start", "--no-browser"], input="n\n")
    assert result.exit_code == 0, result.output
    assert QUESTION in result.stdout


def test_qcw_no_input_applies_only_to_the_command_it_is_given_with(api_env, tmp_path,
                                                                   monkeypatch):
    _stale(api_env, tmp_path)
    _restart_fake(monkeypatch)
    _attached(api_env, monkeypatch)
    _at_a_terminal(monkeypatch)
    first = runner.invoke(cli.app, ["--no-input", "start", "--no-browser"], input="y\n")
    second = runner.invoke(cli.app, ["start", "--no-browser"], input="n\n")
    assert (first.exit_code, second.exit_code) == (0, 0)
    assert QUESTION not in first.stdout and QUESTION in second.stdout


def test_qcw_start_restarts_a_stale_service_when_the_researcher_says_yes(api_env, tmp_path,
                                                                         monkeypatch):
    _stale(api_env, tmp_path)
    calls = _foreground(api_env, monkeypatch, [])
    stops = _restart_fake(monkeypatch)
    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(api_env))
    _at_a_terminal(monkeypatch)
    result = runner.invoke(cli.app, ["start", "--no-browser"], input="y\n")
    assert result.exit_code == 0, result.output
    assert QUESTION in result.stdout
    assert stops == [True]
    assert len(calls) == 1 and calls[0]["demo"] is False
    assert "starting the workbench service in this terminal" in result.stdout


def test_qcw_start_keeps_the_demonstration_target_through_a_restart(api_env_factory, tmp_path,
                                                                    monkeypatch):
    from qchem_workbench.executors.stub import StubExecutor
    from qchem_workbench.jobs.targets import DEMO_TARGET

    env = api_env_factory(targets={"stub": DEMO_TARGET},
                          executors={"stub": StubExecutor(run_seconds=0)})
    _stale(env, tmp_path)
    calls = _foreground(env, monkeypatch, [])
    stops = _restart_fake(monkeypatch)
    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(env))
    result = runner.invoke(cli.app, ["start", "--no-browser", "--restart-if-stale"])
    assert result.exit_code == 0, result.output
    assert stops == [True] and [c["demo"] for c in calls] == [True]


def test_qcw_start_keeps_a_stale_service_when_the_researcher_says_no(api_env, tmp_path,
                                                                     monkeypatch):
    other = _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    followed = _attached(api_env, monkeypatch)
    _at_a_terminal(monkeypatch)
    result = runner.invoke(cli.app, ["start", "--no-browser"], input="n\n")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), QUESTION + ATTACHED]
    assert stops == [] and followed == [{"announce_stop": True}]


def test_qcw_start_treats_the_end_of_input_at_the_question_as_no_and_exits_0(
        api_env, tmp_path, monkeypatch):
    other = _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    followed = _attached(api_env, monkeypatch)
    _at_a_terminal(monkeypatch)
    result = runner.invoke(cli.app, ["start", "--no-browser"], input="")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), QUESTION, *HINTS, ATTACHED]
    assert stops == [] and followed == [{"announce_stop": True}]


def test_ctrl_c_at_the_restart_question_exits_130(api_env, tmp_path, monkeypatch):
    _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    followed = _attached(api_env, monkeypatch)
    _at_a_terminal(monkeypatch)

    def interrupted():
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupted)
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 130, result.output
    assert stops == [] and followed == []


def test_qcw_start_warns_about_a_running_job_before_the_restart_question(api_env, tmp_path,
                                                                         monkeypatch):
    other = _stale(api_env, tmp_path)
    _restart_fake(monkeypatch)
    _attached(api_env, monkeypatch)
    api_env.submit(1)
    api_env.tick()  # the job is handed to the fake executor
    _at_a_terminal(monkeypatch)
    result = runner.invoke(cli.app, ["start", "--no-browser"], input="n\n")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[:3] == [_mismatch(other), ONE_RUNNING,
                                              QUESTION + ATTACHED]


def test_qcw_start_prints_the_running_job_warning_with_the_restart_commands(api_env, tmp_path,
                                                                            monkeypatch):
    other = _stale(api_env, tmp_path)
    _restart_fake(monkeypatch)
    _attached(api_env, monkeypatch)
    api_env.submit(1)
    api_env.tick()
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), ONE_RUNNING, *HINTS, ATTACHED]


def test_qcw_start_with_restart_if_stale_restarts_without_asking(api_env, tmp_path, monkeypatch):
    other = _stale(api_env, tmp_path)
    calls = _foreground(api_env, monkeypatch, [])
    stops = _restart_fake(monkeypatch)
    monkeypatch.setattr(start_cmd, "running_client", lambda home: _test_client(api_env))
    result = runner.invoke(cli.app, ["start", "--no-browser", "--restart-if-stale"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[0] == _mismatch(other)
    assert "Restart the service with this install's code?" not in result.stdout
    assert stops == [True] and len(calls) == 1


def test_qcw_start_compares_the_code_folders_while_the_service_rebuilds_its_index(
        api_env, tmp_path, monkeypatch):
    other = _stale(api_env, tmp_path)
    stops = _restart_fake(monkeypatch)
    _attached(api_env, monkeypatch)
    monkeypatch.setattr(start_cmd, "_attach", lambda *args: None)
    # The service answers GET /service and 503 not_ready to /jobs and /targets.
    api_env.ctx.rebuilding_index = True
    result = runner.invoke(cli.app, ["start", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [
        _mismatch(other),
        "The workbench service could not list its jobs (the service did not answer within "
        "3 s). If it stops now, running jobs continue in their containers and are checked at "
        "the next start, running jobs on the demonstration target end with the service and are "
        "recorded as failed at the next start, and queued and scheduled jobs wait until the "
        "next start.", *HINTS]
    assert stops == []


def test_qcw_start_leaves_a_service_running_this_installs_code_alone(api_env, monkeypatch):
    stops = _restart_fake(monkeypatch)
    _attached(api_env, monkeypatch)
    result = runner.invoke(cli.app, ["start", "--no-browser", "--restart-if-stale"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [ATTACHED] and stops == []


def test_qcw_open_prints_the_restart_commands_for_a_stale_service_and_opens_the_window(
        cli_client, tmp_path, monkeypatch):
    other = _stale(cli_client, tmp_path)
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    result = runner.invoke(cli.app, ["open"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other), *HINTS,
                                          "opened the workbench window"]


def test_qcw_open_json_with_a_stale_service_writes_the_message_to_stderr_and_one_document(
        cli_client, tmp_path, monkeypatch):
    other = _stale(cli_client, tmp_path)
    _at_a_terminal(monkeypatch)  # JSON output never asks, even at a terminal
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    result = runner.invoke(cli.app, ["open", "--json"])
    assert result.exit_code == 0, result.output
    assert result.stderr.splitlines() == [_mismatch(other), *HINTS]
    document = json.loads(result.stdout)
    assert (document["schema"], document["opened"], document["started_service"]) == (
        "qcw.open.v1", True, False)


@pytest.mark.parametrize("args, env", [
    (["open"], {"QCW_ACTOR": "claude-code"}),
    (["--actor", "claude-code", "open"], {}),
    (["open", "--actor", "claude-code"], {}),
    (["--no-input", "open"], {}),
    (["open", "--no-input"], {}),
    (["open"], {"QCW_NO_INPUT": "1"}),
], ids=["QCW_ACTOR", "qcw --actor open", "qcw open --actor", "qcw --no-input open",
        "qcw open --no-input", "QCW_NO_INPUT"])
def test_qcw_open_at_a_console_in_non_interactive_mode_prints_the_restart_commands_and_never_asks(
        cli_client, tmp_path, monkeypatch, args, env):
    other = _stale(cli_client, tmp_path)
    _at_a_terminal(monkeypatch)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    result = runner.invoke(cli.app, args, input="y\n")
    if "claude-code" in args or "QCW_ACTOR" in env:
        # The service refuses a sign-in code to a request with an actor label.
        assert result.exit_code != 0 and "actor label" in result.stderr, result.output
        assert result.stdout.splitlines() == [_mismatch(other), *HINTS]
    else:
        assert result.exit_code == 0, result.output
        assert result.stdout.splitlines() == [_mismatch(other), *HINTS,
                                              "opened the workbench window"]


def test_qcw_open_at_a_console_asks_when_no_condition_for_non_interactive_mode_holds(
        cli_client, tmp_path, monkeypatch):
    other = _stale(cli_client, tmp_path)
    _at_a_terminal(monkeypatch)
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    result = runner.invoke(cli.app, ["open"], input="n\n")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [_mismatch(other),
                                          QUESTION + "opened the workbench window"]


def test_qcw_open_restarts_a_stale_service_in_the_background_when_the_researcher_says_yes(
        cli_client, tmp_path, monkeypatch):
    from qchem_workbench.cli import service_cmds

    _stale(cli_client, tmp_path)
    restarts = []

    def restart_in_background(client, as_json):
        restarts.append(as_json)
        return client

    monkeypatch.setattr(service_cmds, "restart_in_background", restart_in_background)
    _at_a_terminal(monkeypatch)
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    result = runner.invoke(cli.app, ["open"], input="y\n")
    assert result.exit_code == 0, result.output
    assert restarts == [False]
    assert result.stdout.splitlines()[-2:] == [
        QUESTION + "started the workbench service in the background at http://127.0.0.1:8765",
        "opened the workbench window"]


def test_a_stop_says_running_jobs_on_the_demonstration_target_end_with_the_service():
    from qchem_workbench.cli.activity import stop_effect

    assert stop_effect(Pending(running=2, queued=1, scheduled=0, demo_running=1)) == (
        "2 jobs are running and 1 job is queued. If the service stops now, running jobs "
        "continue in their containers and are checked at the next start, running jobs on the "
        "demonstration target end with the service and are recorded as failed at the next "
        "start, and queued jobs wait until the next start.")


def test_a_stop_of_only_demonstration_jobs_says_they_end_with_the_service():
    from qchem_workbench.cli.activity import stop_effect

    assert stop_effect(Pending(running=1, queued=0, scheduled=0, demo_running=1)) == (
        "1 job is running. If the service stops now, running jobs on the demonstration target "
        "end with the service and are recorded as failed at the next start.")


def test_pending_jobs_counts_the_running_jobs_on_the_demonstration_target():
    jobs = [job(state="running", target="stub"), job(state="submitted", target="local"),
            job(state="queued", target="stub")]
    assert pending_jobs(jobs, now=T0, demo_targets=frozenset({"stub"})) == Pending(
        running=2, queued=1, scheduled=0, demo_running=1)


def test_a_failed_uv_vis_step_prints_its_message_and_says_the_ground_state_results_are_kept():
    before = job(state="running", history=entries(("queued", 0), ("running", 2)))
    after = job(state="finished", outcome="failed",
                history=entries(("queued", 0), ("running", 2), ("finished", 3)))
    summary = {"status": "failed", "energy_hartree": -76.0266327, "is_minimum": True,
               "imaginary_count": 0, "stand_in": False, "ground_state_kept": True,
               "failure": {"reason": "excited_states_not_converged",
                           "message": "3 of 5 excited states converged"}}
    assert lines_for(before, after, summary) == [
        "12:03:00  water: the calculation failed: 3 of 5 excited states converged "
        "The ground-state results are kept."]
