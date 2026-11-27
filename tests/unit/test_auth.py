import asyncio
import os
import re
import subprocess
import sys
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from qchem_workbench.api.security import (
    ACTOR_HEADER,
    SESSION_COOKIE,
    SESSION_KEY_HEADER,
    Caller,
    LocalOnlyMiddleware,
    browser_caller,
    caller,
)
from qchem_workbench.service.auth import (
    MAX_OUTSTANDING_CODES,
    Credentials,
    TooManyCodes,
    UnsafeTokenFile,
    check_windows_security,
    write_private_file,
)
from qchem_workbench.storage.private import AccessEntry, WindowsSecurity


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def sign_in(creds):
    """Redeem a fresh code the way the sign-in page does; returns the cookie and key header."""
    browser = creds.redeem_code(creds.issue_code())
    return {SESSION_COOKIE: browser.session}, {SESSION_KEY_HEADER: browser.key}


@pytest.fixture
def setup(tmp_path):
    clock = Clock()
    creds = Credentials(tmp_path / "token", clock=clock)
    app = FastAPI()
    app.add_middleware(LocalOnlyMiddleware, port=8765)
    app.state.ctx = type("Ctx", (), {"credentials": creds})()

    @app.get("/who")
    def who(c: Annotated[Caller, Depends(caller)]):
        return {"route": c.route, "actor": c.actor, "scope": c.scope}

    @app.post("/change")
    def change(c: Annotated[Caller, Depends(caller)]):
        return {"route": c.route}

    @app.post("/approve")
    def approve(c: Annotated[Caller, Depends(browser_caller)]):
        return {"route": c.route}

    return creds, clock, TestClient(app, base_url="http://127.0.0.1:8765")


def test_the_token_is_32_random_bytes_kept_in_the_token_file(tmp_path):
    creds = Credentials(tmp_path / "token")
    assert len(creds.token) >= 43
    assert (tmp_path / "token").read_text().strip() == creds.token
    assert Credentials(tmp_path / "token").token == creds.token


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_the_token_file_is_readable_by_its_owner_only(tmp_path):
    Credentials(tmp_path / "token")
    assert os.stat(tmp_path / "token").st_mode & 0o777 == 0o600


def test_a_request_with_the_token_is_a_command_line_caller_with_its_actor(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    ACTOR_HEADER: "claude-code"})
    assert r.json() == {"route": "cli", "actor": "claude-code", "scope": "cli"}


def test_a_request_without_a_credential_is_refused_with_401(setup):
    _, _, client = setup
    assert client.get("/who").status_code == 401


def test_a_wrong_token_is_refused_with_401(setup):
    _, _, client = setup
    assert client.get("/who", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_a_one_time_code_gives_a_browser_session_once(setup):
    creds, _, client = setup
    code = creds.issue_code()
    browser = creds.redeem_code(code)
    assert browser is not None and creds.redeem_code(code) is None
    client.cookies.set(SESSION_COOKIE, browser.session)
    r = client.get("/who", headers={SESSION_KEY_HEADER: browser.key})
    assert r.json() == {"route": "interface", "actor": None, "scope": "browser"}


def test_a_one_time_code_expires_after_60_seconds(setup):
    creds, clock, _ = setup
    code = creds.issue_code()
    clock.now += 61
    assert creds.redeem_code(code) is None


def test_a_browser_change_without_an_origin_header_is_refused(setup):
    creds, _, client = setup
    cookies, key = sign_in(creds)
    client.cookies.set(SESSION_COOKIE, cookies[SESSION_COOKIE])
    assert client.post("/change", headers=key).status_code == 403
    assert client.post("/change", headers={**key, "Origin": "http://127.0.0.1:8765"}
                       ).status_code == 200


def test_a_request_from_another_origin_is_refused(setup):
    creds, _, client = setup
    r = client.post("/change", headers={"Authorization": f"Bearer {creds.token}",
                                        "Origin": "https://example.org"})
    assert r.status_code == 403


def test_a_request_with_a_foreign_host_header_is_refused(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    "Host": "attacker.example:8765"})
    assert r.status_code == 400


def test_the_command_line_token_cannot_reach_a_browser_only_route(setup):
    creds, _, client = setup
    r = client.post("/approve", headers={"Authorization": f"Bearer {creds.token}"})
    assert r.status_code == 403
    assert "workbench window" in r.json()["detail"]


def test_an_actor_label_with_control_characters_is_refused(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    ACTOR_HEADER: "bad\x01label"})
    assert r.status_code == 400


