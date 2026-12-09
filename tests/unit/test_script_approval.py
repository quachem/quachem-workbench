"""Approval of script jobs: an agent's script waits while the approval of agent scripts is on,
only the researcher in the workbench window turns that approval off, and the administrator's
policy file can force it on. These tests submit through the job manager that the API's
context holds, which applies the script rules on every route; test_api_scripts.py checks the
same rules through POST /submissions and the re-run route."""

import sys
from pathlib import Path, PureWindowsPath

import pytest
from conftest import script_request

from qchem_workbench.jobs.approval import ApprovalLimits
from qchem_workbench.service.audit import read_changes
from qchem_workbench.service.policy import (
    STRICTEST,
    Policy,
    agent_approval_state,
    load_policy,
    policy_path,
)
from qchem_workbench.service.settings import Settings

AGENT = {"X-QCW-Actor": "claude-code"}
OFF = {"enabled": False}


def _submit_script(env, actor=None, route="cli", molecules=None):
    request = script_request(env.project_id, "run.py", "print(1)\n", actor=actor, route=route,
                             molecules=molecules)
    return env.ctx.manager.submit(request)


def _approval_setting(env) -> bool:
    return env.ctx.settings.load().agent_script_approval


# Submissions ---------------------------------------------------------------------------------

def test_a_script_from_an_agent_waits_for_approval_even_within_every_limit(api_env):
    [view] = _submit_script(api_env, actor="claude-code")
    assert view.status.approval == "pending"
    assert view.spec.submission_reasons == (
        "a script submitted by 'claude-code' always needs your approval",)
    assert view.spec.approval_skipped is None


def test_a_script_from_an_agent_in_a_browser_request_also_waits(api_env):
    [view] = _submit_script(api_env, actor="claude-code", route="interface")
    assert view.status.approval == "pending"


def test_a_script_from_the_command_line_without_a_label_starts_without_approval(api_env):
    [view] = _submit_script(api_env)
    assert (view.status.approval, view.spec.approval_skipped) == ("not_required", None)


def test_with_scripts_from_cli_on_every_command_line_script_waits(api_env):
    api_env.ctx.settings.update(approval=ApprovalLimits(scripts_from_cli=True))
    [view] = _submit_script(api_env)
    assert view.spec.submission_reasons == ("scripts from the command line always need approval",)


def test_an_agents_script_starts_without_approval_once_the_researcher_turns_it_off(api_env):
    assert api_env.browser().put("/api/v1/settings/agent-script-approval",
                                 json=OFF).status_code == 200
    [view] = _submit_script(api_env, actor="claude-code")
    assert (view.status.approval, view.spec.approval_skipped) == (
        "not_required", "agent_script_approval_off")
    api_env.tick()
    assert [job for job, _ in api_env.executor.submitted] == [view.spec.job_id]
    out = api_env.client.get(f"/api/v1/jobs/{view.spec.job_id}", headers=api_env.auth()).json()
    assert out["approval_skipped"] == "agent_script_approval_off"


def test_a_job_that_still_waits_for_another_reason_records_no_skipped_approval(api_env):
    api_env.ctx.settings.update(agent_script_approval=False,
                                approval=ApprovalLimits(scripts_from_cli=True))
    [view] = _submit_script(api_env, actor="claude-code")
    assert (view.status.approval, view.spec.approval_skipped) == ("pending", None)


# The setting ---------------------------------------------------------------------------------

def test_the_approval_of_agent_scripts_is_on_by_default(api_env):
    assert Settings().agent_script_approval is True
    out = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert out["scripts"] == {"script_jobs": "on", "agent_script_approval": "on",
                              "policy_problem": None}


def test_a_browser_request_with_an_actor_label_cannot_turn_the_approval_off(api_env):
    r = api_env.browser().put("/api/v1/settings/agent-script-approval", json=OFF, headers=AGENT)
    assert r.status_code == 403
    assert _approval_setting(api_env) is True


def test_the_token_cannot_turn_the_approval_off_with_or_without_a_label(api_env):
    for actor in (None, "claude-code"):
        r = api_env.client.put("/api/v1/settings/agent-script-approval", json=OFF,
                               headers=api_env.auth(actor))
        assert r.status_code == 403, actor
    assert _approval_setting(api_env) is True


