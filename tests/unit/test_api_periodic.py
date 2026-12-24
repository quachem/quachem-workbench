"""Periodic jobs through the HTTP API and the command line: the check, the submission, the
result, the files and the set comparison."""

import base64
import io
import json
import zipfile

import pytest
from conftest import point_cli_at
from periodic_cases import BN_LAYER, SILICON, periodic_result
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.documents import json_schemas
from qchem_workbench.structio.crystals import write_crystal

CIF = write_crystal(SILICON, "cif")
TOML = ('[periodic]\ntask = "relax-cell"\nbands = true\n\n[periodic.band_gap]\n\n'
        '[[crystal]]\nname = "silicon"\nfile = "silicon.cif"\n')


def body(env, toml=TOML, **fields) -> dict:
    return {"project": env.project_id, "input_toml": toml, "script_files": {
        "silicon.cif": base64.b64encode(CIF.encode()).decode()}, **fields}


def submit(env, toml=TOML, **fields) -> dict:
    r = env.client.post("/api/v1/submissions", headers=env.auth(), json=body(env, toml, **fields))
    assert r.status_code == 201, r.text
    return r.json()


def finish(env, job_id: str, result) -> None:
    env.tick()
    env.executor.finish(job_id, result)
    env.tick()


def get(env, path: str):
    return env.client.get(f"/api/v1/{path}", headers=env.auth())


@pytest.fixture
def finished(api_env):
    job_id = submit(api_env)["jobs"][0]["job_id"]
    finish(api_env, job_id, periodic_result(request={"task": "relax-cell", "bands": True,
                                                     "band_gap": {}}))
    return api_env, job_id


def test_the_check_gives_each_job_with_its_k_mesh_and_creates_nothing(api_env):
    sent = {k: v for k, v in body(api_env).items() if k != "project"}
    r = api_env.client.post("/api/v1/periodic/check", headers=api_env.auth(), json=sent)
    assert r.status_code == 200, r.text
    [job] = r.json()["jobs"]
    assert r.json()["problem"] is None
    assert (job["kmesh"], job["atoms"], job["band_gap_display"]) == (
        [7, 7, 7], 2, "HSE06, 4 × 4 × 4 k-mesh")
    assert job["method_display"] == "PBE-D3(BJ)/DZVP-MOLOPT-SR-GTH"
    assert get(api_env, "jobs").json()["total"] == 0


def test_the_check_and_the_submitted_job_give_the_size_and_warn_about_a_large_mesh(api_env):
    toml = ('[periodic]\nmethod = "pbe"\n[[crystal]]\nname = "MgO"\n'
            'lattice = [[0, 2.105, 2.105], [2.105, 0, 2.105], [2.105, 2.105, 0]]\n'
            'atoms = [["Mg", 0, 0, 0], ["O", 2.105, 2.105, 2.105]]\n')
    r = api_env.client.post("/api/v1/periodic/check", headers=api_env.auth(),
                            json={"input_toml": toml, "target": "local"})
    [checked] = r.json()["jobs"]
    assert checked["size"]["set_by"] == "Mg"
    assert checked["size"]["warning"].startswith(
        "If the target has no usable GPU, this job runs on the CPU. Mg needs a dense plane-wave")
    assert checked["size"]["gpu_pw_mesh"] == [169, 169, 169]
    assert submit(api_env, toml)["jobs"][0]["periodic"]["size"] == checked["size"]


def test_the_check_answers_the_reason_a_crystal_is_refused(api_env):
    toml = ('[periodic]\n[[crystal]]\nname = "Al"\nlattice = [[4, 0, 0], [0, 4, 0], [0, 0, 4]]\n'
            'atoms = [["Al", 0, 0, 0]]\n')
    r = api_env.client.post("/api/v1/periodic/check", headers=api_env.auth(),
                            json={"input_toml": toml})
    assert r.json()["jobs"] == [] and "odd number of electrons" in r.json()["problem"]


def test_a_submitted_crystal_is_a_periodic_job_with_its_settings_and_notes(api_env):
    [job] = submit(api_env)["jobs"]
    assert (job["kind"], job["name"], job["task"], job["method"]) == (
        "periodic", "silicon", None, "pbe-d3bj")
    assert job["periodic"]["task"] == "relax-cell"
    assert "periodic.method" in job["provisional_defaults"]
    assert [u["note"] for u in job["unvalidated"]] == [
        "Periodic DFT is unvalidated. Please check your work.",
        "Crystals with Si are unvalidated. Please check your work."]
    found = get(api_env, "jobs?q=silicon").json()
    assert [j["job_id"] for j in found["items"]] == [job["job_id"]]


