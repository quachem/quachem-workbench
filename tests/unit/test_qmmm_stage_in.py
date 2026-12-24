"""A QM/MM job's files reach SSH and Slurm targets with its bundle (executors/remote_common.py)."""

from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.core.bundle import EngineImage, JobBundle, write_bundle_files
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmRequest, QmmmSetup
from qchem_workbench.core.qmmm_job import prepare_qmmm_job
from qchem_workbench.executors.remote_common import script_stage_in

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SYSTEM_BYTES = (FIXTURES / "ala-dipeptide-water.system.json").read_bytes()


def test_stage_in_archive_includes_qmmm_folder(tmp_path):
    system = ProteinSystem.model_validate_json(SYSTEM_BYTES)
    setup = QmmmSetup(system_hash=system.content_hash(), quantum_atoms=(10, 11, 12, 13),
                      charge=0)
    resolved, record, _, files = prepare_qmmm_job(SYSTEM_BYTES, setup, QmmmRequest())
    bundle = JobBundle(job_id="j1", created_at=datetime(2026, 12, 21, tzinfo=UTC),
                       molecule=None, calculation=resolved.calculation, qmmm=record,
                       image=EngineImage(reference="qcw-engine:t", digest="sha256:" + "a" * 64))
    write_bundle_files(tmp_path, bundle.files(files))
    staged = script_stage_in(bundle, tmp_path)
    assert sorted(staged) == ["qmmm/setup.json", "qmmm/system.json"]
    assert staged["qmmm/system.json"] == (SYSTEM_BYTES, 0o644)