def test_any_credential_can_turn_the_approval_back_on(api_env):
    api_env.ctx.settings.update(agent_script_approval=False)
    r = api_env.client.put("/api/v1/settings/agent-script-approval", json={"enabled": True},
                           headers=api_env.auth("claude-code"))
    assert (r.status_code, r.json()["agent_script_approval"]) == (200, "on")
    assert _approval_setting(api_env) is True


def test_turning_the_approval_off_is_recorded_in_the_change_log(api_env):
    api_env.browser().put("/api/v1/settings/agent-script-approval", json=OFF)
    [change] = [c for c in read_changes(api_env.ctx.home.changes)
                if c["kind"] == "agent-script-approval"]
    assert (change["route"], change["actor"], change["data"]) == (
        "interface", None, {"enabled": False})


# The policy file -----------------------------------------------------------------------------

def test_while_the_policy_forces_approval_the_setting_cannot_be_turned_off(api_env):
    api_env.ctx.policy = Policy(agent_script_approval=True)
    r = api_env.browser().put("/api/v1/settings/agent-script-approval", json=OFF)
    assert (r.status_code, r.json()["reason"]) == (409, "agent_script_approval_forced_by_policy")
    assert _approval_setting(api_env) is True


def test_while_the_policy_forces_approval_an_agents_script_waits_whatever_the_setting(api_env):
    api_env.ctx.settings.update(agent_script_approval=False)
    api_env.ctx.policy = Policy(agent_script_approval=True)
    [view] = _submit_script(api_env, actor="claude-code")
    assert (view.status.approval, view.spec.approval_skipped) == ("pending", None)
    out = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert out["scripts"]["agent_script_approval"] == "forced_by_policy"


def test_without_a_policy_file_nothing_is_restricted(tmp_path):
    assert load_policy(tmp_path / "none.json") == (Policy(), None)
    assert agent_approval_state(Settings(agent_script_approval=False), Policy()) == "off"


def test_a_policy_file_can_force_the_approval_of_agent_scripts(tmp_path):
    (tmp_path / "policy.json").write_text('{"agent_script_approval": true}', encoding="utf-8")
    policy, why = load_policy(tmp_path / "policy.json")
    assert (policy.agent_script_approval, why) == (True, None)
    assert agent_approval_state(Settings(agent_script_approval=False), policy) == (
        "forced_by_policy")


def test_a_policy_file_with_keys_from_a_newer_workbench_still_reads(tmp_path):
    (tmp_path / "policy.json").write_text('{"agent_script_approval": true, "later": 1}',
                                          encoding="utf-8")
    assert load_policy(tmp_path / "policy.json") == (Policy(agent_script_approval=True), None)


def test_an_unreadable_policy_file_forces_approval_and_says_why(tmp_path):
    for text in ("{not json", "[1]", '{"agent_script_approval": "maybe"}'):
        (tmp_path / "policy.json").write_text(text, encoding="utf-8")
        policy, why = load_policy(tmp_path / "policy.json")
        assert policy == STRICTEST and "policy.json" in why, text


def test_the_policy_path_on_each_platform():
    assert policy_path("darwin") == Path("/Library/Application Support/Quachem/policy.json")
    assert policy_path("linux") == Path("/etc/quachem/policy.json")
    assert policy_path("freebsd14") == Path("/etc/quachem/policy.json")


def test_the_windows_policy_path_comes_from_the_known_folder_and_ignores_the_environment(
        monkeypatch):
    from qchem_workbench.service import policy as policy_module

    monkeypatch.setenv("ProgramData", r"D:\Elsewhere")
    monkeypatch.setattr(policy_module, "known_program_data", lambda: r"E:\ProgramData")
    assert PureWindowsPath(policy_path("win32")) == PureWindowsPath(
        r"E:\ProgramData\Quachem\policy.json")


