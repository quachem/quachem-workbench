import io
import zipfile

import pytest
from helpers import minimum_result, ts_result

HCN_SET = """[calculation]
method = "hf"
basis = "def2-svp"

[[molecule]]
name = "HCN"
role = "reactant"
xyz = "3\\n\\nC 0 0 0\\nN 1.156 0 0\\nH -1.065 0 0"

[[molecule]]
name = "TS guess"
role = "ts"
xyz = "3\\n\\nC 0 0 0\\nN 1.18 0 0\\nH 0.40 1.13 0"

[[molecule]]
name = "HNC"
role = "product"
xyz = "3\\n\\nC 1.17 0 0\\nN 0 0 0\\nH -0.995 0 0"
"""


def _post(env, text=HCN_SET, name="HCN isomerisation"):
    return env.client.post("/api/v1/sets/reaction", json={
        "project": env.project_id, "name": name, "input_toml": text}, headers=env.auth())


def test_a_reaction_set_runs_its_reactant_and_product_as_opt_freq_and_its_guess_as_ts(api_env):
    out = _post(api_env)
    assert out.status_code == 201, out.text
    record = api_env.ctx.storage.job_set(out.json()["set_id"])
    tasks = {m.role: api_env.ctx.storage.spec(m.job_id).calculation.task.value
             for m in record.reaction.members}
    assert record.kind == "reaction"
    assert tasks == {"reactant": "opt-freq", "ts": "ts", "product": "opt-freq"}
    assert [j["name"] for j in out.json()["jobs"]] == [
        "HCN isomerisation: HCN", "HCN isomerisation: TS guess", "HCN isomerisation: HNC"]


@pytest.mark.parametrize(("change", "reason"), [
    (('role = "product"', 'role = "ts"'), "exactly one molecule with role"),
    (("[calculation]\n", '[calculation]\ntask = "opt"\n'), "leave task out"),
    (('role = "reactant"\n', ""), "needs a role"),
])
def test_a_malformed_reaction_set_is_refused_with_the_reason(api_env, change, reason):
    r = _post(api_env, HCN_SET.replace(*change))
    assert r.status_code == 422 and reason in r.json()["detail"]


def test_an_ordinary_submission_with_a_role_is_refused(api_env):
    r = api_env.client.post("/api/v1/submissions", json={
        "project": api_env.project_id,
        "input_toml": HCN_SET.replace("[calculation]\n", '[calculation]\ntask = "opt"\n')},
        headers=api_env.auth())
    assert r.status_code == 422 and "reaction-submit" in r.json()["detail"]


@pytest.fixture
def finished_set(api_env):
    out = _post(api_env).json()
    api_env.tick()
    results = {"reactant": minimum_result("HCN", -92.8013889099),
               "ts": ts_result(energy=-92.72140066, irc=True),
               "product": minimum_result("HNC", -92.7858171779)}
    record = api_env.ctx.storage.job_set(out["set_id"])
    for member in record.reaction.members:  # the local target runs one job at a time
        api_env.tick()
        api_env.executor.finish(member.job_id, results[member.role])
        api_env.tick()
    return api_env, out["set_id"]


def test_the_barrier_route_gives_the_hcn_to_hnc_barriers_and_the_connection(finished_set):
    env, set_id = finished_set
    out = env.client.get(f"/api/v1/sets/{set_id}/reaction", headers=env.auth()).json()
    [e] = [r for r in out["rows"] if r["quantity"] == "E"]
    assert (round(e["forward_kj"], 3), round(e["reverse_kj"], 3)) == (210.009, 169.126)
    assert out["connection"]["verdict"] == "connects"


def test_the_ts_job_of_a_reaction_set_is_not_called_standalone(finished_set):
    env, set_id = finished_set
    record = env.ctx.storage.job_set(set_id)
    [ts] = [m.job_id for m in record.reaction.members if m.role == "ts"]
    out = env.client.get(f"/api/v1/jobs/{ts}/ts", headers=env.auth()).json()
    assert out["standalone_note"] is None


def test_the_barrier_route_uses_the_saved_choices_unless_the_query_overrides_them(finished_set):
    env, set_id = finished_set
    saved = env.client.put(f"/api/v1/sets/{set_id}/reaction-annotations",
                           json={"thermo": "qrrho", "unit": "kcal"}, headers=env.auth())
    assert saved.status_code == 200 and saved.json()["unit"] == "kcal"
    get = lambda q: env.client.get(f"/api/v1/sets/{set_id}/reaction{q}",  # noqa: E731
                                   headers=env.auth()).json()["choices"]["thermo"]
    assert (get(""), get("?thermo=rrho")) == ("qrrho", "rrho")


