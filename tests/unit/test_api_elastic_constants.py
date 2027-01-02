"""Elastic constants through the HTTP API and the command line: the check, the submitted set, its
comparison and its files. The stresses are made up."""

import io
import json
import zipfile

import pytest
from conftest import point_cli_at
from periodic_cases import periodic_result
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.documents import json_schemas

NOTE = "Periodic DFT is unvalidated. Please check your work."
CRYSTAL = ('[[crystal]]\nname = "silicon"\n'
           'lattice = [[0, 2.7155, 2.7155], [2.7155, 0, 2.7155], [2.7155, 2.7155, 0]]\n'
           'atoms = [["Si", 0, 0, 0], ["Si", 1.35775, 1.35775, 1.35775]]\n')
TOML = f'[periodic]\nmethod = "pbe"\n\n[elastic_constants]\n\n{CRYSTAL}'
EOS_TOML = f'[periodic]\nmethod = "pbe"\n\n[equation_of_state]\n\n{CRYSTAL}'
# A parabola in the volume with its lowest energy at the crystal's own volume, in hartree.
ENERGIES = (-7.8964, -7.8984, -7.8996, -7.9000, -7.8996, -7.8984, -7.8964)
# C11 = 160, C12 = 60 and C44 = 80 GPa: the jobs strain xx, then yz, by -1, -0.5, 0.5 and 1%.
STRESSES = [((160 * e, 0, 0), (0, 60 * e, 0), (0, 0, 60 * e)) for e in (-.01, -.005, .005, .01)
            ] + [((0, 0, 0), (0, 0, 160 * e), (0, 160 * e, 0)) for e in (-.01, -.005, .005, .01)]


def get(env, path: str):
    return env.client.get(f"/api/v1/{path}", headers=env.auth())


def submit(env, toml: str = TOML) -> dict:
    r = env.client.post("/api/v1/submissions", headers=env.auth(), json={
        "project": env.project_id, "input_toml": toml})
    assert r.status_code == 201, r.text
    return r.json()


def finish(env, jobs, results) -> None:
    for job, fields in zip(jobs, results, strict=False):
        structure = env.ctx.storage.spec(job["job_id"]).periodic.structure
        env.tick()
        env.executor.finish(job["job_id"], periodic_result(
            structure, {"method": "pbe", "kmesh": (7, 7, 7)}, **fields))
        env.tick()


def finish_strains(env, jobs, count: int = 8) -> None:
    finish(env, jobs, [{"stress_gpa": s} for s in STRESSES[:count]])


@pytest.fixture
def finished(api_env):
    out = submit(api_env)
    finish_strains(api_env, out["jobs"])
    return api_env, out["set_id"]


def run(*args):
    return CliRunner().invoke(cli.app, list(args))


def test_the_check_gives_the_symmetry_and_the_strain_of_each_job(api_env):
    r = api_env.client.post("/api/v1/periodic/check", headers=api_env.auth(),
                            json={"input_toml": TOML})
    plan = r.json()["elastic_constants"]
    assert plan["space_group"] == {"symbol": "Fd-3m", "number": 227}
    assert plan["independent_constants"] == ["C11", "C12", "C44"]
    assert plan["strains"][3:5] == [{"component": 1, "strain": 0.01},
                                    {"component": 4, "strain": -0.01}]
    assert len(r.json()["jobs"]) == 8 and r.json()["equation_of_state"] is None


def test_a_submission_makes_one_set_that_records_the_strain_of_each_job(api_env):
    out = submit(api_env)
    found = get(api_env, f"sets/{out['set_id']}").json()
    assert (found["name"], found["kind"], found["set_kind"]) == (
        "silicon elastic constants", "periodic", "elastic-constants")
    assert found["jobs"][0]["unvalidated"][0]["note"] == NOTE
    record = api_env.ctx.storage.job_set(out["set_id"]).elastic_constants
    assert [(m.job_id, m.component, m.strain) for m in record.members][::7] == [
        (out["jobs"][0]["job_id"], 1, -0.01), (out["jobs"][7]["job_id"], 4, 0.01)]


def test_the_strains_and_the_symmetry_of_a_set_survive_a_rebuilt_index(api_env):
    set_id = submit(api_env)["set_id"]
    before = api_env.ctx.storage.job_set(set_id)
    api_env.ctx.storage.rebuild_index()
    assert api_env.ctx.storage.job_set(set_id) == before


def test_the_record_of_an_equation_of_state_holds_no_strains(api_env):
    record = api_env.ctx.storage.job_set(submit(api_env, EOS_TOML)["set_id"])
    assert "elastic_constants" not in json.loads(record.model_dump_json())


