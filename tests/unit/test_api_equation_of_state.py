"""An equation of state through the HTTP API and the command line: the check, the submitted set,
its comparison and its files."""

import io
import json
import zipfile
from datetime import UTC, datetime

import pytest
from conftest import point_cli_at
from periodic_cases import SILICON, periodic_result
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.documents import json_schemas
from qchem_workbench.storage.records import JobSetRecord

NOTE = "Periodic DFT is unvalidated. Please check your work."
TOML = ('[periodic]\nmethod = "pbe"\n\n[equation_of_state]\n\n[[crystal]]\nname = "silicon"\n'
        'lattice = [[0, 2.7155, 2.7155], [2.7155, 0, 2.7155], [2.7155, 2.7155, 0]]\n'
        'atoms = [["Si", 0, 0, 0], ["Si", 1.35775, 1.35775, 1.35775]]\n')
# A parabola in the volume with its lowest energy at the crystal's own volume, in hartree.
ENERGIES = (-7.8964, -7.8984, -7.8996, -7.9000, -7.8996, -7.8984, -7.8964)


def get(env, path: str):
    return env.client.get(f"/api/v1/{path}", headers=env.auth())


def submit(env) -> dict:
    r = env.client.post("/api/v1/submissions", headers=env.auth(), json={
        "project": env.project_id, "input_toml": TOML})
    assert r.status_code == 201, r.text
    return r.json()


def finish(env, jobs, energies=ENERGIES) -> None:
    for job, energy in zip(jobs, energies, strict=False):
        structure = env.ctx.storage.spec(job["job_id"]).periodic.structure
        env.tick()
        env.executor.finish(job["job_id"], periodic_result(
            structure, {"method": "pbe", "kmesh": (7, 7, 7)}, energy_hartree=energy))
        env.tick()


@pytest.fixture
def finished(api_env):
    out = submit(api_env)
    finish(api_env, out["jobs"])
    return api_env, out["set_id"]


def run(*args):
    return CliRunner().invoke(cli.app, list(args))


def test_the_check_gives_the_volumes_and_says_whether_the_atoms_relax(api_env):
    r = api_env.client.post("/api/v1/periodic/check", headers=api_env.auth(),
                            json={"input_toml": TOML})
    plan = r.json()["equation_of_state"]
    assert plan["volume_fractions"] == [0.94, 0.96, 0.98, 1.0, 1.02, 1.04, 1.06]
    assert plan["settings"]["relax_atoms"]["value"] is False
    assert "Bosoni" in plan["settings"]["points"]["source"]
    assert plan["settings"]["points"]["provisional"] is True
    assert len(r.json()["jobs"]) == 7


def test_a_submission_makes_one_set_that_records_the_volume_of_each_job(api_env):
    out = submit(api_env)
    found = get(api_env, f"sets/{out['set_id']}").json()
    assert (found["name"], found["kind"], found["set_kind"]) == (
        "silicon equation of state", "periodic", "equation-of-state")
    assert [u["note"] for u in found["jobs"][0]["unvalidated"]][0] == NOTE
    record = api_env.ctx.storage.job_set(out["set_id"]).equation_of_state
    assert [(m.job_id, m.volume_fraction) for m in record.members][::6] == [
        (out["jobs"][0]["job_id"], 0.94), (out["jobs"][6]["job_id"], 1.06)]


def test_the_volumes_of_a_set_survive_a_rebuilt_index(api_env):
    set_id = submit(api_env)["set_id"]
    before = api_env.ctx.storage.job_set(set_id)
    api_env.ctx.storage.rebuild_index()
    assert api_env.ctx.storage.job_set(set_id) == before


def test_the_record_of_another_set_is_unchanged():
    now = datetime(2027, 1, 1, tzinfo=UTC)
    record = JobSetRecord(set_id="s", project_id="p", name="pair", created_at=now, route="cli",
                          job_ids=("a", "b"))
    assert "equation_of_state" not in json.loads(record.model_dump_json())


