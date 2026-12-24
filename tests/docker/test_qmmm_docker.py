"""Protein preparation and a QM/MM single point through a real service, the local executor and
an engine image with the QM/MM layer (a cpu-full or gpu-full image; QCW_DOCKER_TEST_IMAGE names
it, for example one built with `qcw engine build --from-source --variant cpu-full`)."""

import json
import os
import shutil
import threading
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qchem_workbench import DEFAULT_IMAGE
from qchem_workbench.cli import common
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import _answering
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmSetup
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import run_service
from qchem_workbench.service.settings import NotificationSettings, SettingsStore

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]

IMAGE = os.environ.get("QCW_DOCKER_TEST_IMAGE", DEFAULT_IMAGE)
PDB = Path(__file__).parents[1] / "fixtures" / "protein" / "1l2y.pdb"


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


def test_a_prepared_trp_cage_runs_a_qmmm_single_point_on_its_serine_side_chain(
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
    files = tmp_path / "job"
    files.mkdir()
    shutil.copy(PDB, files / "1l2y.pdb")
    (files / "prepare.toml").write_text('[prepare]\nstructure = "1l2y.pdb"\n', encoding="utf-8")
    try:
        [prep] = _json("submit", str(files / "prepare.toml"), "--out",
                       str(tmp_path / "proj"))["jobs"]
        _json("jobs", "wait", prep["job_id"], "--timeout", "1800")
        prepared = _json("jobs", "result", prep["job_id"])
        system = ProteinSystem.model_validate(_json("jobs", "system", prep["job_id"])["system"])
        side_chain = tuple(i for i, a in enumerate(system.atoms) if a.residue_number == 13
                           and a.name in ("CB", "HB2", "HB3", "OG", "HG"))
        (files / "trp.system.json").write_text(system.model_dump_json(), encoding="utf-8")
        (files / "ser13.qmmm.json").write_text(QmmmSetup(
            system_hash=system.content_hash(), quantum_atoms=side_chain,
            charge=0).model_dump_json(), encoding="utf-8")
        (files / "qmmm.toml").write_text(
            '[qmmm]\nsetup = "ser13.qmmm.json"\nsystem = "trp.system.json"\nmethod = "hf"\n'
            'basis = "def2-svp"\ndevice = "cpu"\n', encoding="utf-8")
        [job] = _json("submit", str(files / "qmmm.toml"), "--out",
                      str(tmp_path / "proj"))["jobs"]
        _json("jobs", "wait", job["job_id"], "--timeout", "1800")
        result = _json("jobs", "result", job["job_id"])
    finally:
        CliRunner().invoke(cli.app, ["service", "stop", "--json"])
        thread.join(timeout=90)
    assert prepared["result"]["status"] == "completed"
    assert len(side_chain) == 5
    assert result["kind"] == "qmmm" and result["result"]["status"] == "completed"
    assert result["result"]["provenance"]["boundary_bonds"][0][0] == side_chain[0]
    assert ("This system was prepared by energy minimisation" in
            result["result"]["warnings"][0])