def test_a_plain_set_has_no_barrier_table(api_env):
    set_id = api_env.submit(2)["set_id"]
    r = api_env.client.get(f"/api/v1/sets/{set_id}/reaction", headers=api_env.auth())
    assert r.status_code == 404


def test_sets_barrier_prints_the_hcn_to_hnc_barrier_in_kj_and_kcal_per_mol(finished_set,
                                                                             monkeypatch):
    import re

    from conftest import point_cli_at
    from helpers import plain_text
    from typer.testing import CliRunner

    from qchem_workbench.cli import main as cli

    env, set_id = finished_set
    point_cli_at(env, monkeypatch)
    out = plain_text(CliRunner().invoke(cli.app, ["sets", "barrier", set_id]).stdout)
    assert re.search(r"E\s+210\.0\s+169\.1\s+40\.9", out)
    assert "connects this transition state" in out
    kcal = plain_text(CliRunner().invoke(cli.app, ["sets", "barrier", set_id, "--kcal"]).stdout)
    assert re.search(r"E\s+50\.19\s+40\.42\s+9\.77", kcal)


def _finished_jobs(env, results):
    """Stand-alone jobs, one per result, each finished with it, in the order given."""
    ids = [env.submit(1)["jobs"][0]["job_id"] for _ in results]
    for job_id, result in zip(ids, results, strict=True):
        env.tick()
        env.executor.finish(job_id, result)
        env.tick()
    return ids


def _hcn_jobs(env, **changes):
    results = {"reactant": minimum_result("HCN", -92.8013889099),
               "ts": ts_result(energy=-92.72140066, irc=True),
               "product": minimum_result("HNC", -92.7858171779)} | changes
    return dict(zip(results, _finished_jobs(env, results.values()), strict=True))


def _assemble(env, jobs, **changes):
    members = [{"job_id": job_id, "role": role} for role, job_id in jobs.items()]
    return env.client.post("/api/v1/sets/reaction/from-jobs", headers=env.auth(), json={
        "project": env.project_id, "name": "From my jobs", "members": members} | changes)


def test_a_set_assembled_from_finished_jobs_gives_the_hcn_to_hnc_barrier(api_env):
    jobs = _hcn_jobs(api_env)
    made = _assemble(api_env, jobs)
    assert made.status_code == 201, made.text
    assert [j["job_id"] for j in made.json()["jobs"]] == list(jobs.values())
    table = api_env.client.get(f"/api/v1/sets/{made.json()['set_id']}/reaction",
                               headers=api_env.auth()).json()
    [e] = [r for r in table["rows"] if r["quantity"] == "E"]
    assert (round(e["forward_kj"], 3), round(e["reverse_kj"], 3)) == (210.009, 169.126)


def test_an_assembled_set_is_listed_and_its_jobs_keep_their_own_entries(api_env):
    jobs = _hcn_jobs(api_env)
    set_id = _assemble(api_env, jobs).json()["set_id"]

    def entries(query=""):
        page = api_env.client.get(f"/api/v1/job-entries{query}", headers=api_env.auth()).json()
        assert page["total"] == len(page["items"])
        return page["items"]

    [entry] = [i["set"] for i in entries() if i["kind"] == "set"]
    assert (entry["set_id"], entry["job_count"], entry["state_counts"]["finished"]) == (
        set_id, 3, 3)
    assert {i["job"]["job_id"] for i in entries() if i["kind"] == "job"} == set(jobs.values())
    [matched] = [i["set"] for i in entries(f"?q={jobs['ts']}") if i["kind"] == "set"]
    assert [m["job_id"] for m in matched["members"]] == [jobs["ts"]]


def test_an_assembled_set_survives_an_index_rebuild(api_env):
    jobs = _hcn_jobs(api_env)
    set_id = _assemble(api_env, jobs).json()["set_id"]
    api_env.ctx.storage.rebuild_index()
    out = api_env.client.get(f"/api/v1/sets/{set_id}", headers=api_env.auth()).json()
    assert [j["job_id"] for j in out["jobs"]] == list(jobs.values())


def test_a_transition_state_names_the_set_it_was_assembled_into(api_env):
    jobs = _hcn_jobs(api_env)
    before = api_env.client.get(f"/api/v1/jobs/{jobs['ts']}/ts", headers=api_env.auth()).json()
    set_id = _assemble(api_env, jobs).json()["set_id"]
    after = api_env.client.get(f"/api/v1/jobs/{jobs['ts']}/ts", headers=api_env.auth()).json()
    assert before["reaction_sets"] == [] and before["standalone_note"] is not None
    assert after["reaction_sets"] == [{"set_id": set_id, "name": "From my jobs"}]
    assert after["standalone_note"] is None