def test_the_bundle_of_a_periodic_job_holds_its_structure_and_settings(api_env):
    job_id = submit(api_env)["jobs"][0]["job_id"]
    api_env.tick()
    bundle = json.loads((api_env.executor.bundles[job_id] / "bundle.json").read_text("utf-8"))
    assert bundle["calculation"] is None and bundle["molecule"] is None
    assert bundle["periodic"]["structure"]["elements"] == ["Si", "Si"]
    assert bundle["periodic"]["resolved"]["settings"]["kmesh"]["value"] == [7, 7, 7]


def test_the_kind_of_a_periodic_job_survives_a_rebuilt_index(api_env):
    job_id = submit(api_env)["jobs"][0]["job_id"]
    api_env.ctx.storage.rebuild_index()
    assert get(api_env, f"jobs/{job_id}").json()["kind"] == "periodic"


def test_a_crystal_above_the_atom_limit_waits_for_approval():
    from qchem_workbench.jobs.approval import ApprovalLimits, job_reasons

    assert job_reasons(SILICON, "local", ApprovalLimits(max_atoms=1)) == (
        "a crystal with 2 atoms is above the limit of 1 atom",)


def test_the_result_has_kind_periodic_with_labels_and_a_methods_paragraph(finished):
    env, job_id = finished
    out = get(env, f"jobs/{job_id}/result").json()
    assert out["kind"] == "periodic" and out["labels"][0] == "Periodic solid"
    assert out["methods_paragraph"].startswith("The periodic solid was computed")
    assert "gas" not in json.dumps(out).lower().replace("gas and condensed phases", "")


def test_a_molecular_route_refuses_a_periodic_job_and_the_crystal_route_a_molecule(finished):
    env, job_id = finished
    assert get(env, f"jobs/{job_id}/scale-factors").status_code == 409
    water = env.submit()["jobs"][0]["job_id"]
    r = get(env, f"jobs/{water}/crystal")
    assert r.status_code == 409 and "is not a periodic job" in r.json()["detail"]


def test_the_final_structure_the_bands_and_the_dos_are_served_as_files(finished):
    env, job_id = finished
    r = get(env, f"jobs/{job_id}/crystal?format=cif")
    assert r.text == CIF
    assert r.headers["content-disposition"] == 'attachment; filename="silicon.cif"'
    assert "distance,label,band_1" in get(env, f"jobs/{job_id}/spectrum?kind=bands").text
    assert "energy_ev,total,Si" in get(env, f"jobs/{job_id}/spectrum?kind=dos").text
    assert get(env, f"jobs/{job_id}/spectrum?kind=dos&format=jcamp").status_code == 422


def test_the_download_for_a_paper_holds_the_structure_the_curves_and_the_methods(finished):
    env, job_id = finished
    archive = zipfile.ZipFile(io.BytesIO(get(env, f"jobs/{job_id}/paper").content))
    assert sorted(archive.namelist()) == [
        "METHODS.md", "README.txt", "silicon-bands.csv", "silicon-dos.csv",
        "silicon-result.json", "silicon-summary.txt", "silicon.cif", "silicon.vasp"]
    assert "Periodic solid" in archive.read("silicon-summary.txt").decode()


def test_a_periodic_job_runs_again_with_the_same_crystal_and_settings(finished):
    env, job_id = finished
    r = env.client.post(f"/api/v1/jobs/{job_id}/rerun", headers=env.auth(), json={})
    assert r.status_code == 201, r.text
    again = r.json()["jobs"][0]["job_id"]
    storage = env.ctx.storage
    assert storage.spec(again).periodic == storage.spec(job_id).periodic


def test_an_adsorption_submission_makes_a_set_whose_comparison_is_the_adsorption_energy(api_env):
    x, y, _ = BN_LAYER.coordinates_angstrom[0]
    atoms = [*zip(BN_LAYER.elements, *zip(*BN_LAYER.coordinates_angstrom, strict=True),
                  strict=True), ("He", x, y, 9.0)]
    lattice = [*BN_LAYER.lattice_vectors_angstrom[:2], (0, 0, 20)]
    toml = ('[periodic]\n[[crystal]]\nname = "He on BN"\nslab = true\nadsorbate_atoms = [2]\n'
            f"lattice = {json.dumps(lattice)}\natoms = {json.dumps(atoms)}\n")
    out = submit(api_env, toml, script_files={})
    assert [j["periodic"]["role"] for j in out["jobs"]] == ["combined", "slab", "adsorbate"]
    for job, energy in zip(out["jobs"], (-30.51, -20.0, -10.5), strict=True):
        finish(api_env, job["job_id"], periodic_result(BN_LAYER, energy_hartree=energy))
    found = get(api_env, f"sets/{out['set_id']}/comparison").json()
    assert found["periodic"]["adsorption"]["kj_per_mol"] == pytest.approx(-26.255, abs=1e-3)
    assert found["gas_phase"] is None and found["groups"] == []


