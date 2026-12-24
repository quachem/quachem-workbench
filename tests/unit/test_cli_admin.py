import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from typer.testing import CliRunner

from qchem_workbench.cli import admin_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.jobs.approval import ApprovalLimits

runner = CliRunner()
GUIDE = Path(admin_cmds.__file__).with_name("guide.md")


def _invoke(*args, **kwargs):
    result = runner.invoke(cli.app, [*args, "--json"], **kwargs)
    return result.exit_code, json.loads(result.stdout)


def test_targets_set_changes_the_limit_and_the_run_windows(cli_client):
    code, body = _invoke("targets", "set", "local", "--max-concurrent", "2",
                         "--window", "mon-fri 20:00-07:00", "--window", "sat,sun 00:00-24:00")
    assert code == 0
    assert body["target"]["config"]["max_concurrent"] == 2
    assert body["target"]["config"]["run_windows"] == ["mon-fri 20:00-07:00",
                                                       "sat,sun 00:00-24:00"]


def test_targets_set_jobs_per_gpu_saves_how_many_jobs_share_a_gpu(cli_client):
    code, body = _invoke("targets", "set", "local", "--jobs-per-gpu", "3")
    assert code == 0
    assert body["target"]["config"]["jobs_per_gpu"] == 3


def test_targets_set_all_cpus_returns_to_the_default(cli_client):
    _invoke("targets", "set", "local", "--cpus-per-job", "4")
    code, body = _invoke("targets", "set", "local", "--all-cpus")
    assert body["target"]["config"]["cpus_per_job"] is None


def test_targets_list_answers_at_once_with_an_unchecked_target_as_unknown_and_checking(
        cli_client):
    code, body = _invoke("targets", "list")
    assert [(t["name"], t["available"], t["checking"]) for t in body["targets"]] == [
        ("local", None, True)]
    text = runner.invoke(cli.app, ["targets", "list"]).stdout
    assert text.startswith("local (local-docker): not checked yet; checking now\n")


def test_targets_list_shows_a_checked_target_as_reachable(cli_client):
    _invoke("targets", "list")
    cli_client.tick()  # the scheduler's pass checks the target
    code, body = _invoke("targets", "list")
    assert [(t["name"], t["available"]) for t in body["targets"]] == [("local", True)]
    assert "reachable (checked " in runner.invoke(cli.app, ["targets", "list"]).stdout


def test_targets_list_names_the_reason_a_target_cannot_be_reached(cli_client):
    cli_client.executor.reachable = False
    _invoke("targets", "list")
    cli_client.tick()
    text = runner.invoke(cli.app, ["targets", "show", "local"]).stdout
    assert "cannot be reached: Docker Desktop is not running" in text


def test_targets_set_without_a_change_exits_2(cli_client):
    code, body = _invoke("targets", "set", "local")
    assert code == 2 and "give at least one setting" in body["error"]


def test_targets_show_of_an_unknown_target_names_the_targets(cli_client):
    code, body = _invoke("targets", "show", "cluster")
    assert code == 2 and body["error"] == ("there is no compute target named 'cluster'; the "
                                           "targets are local")


def test_settings_set_notify_replaces_the_notified_events(cli_client):
    code, body = _invoke("settings", "set", "--notify", "job_failed", "--notify", "set_ended")
    assert code == 0 and body["settings"]["notifications"]["kinds"] == ["job_failed",
                                                                        "set_ended"]
    code, body = _invoke("settings", "set", "--notify", "everything")
    assert code == 2 and "--notify must be one of" in body["error"]


def test_settings_set_changes_the_engine_image(cli_client):
    code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    assert code == 0 and body["settings"]["engine_image"] == "qcw-engine:custom"