def test_the_comparison_is_the_fit_with_methods_text_that_cites_it(finished):
    env, set_id = finished
    found = get(env, f"sets/{set_id}/comparison").json()
    eos = found["periodic"]["equation_of_state"]
    assert eos["fit"]["v0_angstrom3"] == pytest.approx(SILICON.volume_angstrom3, rel=2e-3)
    # E'' V for E = 0.0036 (v / 0.06)² hartree, v the relative volume: 2 hartree / 40.05 Å³.
    assert eos["fit"]["b0_gpa"] == pytest.approx(217.7, rel=0.01)
    assert "7 volumes between 94% and 106%" in found["methods_paragraph"]
    assert "Birch-Murnaghan equation of state (Birch, 1947)" in found["methods_paragraph"]
    assert {"birch", "acwf"} <= {c["key"] for c in found["citations"]}


def test_a_set_with_too_few_finished_volumes_gives_its_points_and_the_reason(api_env):
    out = submit(api_env)
    finish(api_env, out["jobs"], ENERGIES[:3])
    found = get(api_env, f"sets/{out['set_id']}/comparison").json()
    assert found["periodic"]["equation_of_state"]["fit"] is None
    assert "3 of 7 have a completed result" in found["periodic"]["reason"]
    assert "Birch" not in found["methods_paragraph"]


def test_the_csv_file_carries_the_unvalidated_note_and_a_row_for_each_volume(finished):
    env, set_id = finished
    r = get(env, f"sets/{set_id}/equation-of-state")
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    lines = r.text.splitlines()
    assert f"# {NOTE}" in lines
    assert sum(line.startswith('"silicon, ') for line in lines) == 7


def test_the_csv_file_is_refused_before_a_volume_has_finished(api_env):
    set_id = submit(api_env)["set_id"]
    r = get(api_env, f"sets/{set_id}/equation-of-state")
    assert r.status_code == 409 and "No volume has a completed result" in r.json()["detail"]


def test_the_download_for_a_paper_holds_the_fit_the_methods_and_a_folder_for_each_volume(
        finished):
    env, set_id = finished
    archive = zipfile.ZipFile(io.BytesIO(get(env, f"sets/{set_id}/paper").content))
    names = archive.namelist()
    assert {n for n in names if "/" not in n} == {"METHODS.md", "README.txt",
                                                  "equation-of-state.csv"}
    assert len({n.split("/")[0] for n in names if "/" in n}) == 7
    assert "F. Birch, Finite elastic strain" in archive.read("METHODS.md").decode()
    assert NOTE in archive.read("README.txt").decode()


# The command line ----------------------------------------------------------------------------

def test_qcw_periodic_check_prints_the_volumes_and_what_the_atoms_do(api_env, monkeypatch,
                                                                     tmp_path):
    point_cli_at(api_env, monkeypatch)
    (tmp_path / "job.toml").write_text(TOML, encoding="utf-8")
    out = run("periodic", "check", str(tmp_path / "job.toml"))
    assert out.exit_code == 0, out.output
    assert "equation of state: 7 volumes from 94% to 106%" in out.stdout
    assert "atoms stay in place at each volume" in out.stdout


def test_qcw_sets_show_prints_the_fit_with_the_note_and_its_json_fits_the_schema(finished,
                                                                                 monkeypatch):
    import jsonschema

    env, set_id = finished
    point_cli_at(env, monkeypatch)
    out = run("sets", "show", set_id)
    assert out.exit_code == 0, out.output
    assert NOTE in out.stdout and "cubic lattice constant at V0 = 5.43" in out.stdout
    data = json.loads(run("sets", "show", set_id, "--json").stdout)
    jsonschema.validate(data, json_schemas()["qcw.set.v1"])


def test_qcw_sets_equation_of_state_writes_the_csv_file(finished, monkeypatch, tmp_path):
    env, set_id = finished
    point_cli_at(env, monkeypatch)
    target = tmp_path / "eos.csv"
    out = run("sets", "equation-of-state", set_id, "--out", str(target))
    assert out.exit_code == 0, out.output
    assert target.read_text("utf-8") == get(env, f"sets/{set_id}/equation-of-state").text
