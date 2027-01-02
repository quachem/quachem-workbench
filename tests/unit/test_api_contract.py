"""The HTTP API's contract: the published OpenAPI document, the declared routes and errors, the
request limits, and the models against literal example documents. Behaviour tests that need the
job manager are in tests/unit/test_api.py (Plan 2b Task 6)."""

import asyncio
import json
import re
from pathlib import Path

import pytest
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from helpers import script_result
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from qchem_workbench import __version__
from qchem_workbench.api import models
from qchem_workbench.api.app import create_app
from qchem_workbench.api.openapi import REGENERATE, render

OPENAPI = Path(__file__).parents[2] / "docs" / "api" / "openapi.json"
ERROR_REF = {"$ref": "#/components/schemas/ErrorOut"}
CREDENTIALS = [{"token": []}, {"browserSession": []}]
BROWSER_SESSION = [{"browserSession": []}]
DOWNLOAD_ROUTE = "GET /api/v1/downloads/archive"
BROWSER_ONLY = {"POST /api/v1/approvals/{job_id}/approve",
                "POST /api/v1/approvals/submissions/{submission_id}/approve",
                "POST /api/v1/approvals/{job_id}/reject", "PUT /api/v1/settings/approval",
                # Spec section 4: login prompts appear only in the workbench window, and
                # trusting or removing a host key is the researcher's decision.
                "GET /api/v1/auth/prompts", "POST /api/v1/auth/prompts/{prompt_id}/answer",
                "POST /api/v1/auth/prompts/{prompt_id}/cancel",
                "DELETE /api/v1/targets/{name}/host-key",
                "PUT /api/v1/service/start-mode"}


@pytest.fixture(scope="module")
def document():
    return create_app(None).openapi()


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(None), base_url="http://127.0.0.1:8765")


def _operations(document):
    return {f"{method.upper()} {path}": op
            for path, item in document["paths"].items() for method, op in item.items()}


def _validator(document, name):
    return Draft202012Validator({"$ref": f"#/components/schemas/{name}",
                                 "components": document["components"]})


# The published document -----------------------------------------------------------------------

def test_the_published_openapi_document_equals_the_one_the_models_give():
    published = OPENAPI.read_text(encoding="utf-8")
    assert published == render(), (
        f"docs/api/openapi.json differs from the API models; regenerate it with: {REGENERATE}")


def test_the_document_is_openapi_3_1_for_this_workbench_version(document):
    assert document["openapi"] == "3.1.0"
    assert document["info"]["version"] == __version__


# Routes, errors and credentials -----------------------------------------------------------------

# Every route may answer 413: the service refuses a large body before it routes the request.
# 422 only where there is input that can be refused: a query parameter, a body, or a handler
# that checks its input. NO_INPUT routes have none.
NO_INPUT = {400, 401, 413, 500, 503}
BASE = NO_INPUT | {422}
CHANGE = BASE | {403}
NO_INPUT_CHANGE = NO_INPUT | {403}
WITH_BODY = CHANGE

