"""Magnetic crystals through the HTTP API and the command line: the check, the submitted job, a
set of magnetic orders, its comparison and its files. The energies and the moments are made up."""

import io
import json
import zipfile

import pytest
from conftest import point_cli_at
from periodic_cases import magnetic_result
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.documents import json_schemas

NOTE = "Magnetic crystals are unvalidated. Please check your work."
CRYSTAL = ('[[crystal]]\nname = "nickel oxide"\n'
           'lattice = [[4.17, 2.085, 2.085], [2.085, 4.17, 2.085], [2.085, 2.085, 4.17]]\n'
           'atoms = [["Ni", 0, 0, 0], ["Ni", 4.17, 4.17, 4.17],\n'
           '         ["O", 2.085, 2.085, 2.085], ["O", 6.255, 6.255, 6.255]]\n')
PERIODIC = '[periodic]\nmethod = "pbe"\n\n'
JOB = f"{PERIODIC}[magnetism]\nmoments = {{ Ni = 2 }}\n\n{CRYSTAL}"
SET = (f"{PERIODIC}[magnetism]\nmoments = {{ Ni = 2 }}\ncompare_orders = true\n\n"
       '[[magnetism.pattern]]\nname = "type II"\natom_moments = [2, -2, 0, 0]\n\n' + CRYSTAL)
FINAL = {"non-magnetic": ((0.0, 0.0, 0.0, 0.0), -400.0),
         "ferromagnetic": ((1.7, 1.7, 0.2, 0.2), -400.01),
         "type II": ((1.6, -1.6, 0.0, 0.0), -400.02)}


def get(env, path: str):
    return env.client.get(f"/api/v1/{path}", headers=env.auth())


def submit(env, toml: str = SET) -> dict:
    r = env.client.post("/api/v1/submissions", headers=env.auth(), json={
        "project": env.project_id, "input_toml": toml})
    assert r.status_code == 201, r.text
    return r.json()


def finish(env, jobs) -> None:
    for job in jobs:
        spec = env.ctx.storage.spec(job["job_id"]).periodic
        start = spec.resolved.magnetism
        moments, energy = FINAL[start.order]
        env.tick()
        env.executor.finish(job["job_id"], magnetic_result(
            start.atom_moments, moments, spec.structure, order=start.order,
            request={"method": "pbe"}, energy_hartree=energy))
        env.tick()


@pytest.fixture
def finished(api_env):
    out = submit(api_env)
    finish(api_env, out["jobs"])
    return api_env, out["set_id"]


def run(*args):
    return CliRunner().invoke(cli.app, list(args))


def check(env, toml: str) -> dict:
    return env.client.post("/api/v1/periodic/check", headers=env.auth(),
                           json={"input_toml": toml}).json()


def test_the_check_gives_the_moment_of_each_atom_and_whether_the_total_is_fixed(api_env):
    [job] = check(api_env, JOB)["jobs"]
    assert job["magnetism"] == {"order": None, "elements": ["Ni", "Ni", "O", "O"],
                                "atom_moments": [2, 2, 0, 0], "total_moment": 4,
                                "total_moment_rule": "fixed"}
    [smeared] = check(api_env, JOB.replace('"pbe"\n', '"pbe"\nsmearing = true\n'))["jobs"]
    assert smeared["magnetism"]["total_moment_rule"] == "free"


def test_the_check_of_a_comparison_lists_one_job_for_each_order(api_env):
    jobs = check(api_env, SET)["jobs"]
    assert [j["magnetism"]["order"] for j in jobs] == ["non-magnetic", "ferromagnetic", "type II"]
    assert [j["name"] for j in jobs][0] == "nickel oxide, non-magnetic"


@pytest.mark.parametrize(("toml", "reason"), [
    (JOB.replace("Ni = 2", "Ni = 1.3"), "must be an even whole number"),
    (JOB.replace("[[crystal]]", "[elastic_constants]\n\n[[crystal]]"),
     "elastic constants take no [magnetism] table"),
    (SET.replace("[[crystal]]", "[equation_of_state]\n\n[[crystal]]"), "two kinds of job set"),
    (SET.replace('"pbe"\n', '"pbe"\ntask = "relax-cell"\n'), "every order in the same cell"),
    (JOB + "adsorbate_atoms = [0]\n", "an adsorption energy takes no [magnetism] table"),
], ids=["total", "elastic constants", "equation of state", "relaxed cell", "adsorption"])
def test_a_magnetic_job_that_cannot_run_is_refused_with_the_reason(api_env, toml, reason):
    found = check(api_env, toml)
    assert reason in json.dumps(found), found


def test_one_magnetic_job_records_its_moments_and_carries_the_unvalidated_note(api_env):
    [job] = submit(api_env, JOB)["jobs"]
    assert job["periodic"]["magnetism"]["atom_moments"] == [2, 2, 0, 0]
    assert NOTE in [u["note"] for u in job["unvalidated"]]