def test_settings_email_then_email_password_from_the_environment(cli_client, monkeypatch):
    stored = {}

    class Notifier:
        def store_password(self, username, password, then=None):
            stored[username] = password
            if then is not None:
                then()

        def status(self):
            return "notifications by desktop and email"

    cli_client.ctx.notifier = Notifier()
    code, body = _invoke("settings", "email", "--smtp-host", "smtp.example.org", "--username",
                         "lab@example.org", "--from-address", "lab@example.org",
                         "--to-address", "me@example.org")
    assert body["settings"]["notifications"]["email"]["smtp_host"] == "smtp.example.org"
    monkeypatch.setenv("QCW_SMTP_PASSWORD", "s3cret-pass")
    code, body = _invoke("settings", "email-password", "--from-env", "QCW_SMTP_PASSWORD")
    assert code == 0 and stored == {"lab@example.org": "s3cret-pass"}
    assert "s3cret-pass" not in json.dumps(body)


def test_email_password_from_an_unset_variable_exits_2(cli_client, monkeypatch):
    monkeypatch.delenv("QCW_SMTP_PASSWORD", raising=False)
    code, body = _invoke("settings", "email-password", "--from-env", "QCW_SMTP_PASSWORD")
    assert code == 2 and "QCW_SMTP_PASSWORD is not set" in body["error"]


def test_approvals_list_shows_the_waiting_jobs_and_where_to_approve_them(cli_client):
    cli_client.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    cli_client.submit(2)
    code, body = _invoke("approvals", "list")
    assert len(body["jobs"]) == 2
    assert body["approve_in"] == ("the workbench window: run qcw open, or open "
                                  "http://127.0.0.1:8765/approvals")


def test_index_rebuild_reports_the_projects_and_jobs_it_found(cli_client):
    cli_client.submit(1)
    code, body = _invoke("index", "rebuild")
    assert (code, body["projects"], body["jobs"]) == (0, 1, 1)


def test_open_opens_the_sign_in_file_in_the_browser_without_a_code_on_its_command_line(cli_client,
                                                                        monkeypatch):
    opened = []
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: opened.append(url) or True)
    code, body = _invoke("open")
    assert code == 0 and body == {"schema": "qcw.open.v1", "opened": True, "url": None,
                                  "started_service": False}
    assert opened[0].startswith("file:///") and opened[0].endswith(".html")
    assert "code=" not in opened[0]


def test_open_print_url_prints_the_sign_in_files_url_instead(cli_client, monkeypatch):
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: (_ for _ in ()).throw(
        AssertionError("the browser must not open")))
    code, body = _invoke("open", "--print-url")
    assert body["opened"] is False and body["url"].startswith("file:///")
    assert "code=" not in body["url"]


def test_open_signs_in_to_the_interface_unless_another_page_is_named(cli_client, monkeypatch):
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    for args, landing in (((), "next=/"), (("--page", "/#/approvals"), "next=/%23/approvals")):
        code, body = _invoke("open", "--print-url", *args)
        page = Path(url2pathname(urlparse(body["url"]).path)).read_text(encoding="utf-8")
        assert landing in page and "next=/approvals" not in page


def test_the_guide_covers_the_spec_workflows_and_the_data_handling_notice():
    code, body = _invoke("guide")
    text = body["text"]
    for heading in ("Run an optimisation then frequencies", "Compare isomers",
                    "Schedule a batch overnight", "Approval", "Data handling"):
        assert heading in text
    assert "QCW_ACTOR" in text and "model provider" in text


def test_every_command_in_the_guide_exists():
    commands = re.findall(r"^qcw ([a-z-]+(?: [a-z-]+)?)", GUIDE.read_text(encoding="utf-8"),
                          re.MULTILINE)
    assert commands
    for command in commands:
        words = command.split()
        result = runner.invoke(cli.app, [*words, "--help"])
        if result.exit_code != 0:  # a one-word command followed by an argument
            result = runner.invoke(cli.app, [words[0], "--help"])
        assert result.exit_code == 0, command


def _guide_section(heading: str) -> str:
    text = GUIDE.read_text(encoding="utf-8")
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def _schema_nodes():
    """Every schema object in the published JSON Schemas and the OpenAPI document, with the
    definitions each one's references point into."""
    root = Path(__file__).parents[2] / "docs"
    documents = [json.loads(p.read_text(encoding="utf-8"))
                 for p in (root / "schemas").rglob("*.json")]
    api = json.loads((root / "api" / "openapi.json").read_text(encoding="utf-8"))
    return [(d, d.get("$defs", {})) for d in documents] + [
        (s, api["components"]["schemas"]) for s in api["components"]["schemas"].values()]


