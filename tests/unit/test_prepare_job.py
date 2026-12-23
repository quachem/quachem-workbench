"""Protein preparation as a job (core/prepare.py, core/inputfile.py, the HTTP API), with the
Trp-cage fixture (tests/fixtures/protein/1l2y.pdb)."""

import base64
import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, EngineImage, JobBundle
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import parse_job_input, prepare_payload
from qchem_workbench.core.prepare import PrepareJob, PrepareRequest, state_at_ph
from qchem_workbench.core.prepare_result import PreparationProvenance, PreparationResult
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm_job import QmmmFile
from qchem_workbench.core.script_result import parse_job_result
from qchem_workbench.executors.arch import job_kind, required_layers

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
PDB = (FIXTURES / "1l2y.pdb").read_bytes()
SYSTEM = (FIXTURES / "ala-dipeptide-water.system.json").read_bytes()
TOML = '[prepare]\nstructure = "1l2y.pdb"\nph = 6.5\nremove_waters = true\n'
AT = datetime(2026, 12, 23, tzinfo=UTC)
IMAGE = EngineImage(reference="qcw-engine:t", digest="sha256:" + "a" * 64)


def test_prepare_table_reads_pdb_ph_and_water_choice():
    job = parse_job_input(TOML, Path("job.toml"), script_files={"1l2y.pdb": PDB})
    assert job.prepare.structure == "1l2y.pdb"
    assert job.prepare.ph == 6.5
    assert job.prepare.remove_waters is True
    assert job.prepare.force_field == "amber-ff14sb-tip3p"
    assert prepare_payload(job) == PDB


def test_prepare_table_refuses_a_structure_that_is_not_pdb_or_mmcif():
    with pytest.raises(InputError, match="must be a .pdb or .cif file"):
        parse_job_input('[prepare]\nstructure = "x.xyz"\n', Path("job.toml"))


def test_prepare_job_bundle_holds_the_input_structure_file_and_its_sha256():
    record = PrepareJob(request=PrepareRequest(structure="1l2y.pdb"),
                        structure=QmmmFile.of("1l2y.pdb", PDB))
    bundle = JobBundle(job_id="j1", created_at=AT, molecule=None, calculation=None,
                       prepare=record, image=IMAGE)
    assert bundle.files({"1l2y.pdb": PDB}) == {"prepare/1l2y.pdb": PDB}
    assert record.structure.sha256 == hashlib.sha256(PDB).hexdigest()
    assert required_layers(job_kind(bundle)) == frozenset({"qmmm"})
    with pytest.raises(ValueError, match="does not match the SHA-256"):
        bundle.files({"1l2y.pdb": PDB + b"\n"})


def preparation_result(job_id="j1") -> PreparationResult:
    return PreparationResult(
        result_id="r1", job_id=job_id, status="completed", atom_count=28, water_count=2,
        provenance=PreparationProvenance(
            workbench_version="0.9.0", engine_versions={}, image=IMAGE,
            request=PrepareRequest(structure="1l2y.pdb"), structure_sha256="b" * 64,
            target="local", route="cli", actor=None, started_at=AT, finished_at=AT))


def test_prepare_job_result_reader_returns_preparation_result():
    assert isinstance(parse_job_result(preparation_result().model_dump_json()),
                      PreparationResult)


@pytest.mark.parametrize(("residue", "pka", "ph", "state"), [
    ("ASP", 3.9, 7.0, "ASP"), ("ASP", 3.9, 2.0, "ASH"), ("LYS", 10.5, 7.0, "LYS"),
    ("LYS", 10.5, 11.0, "LYN"), ("HIS", 6.5, 5.0, "HIP"), ("HIS", 6.5, 7.0, None)])
def test_state_at_ph_protonates_a_residue_whose_pka_is_above_the_ph(residue, pka, ph, state):
    assert state_at_ph(residue, pka, ph) == state


def _post(env, body):
    return env.client.post("/api/v1/submissions", json=body, headers=env.auth())


def test_a_preparation_is_submitted_finished_and_its_system_served(api_env):
    r = _post(api_env, {"project": api_env.project_id, "input_toml": TOML,
                        "script_files": {"1l2y.pdb": base64.b64encode(PDB).decode()}})
    assert r.status_code == 201, r.text
    job = r.json()["jobs"][0]
    assert job["kind"] == "prepare-protein" and job["name"] == "prepare 1l2y"
    job_id = job["job_id"]
    api_env.tick()
    out = api_env.executor.bundles[job_id] / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    (out / "system.json").write_bytes(SYSTEM)
    api_env.executor.finish(job_id, preparation_result(job_id))
    api_env.tick()
    result = api_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=api_env.auth()).json()
    assert result["kind"] == "prepare-protein"
    assert result["unvalidated_notes"] == ["QM/MM is unvalidated. Please check your work."]
    system = api_env.client.get(f"/api/v1/jobs/{job_id}/system", headers=api_env.auth())
    assert system.status_code == 200
    assert ProteinSystem.model_validate(system.json()) == \
        ProteinSystem.model_validate_json(SYSTEM)


def test_the_system_of_a_calculation_job_is_refused_with_409(api_env, water_input):
    from conftest import WATER_XYZ

    r = _post(api_env, {"project": api_env.project_id, "input_toml": water_input,
                        "files": {"water.xyz": WATER_XYZ}})
    job_id = r.json()["jobs"][0]["job_id"]
    got = api_env.client.get(f"/api/v1/jobs/{job_id}/system", headers=api_env.auth())
    assert got.status_code == 409