def test_a_crystal_without_moments_gives_a_job_record_that_does_not_mention_them(api_env):
    [job] = submit(api_env, PERIODIC + CRYSTAL)["jobs"]
    spec = api_env.ctx.storage.spec(job["job_id"])
    assert "magnetism" not in spec.model_dump_json()
    assert NOTE not in [u["note"] for u in job["unvalidated"]]


def test_an_equation_of_state_gives_every_volume_the_same_starting_moments(api_env):
    jobs = submit(api_env, JOB.replace("[[crystal]]", "[equation_of_state]\n\n[[crystal]]"))["jobs"]
    assert [j["periodic"]["magnetism"]["atom_moments"] for j in jobs] == [[2, 2, 0, 0]] * 7


def test_a_comparison_is_one_set_named_after_the_crystal_that_survives_a_rebuilt_index(api_env):
    set_id = submit(api_env)["set_id"]
    found = get(api_env, f"sets/{set_id}").json()
    assert (found["name"], found["set_kind"], len(found["jobs"])) == (
        "nickel oxide magnetic orders", "magnetic-orders", 3)
    before = api_env.ctx.storage.job_set(set_id)
    api_env.ctx.storage.rebuild_index()
    assert api_env.ctx.storage.job_set(set_id) == before


def test_the_comparison_orders_the_energies_and_its_methods_text_names_the_orders(finished):
    env, set_id = finished
    found = get(env, f"sets/{set_id}/comparison").json()
    rows = found["periodic"]["magnetic_orders"]["rows"]
    assert [r["order"] for r in rows] == ["type II", "ferromagnetic", "non-magnetic"]
    assert rows[1]["relative_mev_per_formula_unit"] == pytest.approx(136.0569, abs=1e-3)
    assert "The energies of 3 magnetic orders" in found["methods_paragraph"]


def test_the_csv_file_has_the_note_and_a_row_for_each_order(finished):
    env, set_id = finished
    r = get(env, f"sets/{set_id}/magnetic-orders")
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    lines = r.text.splitlines()
    assert f"# {NOTE}" in lines
    data = [line for line in lines if not line.startswith("#")]
    assert data[0].endswith("total_moment,moment_1_Ni,moment_2_Ni,moment_3_O,moment_4_O")
    assert data[1] == ('"nickel oxide, type II",type II,type II,-400.0200000000,0.000000,0.0000,'
                       "1.6000,-1.6000,0.0000,0.0000")
    assert len(data) == 4


def test_the_csv_file_is_refused_before_two_orders_have_finished_and_for_another_set(api_env):
    out = submit(api_env)
    finish(api_env, out["jobs"][:1])
    r = get(api_env, f"sets/{out['set_id']}/magnetic-orders")
    assert r.status_code == 409 and "at least two finished orders" in r.json()["detail"]
    eos = submit(api_env, JOB.replace("[[crystal]]", "[equation_of_state]\n\n[[crystal]]"))
    assert get(api_env, f"sets/{eos['set_id']}/magnetic-orders").status_code == 409


def test_the_download_for_a_paper_holds_the_table_the_methods_and_a_folder_for_each_order(
        finished):
    env, set_id = finished
    archive = zipfile.ZipFile(io.BytesIO(get(env, f"sets/{set_id}/paper").content))
    names = archive.namelist()
    assert {n for n in names if "/" not in n} == {"METHODS.md", "README.txt",
                                                  "magnetic-orders.csv"}
    assert len({n.split("/")[0] for n in names if "/" in n}) == 3
    readme = archive.read("README.txt").decode()
    assert NOTE in readme and "ferromagnetic: 136.06 meV, total moment 4.00" in readme


# The command line ----------------------------------------------------------------------------

def test_qcw_periodic_check_prints_the_starting_moments(api_env, monkeypatch, tmp_path):
    point_cli_at(api_env, monkeypatch)
    (tmp_path / "job.toml").write_text(SET, encoding="utf-8")
    out = run("periodic", "check", str(tmp_path / "job.toml"))
    assert out.exit_code == 0, out.output
    assert "starting moments: 1 Ni +2.00, 2 Ni -2.00; total 0 Bohr magnetons, fixed" in out.stdout


def test_qcw_sets_show_prints_the_orders_and_its_json_fits_the_schema(finished, monkeypatch):
    import jsonschema

    env, set_id = finished
    point_cli_at(env, monkeypatch)
    out = run("sets", "show", set_id)
    assert out.exit_code == 0, out.output
    assert NOTE in out.stdout and "ferromagnetic: 136.06 meV" in out.stdout
    data = json.loads(run("sets", "show", set_id, "--json").stdout)
    jsonschema.validate(data, json_schemas()["qcw.set.v1"])


def test_qcw_sets_magnetic_orders_writes_the_csv_file(finished, monkeypatch, tmp_path):
    env, set_id = finished
    point_cli_at(env, monkeypatch)
    target = tmp_path / "orders.csv"
    out = run("sets", "magnetic-orders", set_id, "--out", str(target))
    assert out.exit_code == 0, out.output
    assert target.read_text("utf-8") == get(env, f"sets/{set_id}/magnetic-orders").text