ROUTES = {
    "GET /api/v1/health": {400, 413, 422},
    "GET /api/v1/service": NO_INPUT,
    "POST /api/v1/service/stop": NO_INPUT_CHANGE,
    "POST /api/v1/auth/browser-code": CHANGE | {409, 507},
    "GET /api/v1/projects": NO_INPUT,
    "POST /api/v1/projects": WITH_BODY | {409, 507},
    "POST /api/v1/projects/register": WITH_BODY | {404, 409, 507},
    "GET /api/v1/projects/{project}": NO_INPUT | {404},
    "PATCH /api/v1/projects/{project}": WITH_BODY | {404, 409, 507},
    "POST /api/v1/submissions": WITH_BODY | {404, 409, 507},
    "POST /api/v1/qmmm/check": WITH_BODY,
    "GET /api/v1/jobs/{job_id}/system": NO_INPUT | {404, 409},
    "POST /api/v1/periodic/check": WITH_BODY,
    "GET /api/v1/jobs/{job_id}/crystal": BASE | {404, 409},
    "POST /api/v1/submissions/{submission_id}/cancel-waiting": NO_INPUT_CHANGE | {404, 507},
    "GET /api/v1/jobs": BASE | {404},
    "GET /api/v1/job-entries": BASE | {404},
    "GET /api/v1/jobs/{job_id}": NO_INPUT | {404},
    "GET /api/v1/jobs/{job_id}/result": NO_INPUT | {404, 409},
    "GET /api/v1/jobs/{job_id}/files": NO_INPUT | {404, 409},
    "GET /api/v1/jobs/{job_id}/files/{path}": NO_INPUT | {404, 409},
    "GET /api/v1/jobs/{job_id}/script": NO_INPUT | {404, 409},
    "GET /api/v1/script-templates": NO_INPUT,
    "GET /api/v1/jobs/{job_id}/scale-factors": NO_INPUT | {404, 409},
    "GET /api/v1/jobs/{job_id}/nmr": BASE | {404, 409},
    "POST /api/v1/jobs/{job_id}/nmr/reference": NO_INPUT_CHANGE | {404, 409},
    "POST /api/v1/sets/nmr": WITH_BODY | {404, 409, 507},
    "GET /api/v1/sets/{set_id}/nmr": BASE | {404},
    "GET /api/v1/jobs/{job_id}/nmr-annotations": NO_INPUT | {404},
    "PUT /api/v1/jobs/{job_id}/nmr-annotations": WITH_BODY | {404, 409, 507},
    "GET /api/v1/jobs/{job_id}/nmr/export": BASE | {404, 409},
    "GET /api/v1/sets/{set_id}/nmr-annotations": NO_INPUT | {404},
    "PUT /api/v1/sets/{set_id}/nmr-annotations": WITH_BODY | {404, 409, 507},
    "GET /api/v1/jobs/{job_id}/ir-annotations": NO_INPUT | {404},
    "PUT /api/v1/jobs/{job_id}/ir-annotations": WITH_BODY | {404, 409, 507},
    "GET /api/v1/jobs/{job_id}/uv-vis-annotations": NO_INPUT | {404},
    "PUT /api/v1/jobs/{job_id}/uv-vis-annotations": WITH_BODY | {404, 409, 507},
    "GET /api/v1/jobs/{job_id}/spectrum": BASE | {404, 409},
    "GET /api/v1/jobs/{job_id}/ts": BASE | {404, 409},
    "GET /api/v1/jobs/{job_id}/mode": BASE | {404, 409},
    "GET /api/v1/jobs/{job_id}/irc": BASE | {404, 409},
    "GET /api/v1/jobs/{job_id}/scan": BASE | {404, 409},
    "GET /api/v1/jobs/{job_id}/scan-csv": BASE | {404, 409},
    "POST /api/v1/jobs/{job_id}/ts-from-scan": WITH_BODY | {404, 409, 507},
    "POST /api/v1/sets/reaction": WITH_BODY | {404, 409, 507},
    "POST /api/v1/sets/reaction/from-jobs": WITH_BODY | {404, 409, 507},
    "GET /api/v1/sets/{set_id}/reaction": BASE | {404},
    "GET /api/v1/sets/{set_id}/reaction-annotations": NO_INPUT | {404},
    "PUT /api/v1/sets/{set_id}/reaction-annotations": WITH_BODY | {404, 409, 507},
    "POST /api/v1/jobs/{job_id}/cancel": NO_INPUT_CHANGE | {404, 409, 507},
    "POST /api/v1/jobs/{job_id}/priority": WITH_BODY | {404, 409, 507},
    "POST /api/v1/jobs/{job_id}/move": WITH_BODY | {404, 409, 507},
    "POST /api/v1/jobs/{job_id}/reschedule": WITH_BODY | {404, 409, 507},
    "POST /api/v1/jobs/{job_id}/rerun": WITH_BODY | {404, 409, 507},
    "GET /api/v1/sets": BASE | {404},
    "GET /api/v1/sets/{set_id}": NO_INPUT | {404},
    "GET /api/v1/sets/{set_id}/comparison": NO_INPUT | {404, 409},
    "GET /api/v1/sets/{set_id}/equation-of-state": NO_INPUT | {404, 409},
    "GET /api/v1/sets/{set_id}/elastic-constants": NO_INPUT | {404, 409},
    "GET /api/v1/sets/{set_id}/magnetic-orders": NO_INPUT | {404, 409},
    "POST /api/v1/sets/{set_id}/spectrum-match": WITH_BODY | {404, 409},
    "POST /api/v1/sets/{set_id}/cancel": NO_INPUT_CHANGE | {404, 409, 507},
    "POST /api/v1/sets/{set_id}/reschedule": WITH_BODY | {404, 409, 507},
    "GET /api/v1/targets": NO_INPUT,
    "PATCH /api/v1/targets/{name}": WITH_BODY | {404, 507},
    "GET /api/v1/settings": NO_INPUT,
    "PATCH /api/v1/settings": WITH_BODY | {507},
    "PUT /api/v1/settings/email-password": WITH_BODY | {409, 507},
    "GET /api/v1/approvals": NO_INPUT,
    # The optional body (stop_asking_for_agent_scripts) can be refused with 422.
    "POST /api/v1/approvals/{job_id}/approve": CHANGE | {404, 409, 507},
    "POST /api/v1/approvals/submissions/{submission_id}/approve": CHANGE | {404, 409, 507},
    "POST /api/v1/approvals/{job_id}/reject": NO_INPUT_CHANGE | {404, 409, 507},
    "PUT /api/v1/settings/approval": WITH_BODY | {507},
    "PUT /api/v1/settings/agent-script-approval": WITH_BODY | {409, 507},
    "PUT /api/v1/settings/script-jobs": WITH_BODY | {409, 507},
    "POST /api/v1/index/rebuild": NO_INPUT_CHANGE | {507},
    "GET /api/v1/events": BASE,
    # Remote targets and login prompts (Plan 3, Task 13).
    "POST /api/v1/targets": WITH_BODY | {409, 507},
    "DELETE /api/v1/targets/{name}": NO_INPUT_CHANGE | {404, 409, 507},
    "POST /api/v1/targets/{name}/connect": NO_INPUT_CHANGE | {404, 409},
    "POST /api/v1/targets/{name}/disconnect": NO_INPUT_CHANGE | {404, 409},
    "GET /api/v1/auth/prompts": NO_INPUT_CHANGE,
    "POST /api/v1/auth/prompts/{prompt_id}/answer": WITH_BODY | {404},
    "POST /api/v1/auth/prompts/{prompt_id}/cancel": NO_INPUT_CHANGE | {404},
    "DELETE /api/v1/targets/{name}/host-key": NO_INPUT_CHANGE | {404, 409, 507},
    "POST /api/v1/targets/{name}/automation/key": WITH_BODY | {404, 409, 507},
    "POST /api/v1/targets/{name}/automation/guard": NO_INPUT_CHANGE | {404, 409, 507},
    "POST /api/v1/targets/{name}/automation/check": NO_INPUT_CHANGE | {404, 409},
    "POST /api/v1/targets/{name}/image": WITH_BODY | {404, 409, 507},
    "POST /api/v1/targets/{name}/image/cancel": NO_INPUT_CHANGE | {404, 409, 507},
    "POST /api/v1/targets/{name}/environment/check": NO_INPUT_CHANGE | {403, 404, 409},
    "POST /api/v1/targets/{name}/environment/setup": NO_INPUT_CHANGE | {403, 404, 409},
    "GET /api/v1/cluster-setups": NO_INPUT,
    "POST /api/v1/cluster-setups": WITH_BODY | {409},
    "GET /api/v1/cluster-setups/{name}": NO_INPUT | {404},
    "DELETE /api/v1/cluster-setups/{name}": NO_INPUT_CHANGE | {404, 507},
    "POST /api/v1/cluster-setups/{name}/connect": NO_INPUT_CHANGE | {404},
    "POST /api/v1/cluster-setups/{name}/check": NO_INPUT_CHANGE | {404, 409},
    "POST /api/v1/cluster-setups/{name}/proposal": WITH_BODY | {404, 409},
    "POST /api/v1/cluster-setups/{name}/test-script": WITH_BODY | {404, 409},
    "POST /api/v1/cluster-setups/{name}/test": WITH_BODY | {404, 409},
    "POST /api/v1/cluster-setups/{name}/accept": WITH_BODY | {404, 409, 507},
    "GET /api/v1/jobs/{job_id}/job-script": NO_INPUT | {404},
    "GET /api/v1/methods": NO_INPUT,
    "POST /api/v1/molecules/prepare": WITH_BODY,
    "POST /api/v1/molecules/check": WITH_BODY,
    "GET /api/v1/basis-sets": BASE,
    "POST /api/v1/basis-sets/check": WITH_BODY,
    "POST /api/v1/validation-status/check": WITH_BODY,
    "POST /api/v1/molecules/depict": WITH_BODY,
    "GET /api/v1/lookup/name": BASE | {404, 409},
    "GET /api/v1/service/start-mode": NO_INPUT,
    "PUT /api/v1/service/start-mode": WITH_BODY | {409, 507},
    "GET /api/v1/projects/{project}/archive": NO_INPUT | {404, 409},
    "POST /api/v1/projects/{project}/archive-link": NO_INPUT_CHANGE | {404, 409},
    "GET /api/v1/downloads/archive": NO_INPUT | {409, 507},
    "GET /api/v1/jobs/{job_id}/paper": NO_INPUT | {404, 409},
    "POST /api/v1/jobs/{job_id}/paper-link": NO_INPUT_CHANGE | {404, 409},
    "GET /api/v1/sets/{set_id}/paper": NO_INPUT | {404, 409},
    "POST /api/v1/sets/{set_id}/paper-link": NO_INPUT_CHANGE | {404, 409},
    "GET /api/v1/editor/vocabulary": NO_INPUT,
    "POST /api/v1/editor/sessions": WITH_BODY,
    "GET /api/v1/editor/sessions/{session_id}": NO_INPUT | {404},
    "DELETE /api/v1/editor/sessions/{session_id}": NO_INPUT_CHANGE | {404},
    "POST /api/v1/editor/sessions/{session_id}/commands": WITH_BODY | {404},
    "POST /api/v1/editor/sessions/{session_id}/input": WITH_BODY | {404},
    "POST /api/v1/editor/sessions/{session_id}/cancel": NO_INPUT_CHANGE | {404},
    "POST /api/v1/editor/sessions/{session_id}/complete": WITH_BODY | {404},
    "POST /api/v1/editor/sessions/{session_id}/replay": WITH_BODY | {404},
    "GET /api/v1/editor/sessions/{session_id}/export": NO_INPUT | {404},
    "GET /api/v1/editor/sessions/{session_id}/file": BASE | {404},
    "GET /api/v1/editor/fetch": BASE | {409},
    "POST /api/v1/editor/sessions/{session_id}/ligand": WITH_BODY | {404},
}