def _walk(node, defs):
    """The object schemas a schema node can be: through references, anyOf, oneOf, allOf and
    array items."""
    if not isinstance(node, dict):
        return
    if "$ref" in node:
        yield from _walk(defs.get(node["$ref"].rsplit("/", 1)[-1]), defs)
    for key in ("anyOf", "oneOf", "allOf"):
        for part in node.get(key, []):
            yield from _walk(part, defs)
    if "items" in node:
        yield from _walk(node["items"], defs)
    if "properties" in node:
        yield node


def _resolves(path: list[str], nodes) -> bool:
    """True when some published schema has the field path, for example jobs, is_minimum."""
    def down(node, defs, rest):
        if not rest:
            return True
        return any(rest[0] in obj["properties"] and down(obj["properties"][rest[0]], defs, rest[1:])
                   for obj in _walk(node, defs))
    def everywhere(node, defs):
        yield node
        if isinstance(node, dict):
            for value in node.values():
                yield from everywhere(value, defs)
        elif isinstance(node, list):
            for value in node:
                yield from everywhere(value, defs)
    return any(down(n, defs, path) for schema, defs in nodes for n in everywhere(schema, defs))


def _enum_values(nodes) -> set[str]:
    found: set[str] = set()
    def collect(node):
        if isinstance(node, dict):
            found.update(v for v in node.get("enum", []) if isinstance(v, str))
            if isinstance(node.get("const"), str):
                found.add(node["const"])
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)
    for schema, _ in nodes:
        collect(schema)
    return found


def test_every_json_field_and_value_the_guide_names_is_in_the_published_schemas(cli_client):
    nodes = _schema_nodes()
    values = _enum_values(nodes)
    code, body = _invoke("edit", "commands")
    edit_commands = {c["name"] for c in body["commands"]}
    unknown = []
    for token in re.findall(r"`([^`\n]+)`", GUIDE.read_text(encoding="utf-8")):
        if token.startswith(("qcw", "-", "QCW_", "[[")) or " " in token or "=" in token:
            continue  # a command, an option, an environment variable or TOML
        if token.startswith('"'):
            if token.strip('"') not in values:
                unknown.append(token)
        elif token in values or token in edit_commands:
            continue
        elif not _resolves(token.replace("[0]", "").split("."), nodes):
            unknown.append(token)
    assert unknown == []


def test_the_guide_says_a_held_job_reads_approval_pending_as_the_submit_document_shows(
        cli_client, tmp_path):
    from helpers import two_molecule_input

    cli_client.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    code, body = _invoke("submit", str(two_molecule_input(tmp_path)),
                         "--out", str(tmp_path / "held"))
    assert (code, body["approval_required"]) == (0, True)
    assert [(j["approval"], j["holds"]) for j in body["jobs"]] == [("pending", []),
                                                                    ("pending", [])]
    rejected = body["jobs"][0]["job_id"]
    cli_client.ctx.manager.reject(rejected, route="interface")
    cli_client.ctx.manager.tick()
    code, shown = _invoke("jobs", "show", rejected)
    assert (shown["job"]["approval"], shown["job"]["state"]) == ("rejected", "cancelled")
    approval = _guide_section("Approval")
    assert '`approval` is `"pending"`' in approval
    assert "holds` include `awaiting_approval`" not in approval
    assert ('its `approval` becomes `"rejected"` and the service cancels it, so its `state` '
            'becomes `"cancelled"`') in approval


def test_the_guide_describes_no_command_as_still_to_come():
    text = GUIDE.read_text(encoding="utf-8")
    assert re.findall(r"[^.]*\b(?:arrives? with|to come|not yet available)\b[^.]*\.", text) == []


def test_schemas_lists_every_published_document(cli_client):
    code, body = _invoke("schemas")
    assert "qcw.run.v1" in body["schemas"] and "records/result" in body["schemas"]


