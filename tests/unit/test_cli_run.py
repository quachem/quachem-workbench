import json
from pathlib import Path

import jsonschema
from typer.testing import CliRunner

from qchem_workbench.cli import common, job_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import ServiceUnavailable
from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.jobs.approval import ApprovalLimits

EXAMPLE = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"
SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
runner = CliRunner()


def _run(tmp_path, *extra):
    return runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path / "results"),
                                   *extra])


def test_run_submits_through_the_service_waits_and_exits_0(cli_env, tmp_path):
    result = _run(tmp_path, "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["schema"] == "qcw.run.v1"
    [job] = document["jobs"]
    assert (job["molecule"], job["status"], job["phase"]) == ("water", "completed", "gas")
    assert job["energy_hartree"] == -76.41888582246563 and job["methods_paragraph"]
    assert (Path(job["directory"]) / "bundle.json").is_file()
    projects = cli_env.client.get("/api/v1/projects", headers=cli_env.auth()).json()
    assert (tmp_path / "results").resolve() in [Path(p["path"]) for p in projects]


def test_run_output_validates_against_its_published_schema(cli_env, tmp_path):
    schema = json.loads((SCHEMAS / "qcw.run.v1.json").read_text(encoding="utf-8"))
    jsonschema.validate(json.loads(_run(tmp_path, "--json").stdout), schema)


def test_a_failed_calculation_exits_3_with_its_reason(cli_env, tmp_path, completed_result):
    from qchem_workbench.core.result import Failure

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="SCF did not converge.")})
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(job_id, failed)
    result = _run(tmp_path, "--json")
    [job] = json.loads(result.stdout)["jobs"]
    assert result.exit_code == 3
    assert (job["status"], job["failure"]["reason"]) == ("failed", "scf_not_converged")


def test_an_engine_that_stopped_without_a_result_is_reported_as_engine_crashed(cli_env,
                                                                              tmp_path):
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(
        job_id, None, ExecutionState.FAILED)
    result = _run(tmp_path, "--json")
    [job] = json.loads(result.stdout)["jobs"]
    assert result.exit_code == 3 and job["failure"]["reason"] == "engine_crashed"


def test_run_records_the_actor_label_from_qcw_actor(cli_env, tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "claude-code")
    [job] = json.loads(_run(tmp_path, "--json").stdout)["jobs"]
    assert cli_env.ctx.storage.spec(job["job_id"]).actor == "claude-code"


def _run_actor(cli_env, args) -> str | None:
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    [job] = json.loads(result.stdout)["jobs"]
    return cli_env.ctx.storage.spec(job["job_id"]).actor


def test_run_records_the_actor_label_given_before_the_command(cli_env, tmp_path):
    args = ["--actor", "claude-code", "run", str(EXAMPLE), "--out", str(tmp_path / "r"), "--json"]
    assert _run_actor(cli_env, args) == "claude-code"


def test_run_records_the_actor_label_given_after_the_command(cli_env, tmp_path):
    args = ["run", str(EXAMPLE), "--out", str(tmp_path / "r"), "--json", "--actor", "claude-code"]
    assert _run_actor(cli_env, args) == "claude-code"


def test_an_actor_after_the_command_wins_over_one_before_it(cli_env, tmp_path):
    args = ["--actor", "outer", "run", str(EXAMPLE), "--out", str(tmp_path / "r"), "--json",
            "--actor", "inner"]
    assert _run_actor(cli_env, args) == "inner"


def test_an_actor_before_the_command_wins_over_qcw_actor(cli_env, tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "from-env")
    args = ["--actor", "typed", "run", str(EXAMPLE), "--out", str(tmp_path / "r"), "--json"]
    assert _run_actor(cli_env, args) == "typed"


def test_an_actor_after_the_command_wins_over_qcw_actor(cli_env, tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "from-env")
    args = ["run", str(EXAMPLE), "--out", str(tmp_path / "r"), "--json", "--actor", "typed"]
    assert _run_actor(cli_env, args) == "typed"


def test_run_without_a_label_records_no_actor(cli_env, tmp_path):
    args = ["run", str(EXAMPLE), "--out", str(tmp_path / "r"), "--json"]
    assert _run_actor(cli_env, args) is None


def test_an_actor_before_the_command_reaches_only_that_command(cli_env, tmp_path):
    first = ["--actor", "claude-code", "run", str(EXAMPLE), "--out", str(tmp_path / "a"),
             "--json"]
    second = ["run", str(EXAMPLE), "--out", str(tmp_path / "b"), "--json"]
    assert (_run_actor(cli_env, first), _run_actor(cli_env, second)) == ("claude-code", None)


