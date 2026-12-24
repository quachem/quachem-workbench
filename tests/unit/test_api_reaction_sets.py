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