SUCCESS = {"POST /api/v1/service/stop": "202", "POST /api/v1/projects": "201",
           "POST /api/v1/sets/nmr": "201",
           "POST /api/v1/submissions": "201", "POST /api/v1/jobs/{job_id}/rerun": "201",
           "POST /api/v1/jobs/{job_id}/ts-from-scan": "201", "POST /api/v1/sets/reaction": "201",
           "POST /api/v1/sets/reaction/from-jobs": "201",
           "PUT /api/v1/settings/email-password": "204", "POST /api/v1/targets": "201",
           "DELETE /api/v1/targets/{name}": "204", "POST /api/v1/targets/{name}/connect": "202",
           "POST /api/v1/auth/prompts/{prompt_id}/answer": "204",
           "POST /api/v1/auth/prompts/{prompt_id}/cancel": "204",
           "POST /api/v1/targets/{name}/automation/check": "202",
           "POST /api/v1/targets/{name}/image": "202",
           "POST /api/v1/targets/{name}/image/cancel": "202",
           "POST /api/v1/targets/{name}/environment/setup": "202",
           "POST /api/v1/cluster-setups": "201",
           "DELETE /api/v1/cluster-setups/{name}": "204",
           "POST /api/v1/cluster-setups/{name}/connect": "202",
           "POST /api/v1/cluster-setups/{name}/check": "202",
           "POST /api/v1/cluster-setups/{name}/test": "202",
           "POST /api/v1/cluster-setups/{name}/accept": "201",
           "POST /api/v1/editor/sessions": "201",
           "DELETE /api/v1/editor/sessions/{session_id}": "204"}


def test_the_api_declares_exactly_these_routes_with_these_error_responses(document):
    declared = {name: {int(code) for code in op["responses"] if not code.startswith("2")}
                for name, op in _operations(document).items()}
    assert declared == ROUTES


def test_each_route_declares_one_success_status(document):
    for name, op in _operations(document).items():
        assert [c for c in op["responses"] if c.startswith("2")] == [SUCCESS.get(name, "200")]


def test_every_error_response_is_the_json_error_document(document):
    for name, op in _operations(document).items():
        for code, response in op["responses"].items():
            if not code.startswith("2"):
                assert response["content"] == {"application/json": {"schema": ERROR_REF}}, (
                    name, code)
    assert "HTTPValidationError" not in document["components"]["schemas"]


def test_every_route_except_health_accepts_the_token_or_a_browser_session(document):
    for name, op in _operations(document).items():
        if name == DOWNLOAD_ROUTE:
            assert op.get("security") == [{"downloadToken": []}], name
        elif name not in BROWSER_ONLY:
            assert op.get("security") == (None if name == "GET /api/v1/health"
                                          else CREDENTIALS), name
    schemes = document["components"]["securitySchemes"]
    assert schemes["token"] == {**schemes["token"], "type": "http", "scheme": "bearer"}
    assert schemes["browserSession"] == {**schemes["browserSession"], "type": "apiKey",
                                         "in": "cookie", "name": "qcw_session"}
    # The one route a browser reaches by following a link: a single-use token in the query.
    assert schemes["downloadToken"] == {**schemes["downloadToken"], "type": "apiKey",
                                        "in": "query", "name": "token"}


def test_approving_rejecting_and_approval_limits_accept_only_a_browser_session(document):
    ops = _operations(document)
    for name in BROWSER_ONLY:
        assert ops[name]["security"] == BROWSER_SESSION, name
        assert "browser session" in ops[name]["responses"]["403"]["description"]
    assert ops["GET /api/v1/approvals"]["security"] == CREDENTIALS


def test_the_approval_limits_route_takes_the_approval_limits_model(document):
    body = _operations(document)["PUT /api/v1/settings/approval"]["requestBody"]
    assert body["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ApprovalLimits"}


def test_the_email_password_route_answers_204_without_a_body(document):
    ok = _operations(document)["PUT /api/v1/settings/email-password"]["responses"]["204"]
    assert "content" not in ok


def test_every_route_except_health_declares_the_actor_header(document):
    for name, op in _operations(document).items():
        headers = [p["name"] for p in op.get("parameters", []) if p["in"] == "header"]
        assert ("X-QCW-Actor" in headers) == (
            name not in ("GET /api/v1/health", DOWNLOAD_ROUTE)), name


def test_each_operation_id_is_its_handlers_name(document):
    ops = _operations(document)
    assert ops["POST /api/v1/submissions"]["operationId"] == "submit"
    assert ops["POST /api/v1/jobs/{job_id}/cancel"]["operationId"] == "cancel_job"
    assert len({op["operationId"] for op in ops.values()}) == len(ops)


