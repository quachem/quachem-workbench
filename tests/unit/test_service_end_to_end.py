"""The workbench end to end without Docker: a real service process started with --demo, the
command line submitting to its stub target, a wait that follows the event stream, a labelled
stand-in result, a cancel, and a clean stop."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
from typer.testing import CliRunner

from qchem_workbench.cli import common, job_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import ServiceClient, connect
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import read_service_file
from qchem_workbench.service.settings import NotificationSettings, SettingsStore
from qchem_workbench.storage.folders import FolderStorage

EXAMPLE = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"


class CountingClient(ServiceClient):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.paths = []

    def request(self, method, path, **kwargs):
        self.paths.append(path)
        return super().request(method, path, **kwargs)


def _invoke(*args):
    result = CliRunner().invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def test_a_demo_service_process_runs_waits_on_events_labels_stand_ins_cancels_and_stops(
        tmp_path, monkeypatch):
    home = Home(tmp_path / "home")
    home.ensure()
    # No desktop banners from a test run.
    SettingsStore(home.settings).update(notifications=NotificationSettings(desktop=False))
    user = tmp_path / "user"  # the sign-in folder is created under the user's home folder
    user.mkdir()
    env = {**os.environ, "HOME": str(user), "USERPROFILE": str(user)}
    process = subprocess.Popen([sys.executable, "-m", "qchem_workbench.service", "run",
                                "--home", str(home.root), "--demo"], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    monkeypatch.setenv("QCW_HOME", str(home.root))
    monkeypatch.setenv("QCW_NO_AUTOSTART", "1")
    monkeypatch.setattr(common, "CLIENT_FACTORY", common.default_client)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and process.poll() is None:
            info = read_service_file(home)
            if info:
                try:
                    if httpx.get(info["url"] + "/api/v1/health", timeout=1).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
            time.sleep(0.1)
        code, status = _invoke("service", "status")
        assert code == 0 and status["running"] is True, process.poll()

        # qcw run on the stub target waits and prints a labelled stand-in result.
        code, run = _invoke("run", str(EXAMPLE), "--out", str(tmp_path / "results"),
                            "--target", "stub")
        assert code == 0, run
        [job] = run["jobs"]
        assert (job["status"], job["stand_in"], job["phase"]) == ("completed", True, "gas")
        assert "No calculation was run" in job["methods_paragraph"]

        # A wait follows the event stream: one listing, then events.
        code, held = _invoke("submit", str(EXAMPLE), "--project", "results", "--target",
                             "stub", "--start-at", "2999-01-01T00:00")
        assert code == 0, held
        waited_id = held["jobs"][0]["job_id"]
        real = connect(home, None, autostart=False)
        counting = CountingClient(real.http, None, home, streams=True)
        result = {}
        waiter = threading.Thread(target=lambda: result.update(
            done=job_cmds.wait_for(counting, [waited_id], timeout=60)))
        waiter.start()
        time.sleep(1.0)
        assert _invoke("jobs", "reschedule", waited_id, "--now")[0] == 0
        waiter.join(timeout=60)
        jobs, outcome = result["done"]
        assert outcome == "done" and jobs[0]["state"] == "finished"
        assert counting.paths == ["/jobs"]

        # A queued job is cancelled.
        code, held = _invoke("submit", str(EXAMPLE), "--project", "results", "--target",
                             "stub", "--start-at", "2999-01-01T00:00")
        cancel_id = held["jobs"][0]["job_id"]
        code, cancelled = _invoke("jobs", "cancel", cancel_id)
        assert code == 0 and cancelled["jobs"][0]["state"] == "cancelled"

        # The service stops cleanly.
        code, stopped = _invoke("service", "stop")
        assert code == 0 and stopped["running"] is False
        output = process.communicate(timeout=60)[0]
        assert process.returncode == 0, output
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    assert read_service_file(home) is None
    store = FolderStorage(home.index, home.registry)
    assert store.index_clean() is True
    store.close()