def test_exit_codes_follow_the_cause_of_a_503_or_507_not_the_status_alone():
    from qchem_workbench.cli.client import ApiError
    from qchem_workbench.cli.common import exit_code

    cases = [(503, "engine_unavailable", 4), (503, "settings_unusable", 8),
             (503, "keyring_unavailable", 8), (503, "not_ready", 5), (503, None, 5),
             (503, "editor_sessions_full", 5), (507, "storage_full", 7), (507, None, 7),
             (404, None, 2), (500, None, 1)]
    assert [exit_code(ApiError(s, "m", r)) for s, r, _ in cases] == [c for _, _, c in cases]


def test_an_unusable_settings_file_exits_8_and_names_the_file_not_the_engine(cli_client):
    cli_client.ctx.settings.path.write_text("{not json", encoding="utf-8")
    code, body = _invoke("settings", "show")
    assert code == 8 and "settings.json is unusable" in body["error"]
    assert "engine" not in body["error"]


def test_a_full_disk_exits_7_with_the_services_message(cli_client, tmp_path, monkeypatch):
    from qchem_workbench.storage.base import StorageFull

    def full(*args, **kwargs):
        raise StorageFull(f"the disk that holds {tmp_path} is full (No space left on device)")
    monkeypatch.setattr(cli_client.ctx.storage, "rebuild_index", full)
    code, body = _invoke("index", "rebuild")
    assert (code, body["error"]) == (7, f"the disk that holds {tmp_path} is full (No space "
                                        "left on device)")


def test_a_service_error_names_its_reason_in_the_response(cli_client):
    cli_client.ctx.settings.path.write_text("{not json", encoding="utf-8")
    response = cli_client.client.get("/api/v1/settings", headers=cli_client.auth())
    assert response.status_code == 503 and response.json()["reason"] == "settings_unusable"


def test_an_actor_label_that_is_not_printable_ascii_exits_2_before_any_request(monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "caf\u00e9-agent")
    code, body = _invoke("index", "rebuild")
    assert (code, body["error"]) == (2, "--actor (or QCW_ACTOR) must be 1 to 100 printable "
                                        "ASCII characters, such as claude-code")


def _no_service(monkeypatch, tmp_path, calls):
    from qchem_workbench.cli import common
    from qchem_workbench.cli.client import ServiceNotRunning

    def factory(actor, autostart=True, demo=False):
        calls.append(autostart)
        raise ServiceNotRunning("the workbench service is not running; start it with: "
                                "qcw service start")

    monkeypatch.setattr(common, "CLIENT_FACTORY", factory)
    monkeypatch.setenv("QCW_HOME", str(tmp_path))


def test_settings_set_without_a_running_service_saves_the_setting_and_starts_nothing(
        monkeypatch, tmp_path):
    calls = []
    _no_service(monkeypatch, tmp_path, calls)
    code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    assert code == 0 and body["settings"]["engine_image"] == "qcw-engine:custom"
    assert calls == [False]  # the command asked for a client that never starts the service
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["engine_image"] == "qcw-engine:custom"


