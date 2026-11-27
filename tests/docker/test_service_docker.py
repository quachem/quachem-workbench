"""qcw run through a real service and the real engine container."""

import json
import os
import threading
import time

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import common
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import _answering
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import read_service_file, run_service
from qchem_workbench.service.settings import NotificationSettings, SettingsStore

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]


class _Quiet:
    def status(self):
        return "quiet"

    def send(self, notice):
        pass

    def close(self):
        pass


def test_qcw_run_through_the_real_service_and_docker_completes_a_job(tmp_path, monkeypatch,
                                                                    water_xyz):
    home = Home(tmp_path / "home")
    home.ensure()
    SettingsStore(home.settings).update(notifications=NotificationSettings(desktop=False))
    monkeypatch.setenv("QCW_HOME", str(home.root))
    monkeypatch.setenv("QCW_NO_AUTOSTART", "1")
    monkeypatch.setattr(common, "CLIENT_FACTORY", common.default_client)
    thread = threading.Thread(target=run_service, args=(home,), daemon=True,
                              kwargs={"notifier": _Quiet(),
                                      "signin_folder": tmp_path / "signin"})
    thread.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if _answering(home):
            break
        time.sleep(0.2)
    path = tmp_path / "h2o.toml"
    path.write_text('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    'device = "cpu"\n[[molecule]]\nname = "water"\nxyz = """\n' + water_xyz
                    + '"""\n', encoding="utf-8")
    try:
        result = CliRunner().invoke(cli.app, ["run", str(path), "--out", str(tmp_path / "proj"),
                                              "--json", "--timeout", "600"])
        assert result.exit_code == 0, result.output
        [job] = json.loads(result.stdout)["jobs"]
        assert (job["status"], job["phase"], job["stand_in"]) == ("completed", "gas", False)
        assert job["energy_hartree"] < -75.0
    finally:
        stop = CliRunner().invoke(cli.app, ["service", "stop", "--json"])
        thread.join(timeout=90)
    assert stop.exit_code == 0
    assert read_service_file(home) is None