def test_the_event_stream_is_declared_as_server_sent_event_messages(document):
    ok = document["paths"]["/api/v1/events"]["get"]["responses"]["200"]
    assert ok["content"] == {"text/event-stream": {
        "schema": {"$ref": "#/components/schemas/EventMessage"}}}
    message = document["components"]["schemas"]["EventMessage"]
    assert message["discriminator"]["propertyName"] == "event"
    assert sorted(message["discriminator"]["mapping"]) == [
        "cluster-setup", "job", "progress", "project", "resync", "target"]


def test_the_command_line_settings_patch_has_no_approval_limits(document):
    assert sorted(document["components"]["schemas"]["SettingsPatch"]["properties"]) == [
        "engine_image", "name_lookup", "notifications", "port", "projects_root",
        "start_mode"]


# Answers before the service is ready ------------------------------------------------------------

def test_health_answers_without_a_credential(client):
    assert client.get("/api/v1/health").json() == {"status": "ok", "version": __version__,
                                                    "instance": "", "proof": None}


@pytest.mark.parametrize("name", sorted(set(ROUTES) - {"GET /api/v1/health"}))
def test_every_other_route_answers_503_service_not_ready_until_the_service_has_a_context(
        client, name):
    method, path = name.split(" ")
    path = re.sub(r"\{[a-z_]+\}", "x", path)
    params = {"project": "Test"} if path == "/api/v1/sets" else None
    kwargs = {"json": {}} if method in ("POST", "PATCH", "PUT") else {}
    r = client.request(method, path, params=params, **kwargs)
    assert (r.status_code, r.json()) == (503, {"detail": "service not ready",
                                               "reason": "not_ready"})