def test_settings_set_without_a_running_service_logs_the_change_as_a_command_line_change(
        monkeypatch, tmp_path):
    _no_service(monkeypatch, tmp_path, [])
    _invoke("settings", "set", "--desktop", "off", "--actor", "claude-code")
    entry = json.loads((tmp_path / "changes.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert (entry["route"], entry["actor"], entry["kind"]) == ("cli", "claude-code", "settings")
    assert entry["data"] == {"notifications": {
        "desktop": False, "email": None,
        "kinds": ["job_finished", "job_failed", "job_cancelled", "set_ended",
                  "approval_needed"]}}


def test_settings_set_without_a_running_service_keeps_the_other_notification_settings(
        monkeypatch, tmp_path):
    _no_service(monkeypatch, tmp_path, [])
    _invoke("settings", "set", "--notify", "job_failed")
    code, body = _invoke("settings", "set", "--desktop", "off")
    assert code == 0
    assert body["settings"]["notifications"]["kinds"] == ["job_failed"]
    assert body["settings"]["notifications"]["desktop"] is False


def test_settings_set_without_a_running_service_recovers_an_unusable_settings_file_like_the_service(
        monkeypatch, tmp_path):
    _no_service(monkeypatch, tmp_path, [])
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")
    code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    assert code == 0 and body["settings"]["engine_image"] == "qcw-engine:custom"
    kinds = [json.loads(line)["kind"] for line in
             (tmp_path / "changes.jsonl").read_text(encoding="utf-8").splitlines()]
    assert kinds == ["settings_recovered", "settings"]


def test_settings_set_notify_without_a_running_service_refuses_an_unusable_settings_file(
        monkeypatch, tmp_path):
    _no_service(monkeypatch, tmp_path, [])
    (tmp_path / "settings.json").write_text("{not json", encoding="utf-8")
    code, body = _invoke("settings", "set", "--desktop", "off")
    assert code == 8 and "settings.json is unusable" in body["error"]


def test_settings_set_with_a_service_of_another_version_still_exits_5(monkeypatch, tmp_path):
    from qchem_workbench.cli import common
    from qchem_workbench.cli.client import ServiceUnavailable

    def factory(actor, autostart=True, demo=False):
        raise ServiceUnavailable("the running workbench service is version 0.0.1")

    monkeypatch.setattr(common, "CLIENT_FACTORY", factory)
    monkeypatch.setenv("QCW_HOME", str(tmp_path))
    code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    assert code == 5 and not (tmp_path / "settings.json").exists()


def _real_client_factory(monkeypatch, tmp_path):
    from qchem_workbench.cli import common
    from qchem_workbench.cli.client import connect
    from qchem_workbench.service.home import Home

    monkeypatch.setattr(common, "CLIENT_FACTORY",
                        lambda actor, autostart=True, demo=False: connect(
                            Home(tmp_path), actor, autostart=False))
    monkeypatch.setenv("QCW_HOME", str(tmp_path))


def test_settings_set_exits_5_and_writes_nothing_while_the_service_lock_is_held_unanswered(
        monkeypatch, tmp_path):
    from qchem_workbench.service.lock import InstanceLock

    _real_client_factory(monkeypatch, tmp_path)
    holder = InstanceLock(tmp_path / "service.lock")
    assert holder.acquire()
    try:
        code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    finally:
        holder.release()
    assert code == 5 and "starting or does not answer" in body["error"]
    assert not (tmp_path / "settings.json").exists()


def test_settings_set_with_no_service_holds_the_service_lock_while_it_writes(
        monkeypatch, tmp_path):
    from qchem_workbench.service import settings as settings_module
    from qchem_workbench.service.lock import InstanceLock

    _real_client_factory(monkeypatch, tmp_path)
    during = []
    real_update = settings_module.SettingsStore.update

    def update(self, **changes):
        probe = InstanceLock(tmp_path / "service.lock")
        during.append(probe.acquire())  # False while the command holds the lock
        if during[-1]:
            probe.release()
        return real_update(self, **changes)

    monkeypatch.setattr(settings_module.SettingsStore, "update", update)
    code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    assert code == 0 and during == [False]
    probe = InstanceLock(tmp_path / "service.lock")
    assert probe.acquire()  # released afterwards
    probe.release()


def test_open_with_an_actor_label_is_refused_and_opens_no_browser(cli_client, monkeypatch):
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: (_ for _ in ()).throw(
        AssertionError("the browser must not open")))
    monkeypatch.setenv("QCW_ACTOR", "claude-code")
    code, body = _invoke("open")
    assert code != 0 and "actor label" in body["error"]


def test_targets_set_gpu_memory_saves_each_gpu_jobs_share_in_gb(cli_client):
    code, body = _invoke("targets", "set", "local", "--gpu-memory", "3")
    assert code == 0
    assert body["target"]["config"]["gpu_memory_gb"] == 3


def test_targets_set_default_gpu_memory_returns_to_the_default_share(cli_client):
    _invoke("targets", "set", "local", "--gpu-memory", "3")
    code, body = _invoke("targets", "set", "local", "--default-gpu-memory")
    assert body["target"]["config"]["gpu_memory_gb"] is None


def test_targets_set_refuses_a_gpu_memory_share_below_a_quarter_gb(cli_client):
    code, _ = _invoke("targets", "set", "local", "--gpu-memory", "0.1")
    assert code != 0