def test_jobs_at_different_basis_sets_are_refused_and_no_set_is_made(api_env):
    jobs = _hcn_jobs(api_env, reactant=minimum_result("HCN", -92.8, basis="def2-tzvp"))
    r = _assemble(api_env, jobs)
    assert r.status_code == 409 and "would mix two levels of theory" in r.json()["detail"]
    assert api_env.ctx.storage.sets(api_env.project_id) == []


def test_a_job_that_has_not_finished_is_refused_by_name(api_env):
    jobs = _hcn_jobs(api_env)
    jobs["product"] = api_env.submit(1)["jobs"][0]["job_id"]
    r = _assemble(api_env, jobs)
    assert r.status_code == 409 and "has not finished" in r.json()["detail"]


@pytest.mark.parametrize(("roles", "reason"), [
    (("reactant", "ts", "ts"), "exactly one transition state"),
    (("product", "ts", "product"), "at least one reactant"),
])
def test_jobs_whose_roles_do_not_make_a_reaction_are_refused(api_env, roles, reason):
    members = [{"job_id": j, "role": r} for r, j in
               zip(roles, _hcn_jobs(api_env).values(), strict=True)]
    r = _assemble(api_env, {}, members=members)
    assert r.status_code == 422 and reason in r.json()["detail"]


def test_reaction_create_counts_a_repeated_reactant_twice(api_env, monkeypatch):
    from conftest import point_cli_at
    from typer.testing import CliRunner

    from qchem_workbench.cli import main as cli

    jobs = _hcn_jobs(api_env)
    point_cli_at(api_env, monkeypatch)
    out = CliRunner().invoke(cli.app, [
        "sets", "reaction-create", "--project", api_env.project_id, "--name", "Twice",
        "--reactant", jobs["reactant"], "--reactant", jobs["reactant"], "--ts", jobs["ts"]])
    assert out.exit_code == 0, out.output
    [record] = api_env.ctx.storage.sets(api_env.project_id)
    assert [(m.role, m.count) for m in record.reaction.members] == [("reactant", 2), ("ts", 1)]


def test_reaction_submit_dry_run_lists_roles_and_tasks(tmp_path):
    from helpers import plain_text
    from typer.testing import CliRunner

    from qchem_workbench.cli import main as cli

    path = tmp_path / "hcn.toml"
    path.write_text(HCN_SET, encoding="utf-8")
    out = plain_text(CliRunner().invoke(cli.app, ["sets", "reaction-submit", str(path),
                                                  "--project", "Test", "--dry-run"]).stdout)
    assert "HCN: reactant, runs as opt-freq" in out and "TS guess: ts, runs as ts" in out


def test_the_reaction_set_example_submits_as_a_reaction_set(api_env):
    from pathlib import Path

    text = (Path(__file__).parents[2] / "examples" / "ts-hcn-isomerisation.toml").read_text(
        encoding="utf-8")
    assert _post(api_env, text).status_code == 201


def _paper(env, set_id) -> zipfile.ZipFile:
    r = env.client.get(f"/api/v1/sets/{set_id}/paper", headers=env.auth())
    assert r.status_code == 200, r.text
    return zipfile.ZipFile(io.BytesIO(r.content))


def test_a_reaction_sets_paper_download_holds_its_barriers(finished_set):
    env, set_id = finished_set
    z = _paper(env, set_id)
    lines = z.read("barriers.csv").decode().splitlines()
    assert ("quantity,forward_kj_mol,forward_from_reactant_complex_kj_mol,reverse_kj_mol,"
            "reaction_kj_mol") in lines
    assert "E,210.0091,,169.1255,40.8836" in lines
    assert ("# The IRC connects this transition state to the reactants and to the products."
            in lines)
    assert "barriers.csv: " in z.read("README.txt").decode()


def test_a_reaction_sets_methods_document_cites_the_sources_of_its_barriers_once(finished_set):
    env, set_id = finished_set
    text = _paper(env, set_id).read("METHODS.md").decode()
    assert "Barriers were computed from the" in text
    references = text.split("## References")[1]
    assert references.count("Gonzalez") == 1
    assert "The transition state was located with geomeTRIC" in text


def test_a_reaction_set_without_a_finished_transition_state_downloads_without_barriers(api_env):
    out = _post(api_env).json()
    api_env.tick()
    record = api_env.ctx.storage.job_set(out["set_id"])
    [reactant] = [m.job_id for m in record.reaction.members if m.role == "reactant"]
    api_env.executor.finish(reactant, minimum_result("HCN", -92.8013889099))
    api_env.tick()
    z = _paper(api_env, out["set_id"])
    assert "barriers.csv" not in z.namelist()
    assert "Barriers were computed" not in z.read("METHODS.md").decode()
