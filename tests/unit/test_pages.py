import os

from qchem_workbench.jobs.approval import ApprovalLimits
from qchem_workbench.service.auth import check_private_file


def _held(api_env, n=2):
    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    return [j["job_id"] for j in api_env.submit(n)["jobs"]]


def test_the_command_line_can_list_but_not_approve_jobs_that_wait_for_approval(api_env):
    ids = _held(api_env)
    listed = api_env.client.get("/api/v1/approvals", headers=api_env.auth()).json()
    assert [j["job_id"] for j in listed] == ids  # submitted together: in submission order
    r = api_env.client.post(f"/api/v1/approvals/{ids[0]}/approve", headers=api_env.auth())
    assert r.status_code == 403


def test_a_browser_session_approves_a_job_and_the_next_pass_starts_it(api_env):
    ids = _held(api_env)
    r = api_env.browser().post(f"/api/v1/approvals/{ids[0]}/approve")
    assert r.json()["approval"] == "approved" and r.json()["route"] == "cli"
    api_env.tick()
    assert api_env.ctx.manager.view(ids[0]).status.state == "submitted"
    assert api_env.ctx.manager.view(ids[1]).status.state == "queued"


def test_a_browser_rejection_cancels_the_job(api_env):
    ids = _held(api_env)
    r = api_env.browser().post(f"/api/v1/approvals/{ids[1]}/reject")
    assert (r.json()["state"], r.json()["approval"]) == ("cancelled", "rejected")


def test_only_the_browser_can_change_the_approval_limits(api_env):
    body = {"max_jobs_per_submission": 5, "max_atoms": 80, "targets_requiring_approval": []}
    assert api_env.client.put("/api/v1/settings/approval", json=body,
                              headers=api_env.auth()).status_code == 403
    r = api_env.browser().put("/api/v1/settings/approval", json=body)
    assert r.json()["approval"]["max_atoms"] == 80


def test_signing_in_with_a_one_time_code_sets_a_strict_http_only_cookie(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code, "next": "/#/approvals"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "qcw_session=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert '<meta name="qcw-next" content="/#/approvals">' in r.text


def test_the_sign_in_page_hands_the_session_key_to_a_script_served_by_the_service(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code})
    key = r.text.split('name="qcw-session-key" content="')[1].split('"')[0]
    assert len(key) >= 43 and "<script>" not in r.text
    assert '<script src="/static/signin.js"></script>' in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    cookie = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    assert api_env.ctx.credentials.check_session(cookie, key)


def test_a_used_sign_in_code_is_refused(api_env):
    code = api_env.ctx.credentials.issue_code()
    api_env.client.get("/auth/browser", params={"code": code})
    r = api_env.client.get("/auth/browser", params={"code": code})
    assert r.status_code == 401 and "qcw open" in r.text and "set-cookie" not in r.headers


def test_the_sign_in_never_sends_the_browser_to_another_site(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code, "next": "//evil.example/"})
    assert '<meta name="qcw-next" content="/">' in r.text


def test_redeeming_a_code_deletes_its_sign_in_file(api_env):
    path = api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth()).json()["path"]
    page = open(path, encoding="utf-8").read()
    code = page.split("code=")[1].split("&")[0]
    api_env.client.get("/auth/browser", params={"code": code})
    assert not os.path.exists(path)


def test_the_sign_in_file_redirects_to_the_service_and_is_readable_by_the_user_only(api_env):
    path = api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth()).json()["path"]
    page = open(path, encoding="utf-8").read()
    assert "http://127.0.0.1:8765/auth/browser?code=" in page
    check_private_file(path)


def test_signing_in_without_a_page_lands_on_the_interface(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code})
    assert '<meta name="qcw-next" content="/">' in r.text


def test_the_sign_in_script_is_served_and_builds_nothing_from_html(api_env):
    script = api_env.client.get("/static/signin.js").text
    assert "innerHTML" not in script and "outerHTML" not in script
    assert "location.replace(next)" in script


def test_the_sign_in_page_loads_its_own_stylesheet_and_no_inline_style_or_script(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code})
    assert '<link rel="stylesheet" href="/static/signin.css">' in r.text
    assert "<style" not in r.text and "<script>" not in r.text
    assert api_env.client.get("/static/signin.css").headers["content-type"].startswith("text/css")


def test_the_removed_approvals_scripts_are_gone(api_env):
    assert api_env.client.get("/static/approvals.js").status_code == 404
    assert api_env.client.get("/static/approvals.css").status_code == 404


def test_an_unknown_static_file_is_404(api_env):
    assert api_env.client.get("/static/../pages.py").status_code == 404
    assert api_env.client.get("/static/other.js").status_code == 404


def test_approving_a_job_that_is_no_longer_queued_is_a_conflict_with_a_clear_message(api_env):
    ids = _held(api_env)
    browser = api_env.browser()
    assert browser.post(f"/api/v1/approvals/{ids[1]}/reject").status_code == 200
    r = browser.post(f"/api/v1/approvals/{ids[1]}/approve")
    assert r.status_code == 409 and ids[1] in r.json()["detail"]


def test_a_rejected_job_no_longer_appears_in_the_approvals_list(api_env):
    ids = _held(api_env)
    api_env.browser().post(f"/api/v1/approvals/{ids[0]}/reject")
    listed = api_env.client.get("/api/v1/approvals", headers=api_env.auth()).json()
    assert [j["job_id"] for j in listed] == [ids[1]]


def test_a_request_with_an_actor_label_cannot_get_a_browser_sign_in_code(api_env):
    r = api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth("agent"))
    assert r.status_code == 403 and "actor label" in r.json()["detail"]
    assert api_env.ctx.credentials.outstanding_codes() == 0


def test_a_browser_session_from_a_labelled_requests_code_cannot_turn_off_agent_script_approval(
        api_env):
    from conftest import script_request

    [view] = api_env.ctx.manager.submit(script_request(
        api_env.project_id, "run.py", "print(1)\n", actor="agent"))
    browser = api_env.browser(issued_by_actor="agent")
    stop = {"stop_asking_for_agent_scripts": True}
    assert browser.put("/api/v1/settings/agent-script-approval",
                       json={"enabled": False}).status_code == 403
    assert browser.post(f"/api/v1/approvals/{view.spec.job_id}/approve",
                        json=stop).status_code == 403
    assert api_env.ctx.settings.load().agent_script_approval is True
    assert api_env.ctx.manager.view(view.spec.job_id).status.approval == "pending"


def test_a_session_signed_in_from_a_tainted_session_inherits_its_actor_label(api_env):
    tainted = api_env.browser(issued_by_actor="agent")
    path = tainted.post("/api/v1/auth/browser-code").json()["path"]
    code = open(path, encoding="utf-8").read().split("code=")[1].split("&")[0]
    session = api_env.ctx.credentials.redeem_code(code)
    grant = api_env.ctx.credentials.check_session_grant(session.session, session.key)
    assert grant is not None and grant.issued_by_actor == "agent"