@pytest.mark.skipif(sys.platform != "win32", reason="Windows access lists")
def test_the_token_file_grants_access_to_the_current_user_only(tmp_path):
    import subprocess

    Credentials(tmp_path / "token")
    shown = subprocess.run(["icacls", str(tmp_path / "token")], capture_output=True,
                           text=True, check=True).stdout
    entries = re.findall(r"(\S+):\(", shown)
    assert [e.split("\\")[-1].lower() for e in entries] == [os.environ["USERNAME"].lower()]


def test_an_actor_label_over_100_characters_is_refused_with_400(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    ACTOR_HEADER: "a" * 101})
    assert r.status_code == 400
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    ACTOR_HEADER: "a" * 100})
    assert r.status_code == 200


def test_a_post_with_origin_null_is_refused(setup):
    creds, _, client = setup
    r = client.post("/change", headers={"Authorization": f"Bearer {creds.token}",
                                        "Origin": "null"})
    assert r.status_code == 403


def test_a_post_marked_cross_site_by_the_browser_is_refused(setup):
    creds, _, client = setup
    r = client.post("/change", headers={"Authorization": f"Bearer {creds.token}",
                                        "Origin": "http://127.0.0.1:8765",
                                        "Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_a_request_to_another_port_of_this_machine_is_refused(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    "Host": "127.0.0.1:9999"})
    assert r.status_code == 400


def test_the_localhost_host_name_is_accepted_on_the_service_port(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    "Host": "localhost:8765"})
    assert r.status_code == 200


def _asgi(middleware, scope):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(middleware(scope, receive, send))
    return sent


def _middleware():
    reached = []

    async def inner(scope, receive, send):
        reached.append(scope["type"])

    return LocalOnlyMiddleware(inner, port=8765), reached


def test_a_request_without_a_host_header_is_refused_with_400():
    middleware, reached = _middleware()
    sent = _asgi(middleware, {"type": "http", "method": "GET", "headers": []})
    assert sent[0]["status"] == 400 and reached == []


def test_a_websocket_with_a_foreign_host_is_closed_before_it_is_accepted():
    middleware, reached = _middleware()
    sent = _asgi(middleware, {"type": "websocket",
                              "headers": [(b"host", b"attacker.example:8765")]})
    assert sent == [{"type": "websocket.close", "code": 1008}] and reached == []


def test_a_websocket_from_another_origin_is_closed_before_it_is_accepted():
    middleware, reached = _middleware()
    sent = _asgi(middleware, {"type": "websocket", "headers": [
        (b"host", b"127.0.0.1:8765"), (b"origin", b"https://example.org")]})
    assert sent == [{"type": "websocket.close", "code": 1008}] and reached == []


def test_a_websocket_from_the_service_origin_reaches_the_application():
    middleware, reached = _middleware()
    _asgi(middleware, {"type": "websocket", "headers": [
        (b"host", b"127.0.0.1:8765"), (b"origin", b"http://127.0.0.1:8765")]})
    assert reached == ["websocket"]


def test_the_token_wins_over_a_browser_cookie_that_is_also_sent(setup):
    creds, _, client = setup
    cookies, key = sign_in(creds)
    client.cookies.set(SESSION_COOKIE, cookies[SESSION_COOKIE])
    r = client.post("/change", headers={"Authorization": f"Bearer {creds.token}", **key})
    assert r.json() == {"route": "cli"}


def test_a_cookie_without_the_session_key_header_is_refused_with_401(setup):
    creds, _, client = setup
    cookies, _ = sign_in(creds)
    client.cookies.set(SESSION_COOKIE, cookies[SESSION_COOKIE])
    assert client.get("/who").status_code == 401


def test_a_cookie_with_a_wrong_session_key_is_refused_with_401(setup):
    creds, _, client = setup
    cookies, _ = sign_in(creds)
    client.cookies.set(SESSION_COOKIE, cookies[SESSION_COOKIE])
    assert client.get("/who", headers={SESSION_KEY_HEADER: "wrong"}).status_code == 401


def test_a_session_key_with_the_cookie_of_another_session_is_refused(setup):
    creds, _, client = setup
    cookies, _ = sign_in(creds)
    _, other_key = sign_in(creds)
    client.cookies.set(SESSION_COOKIE, cookies[SESSION_COOKIE])
    assert client.get("/who", headers=other_key).status_code == 401


def test_a_session_key_without_the_cookie_is_refused_with_401(setup):
    creds, _, client = setup
    _, key = sign_in(creds)
    assert client.get("/who", headers=key).status_code == 401


def test_a_browser_session_expires_after_7_days(setup):
    creds, clock, client = setup
    cookies, key = sign_in(creds)
    client.cookies.set(SESSION_COOKIE, cookies[SESSION_COOKIE])
    clock.now += 7 * 24 * 3600 - 1
    assert client.get("/who", headers=key).status_code == 200
    clock.now += 2
    assert client.get("/who", headers=key).status_code == 401


def test_signing_out_ends_the_session_at_once(setup):
    creds, _, _ = setup
    browser = creds.redeem_code(creds.issue_code())
    assert creds.revoke_session(browser.session) is True
    assert creds.check_session(browser.session, browser.key) is False
    assert creds.revoke_session(browser.session) is False


def test_the_session_key_is_32_random_bytes_and_differs_between_sessions(setup):
    creds, _, _ = setup
    first = creds.redeem_code(creds.issue_code())
    second = creds.redeem_code(creds.issue_code())
    assert len(first.key) >= 43 and first.key != second.key
    assert first.key != first.session


def test_no_more_than_16_one_time_codes_can_be_outstanding(setup):
    creds, _, _ = setup
    assert MAX_OUTSTANDING_CODES == 16
    for _ in range(16):
        creds.issue_code()
    with pytest.raises(TooManyCodes):
        creds.issue_code()


def test_expired_codes_do_not_count_against_the_cap(setup):
    creds, clock, _ = setup
    for _ in range(16):
        creds.issue_code()
    clock.now += 61
    assert creds.redeem_code(creds.issue_code()) is not None


def test_expired_sessions_are_removed_when_the_next_code_is_redeemed(setup):
    creds, clock, _ = setup
    creds.redeem_code(creds.issue_code())
    clock.now += 7 * 24 * 3600 + 1
    creds.redeem_code(creds.issue_code())
    assert len(creds._sessions) == 1


def test_a_token_file_that_is_a_symbolic_link_is_refused(tmp_path):
    real = tmp_path / "real"
    real.write_text("x" * 43 + "\n")
    try:
        os.symlink(real, tmp_path / "token")
    except (OSError, NotImplementedError):
        pytest.skip("this account cannot create symbolic links")
    with pytest.raises(UnsafeTokenFile, match="symbolic link"):
        Credentials(tmp_path / "token")


def test_a_token_path_that_reports_a_symbolic_link_is_refused_even_where_links_cannot_be_made(
        tmp_path, monkeypatch):
    path = tmp_path / "token"
    Credentials(path)
    monkeypatch.setattr(type(path), "is_symlink", lambda self: self.name == "token")
    with pytest.raises(UnsafeTokenFile, match="symbolic link"):
        Credentials(path)


def _loosen(path):
    if sys.platform == "win32":
        subprocess.run(["icacls", str(path), "/grant", "*S-1-1-0:R"], check=True,
                       capture_output=True)
    else:
        os.chmod(path, 0o644)


def test_an_existing_token_file_that_others_can_read_is_refused(tmp_path):
    path = tmp_path / "token"
    Credentials(path)
    _loosen(path)
    with pytest.raises(UnsafeTokenFile, match="Delete"):
        Credentials(path)


@pytest.mark.skipif(sys.platform != "win32", reason="POSIX files are 0600 under a private umask")
def test_an_existing_token_file_with_the_inherited_access_list_is_refused_on_windows(tmp_path):
    (tmp_path / "token").write_text("x" * 43 + "\n")
    with pytest.raises(UnsafeTokenFile):
        Credentials(tmp_path / "token")


def test_a_private_file_is_written_whole_and_leaves_no_temporary_file(tmp_path):
    write_private_file(tmp_path / "signin.html", "<p>one</p>")
    write_private_file(tmp_path / "signin.html", "<p>two</p>")
    assert (tmp_path / "signin.html").read_text() == "<p>two</p>"
    assert [p.name for p in tmp_path.iterdir()] == ["signin.html"]


def test_a_short_token_file_is_replaced_by_a_new_token(tmp_path):
    write_private_file(tmp_path / "token", "short\n")
    creds = Credentials(tmp_path / "token")
    assert len(creds.token) >= 43
    assert (tmp_path / "token").read_text().strip() == creds.token


USER = "S-1-5-21-1-2-3-1001"
ADMINISTRATORS = "S-1-5-32-544"
SYSTEM = "S-1-5-18"
ONLY_USER = (AccessEntry("allow", USER),)


def _check(owner, entries, *, default_owner=USER):
    check_windows_security(WindowsSecurity(owner, entries), user_sid=USER,
                           default_owner_sid=default_owner, path="token")


def test_a_file_owned_by_the_user_that_grants_only_the_user_is_accepted():
    _check(USER, ONLY_USER)


def test_a_file_owned_by_administrators_is_accepted_when_the_process_gives_new_files_that_owner():
    _check(ADMINISTRATORS, ONLY_USER, default_owner=ADMINISTRATORS)


def test_a_file_owned_by_the_user_is_accepted_in_an_elevated_process():
    _check(USER, ONLY_USER, default_owner=ADMINISTRATORS)


@pytest.mark.parametrize("owner, entries, default_owner, reason", [
    (ADMINISTRATORS, ONLY_USER, USER, "not owned by the current user"),
    ("S-1-5-21-1-2-3-1002", ONLY_USER, ADMINISTRATORS, "not owned by the current user"),
    (USER, None, USER, "no access list"),
    (USER, (), USER, "empty access list"),
    (USER, ONLY_USER + (AccessEntry("allow", SYSTEM),), USER, "more than the current user"),
    (USER, ONLY_USER + (AccessEntry("allow", ADMINISTRATORS),), ADMINISTRATORS,
     "more than the current user"),
    (USER, (AccessEntry("deny", USER),), USER, "more than the current user"),
    (USER, ONLY_USER + (AccessEntry("other", ""),), USER, "more than the current user"),
    (USER, (AccessEntry("allow", "S-1-1-0"),), USER, "more than the current user"),
], ids=["administrators-owner-on-a-normal-account", "other-users-owner-when-elevated",
        "null-dacl", "empty-dacl", "system-entry", "administrators-entry", "deny-entry",
        "object-entry", "everyone-entry"])
def test_a_file_with_another_owner_or_a_null_empty_or_wider_access_list_is_refused(
        owner, entries, default_owner, reason):
    with pytest.raises(UnsafeTokenFile, match=reason):
        _check(owner, entries, default_owner=default_owner)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows security descriptors")
def test_sddl_aliases_of_a_descriptor_are_read_back_as_numeric_sids():
    from qchem_workbench.storage.private import _sddl_security

    security = _sddl_security("O:BAD:P(A;;FA;;;SY)(D;;FA;;;S-1-5-21-1-2-3-1001)")
    assert security == WindowsSecurity("S-1-5-32-544", (
        AccessEntry("allow", "S-1-5-18"), AccessEntry("deny", "S-1-5-21-1-2-3-1001")))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows security descriptors")
def test_the_built_in_administrator_account_is_read_back_by_its_sid_not_its_alias():
    from qchem_workbench.storage.private import _current_sid, _sddl_security

    machine = _current_sid().rsplit("-", 1)[0]
    if not machine.startswith("S-1-5-21-"):
        pytest.skip("the current account is not a local or domain account")
    if _sddl_security(f"O:{machine}-500").owner != f"{machine}-500":
        pytest.skip("this account's domain is not the machine's, so LA names another SID")
    security = _sddl_security("O:LAD:P(A;;FA;;;LA)")
    assert security == WindowsSecurity(f"{machine}-500", (AccessEntry("allow", f"{machine}-500"),))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows security descriptors")
def test_a_null_access_list_is_read_back_as_none():
    from qchem_workbench.storage.private import _sddl_security

    assert _sddl_security("O:SYD:NO_ACCESS_CONTROL") == WindowsSecurity("S-1-5-18", None)


def test_the_token_is_read_from_the_handle_that_was_checked(tmp_path, monkeypatch):
    from qchem_workbench.storage import private as auth  # the private-file helpers

    path = tmp_path / "token"
    Credentials(path)
    opened, checked, read = [], [], []
    real_open, real_check, real_fdopen = os.open, auth._check_open_file, os.fdopen

    def recording_open(name, *args, **kwargs):
        fd = real_open(name, *args, **kwargs)
        if str(name) == str(path):
            opened.append(fd)
        return fd

    def recording_check(fd, where):
        checked.append(fd)
        return real_check(fd, where)

    def recording_fdopen(fd, *args, **kwargs):
        read.append(fd)
        return real_fdopen(fd, *args, **kwargs)

    monkeypatch.setattr(auth.os, "open", recording_open)
    monkeypatch.setattr(auth, "_check_open_file", recording_check)
    monkeypatch.setattr(auth.os, "fdopen", recording_fdopen)
    assert len(Credentials(path).token) >= 43
    assert len(opened) == 1 and checked == opened and read == opened
