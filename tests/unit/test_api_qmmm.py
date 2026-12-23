"""The HTTP API's QM/MM routes: the setup check the 3D editor uses, and QM/MM results."""

import base64
import json
from pathlib import Path

import pytest

from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmSetup

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SYSTEM_JSON = json.loads((FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
SYSTEM = ProteinSystem.model_validate(SYSTEM_JSON)


def setup(quantum, charge=0) -> dict:
    return json.loads(QmmmSetup(system_hash=SYSTEM.content_hash(), quantum_atoms=quantum,
                                charge=charge).model_dump_json())


def check(env, body):
    return env.client.post("/api/v1/qmmm/check", json=body, headers=env.auth())


def test_qmmm_check_returns_no_problems_and_the_cut_bond_for_the_alanine_side_chain(api_env):
    r = check(api_env, {"system": SYSTEM_JSON, "setup": setup([10, 11, 12, 13]),
                        "movable_radius_angstrom": 2.0})
    assert r.status_code == 200, r.text
    assert r.json() == {"problems": [], "metal_note": None, "open_shell_note": None,
                        "boundary_bonds": [[10, 8]],
                        "movable_atoms": list(range(6, 16))}


def test_qmmm_check_returns_every_problem_of_a_setup(api_env):
    r = check(api_env, {"system": SYSTEM_JSON, "setup": setup([16, 17, 18, 19, 20, 21], 1)})
    problems = r.json()["problems"]
    assert len(problems) == 3
    assert problems[0].startswith("The selection cuts the bond between N of NME A3 (atom 16)")
    assert problems[1] == ("The quantum region's charge is 1, but the formal charges of its "
                           "atoms add up to 0.")
    assert problems[2] == "The quantum region has 17 electrons, which cannot have multiplicity 1."


def test_a_qmmm_submission_with_a_topology_over_10_mib_is_refused_with_the_limit(api_env):
    toml = ('[qmmm]\nsetup = "s.qmmm.json"\nsystem = "a.system.json"\n'
            'topology = "a.prmtop"\n')
    files = {"s.qmmm.json": base64.b64encode(json.dumps(setup([10, 11, 12, 13])).encode()
                                             ).decode(),
             "a.system.json": base64.b64encode(json.dumps(SYSTEM_JSON).encode()).decode(),
             "a.prmtop": base64.b64encode(b"x" * (10 * 1024 * 1024 + 1)).decode()}
    r = api_env.client.post("/api/v1/submissions", headers=api_env.auth(),
                            json={"project": api_env.project_id, "input_toml": toml,
                                  "script_files": files})
    assert r.status_code == 422
    assert "the file a.prmtop is 10485761 bytes, and a QM/MM job takes at most 10485760 bytes" \
        in r.json()["detail"]


def test_a_qmmm_set_comparison_gives_kj_per_mol_within_one_partition(api_env):
    from test_qmmm_comparison import with_total

    files = {"a.qmmm.json": base64.b64encode(json.dumps(setup([10, 11, 12, 13])).encode()
                                             ).decode(),
             "b.qmmm.json": base64.b64encode(json.dumps(setup([10, 11, 12, 13])).encode()
                                             ).decode(),
             "s.system.json": base64.b64encode(json.dumps(SYSTEM_JSON).encode()).decode()}
    toml = ('[qmmm]\nsetup = ["a.qmmm.json", "b.qmmm.json"]\nsystem = "s.system.json"\n'
            'method = "hf"\nbasis = "def2-svp"\n')
    r = api_env.client.post("/api/v1/submissions", headers=api_env.auth(),
                            json={"project": api_env.project_id, "input_toml": toml,
                                  "script_files": files})
    assert r.status_code == 201, r.text
    set_id = r.json()["set_id"]
    for job, total in zip(r.json()["jobs"], (-1000.0, -1000.01), strict=True):
        api_env.tick()
        api_env.executor.finish(job["job_id"], with_total(total).model_copy(
            update={"job_id": job["job_id"]}))
        api_env.tick()
    out = api_env.client.get(f"/api/v1/sets/{set_id}/comparison", headers=api_env.auth()).json()
    assert out["gas_phase"] is None and out["groups"] == []
    [group] = out["qmmm"]["groups"]
    assert [row["name"] for row in group["rows"]] == ["b", "a"]
    assert group["rows"][1]["relative_kj_per_mol"] == pytest.approx(26.255, abs=1e-3)
    assert out["methods_paragraph"].startswith("The calculation is a QM/MM calculation")