def test_the_comparison_is_the_fit_with_methods_text_that_cites_it(finished):
    env, set_id = finished
    found = get(env, f"sets/{set_id}/comparison").json()
    fit = found["periodic"]["elastic_constants"]["fit"]
    assert [round(c["value_gpa"], 6) for c in fit["constants"]] == [160, 60, 80]
    assert "strained by -1%, -0.5%, 0.5% and 1% in 2 of the 6" in found["methods_paragraph"]
    assert {"dejong2015", "lepage-saxe", "hill", "mouhat-coudert"} <= {
        c["key"] for c in found["citations"]}


def test_a_set_with_too_few_finished_strains_gives_its_stresses_and_the_reason(api_env):
    out = submit(api_env)
    finish_strains(api_env, out["jobs"], 5)
    found = get(api_env, f"sets/{out['set_id']}/comparison").json()
    assert found["periodic"]["elastic_constants"]["fit"] is None
    assert len(found["periodic"]["elastic_constants"]["points"]) == 5
    assert "5 of 8 jobs have a completed result" in found["periodic"]["reason"]


def test_an_equation_of_state_of_the_same_crystal_gives_its_bulk_modulus_beside_the_constants(
        finished):
    env, set_id = finished
    eos = submit(env, EOS_TOML)
    finish(env, eos["jobs"], [{"energy_hartree": e} for e in ENERGIES])
    other = submit(env, EOS_TOML.replace("2.7155", "2.7"))  # another starting crystal
    finish(env, other["jobs"], [{"energy_hartree": e} for e in ENERGIES])
    found = get(env, f"sets/{set_id}/comparison").json()["periodic"]["elastic_constants"]
    assert [e["set_id"] for e in found["equations_of_state"]] == [eos["set_id"]]
    assert found["equations_of_state"][0]["b0_gpa"] == pytest.approx(217.7, rel=0.01)


def test_the_csv_file_carries_the_unvalidated_note_and_a_row_for_each_strained_cell(finished):
    env, set_id = finished
    r = get(env, f"sets/{set_id}/elastic-constants")
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    lines = r.text.splitlines()
    assert f"# {NOTE}" in lines
    assert sum(line.startswith('"silicon, ') for line in lines) == 8


def test_the_csv_file_is_refused_before_a_strained_cell_has_finished(api_env):
    set_id = submit(api_env)["set_id"]
    r = get(api_env, f"sets/{set_id}/elastic-constants")
    assert r.status_code == 409
    assert "No strained cell has a completed result" in r.json()["detail"]


def test_an_equation_of_state_has_no_csv_file_of_elastic_constants(api_env):
    set_id = submit(api_env, EOS_TOML)["set_id"]
    assert get(api_env, f"sets/{set_id}/elastic-constants").status_code == 409


def test_the_download_for_a_paper_holds_the_fit_the_methods_and_a_folder_for_each_strained_cell(
        finished):
    env, set_id = finished
    archive = zipfile.ZipFile(io.BytesIO(get(env, f"sets/{set_id}/paper").content))
    names = archive.namelist()
    assert {n for n in names if "/" not in n} == {"METHODS.md", "README.txt",
                                                  "elastic-constants.csv"}
    assert len({n.split("/")[0] for n in names if "/" in n}) == 8
    assert "R. Hill, The elastic behaviour" in archive.read("METHODS.md").decode()
    assert NOTE in archive.read("README.txt").decode()


# The command line ----------------------------------------------------------------------------

def test_qcw_periodic_check_prints_the_symmetry_and_the_number_of_jobs(api_env, monkeypatch,
                                                                       tmp_path):
    point_cli_at(api_env, monkeypatch)
    (tmp_path / "job.toml").write_text(TOML, encoding="utf-8")
    out = run("periodic", "check", str(tmp_path / "job.toml"))
    assert out.exit_code == 0, out.output
    assert "Fd-3m (227), cubic, with 3 independent constants: C11, C12, C44" in out.stdout
    assert "8 jobs: strains of -1%, -0.5%, 0.5%, 1% in xx, yz" in out.stdout


def test_qcw_sets_show_prints_the_constants_with_the_note_and_its_json_fits_the_schema(
        finished, monkeypatch):
    import jsonschema

    env, set_id = finished
    point_cli_at(env, monkeypatch)
    out = run("sets", "show", set_id)
    assert out.exit_code == 0, out.output
    assert NOTE in out.stdout and "C44 = 80.00 GPa" in out.stdout
    data = json.loads(run("sets", "show", set_id, "--json").stdout)
    jsonschema.validate(data, json_schemas()["qcw.set.v1"])


def test_qcw_sets_elastic_constants_writes_the_csv_file(finished, monkeypatch, tmp_path):
    env, set_id = finished
    point_cli_at(env, monkeypatch)
    target = tmp_path / "elastic.csv"
    out = run("sets", "elastic-constants", set_id, "--out", str(target))
    assert out.exit_code == 0, out.output
    assert target.read_text("utf-8") == get(env, f"sets/{set_id}/elastic-constants").text