def test_the_windows_policy_path_falls_back_to_c_programdata_without_the_known_folder_api(
        monkeypatch):
    from qchem_workbench.service import policy as policy_module

    monkeypatch.setenv("ProgramData", r"D:\Elsewhere")
    monkeypatch.setattr(policy_module, "known_program_data", lambda: None)
    assert PureWindowsPath(policy_path("win32")) == PureWindowsPath(
        r"C:\ProgramData\Quachem\policy.json")


@pytest.mark.skipif(sys.platform != "win32", reason="the known-folder API is Windows only")
def test_the_known_folder_api_names_programdata_on_windows(monkeypatch):
    from qchem_workbench.service.policy import known_program_data

    monkeypatch.setenv("ProgramData", r"D:\Elsewhere")
    assert known_program_data().lower().endswith("programdata")


def test_the_service_reports_a_policy_file_it_could_not_use(api_env):
    api_env.ctx.policy, api_env.ctx.policy_problem = STRICTEST, "the policy file x is not JSON"
    out = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert out["scripts"] == {"script_jobs": "off_by_policy",
                              "agent_script_approval": "forced_by_policy",
                              "policy_problem": "the policy file x is not JSON"}


# Approving with "Don't ask again for scripts from my agents" ------------------------------------

STOP = {"stop_asking_for_agent_scripts": True}


def test_approving_with_stop_asking_approves_the_job_and_turns_the_approval_off(api_env):
    [view] = _submit_script(api_env, actor="claude-code")
    r = api_env.browser().post(f"/api/v1/approvals/{view.spec.job_id}/approve", json=STOP)
    assert (r.status_code, r.json()["approval"]) == (200, "approved")
    assert _approval_setting(api_env) is False
    [later] = _submit_script(api_env, actor="claude-code")
    assert later.spec.approval_skipped == "agent_script_approval_off"


def test_approving_a_submission_with_stop_asking_approves_it_and_turns_the_approval_off(
        api_env, water):
    views = _submit_script(api_env, actor="claude-code", molecules=[water, water])
    r = api_env.browser().post(
        f"/api/v1/approvals/submissions/{views[0].spec.submission_id}/approve", json=STOP)
    assert [j["approval"] for j in r.json()] == ["approved", "approved"]
    assert _approval_setting(api_env) is False


def test_approving_without_a_body_leaves_the_setting_on(api_env):
    [view] = _submit_script(api_env, actor="claude-code")
    assert api_env.browser().post(
        f"/api/v1/approvals/{view.spec.job_id}/approve").status_code == 200
    assert _approval_setting(api_env) is True


def test_a_labelled_approval_with_stop_asking_is_refused_and_approves_nothing(api_env):
    [view] = _submit_script(api_env, actor="claude-code")
    browser = api_env.browser()
    single = browser.post(f"/api/v1/approvals/{view.spec.job_id}/approve", json=STOP,
                          headers=AGENT)
    whole = browser.post(f"/api/v1/approvals/submissions/{view.spec.submission_id}/approve",
                         json=STOP, headers=AGENT)
    assert (single.status_code, whole.status_code) == (403, 403)
    assert api_env.ctx.manager.view(view.spec.job_id).status.approval == "pending"
    assert _approval_setting(api_env) is True


def test_an_approval_with_stop_asking_while_the_policy_forces_approval_is_refused(api_env):
    api_env.ctx.policy = Policy(agent_script_approval=True)
    [view] = _submit_script(api_env, actor="claude-code")
    r = api_env.browser().post(f"/api/v1/approvals/{view.spec.job_id}/approve", json=STOP)
    assert (r.status_code, r.json()["reason"]) == (409, "agent_script_approval_forced_by_policy")
    assert api_env.ctx.manager.view(view.spec.job_id).status.approval == "pending"
    assert _approval_setting(api_env) is True


def test_stop_asking_on_a_job_that_no_longer_waits_changes_nothing(api_env):
    [view] = _submit_script(api_env, actor="claude-code")
    browser = api_env.browser()
    browser.post(f"/api/v1/approvals/{view.spec.job_id}/approve")
    r = browser.post(f"/api/v1/approvals/{view.spec.job_id}/approve", json=STOP)
    assert r.status_code == 409
    assert _approval_setting(api_env) is True