def test_run_above_the_approval_limits_with_wait_for_approval_waits_and_times_out_with_exit_6(
        cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = _run(tmp_path, "--timeout", "0.3", "--wait-for-approval", "--json")
    assert result.exit_code == 6
    assert "wait for the researcher's approval" in result.stderr
    document = json.loads(result.stdout)
    assert document["jobs"][0]["status"] == "awaiting_approval"
    assert document["error"]["code"] == 6


def test_run_above_the_approval_limits_with_no_approval_wait_cancels_the_jobs_and_exits_2(
        cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = _run(tmp_path, "--no-approval-wait", "--json")
    error = json.loads(result.stdout)
    assert result.exit_code == 2 and "above the limit of 2 atoms" in error["error"]
    jobs = cli_env.client.get("/api/v1/jobs", headers=cli_env.auth()).json()["items"]
    assert [j["state"] for j in jobs] == ["cancelled"]


def test_run_with_no_approval_wait_cancels_only_the_job_that_waits_and_runs_the_other(
        cli_env, tmp_path):
    from helpers import small_and_large_input

    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = runner.invoke(cli.app, ["run", str(small_and_large_input(tmp_path)), "--out",
                                     str(tmp_path / "results"), "--no-approval-wait", "--json"])
    document = json.loads(result.stdout)
    assert result.exit_code == 2
    assert [(j["molecule"], j["status"]) for j in document["jobs"]] == [
        ("hydrogen", "completed"), ("water", "cancelled")]
    assert document["error"]["error"] == (
        "1 of the 2 jobs (water) needs the researcher's approval (a molecule with 3 atoms is "
        "above the limit of 2 atoms) and was cancelled because of --no-approval-wait.")


def test_run_with_no_approval_wait_leaves_a_job_approved_after_the_submission_running(
        cli_env, tmp_path, monkeypatch):
    from qchem_workbench.cli.client import ServiceClient

    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    post = ServiceClient.post

    def approve_first(self, path, body=None):
        answer = post(self, path, body)
        if path == "/submissions":  # the researcher approves before qcw cancels
            cli_env.ctx.manager.approve(answer["jobs"][0]["job_id"], route="interface")
        return answer

    monkeypatch.setattr(ServiceClient, "post", approve_first)
    result = _run(tmp_path, "--no-approval-wait", "--json")
    assert result.exit_code == 0, result.output
    [job] = json.loads(result.stdout)["jobs"]
    assert job["status"] == "completed"


def test_run_with_an_unreachable_engine_cancels_its_jobs_and_exits_4(cli_env, tmp_path,
                                                                     monkeypatch):
    monkeypatch.setattr(job_cmds, "UNAVAILABLE_GRACE", 0.0)
    cli_env.executor.reachable = False
    result = _run(tmp_path, "--json")
    assert result.exit_code == 4
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and "Docker Desktop is not running" in error["error"]
    jobs = cli_env.client.get("/api/v1/jobs", headers=cli_env.auth()).json()["items"]
    assert [j["state"] for j in jobs] == ["cancelled"]


def test_run_with_the_service_unavailable_exits_5(monkeypatch, tmp_path):
    def unavailable(actor, autostart=True, demo=False):
        raise ServiceUnavailable("the workbench service did not start within 30 s")
    monkeypatch.setattr(common, "CLIENT_FACTORY", unavailable)
    result = _run(tmp_path, "--json")
    assert result.exit_code == 5 and json.loads(result.stdout)["code"] == 5


def test_run_text_output_prints_the_energy_and_the_gas_phase_note(cli_env, tmp_path):
    result = _run(tmp_path)
    assert result.exit_code == 0
    assert "completed: E = -76.4188858225 hartree" in result.stdout
    assert "All results are gas-phase values." in result.stdout


def test_run_above_the_approval_limits_in_json_mode_exits_9_and_leaves_the_job_queued(
        cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = _run(tmp_path, "--json")
    document = json.loads(result.stdout)
    [job] = document["jobs"]
    assert (result.exit_code, job["status"]) == (9, "awaiting_approval")
    assert (document["error"]["code"], document["error"]["reason"]) == (9, "awaiting_approval")
    approval = document["approval"]
    assert approval["job_ids"] == [job["job_id"]]
    assert approval["reasons"] == ["a molecule with 3 atoms is above the limit of 2 atoms"]
    assert approval["agent_script_approval"] == "on"
    assert approval["check"][0] == f"qcw jobs show {job['job_id']} --json"
    assert "approve it there; the command line cannot approve jobs" in approval["message"]
    assert cli_env.ctx.storage.status(job["job_id"]).state == "queued"
    schema = json.loads((SCHEMAS / "qcw.run.v1.json").read_text(encoding="utf-8"))
    jsonschema.validate(document, schema)


def test_run_in_text_mode_at_no_console_also_stops_with_exit_9_and_says_how_to_check(
        cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = _run(tmp_path)
    assert result.exit_code == 9
    assert "Check with qcw jobs show" in result.stderr


def test_run_refuses_both_no_approval_wait_and_wait_for_approval_with_exit_2(cli_env, tmp_path):
    result = _run(tmp_path, "--no-approval-wait", "--wait-for-approval", "--json")
    assert result.exit_code == 2
    assert "not both" in json.loads(result.stdout)["error"]


def test_jobs_wait_in_json_mode_exits_9_while_the_job_waits_for_approval(cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    [job] = json.loads(_run(tmp_path, "--json").stdout)["jobs"]
    result = runner.invoke(cli.app, ["jobs", "wait", job["job_id"], "--json"])
    document = json.loads(result.stdout)
    assert (result.exit_code, document["timed_out"]) == (9, False)
    assert document["approval"]["job_ids"] == [job["job_id"]]
    schema = json.loads((SCHEMAS / "qcw.wait.v1.json").read_text(encoding="utf-8"))
    jsonschema.validate(document, schema)


def test_jobs_wait_with_wait_for_approval_keeps_waiting_until_its_timeout(cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    [job] = json.loads(_run(tmp_path, "--json").stdout)["jobs"]
    result = runner.invoke(cli.app, ["jobs", "wait", job["job_id"], "--wait-for-approval",
                                     "--timeout", "0.3", "--json"])
    assert (result.exit_code, json.loads(result.stdout)["timed_out"]) == (6, True)
