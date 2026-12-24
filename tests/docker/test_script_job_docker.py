"""A script job through a real service, the local executor and the engine container: the
script has no network and cannot change its bundle, its inputs or the image, its output files
come back, and the container is removed.

The image is the production engine image built by `qcw engine build`; QCW_DOCKER_TEST_IMAGE
names another tag (for example one built with `qcw engine build --tag`)."""

import json
import os
import subprocess
import threading
import time

import pytest
from typer.testing import CliRunner

from qchem_workbench import DEFAULT_IMAGE
from qchem_workbench.cli import common
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import _answering
from qchem_workbench.executors.local import JOB_LABEL
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import read_service_file, run_service
from qchem_workbench.service.settings import NotificationSettings, SettingsStore

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]

IMAGE = os.environ.get("QCW_DOCKER_TEST_IMAGE", DEFAULT_IMAGE)

# Each attempt prints the path and the class of the exception it raised, or "written".
SCRIPT = """\
import socket

for path in ("/bundle/bundle.json", "/bundle/inputs/a.csv", "/bundle/script/run.py",
             "/opt/venv/x"):
    try:
        with open(path, "a") as fh:
            fh.write("changed")
        print(path, "written")
    except OSError as exc:
        print(path, "refused", type(exc).__name__)
try:
    socket.create_connection(("1.1.1.1", 53), 3)
    print("network open")
except OSError as exc:
    print("network refused", type(exc).__name__)
status = dict(line.split(":", 1) for line in open("/proc/self/status") if ":" in line)
print("capabilities", status["CapEff"].strip(), "no_new_privs", status["NoNewPrivs"].strip())
with open("out.txt", "w") as fh:
    fh.write("abc")
"""


class _Quiet:
    def status(self):
        return "quiet"

    def send(self, notice):
        pass

    def close(self):
        pass


def _json(*args):
    result = CliRunner().invoke(cli.app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_a_script_job_in_docker_has_no_network_cannot_change_its_bundle_and_returns_its_files(
        tmp_path, monkeypatch):
    home = Home(tmp_path / "home")
    home.ensure()
    SettingsStore(home.settings).update(notifications=NotificationSettings(desktop=False),
                                        engine_image=IMAGE)
    monkeypatch.setenv("QCW_HOME", str(home.root))
    monkeypatch.setenv("QCW_NO_AUTOSTART", "1")
    monkeypatch.setattr(common, "CLIENT_FACTORY", common.default_client)
    thread = threading.Thread(target=run_service, args=(home,), daemon=True,
                              kwargs={"notifier": _Quiet(),
                                      "signin_folder": tmp_path / "signin"})
    thread.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not _answering(home):
        time.sleep(0.2)
    job_files = tmp_path / "job"
    job_files.mkdir()
    (job_files / "run.py").write_text(SCRIPT, encoding="utf-8")
    (job_files / "a.csv").write_bytes(b"x,y\n1,2\n")
    (job_files / "job.toml").write_text(
        '[script]\nfile = "run.py"\ninputs = ["a.csv"]\ndevice = "cpu"\n', encoding="utf-8")
    try:
        [job] = _json("submit", str(job_files / "job.toml"), "--out",
                      str(tmp_path / "proj"))["jobs"]
        job_id = job["job_id"]
        _json("jobs", "wait", job_id, "--timeout", "600")
        result = _json("jobs", "result", job_id)
        _json("jobs", "files", job_id, "--out", str(tmp_path / "got"))
    finally:
        stop = CliRunner().invoke(cli.app, ["service", "stop", "--json"])
        thread.join(timeout=90)
    assert stop.exit_code == 0
    assert read_service_file(home) is None

    assert (result["kind"], result["result"]["status"]) == ("script", "completed")
    assert result["result"]["files"][0]["path"] == "out.txt"
    assert (tmp_path / "got" / "out.txt").read_bytes() == b"abc"
    log = (tmp_path / "got" / "script.log").read_text(encoding="utf-8").splitlines()
    assert log == [
        "/bundle/bundle.json refused OSError",
        "/bundle/inputs/a.csv refused OSError",
        "/bundle/script/run.py refused OSError",
        "/opt/venv/x refused OSError",
        "network refused OSError",
        "capabilities 0000000000000000 no_new_privs 1",
    ]
    # The job folder on this computer still holds the bundle and input as they were staged.
    [bundle_json] = [p for p in tmp_path.rglob("bundle.json") if job_id in str(p)]
    folder = bundle_json.parent
    assert json.loads(bundle_json.read_text(encoding="utf-8"))["job_id"] == job_id
    assert (folder / "inputs" / "a.csv").read_bytes() == b"x,y\n1,2\n"
    assert (folder / "script" / "run.py").read_text(encoding="utf-8") == SCRIPT
    left = subprocess.run(["docker", "ps", "-a", "-q", "--filter", f"label={JOB_LABEL}={job_id}"],
                          capture_output=True, text=True, check=True)
    assert left.stdout.strip() == ""