def test_the_projects_methods_file_names_the_periodic_solid(finished):
    from qchem_workbench.storage.archive import methods_document

    env, _ = finished
    text, count = methods_document(env.ctx.storage.project_path(env.project_id))
    assert count == 1 and "Periodic solid. The periodic solid was computed" in text


# The command line ----------------------------------------------------------------------------

def run(*args):
    return CliRunner().invoke(cli.app, list(args))


def test_qcw_periodic_check_prints_the_cell_and_mesh_and_exits_3_for_a_refused_file(
        api_env, monkeypatch, tmp_path):
    point_cli_at(api_env, monkeypatch)
    (tmp_path / "silicon.cif").write_text(CIF, encoding="utf-8")
    (tmp_path / "job.toml").write_text(TOML, encoding="utf-8")
    out = run("periodic", "check", str(tmp_path / "job.toml"))
    assert out.exit_code == 0, out.output
    assert "silicon: relax-cell of a crystal of 2 atoms (Si2)" in out.stdout
    assert "7 × 7 × 7 k-mesh" in out.stdout


def test_qcw_jobs_result_prints_the_gap_and_its_json_fits_the_schema(finished, monkeypatch):
    import jsonschema

    env, job_id = finished
    point_cli_at(env, monkeypatch)
    out = run("jobs", "result", job_id)
    assert out.exit_code == 0, out.output
    assert "PBE band gap on the k-mesh: 0.700 eV, indirect" in out.stdout
    assert "gas" not in out.stdout.lower()
    data = json.loads(run("jobs", "result", job_id, "--json").stdout)
    assert data["schema"] == "qcw.periodic-result.v1"
    jsonschema.validate(data, json_schemas()["qcw.periodic-result.v1"])


def test_qcw_writes_the_poscar_and_the_bands_of_a_periodic_job(finished, monkeypatch, tmp_path):
    env, job_id = finished
    point_cli_at(env, monkeypatch)
    target = tmp_path / "POSCAR"
    out = run("jobs", "crystal", job_id, "--format", "poscar", "--out", str(target))
    assert out.exit_code == 0, out.output
    assert target.read_text("utf-8") == write_crystal(SILICON, "poscar")
    assert "distance,label,band_1" in run("jobs", "spectrum", job_id, "--kind", "bands").stdout


def test_qcw_run_prints_a_periodic_result_and_never_calls_it_a_gas_phase_value(
        api_env, monkeypatch, tmp_path):
    from qchem_workbench.cli.documents import document
    from qchem_workbench.cli.job_cmds import run_entry
    from qchem_workbench.cli.main import _print_job

    job_id = submit(api_env)["jobs"][0]["job_id"]
    finish(api_env, job_id, periodic_result())

    class Client:
        def get(self, path):
            return get(api_env, path.lstrip("/")).json()

    entry = run_entry(Client(), Client().get(f"/jobs/{job_id}"))
    assert (entry["kind"], entry["phase"], entry["status"]) == ("periodic", None, "completed")
    assert entry["energy_hartree"] == -7.84
    assert "Periodic solid" in entry["summary_lines"]
    document("qcw.run.v1", jobs=[entry])
    _print_job(entry)  # it reads no molecular summary


def test_an_adsorption_set_is_named_after_its_slab(api_env):
    lattice = [*BN_LAYER.lattice_vectors_angstrom[:2], (0, 0, 20)]
    atoms = [("B", *BN_LAYER.coordinates_angstrom[0]), ("N", *BN_LAYER.coordinates_angstrom[1]),
             ("He", 0.0, 1.4, 9.0)]
    toml = ('[periodic]\n[[crystal]]\nname = "BN"\nslab = true\nadsorbate_atoms = [2]\n'
            f"lattice = {json.dumps(lattice)}\natoms = {json.dumps(atoms)}\n")
    set_id = submit(api_env, toml, script_files={})["set_id"]
    assert get(api_env, f"sets/{set_id}").json()["name"] == "BN adsorption"


def test_a_periodic_job_cannot_be_saved_as_a_script_and_the_answer_says_why(finished):
    env, job_id = finished
    r = get(env, f"jobs/{job_id}/script")
    assert r.status_code == 409
    assert "the workbench's own code for the forces, the k-points" in r.json()["detail"]
