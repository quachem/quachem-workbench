"""QM/MM jobs from the job file (core/inputfile.py, core/qmmm_job.py) and through the HTTP API's
POST /submissions, on the capped alanine fixture with the alanine side chain (atoms 10-13)
quantum."""

import base64
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.gpu import job_wants_gpu
from qchem_workbench.core.inputfile import parse_job_input, qmmm_payload
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmRequest, QmmmSetup
from qchem_workbench.core.qmmm_job import prepare_qmmm_job
from qchem_workbench.executors.arch import job_kind, required_layers

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SYSTEM_BYTES = (FIXTURES / "ala-dipeptide-water.system.json").read_bytes()
SYSTEM = ProteinSystem.model_validate_json(SYSTEM_BYTES)
PRMTOP = (FIXTURES / "alanine-dipeptide-implicit.prmtop").read_bytes()


def setup_bytes(quantum=(10, 11, 12, 13), charge=0, system=SYSTEM) -> bytes:
    return QmmmSetup(system_hash=system.content_hash(), quantum_atoms=quantum,
                     charge=charge).model_dump_json().encode()


def toml(setups=("side-chain.qmmm.json",), extra="") -> str:
    names = ", ".join(f'"{n}"' for n in setups)
    return f'[qmmm]\nsetup = [{names}]\nsystem = "ala.system.json"\n{extra}'


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def test_qmmm_table_resolves_defaults_with_sources():
    job = parse_job_input(toml(), Path("job.toml"),
                          script_files={"side-chain.qmmm.json": setup_bytes(),
                                        "ala.system.json": SYSTEM_BYTES})
    setups, system, topology = qmmm_payload(job)
    request = QmmmRequest.model_validate(job.qmmm.model_dump(exclude={"setup", "system",
                                                                      "topology"}))
    resolved, record, _, files = prepare_qmmm_job(system, setups[0][1], request, topology)
    assert resolved.calculation.value("method") == "wb97x-3c"
    assert resolved.settings["boundary_charges"].value == "rcd"
    assert "Lin and Truhlar" in resolved.settings["boundary_charges"].source
    assert resolved.settings["movable_radius_angstrom"].provisional is True
    assert set(files) == {"system.json"}
    assert record.system.sha256 == hashlib.sha256(SYSTEM_BYTES).hexdigest()


def test_qmmm_table_refuses_a_molecule_table_beside_it():
    text = toml() + '[[molecule]]\nname = "water"\nsmiles = "O"\n'
    with pytest.raises(InputError, match="takes no \\[\\[molecule\\]\\] table"):
        parse_job_input(text, Path("job.toml"))


def test_qmmm_job_bundle_holds_setup_system_and_prmtop_with_sha256():
    data = json.loads(SYSTEM_BYTES)
    digest = hashlib.sha256(PRMTOP).hexdigest()
    data["force_field"] = {"name": "amber-prmtop", "prmtop_sha256": digest}
    system_bytes = json.dumps(data).encode()
    system = ProteinSystem.model_validate_json(system_bytes)
    resolved, record, _, files = prepare_qmmm_job(system_bytes, QmmmSetup.model_validate_json(
        setup_bytes(system=system)), QmmmRequest(), PRMTOP)
    bundle = JobBundle(job_id="j1", created_at=datetime(2026, 12, 21, tzinfo=UTC), molecule=None,
                       calculation=resolved.calculation, qmmm=record,
                       image=EngineImage(reference="qcw-engine:t", digest="sha256:" + "a" * 64))
    out = bundle.files(files)
    assert sorted(out) == ["qmmm/setup.json", "qmmm/system.json", "qmmm/topology.prmtop"]
    assert out["qmmm/topology.prmtop"] == PRMTOP
    assert record.topology.sha256 == digest
    with pytest.raises(ValueError, match="does not match the SHA-256"):
        bundle.files({**files, "topology.prmtop": PRMTOP + b" "})


def test_qmmm_job_with_wb97x_3c_wants_the_gpu_and_with_r2scan_3c_runs_on_cpu():
    setup = QmmmSetup.model_validate_json(setup_bytes())
    wb97x = prepare_qmmm_job(SYSTEM_BYTES, setup, QmmmRequest())[0].calculation
    hf = prepare_qmmm_job(SYSTEM_BYTES, setup, QmmmRequest(method="hf", basis="def2-svp",
                                                           device="cpu"))[0].calculation
    assert job_wants_gpu(wb97x, None) is True
    assert job_wants_gpu(hf, None) is False


