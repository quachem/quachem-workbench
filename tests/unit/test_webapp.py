import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from qchem_workbench.api.webapp import EDITOR_CSP, INTERFACE_CSP, SKETCHER_CSP, router

STRICT_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                 "connect-src 'self'; img-src 'self' blob:; frame-src 'self'; base-uri 'none'; "
                 "form-action 'none'; frame-ancestors 'none'")


@pytest.fixture
def client(tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "assets").mkdir(parents=True)
    (bundle / "index.html").write_text("<!doctype html><title>qchem-workbench</title>")
    (bundle / "sketcher.html").write_text("<!doctype html><title>Sketcher</title>")
    (bundle / "editor.html").write_text("<!doctype html><title>3D editor</title>")
    (bundle / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    (bundle / "assets" / "main-abc.js").write_text("console.log(1)")
    (bundle / "assets" / "main-abc.css").write_text("body{margin:0}")
    (bundle / "third-party-licences.json").write_text("[]")
    (tmp_path / "secret.txt").write_text("not served")
    (bundle / "secret-in-bundle.txt").write_text("not served either")
    app = FastAPI()
    app.state.web_dir = bundle
    app.include_router(router)
    return TestClient(app)


def test_the_interface_page_carries_the_services_strict_policy(client):
    r = client.get("/")
    assert r.status_code == 200 and "qchem-workbench" in r.text
    assert r.headers["content-security-policy"] == INTERFACE_CSP == STRICT_POLICY
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"


def test_the_interface_policy_allows_fonts_from_the_service_only_and_the_sketcher_none():
    assert "font-src 'self'" in INTERFACE_CSP.split("; ")
    assert "font-src" not in SKETCHER_CSP


def test_a_font_in_the_bundle_is_served_as_font_woff2(client):
    (client.app.state.web_dir / "assets" / "InterVariable-abc.woff2").write_bytes(b"wOF2\x00\x01")
    r = client.get("/assets/InterVariable-abc.woff2")
    assert (r.status_code, r.headers["content-type"]) == (200, "font/woff2")
    assert r.content == b"wOF2\x00\x01"


def test_the_sketcher_page_carries_its_own_wider_policy_and_may_be_framed_by_the_interface(client):
    r = client.get("/sketcher.html")
    assert r.headers["content-security-policy"] == SKETCHER_CSP
    assert "frame-ancestors 'self'" in SKETCHER_CSP and "x-frame-options" not in r.headers


def test_the_editor_page_may_be_framed_only_by_the_workbench_itself(client):
    r = client.get("/editor.html")
    csp = r.headers["content-security-policy"]
    assert r.status_code == 200 and "3D editor" in r.text
    assert "frame-ancestors 'self'" in csp and "script-src 'self'" in csp and "unsafe" not in csp
    assert "x-frame-options" not in r.headers


def test_the_editor_policy_is_the_interface_policy_with_only_its_framing_changed():
    assert EDITOR_CSP == STRICT_POLICY.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
    assert "sandbox" not in EDITOR_CSP


def test_a_missing_sketcher_page_is_404_while_the_interface_is_built(client):
    (client.app.state.web_dir / "sketcher.html").unlink()
    assert client.get("/sketcher.html").status_code == 404


def test_bundle_files_are_served_with_their_content_types(client):
    js = client.get("/assets/main-abc.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript")
    assert js.headers["access-control-allow-origin"] == "*"
    assert js.headers["x-content-type-options"] == "nosniff"
    assert client.get("/assets/main-abc.css").headers["content-type"].startswith("text/css")
    assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg+xml")
    assert client.get("/third-party-licences.json").headers["content-type"].startswith(
        "application/json")


@pytest.mark.parametrize("path", [
    "/assets/..%2Fsecret.txt", "/assets/%2e%2e%2fsecret.txt", "/assets/..%5Csecret.txt",
    "/assets/../secret.txt", "/assets/../../secret.txt", "/assets/%2e%2e/secret.txt",
    "/assets//etc/passwd", "/assets/%2Fetc%2Fpasswd", "/assets/C:%5CWindows%5Cwin.ini",
    "/assets/C:/Windows/win.ini", "/assets/", "/assets/missing.js",
    "/secret.txt", "/secret-in-bundle.txt", "/..%2Fsecret.txt", "/index.html",
    "/assets/a%00b", "/assets/%00", "/assets/main-abc.js%00.txt", "/assets/a%0Ab", "/assets/a*b",
    "/assets/a%3Fb", "/assets/%EF%BF%BE", "/assets/con", "/assets/nul.js",
])
def test_nothing_outside_the_assets_folder_is_served(client, path):
    r = client.get(path)
    assert r.status_code in (404, 405) and "not served" not in r.text


def test_a_link_inside_the_assets_folder_to_a_file_outside_it_is_not_served(client, tmp_path):
    link = client.app.state.web_dir / "assets" / "link.txt"
    try:
        link.symlink_to(tmp_path / "secret.txt")
    except OSError:
        pytest.skip("this system does not allow symbolic links here")
    assert client.get("/assets/link.txt").status_code == 404


def test_the_old_approvals_page_opens_the_interfaces_approvals(client):
    r = client.get("/approvals", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/#/approvals")


def test_a_missing_bundle_says_how_to_build_it(monkeypatch):
    import qchem_workbench.api.webapp as webapp

    monkeypatch.setattr(webapp, "web_dir", lambda: None)
    app = FastAPI()
    app.include_router(router)
    r = TestClient(app).get("/")
    assert r.status_code == 503 and "npm run build" in r.text
    assert r.headers["content-security-policy"] == STRICT_POLICY


def test_the_packaged_bundle_folder_is_found_before_a_source_checkout(tmp_path, monkeypatch):
    import qchem_workbench.api.webapp as webapp

    monkeypatch.delenv("QCW_WEB_DIR", raising=False)
    folder = tmp_path / "web"
    folder.mkdir()
    (folder / "index.html").write_text("x")
    monkeypatch.setattr(webapp, "_packaged_folder", lambda: folder)
    assert webapp.web_dir() == folder


def test_the_real_service_serves_the_interface_and_signs_in_to_it(api_env, tmp_path):
    bundle = tmp_path / "real-bundle"
    bundle.mkdir()
    (bundle / "index.html").write_text("<!doctype html><title>qchem-workbench</title>")
    api_env.client.app.state.web_dir = bundle
    assert api_env.client.get("/").status_code == 200
    code = api_env.ctx.credentials.issue_code()
    page = api_env.client.get("/auth/browser", params={"code": code}).text
    assert '<meta name="qcw-next" content="/">' in page


def test_the_sketcher_policy_sandboxes_the_page_so_that_its_origin_is_opaque_even_at_top_level():
    directives = [d.strip() for d in SKETCHER_CSP.split(";")]
    assert directives[0] == "sandbox allow-scripts"
    assert "allow-same-origin" not in SKETCHER_CSP and "allow-top-navigation" not in SKETCHER_CSP
    assert "frame-ancestors 'self'" in directives


def test_the_interface_policy_allows_only_its_own_frames_and_no_base_or_form_target():
    for directive in ("frame-src 'self'", "base-uri 'none'", "form-action 'none'",
                      "frame-ancestors 'none'", "default-src 'none'"):
        assert directive in INTERFACE_CSP.split("; ")
    assert "unsafe" not in INTERFACE_CSP


SKETCHER_POLICY = ("sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-eval'; "
                   "style-src 'self' 'unsafe-inline'; img-src data:; worker-src blob:; "
                   "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")


def test_the_sketcher_policy_allows_only_what_the_real_ketcher_needed():
    assert SKETCHER_CSP == SKETCHER_POLICY
    for refused in ("wasm-unsafe-eval", "connect-src", "font-src", "allow-same-origin",
                    "allow-forms",
                    "allow-popups", "allow-top-navigation", "allow-modals", "http:", "https:", "*"):
        assert refused not in SKETCHER_CSP


def test_only_bundle_files_under_assets_carry_the_open_cors_header(api_env, tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "assets").mkdir(parents=True)
    for name, text in (("index.html", "<title>i</title>"), ("sketcher.html", "<title>s</title>"),
                       ("editor.html", "<title>e</title>"),
                       ("favicon.svg", "<svg xmlns='http://www.w3.org/2000/svg'/>"),
                       ("third-party-licences.json", "[]"), ("assets/app.js", "1")):
        (bundle / name).write_text(text)
    api_env.client.app.state.web_dir = bundle
    headers = {"Origin": "null"}
    asset = api_env.client.get("/assets/app.js", headers=headers)
    assert asset.headers["access-control-allow-origin"] == "*"
    for path in ("/", "/sketcher.html", "/editor.html", "/favicon.svg",
                 "/third-party-licences.json", "/approvals",
                 "/static/signin.js", "/static/signin.css", "/auth/browser", "/api/v1/health",
                 "/api/v1/methods", "/api/v1/projects", "/api/v1/settings",
                 "/api/v1/projects/" + api_env.project_id + "/archive"):
        r = api_env.client.get(path, headers={**headers, **api_env.auth()})
        assert "access-control-allow-origin" not in r.headers, path
    preflight = api_env.client.options("/api/v1/projects", headers={
        "Origin": "null", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in preflight.headers