def test_a_request_body_above_16_mib_is_refused_with_413(client):
    body = b'{"project": "Test", "input_toml": "' + b"x" * models.MAX_BODY_BYTES + b'"}'
    r = client.post("/api/v1/submissions", content=body,
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json() == {"detail": "the request body is larger than 16777216 bytes"}


def test_a_streamed_body_without_a_length_above_16_mib_is_refused_with_413(client):
    def chunks():
        for _ in range(17):
            yield b"x" * (1024 * 1024)

    r = client.post("/api/v1/submissions", content=chunks(),
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_a_body_at_the_limit_passes_the_size_check(client):
    body = b" " * (models.MAX_BODY_BYTES - 2) + b"{}"
    r = client.post("/api/v1/submissions", content=body,
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 503


def test_a_request_that_fails_validation_is_reported_as_one_line_of_text():
    app = create_app(None)
    handler = app.exception_handlers[RequestValidationError]
    exc = RequestValidationError([
        {"loc": ("body", "project"), "msg": "Field required", "type": "missing"},
        {"loc": ("query", "limit"), "msg": "Input should be less than or equal to 1000",
         "type": "less_than_equal"}])
    response = asyncio.run(handler(None, exc))
    assert response.status_code == 422
    assert json.loads(response.body) == {"detail": "body.project: Field required; query.limit: "
                                                   "Input should be less than or equal to 1000"}


# Input files and request limits -----------------------------------------------------------------

ACCEPTED = ["water.xyz", "geoms/water.xyz", "batch 2/conformers/c-01.xyz", "água 1.xyz",
            "..x.xyz", ".hidden/.x.xyz", "a" * 255, "/".join(["a" * 255] * 4)]
REFUSED = ["", ".", "..", "../water.xyz", "geoms/../water.xyz", "geoms/./water.xyz",
           "./water.xyz", "geoms/..", "geoms//water.xyz", "geoms/", "/geoms/water.xyz",
           "/etc/passwd", "geoms\\water.xyz", "a\\b.xyz", "C:water.xyz", "C:/water.xyz",
           "C:\\water.xyz", "\\\\server\\share.xyz", "geoms/c:x.xyz", "bad\nname.xyz",
           "a" * 256, "geoms/" + "a" * 256, "/".join(["a" * 255] * 5)]


def _submission(**fields):
    return {"project": "Test", "input_toml": "[calculation]\n", **fields}


@pytest.mark.parametrize("name", ACCEPTED)
def test_a_relative_file_path_of_plain_names_is_accepted(name):
    models.SubmissionIn.model_validate(_submission(files={name: "1\n\nH 0 0 0\n"}))


@pytest.mark.parametrize("name", REFUSED)
def test_a_file_path_that_is_absolute_has_dots_empty_parts_drives_or_backslashes_is_refused(
        name):
    with pytest.raises(ValidationError, match="not a relative file path"):
        models.SubmissionIn.model_validate(_submission(files={name: "1\n\nH 0 0 0\n"}))


@pytest.mark.parametrize("name", ACCEPTED + REFUSED)
def test_the_published_file_path_rule_agrees_with_the_model(document, name):
    validator = _validator(document, "SubmissionIn")
    accepted = validator.is_valid(_submission(files={name: ""}))
    assert accepted == (name in ACCEPTED)


@pytest.mark.parametrize(("fields", "message"), [
    ({"input_toml": "x" * 1_000_001}, "at most 1000000 characters"),
    ({"files": {f"m{i}.xyz": "" for i in range(1001)}}, "at most 1000 items"),
    ({"files": {"big.xyz": "x" * 1_000_001}}, "at most 1000000 characters"),
    ({"after": ["j"] * 1001}, "at most 1000 items"),
    ({"after": ["j" * 65]}, "at most 64 characters"),
    ({"project": "p" * 201}, "at most 200 characters"),
    ({"set_name": "s" * 201}, "at most 200 characters"),
    ({"target": "t" * 65}, "at most 64 characters"),
    ({"priority": 1_000_001}, "less than or equal to 1000000"),
    ({"priority": -1_000_001}, "greater than or equal to -1000000"),
])
def test_a_submission_field_above_its_limit_is_refused(fields, message):
    with pytest.raises(ValidationError, match=message):
        models.SubmissionIn.model_validate(_submission(**fields))


def test_a_submission_at_every_limit_is_accepted():
    models.SubmissionIn.model_validate(_submission(
        input_toml="x" * 1_000_000, files={f"m{i}.xyz": "" for i in range(1000)},
        after=["j" * 64] * 1000, project="p" * 200, set_name="s" * 200, target="t" * 64,
        priority=1_000_000))


@pytest.mark.parametrize(("model", "fields", "message"), [
    (models.ProjectIn, {"name": "n", "path": "p" * 4097}, "at most 4096 characters"),
    (models.RegisterIn, {"path": "p" * 4097}, "at most 4096 characters"),
    (models.TargetPatch, {"run_windows": ["daily 20:00-07:00"] * 65}, "at most 64 items"),
    (models.TargetPatch, {"gpu_devices": ["0"] * 65}, "at most 64 items"),
    (models.TargetPatch, {"max_concurrent": 65}, "less than or equal to 64"),
    (models.SettingsPatch, {"engine_image": "i" * 513}, "at most 512 characters"),
    (models.SettingsPatch, {"approval": {"max_atoms": 500}}, "Extra inputs are not permitted"),
    (models.PasswordIn, {"password": "p" * 1025}, "at most 1024 characters"),
    (models.PasswordIn, {"password": ""}, "at least 1 character"),
    (models.ApprovalLimits, {"targets_requiring_approval": ["t"] * 65}, "at most 64 items"),
    (models.ApprovalLimits, {"targets_requiring_approval": ["t" * 65]}, "at most 64 characters"),
])
def test_other_request_fields_above_their_limits_are_refused(model, fields, message):
    with pytest.raises(ValidationError, match=message):
        model.model_validate(fields)


# Literal example documents ----------------------------------------------------------------------

JOB = {
    "job_id": "33333333-3333-4333-8333-333333333333",
    "project_id": "44444444-4444-4444-8444-444444444444", "project_name": "Tautomers",
    "set_id": "55555555-5555-4555-8555-555555555555", "set_name": "C2H4O isomers",
    "name": "water-1", "kind": "calculation", "script": None,
    "periodic": None, "target": "local",
    "task": "single-point", "method": "hf",
    "basis": "def2-svp", "method_display": "HF/def2-SVP", "uv_vis_display": None,
    "route": "cli", "actor": "agent-1",
    "created_at": "2026-11-24T12:00:00Z", "state": "queued", "outcome": None, "failure": None,
    "priority": 0, "position": 1795521600.0, "not_before": "2026-11-24T20:00:00Z",
    "approval": "pending",
    "approval_reasons": [],
    "submission_id": "66666666-6666-4666-8666-666666666666",
    "submission_reasons": ["2 jobs in one submission is above the limit of 1"],
    "approval_skipped": None,
    "cancel_requested": False, "depends_on": [], "depends_on_names": [], "rerun_of": None,
    "holds": [{"code": "awaiting_approval",
               "message": "waiting for the researcher's approval in the workbench window"}],
    "late_start": None,
    "history": [{"state": "queued", "at": "2026-11-24T12:00:00Z"}],
    "confirmed_current": True, "confirmation": "current",
    "last_confirmed_at": "2026-11-24T12:00:05Z",
    "unconfirmed_reason": None, "begin_at": None,
    "provisional_defaults": ["scf_conv_tol"],
    "bundle_dir": "/home/researcher/qchem-workbench/test/jobs/33333333/bundle",
    "remote_folder": None,
    "result_available": False,
    "is_minimum": None, "imaginary_count": None, "outcome_reason": None, "progress": None,
    "unvalidated": [{"key": "method:other",
                     "note": "HF/def2-SVP is unvalidated. Please check your work."}],
}
FAILED_JOB = {**JOB, "state": "failed", "approval": "not_required", "approval_reasons": [],
              "holds": [], "not_before": None,
              "failure": {"reason": "container_vanished",
                          "message": "The container was removed.", "dependency_id": None},
              "late_start": {"scheduled_for": "2026-11-24T20:00:00Z",
                             "reason": "the computer was asleep"},
              "history": [{"state": "queued", "at": "2026-11-24T12:00:00Z"},
                          {"state": "submitted", "at": "2026-11-24T20:05:00Z"},
                          {"state": "failed", "at": "2026-11-24T20:06:00Z"}]}
PROGRESS = {
    "stage": "optimisation", "step": 12, "energy_hartree": -154.07312,
    "energy_change_hartree": -2.1e-5, "max_gradient_hartree_per_bohr": 3.4e-4,
    "rms_gradient_hartree_per_bohr": 1.9e-4,
    "thresholds": {"energy_hartree": 1e-6, "rms_gradient_hartree_per_bohr": 3e-4,
                   "max_gradient_hartree_per_bohr": 4.5e-4, "rms_displacement_angstrom": 1.2e-3,
                   "max_displacement_angstrom": 1.8e-3},
    "message": None, "at": "2026-11-24T20:09:30Z",
    "summary": "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; "
               "max gradient 3.4e-4",
    "stage_index": 1, "stage_count": 2, "stage_started_at": "2026-11-24T20:05:10Z",
    "job_started_at": "2026-11-24T20:05:05Z", "measured_at": "2026-11-24T20:09:35Z",
    "energies_hartree": [-154.0702, -154.0729, -154.07310, -154.07312]}
RUNNING_JOB = {**JOB, "task": "opt", "state": "running", "approval": "not_required",
               "approval_reasons": [], "holds": [], "not_before": None,
               "history": [{"state": "queued", "at": "2026-11-24T12:00:00Z"},
                           {"state": "submitted", "at": "2026-11-24T20:05:00Z"},
                           {"state": "running", "at": "2026-11-24T20:05:05Z"}],
               "last_confirmed_at": "2026-11-24T20:09:35Z", "progress": PROGRESS}
PROJECT = {"project_id": "44444444-4444-4444-8444-444444444444", "name": "Tautomers",
           "path": "/home/researcher/qchem-workbench/tautomers",
           "created_at": "2026-11-24T12:00:00Z", "route": "interface", "actor": None,
           "available": True, "job_count": 3, "set_count": 1}
TARGET_CONFIG = {"name": "local", "kind": "local-docker", "engine": "real", "max_concurrent": 2,
                 "cpus_per_job": None, "gpu_devices": ["0"], "jobs_per_gpu": 1,
                 "gpu_memory_gb": 6.0,
                 "run_windows": ["daily 20:00-07:00"], "min_free_disk_mb": 1024,
                 "remote": None}
SIF = "/home/clg_x/qcw/images/qcw-engine-cccccccccccc.sif"
HPC_DEVICE_TEXT = ("Authenticate at\n-----------------\nhttps://cilogon.org/device/?user_code="
                      "AAA-BBB-CCC\n-----------------\nWaiting for user authentication...")
REMOTE_TARGET = {
    "name": "hpc",
    "config": {"name": "hpc", "kind": "slurm", "engine": "real", "max_concurrent": 4,
               "cpus_per_job": 8, "gpu_devices": None, "jobs_per_gpu": 1,
               "gpu_memory_gb": None, "run_windows": [], "min_free_disk_mb": 1024,
               "remote": {"connection": "ssh", "portal_url": None, "portal_description": None,
                          "host": "hpc.example.org", "port": 22, "username": "clg_x",
                          "identity_file": None, "use_agent": True, "use_ssh_config": True,
                          "remote_root": "/home/clg_x/qcw", "runtime": "apptainer",
                          "image": None, "image_variant": "auto",
                          "modules": ["apptainer/1.4.5"], "environment": None,
                          "environment_kind": "venv", "setup": "cluster",
                          "engine_module": None,
                          "isolate_network": True, "auto_reconnect": False,
                          "poll_seconds": 120.0, "max_poll_seconds": 600.0,
                          "command_timeout_seconds": 60.0, "max_output_mb": 512,
                          "slurm": {"partition": "compute", "account": None,
                                    "time_limit": "24:00:00", "mem_per_job": None,
                                    "gpus_per_job": 0, "gpu_type": None, "mail": None,
                                    "extra_directives": [], "delayed_handover": "early"},
                          "automation": None}},
    "available": True, "unavailable_reason": None, "checked_at": "2026-11-25T10:00:05Z",
    "checking": False, "running": 1, "queued": 0,
    "connection": {"interactive": "open", "automation": "not_configured",
                   "summary": "connected",
                   "message": "Connected to hpc.example.org as clg_x since 03:00. The "
                              "workbench checks this target's jobs no more often than every 2 "
                              "minutes.",
                   "connected_since": "2026-11-25T10:00:00Z", "last_error": None,
                   "automation_error": None, "last_checked_at": "2026-11-25T10:02:00Z",
                   "next_check_at": "2026-11-25T10:04:00Z", "waiting_prompts": 0,
                   "facts": {"user": "clg_x", "cpus": 32,
                             "tools": ["apptainer", "sacct", "sbatch"], "gpus": [],
                             "arch": "x86_64", "registry_reachable": True},
                   "host_key_fingerprints": ["SHA256:" + "A" * 43], "login_pod": None,
                   "automation_check": {"started_at": "2026-11-24T09:00:00Z",
                                        "finished_at": "2026-11-24T09:00:03Z", "ok": True,
                                        "error": None}},
    "image": {"state": "building", "reference": SIF, "digest": "sha256:" + "c" * 64,
              "message": f"Building {SIF} on hpc.example.org in Slurm job 4242.",
              "updated_at": "2026-11-25T10:01:00Z", "build_job": "4242", "variant": "cpu",
              "variant_note": None, "built_variant": "cpu"},
    "automation_guard": {"installed_version": 1, "required_version": 2, "outdated": True,
                         "message": "The automation host robot.hpc.example.org of target "
                                    "hpc refused the workbench's progress read."},
    "environment": None,
}
CLUSTER_ENVIRONMENT = {
    "state": "not_set_up", "message": "/home/clg_x/quachem/env does not exist yet.",
    "checked_at": "2026-11-25T10:00:06Z", "home": "/home/clg_x",
    "environment": "/home/clg_x/quachem/env", "module_system": "lmod",
    "engine_modules": ["quachem-engine/0.11.0"],
    "python_modules": ["python/3.11.5", "python/3.12.4"], "wheelhouse": True,
    "python_version": None, "packages": {}, "made_with": None, "machine": "x86_64",
    "reaches_github": True, "reaches_pypi": True,
    "setup_commands": ["module load python/3.12.4 scipy-stack",
                       "python3 -m venv --clear /home/clg_x/quachem/env",
                       "source /home/clg_x/quachem/env/bin/activate",
                       "pip install --no-index pyscf geometric pyscf-dispersion pydantic "
                       "basis-set-exchange dftd4"],
    "setup_modules": ["python/3.12.4", "scipy-stack"], "setup_problem": None, "limits": [],
    "setup": {"state": "running", "commands": ["module load python/3.12.4 scipy-stack"],
              "output": ["$ module load python/3.12.4 scipy-stack"],
              "started_at": "2026-11-25T10:01:00Z", "finished_at": None, "exit_status": None,
              "message": ""},
}
CLUSTER_TARGET = {
    **REMOTE_TARGET,
    "config": {**REMOTE_TARGET["config"],
               "remote": {**REMOTE_TARGET["config"]["remote"], "runtime": "cluster",
                          "modules": []}},
    "image": None, "automation_guard": None, "environment": CLUSTER_ENVIRONMENT,
}
SETTINGS = {
    "schema_version": 1, "port": 48211, "engine_image": "registry.example.org/qcw-engine:lab",
    "projects_root": None, "start_mode": "login", "name_lookup": True,
    "script_jobs": True, "agent_script_approval": True,
    "approval": {"max_jobs_per_submission": 20, "max_atoms": 50,
                 "targets_requiring_approval": [], "scripts_from_cli": False},
    "notifications": {
        "desktop": True,
        "email": {"smtp_host": "smtp.example.org", "smtp_port": 587, "security": "starttls",
                  "username": "researcher", "from_address": "qcw@example.org",
                  "to_address": "researcher@example.org", "include_names": False},
        "kinds": ["job_finished", "job_failed", "job_cancelled", "set_ended",
                  "approval_needed"]},
}

EXAMPLES = [
    ("ErrorOut", {"detail": "there is no job with ID 'nope'", "reason": None}),
    ("ErrorOut", {"detail": "the disk that holds /data is full (No space left on device)",
                  "reason": "storage_full"}),
    ("HealthOut", {"status": "ok", "version": "0.1.0",
                   "instance": "9b1c0f2e7d6a5b4c3d2e1f0a9b8c7d6e",
                   "proof": "3f" * 32}),
    ("JobOut", JOB),
    ("JobOut", FAILED_JOB),
    ("JobOut", RUNNING_JOB),
    ("JobOut", {**JOB, "state": "finished", "outcome": "failed",
                "outcome_reason": "gpu_unavailable", "approval": "not_required", "holds": [],
                "not_before": None, "result_available": True}),
    ("ProjectOut", PROJECT),
    ("ProjectIn", {"name": "Tautomers", "path": None}),
    ("RegisterIn", {"path": "/home/researcher/old-project"}),
    ("SubmissionIn", {"project": "Test", "input_toml": "[calculation]\ntask = \"opt\"\n",
                      "files": {"water.xyz": "3\nwater\nO 0 0 0.1173\n"},
                      "target": "local", "device": "gpu", "not_before": "2026-11-24T20:00:00Z",
                      "after": ["33333333-3333-4333-8333-333333333333"], "priority": 5,
                      "set_name": "pair", "script_files": {}}),
    ("SubmissionIn", {"project": "Test",
                      "input_toml": "[script]\nfile = \"run.py\"\ninputs = [\"a.csv\"]\n",
                      "files": {}, "target": "local", "device": "cpu", "not_before": None,
                      "after": [], "priority": 0, "set_name": None,
                      "script_files": {"run.py": "cHJpbnQoMSkK", "a.csv": "MSwyCg=="}}),
    ("ScriptResultOut", {"kind": "script", "job_id": JOB["job_id"],
                         "trust_label": "Computed by your script",
                         "unvalidated_notes": ["Your own scripts are unvalidated. Please check "
                                               "your work."], "stand_in": False,
                         "result": script_result().model_dump(mode="json")}),
    ("ScriptFilesOut", {"job_id": JOB["job_id"], "trust_label": "Computed by your script",
                        "unvalidated_notes": [],
                        "files": [{"path": "plots/scan.csv", "bytes": 4,
                                   "sha256": "f" * 64},
                                  {"path": "script.log", "bytes": 18, "sha256": "e" * 64}]}),
    ("ScriptOut", {"job_id": JOB["job_id"], "origin": "submitted", "name": "run.py",
                   "text": "print(1)\n",
                   "sha256": "c" * 64, "device": "gpu", "time_limit_minutes": 60,
                   "inputs": [{"name": "a.csv", "bytes": 4, "sha256": "d" * 64}]}),
    ("SubmissionOut", {"jobs": [JOB], "set_id": JOB["set_id"],
                       "submission_id": JOB["submission_id"], "approval_required": True,
                       "waiting_job_ids": [JOB["job_id"]],
                       "approval_reasons": JOB["submission_reasons"]}),
    ("SetOut", {"set_id": JOB["set_id"], "project_id": JOB["project_id"], "name": "pair",
                "created_at": "2026-11-24T12:00:00Z", "route": "cli", "actor": "agent-1",
                "kind": "calculation", "set_kind": "plain", "jobs": [JOB, FAILED_JOB]}),
    ("EntryPage", {"items": [
        {"kind": "job", "job": {**RUNNING_JOB, "set_id": None, "set_name": None, "target": "hpc",
                                "remote_folder": "/home/clg_x/qcw/jobs/" + JOB["job_id"]},
         "set": None},
        {"kind": "set", "job": None, "set": {
            "set_id": JOB["set_id"], "project_id": JOB["project_id"], "name": "C2H4O isomers",
            "created_at": "2026-11-24T12:00:00Z", "route": "cli", "actor": "agent-1",
            "kind": "calculation", "job_count": 3,
            "state_counts": {"queued": 1, "submitted": 0, "running": 0, "finished": 1,
                             "failed": 1, "cancelled": 0},
            "not_minimum": 0, "targets": ["local"],
            "calculations": [{"task": "single-point", "method": "hf", "basis": "def2-svp",
                              "method_display": "HF/def2-SVP", "uv_vis_display": None}],
            "members": [FAILED_JOB]}}],
        "total": 2, "limit": 200, "offset": 0}),
    ("PriorityIn", {"priority": -3}),
    ("MoveIn", {"before": None, "after": None, "to": "top"}),
    ("RescheduleIn", {"not_before": None}),
    ("RerunIn", {"target": None}),
    ("TargetOut", {"name": "local", "config": TARGET_CONFIG, "available": False,
                   "unavailable_reason": "Docker is not running",
                   "checked_at": "2026-11-25T03:00:05Z", "checking": False, "running": 0,
                   "queued": 3, "connection": None, "image": None,
                   "automation_guard": None, "environment": None}),
    ("TargetOut", REMOTE_TARGET),
    ("TargetOut", CLUSTER_TARGET),
    ("JobScriptOut", {"job_id": "0f8fad5b-d9cb-469f-a165-70867728950e",
                      "text": "#!/bin/bash\nmodule load python/3.12.4\n"}),
    ("TargetPatch", {"max_concurrent": 2, "cpus_per_job": None, "gpu_devices": None,
                     "jobs_per_gpu": None,
                     "run_windows": ["daily 20:00-07:00"], "min_free_disk_mb": None,
                     "gpu_memory_gb": 3.0, "engine": None, "remote": None,
                     "clear": ["cpus_per_job"]}),
    ("TargetPatch", {"max_concurrent": None, "cpus_per_job": None, "gpu_devices": None,
                     "jobs_per_gpu": None,
                     "run_windows": None, "min_free_disk_mb": None, "gpu_memory_gb": None,
                     "engine": "stub",
                     "remote": REMOTE_TARGET["config"]["remote"], "clear": []}),
    ("AuthPromptOut", {"prompt_id": "0f8fad5b-d9cb-469f-a165-70867728950e",
                       "target": "hpc", "kind": "keyboard_interactive",
                       "name": "Duo two-factor login for clg_x",
                       "instructions": "Enter a passcode or select one of the options:",
                       "fields": [{"text": "Passcode or option (1-1): ", "echo": True}],
                       "host_key": None, "device_url": None, "requested_by": "cli",
                       "created_at": "2026-11-25T10:00:00Z",
                       "expires_at": "2026-11-25T10:05:00Z"}),
    ("AuthPromptOut", {"prompt_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
                       "target": "hpc", "kind": "host_key", "name": "", "instructions": "",
                       "fields": [],
                       "host_key": {"host": "hpc.example.org", "port": 22,
                                    "algorithm": "ssh-ed25519",
                                    "fingerprint": "SHA256:" + "A" * 43},
                       "device_url": None,
                       "requested_by": "interface", "created_at": "2026-11-25T10:00:00Z",
                       "expires_at": "2026-11-25T10:05:00Z"}),
    ("AuthPromptOut", {"prompt_id": "5a1b2c3d-0000-4000-8000-000000000001", "target": "hpc",
                       "kind": "keyboard_interactive", "name": "",
                       "instructions": HPC_DEVICE_TEXT,
                       "fields": [], "host_key": None,
                       "device_url": "https://cilogon.org/device/?user_code=AAA-BBB-CCC",
                       "requested_by": "interface", "created_at": "2026-11-26T10:00:00Z",
                       "expires_at": "2026-11-26T10:05:00Z"}),
    ("AuthAnswerIn", {"responses": [], "accept_host_key": True}),
    ("AutomationKeyIn", {"host": "robot.example.org", "port": 22, "username": None,
                         "source_addresses": ["203.0.113.*"], "address_family": "ipv4",
                         "regenerate": False}),
    ("AutomationSetupOut", {
        "key_path": "/home/ada/.local/share/qchem-workbench/remote/hpc/automation_ed25519",
        "public_key": "ssh-ed25519 AAAAC3Nza qchem-workbench automation",
        "fingerprint": "SHA256:" + "B" * 43,
        "authorized_keys_line": 'restrict,from="203.0.113.*",command="/home/clg_x/qcw/bin/'
                                'qcw-remote-guard /home/clg_x/qcw clg_x" ssh-ed25519 AAAAC3Nza '
                                "qchem-workbench automation",
        "guard_path": "/home/clg_x/qcw/bin/qcw-remote-guard", "guard_installed": False,
        "guard_version": None}),
    ("ImageBuildIn", {"image": None, "variant": "auto"}),
    ("Settings", SETTINGS),
    ("SettingsPatch", {"port": 48211, "engine_image": None, "projects_root": "/data/qcw",
                       "notifications": SETTINGS["notifications"], "start_mode": "login",
                       "name_lookup": False}),
    ("ServiceOut", {"version": "0.1.0", "pid": 4242, "port": 8765,
                    "url": "http://127.0.0.1:8765", "started_at": "2026-11-24T12:00:00Z",
                    "code_dir": "/home/ada/src/qchem-workbench/src/qchem_workbench",
                    "reconciled": True, "sleep": "sleep is allowed: no job is queued or running",
                    "notifications": "desktop notifications are on", "storage_problem": None,
                    "rebuilding_index": False, "unavailable_targets": {},
                    "default_projects_folder": "/home/ada/qchem-workbench",
                    "scripts": {"script_jobs": "off_by_policy",
                                "agent_script_approval": "forced_by_policy",
                                "policy_problem": None}}),
    ("ApproveIn", {"stop_asking_for_agent_scripts": True}),
    ("EnabledIn", {"enabled": False}),
    ("ScriptSwitchesOut", {"script_jobs": "off", "agent_script_approval": "off",
                           "policy_problem": None}),
    ("ErrorOut", {"detail": "Script jobs are switched off in Settings",
                  "reason": "script_jobs_off"}),
    ("StopOut", {"stopping": True}),
    ("BrowserCodeOut", {"path": "/home/ada/.local/share/qchem-workbench/signin-3f9c2a.html"}),
    ("RebuildOut", {"projects": 1, "jobs": 2, "sets": 1, "problems": []}),
    ("EventMessage", {"event": "job", "id": "e1:7", "data": JOB}),
    ("EventMessage", {"event": "resync", "data": {}}),
    ("EventMessage", {"event": "target", "id": "e1:8", "data": REMOTE_TARGET}),
    ("EventMessage", {"event": "progress", "id": "e1:9",
                      "data": {"job_id": RUNNING_JOB["job_id"], "progress": PROGRESS}}),
    ("EventMessage", {"event": "project", "id": "e1:10", "data": PROJECT}),
    ("ProjectPatch", {"name": "Tautomers, round 2"}),
    ("PasswordIn", {"password": "s3cret-pass"}),
    ("ApprovalLimits", {"max_jobs_per_submission": 5, "max_atoms": 80,
                        "targets_requiring_approval": ["cluster"], "scripts_from_cli": True}),
]


@pytest.mark.parametrize(("name", "example"), EXAMPLES,
                         ids=[f"{n}-{i}" for i, (n, _) in enumerate(EXAMPLES)])
def test_each_model_reads_and_writes_its_example_document_unchanged(name, example):
    model = getattr(models, name)
    assert model.model_validate(example).model_dump(mode="json") == example


@pytest.mark.parametrize(("name", "example"), EXAMPLES,
                         ids=[f"{n}-{i}" for i, (n, _) in enumerate(EXAMPLES)])
def test_each_example_document_is_valid_under_its_published_schema(document, name, example):
    errors = [e.message for e in _validator(document, name).iter_errors(example)]
    assert errors == []


def test_a_result_document_is_valid_under_its_published_schema(document, completed_result):
    summary = models.ResultSummary(
        status="completed", phase="gas", energy_hartree=-76.41888582246563, is_minimum=True,
        imaginary_count=0, not_minimum_cause=None, warnings=[], device="cpu",
        thermochemistry=completed_result.thermochemistry, failure=None,
        methods_paragraph="Calculations used PySCF 2.15.1.",
        citations=[{"key": "pyscf-2020", "short": "Sun et al., 2020",
                    "full": "Q. Sun et al., J. Chem. Phys. 153, 024109 (2020)."}],
        stand_in=False, ground_state_kept=False)
    out = models.ResultOut(job_id=completed_result.job_id, summary=summary, script_refusal=None,
                           result=completed_result).model_dump(mode="json")
    assert out["result"]["vibrations"]["is_minimum"] is True
    assert out["summary"]["citations"][0]["short"] == "Sun et al., 2020"
    assert [e.message for e in _validator(document, "ResultOut").iter_errors(out)] == []


def test_a_job_with_an_unknown_state_or_hold_code_is_refused():
    with pytest.raises(ValidationError):
        models.JobOut.model_validate({**JOB, "state": "paused"})
    with pytest.raises(ValidationError):
        models.JobOut.model_validate({**JOB, "holds": [{"code": "later", "message": ""}]})


def test_the_openapi_script_prints_its_help_and_writes_no_file(tmp_path, monkeypatch, capsys):
    from qchem_workbench.api.openapi import main

    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0 and "the file to write" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_the_openapi_script_refuses_a_path_that_looks_like_an_option(tmp_path, monkeypatch,
                                                                     capsys):
    from qchem_workbench.api.openapi import main

    monkeypatch.chdir(tmp_path)
    for argv in (["--out"], ["--", "-x.json"]):
        with pytest.raises(SystemExit) as stop:
            main(argv)
        assert stop.value.code == 2
    assert list(tmp_path.iterdir()) == []
    assert main([str(tmp_path / "api" / "openapi.json")]) == 0
    assert (tmp_path / "api" / "openapi.json").read_text(encoding="utf-8") == render()


def test_login_prompt_answers_are_declared_as_write_only_passwords(document):
    responses = document["components"]["schemas"]["AuthAnswerIn"]["properties"]["responses"]
    assert responses["items"] == {"type": "string", "format": "password", "writeOnly": True,
                                  "maxLength": 1024}


def test_the_connection_state_carries_a_prompt_count_and_no_prompt_text(document):
    fields = set(document["components"]["schemas"]["ConnectionOut"]["properties"])
    assert "waiting_prompts" in fields
    assert not fields & {"prompts", "fields", "instructions", "host_key"}