def test_qmmm_job_refused_when_check_setup_reports_a_problem():
    setup = QmmmSetup.model_validate_json(setup_bytes(quantum=(16, 17, 18, 19, 20, 21),
                                                      charge=1))
    with pytest.raises(InputError) as caught:
        prepare_qmmm_job(SYSTEM_BYTES, setup, QmmmRequest(), source="nme.qmmm.json")
    message = str(caught.value)
    assert message.startswith("nme.qmmm.json: the QM/MM setup cannot run: ")
    assert "a cut needs an sp3 carbon" in message
    assert "add up to 0" in message


def test_qmmm_job_refuses_a_topology_above_10_mib():
    data = json.loads(SYSTEM_BYTES)
    data["force_field"] = {"name": "amber-prmtop", "prmtop_sha256": "0" * 64}
    system_bytes = json.dumps(data).encode()
    system = ProteinSystem.model_validate_json(system_bytes)
    setup = QmmmSetup.model_validate_json(setup_bytes(system=system))
    with pytest.raises(InputError, match="at most 10485760 bytes"):
        prepare_qmmm_job(system_bytes, setup, QmmmRequest(), b"x" * (10 * 1024 * 1024 + 1))


def test_a_qmmm_bundle_needs_the_qmmm_layer():
    setup = QmmmSetup.model_validate_json(setup_bytes())
    resolved, record, _, _ = prepare_qmmm_job(SYSTEM_BYTES, setup, QmmmRequest())
    bundle = JobBundle(job_id="j1", created_at=datetime(2026, 12, 21, tzinfo=UTC), molecule=None,
                       calculation=resolved.calculation, qmmm=record,
                       image=EngineImage(reference="qcw-engine:t", digest="sha256:" + "a" * 64))
    assert job_kind(bundle) == "qmmm"
    assert required_layers(job_kind(bundle)) == frozenset({"qmmm"})


def _post(env, body):
    return env.client.post("/api/v1/submissions", json=body, headers=env.auth())


def test_two_setups_in_one_file_make_a_job_set(api_env):
    files = {"reactant.qmmm.json": b64(setup_bytes()),
             "product.qmmm.json": b64(setup_bytes(quantum=(14, 15))),
             "ala.system.json": b64(SYSTEM_BYTES)}
    # The second setup is the carbonyl C=O, whose cuts start from a carbon with three bonds.
    body = {"project": api_env.project_id, "script_files": files,
            "input_toml": toml(("reactant.qmmm.json", "product.qmmm.json"),
                               'method = "hf"\nbasis = "def2-svp"\n')}
    r = _post(api_env, body)
    assert r.status_code == 422 and "product.qmmm.json" in r.json()["detail"]
    files["product.qmmm.json"] = b64(setup_bytes(quantum=(8, 9, 10, 11, 12, 13)))
    r = _post(api_env, body)
    assert r.status_code == 201, r.text
    jobs = r.json()["jobs"]
    assert [j["name"] for j in jobs] == ["reactant", "product"]
    assert r.json()["set_id"] is not None


def test_a_qmmm_job_carries_the_qmmm_note_and_keeps_its_system_in_the_job_folder(api_env):
    body = {"project": api_env.project_id, "input_toml": toml(extra='method = "hf"\n'
                                                                    'basis = "def2-svp"\n'),
            "script_files": {"side-chain.qmmm.json": b64(setup_bytes()),
                             "ala.system.json": b64(SYSTEM_BYTES)}}
    r = _post(api_env, body)
    assert r.status_code == 201, r.text
    job_id = r.json()["jobs"][0]["job_id"]
    spec = api_env.ctx.storage.spec(job_id)
    assert spec.kind == "qmmm"
    assert [n.note for n in spec.unvalidated_notes()] == [
        "HF/def2-SVP is unvalidated. Please check your work.",
        "QM/MM is unvalidated. Please check your work."]
    assert api_env.ctx.storage.script_inputs(job_id) == {"system.json": SYSTEM_BYTES}
