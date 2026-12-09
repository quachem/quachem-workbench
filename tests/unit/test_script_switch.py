"""Switching script jobs off: in Settings by any credential, on again only in the workbench
window, and off on this computer by the administrator's policy file. POST /submissions takes
scripts from Task 14 of the script jobs plan, so these tests submit through the job manager
that the API's context holds."""

import pytest
from conftest import script_request

from qchem_workbench.jobs.manager import StateConflict
from qchem_workbench.service.audit import read_changes
from qchem_workbench.service.policy import Policy, load_policy, script_jobs_state
from qchem_workbench.service.settings import Settings

ON, OFF = {"enabled": True}, {"enabled": False}


def _submit_script(env, actor=None):
    return env.ctx.manager.submit(script_request(env.project_id, "run.py", "print(1)\n",
                                                 actor=actor))


def _state(env) -> str:
    return env.client.get("/api/v1/service", headers=env.auth()).json()["scripts"]["script_jobs"]


# The state -----------------------------------------------------------------------------------

def test_without_a_policy_file_script_jobs_follow_the_researchers_setting(tmp_path):
    assert load_policy(tmp_path / "none.json") == (Policy(script_jobs=True), None)
    assert script_jobs_state(Settings(), Policy()) == "on"
    assert script_jobs_state(Settings(script_jobs=False), Policy()) == "off"


def test_a_policy_file_can_switch_script_jobs_off(tmp_path):
    (tmp_path / "policy.json").write_text('{"script_jobs": false}', encoding="utf-8")
    policy, _ = load_policy(tmp_path / "policy.json")
    assert script_jobs_state(Settings(), policy) == "off_by_policy"


def test_an_unreadable_policy_file_switches_script_jobs_off_and_says_why(tmp_path):
    (tmp_path / "policy.json").write_text("{not json", encoding="utf-8")
    policy, why = load_policy(tmp_path / "policy.json")
    assert policy.script_jobs is False and "policy.json" in why


# The route -----------------------------------------------------------------------------------

def test_any_credential_can_switch_script_jobs_off_but_only_the_window_can_switch_them_on(
        api_env):
    client, browser = api_env.client, api_env.browser()
    path = "/api/v1/settings/script-jobs"
    assert client.put(path, json=OFF, headers=api_env.auth("claude-code")).status_code == 200
    assert client.put(path, json=ON, headers=api_env.auth()).status_code == 403
    assert _state(api_env) == "off"
    r = browser.put(path, json=ON)
    assert (r.status_code, r.json()["script_jobs"]) == (200, "on")


def test_while_the_policy_switches_them_off_the_window_cannot_switch_script_jobs_on(api_env):
    api_env.ctx.policy = Policy(script_jobs=False)
    r = api_env.browser().put("/api/v1/settings/script-jobs", json=ON)
    assert (r.status_code, r.json()["reason"]) == (409, "script_jobs_off_by_policy")
    assert _state(api_env) == "off_by_policy"


def test_each_switch_is_recorded_in_the_change_log(api_env):
    api_env.client.put("/api/v1/settings/script-jobs", json=OFF, headers=api_env.auth("bot"))
    api_env.browser().put("/api/v1/settings/script-jobs", json=ON)
    changes = [(c["route"], c["actor"], c["data"]) for c in read_changes(api_env.ctx.home.changes)
               if c["kind"] == "script-jobs"]
    assert changes == [("cli", "bot", {"enabled": False}), ("interface", None, {"enabled": True})]


# Submissions and the scheduler ---------------------------------------------------------------

def test_a_script_submission_while_switched_off_is_refused(api_env):
    api_env.ctx.settings.update(script_jobs=False)
    with pytest.raises(StateConflict, match="switched off in Settings") as caught:
        _submit_script(api_env)
    assert caught.value.reason == "script_jobs_off"
    assert api_env.ctx.storage.job_count() == 0


def test_a_script_submission_while_the_policy_switches_them_off_names_the_administrator(
        api_env):
    api_env.ctx.policy = Policy(script_jobs=False)
    with pytest.raises(StateConflict, match="by its administrator"):
        _submit_script(api_env)


def test_a_calculation_is_accepted_while_script_jobs_are_switched_off(api_env):
    api_env.ctx.settings.update(script_jobs=False)
    assert api_env.submit(1)["jobs"][0]["state"] == "queued"


def test_a_queued_script_job_waits_while_script_jobs_are_switched_off(api_env):
    [view] = _submit_script(api_env)
    api_env.ctx.settings.update(script_jobs=False)
    api_env.tick()
    holds = api_env.ctx.manager.view(view.spec.job_id).holds
    assert [(h.code, h.message) for h in holds] == [
        ("script_jobs_off", "Script jobs are switched off in Settings")]
    assert api_env.executor.submitted == []
    api_env.ctx.settings.update(script_jobs=True)
    api_env.tick()
    assert [job for job, _ in api_env.executor.submitted] == [view.spec.job_id]


def test_a_running_script_job_continues_when_script_jobs_are_switched_off(api_env):
    [view] = _submit_script(api_env)
    api_env.tick()
    api_env.ctx.settings.update(script_jobs=False)
    api_env.tick()
    assert api_env.ctx.manager.view(view.spec.job_id).status.state == "running"


def test_rules_that_cannot_be_read_hold_queued_script_jobs(api_env):
    [view] = _submit_script(api_env)

    def broken():
        raise OSError("settings.json cannot be read")

    api_env.ctx.manager.script_rules = broken
    api_env.tick()
    assert [h.code for h in api_env.ctx.manager.view(view.spec.job_id).holds] == [
        "script_jobs_off"]
    assert api_env.executor.submitted == []
