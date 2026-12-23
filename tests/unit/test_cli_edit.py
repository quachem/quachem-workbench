"""qcw edit run and qcw edit commands, over the api_env service."""

import json

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli

WATER_XYZ = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


@pytest.fixture
def water_file(tmp_path):
    path = tmp_path / "water.xyz"
    path.write_text(WATER_XYZ, encoding="utf-8")
    return path


def _invoke(*args):
    result = CliRunner().invoke(cli.app, ["edit", *args])
    return result.exit_code, result.output


def test_edit_run_applies_each_command_and_writes_the_structure_and_its_log(cli_client,
                                                                           water_file, tmp_path):
    out, log = tmp_path / "edited.xyz", tmp_path / "edited.log"
    code, output = _invoke("run", str(water_file), "-c", "delete 3", "-c", "charge -1",
                           "--out", str(out), "--log-out", str(log), "--json")
    body = json.loads(output)
    assert (code, body["schema"], body["error"]) == (0, "qcw.edit.v1", None)
    assert [line["line"] for line in body["lines"]] == ["delete 3", "charge -1"]
    assert body["molecule"]["elements"] == ["O", "H"] and body["molecule"]["charge"] == -1
    # Deleting a hydrogen changes the formula, so the structure is named by its new one.
    assert out.read_text(encoding="utf-8").startswith("2\nHO\nO ")
    assert log.read_text(encoding="utf-8") == (
        f"# qcw editor log 1\n# start {WATER_HASH}\n"
        "delete 3  # script cli\ncharge -1  # script cli\n"
        f"# end {body['structures'][0]['content_hash']}\n")


def test_edit_run_reads_a_script_and_skips_its_comments(cli_client, water_file, tmp_path):
    script = tmp_path / "edits.txt"
    script.write_text("# shorten one bond\ndistance 1, 2, 0.9\n\n", encoding="utf-8")
    code, output = _invoke("run", str(water_file), "--script", str(script), "--json")
    assert (code, [line["message"] for line in json.loads(output)["lines"]]) == (
        0, ["distance 1-2 set to 0.9000 Å"])


def test_a_failing_line_stops_the_run_exits_2_and_writes_nothing(cli_client, water_file,
                                                                 tmp_path):
    out = tmp_path / "edited.xyz"
    code, output = _invoke("run", str(water_file), "-c", "unbond 2, 3", "-c", "charge 2",
                           "--out", str(out), "--json")
    body = json.loads(output)
    assert (code, body["error"], len(body["lines"])) == (
        2, '"unbond 2, 3": atoms 2 and 3 are not bonded', 1)
    assert not out.exists()


def test_a_window_command_is_refused_on_the_command_line(cli_client, water_file):
    code, output = _invoke("run", str(water_file), "-c", "tool draw", "--json")
    assert (code, json.loads(output)["error"]) == (
        2, '"tool draw": tool acts on the editor window, which the command line does not have')


def test_a_structure_that_a_calculation_cannot_use_is_reported_in_the_document(cli_client,
                                                                              water_file):
    code, output = _invoke("run", str(water_file), "-c", "charge 1", "--json")
    body = json.loads(output)
    assert (code, body["molecule"]) == (0, None)
    assert body["structures"][0]["v1_issues"] == [
        "an odd number of electrons (9) cannot be closed-shell; check the charge"]


def test_edit_run_closes_the_session_it_opened(cli_client, water_file):
    _invoke("run", str(water_file), "-c", "charge 2")
    assert len(cli_client.ctx.editor_sessions) == 0


def test_edit_commands_lists_every_command_with_its_usage(cli_client):
    code, output = _invoke("commands", "--json")
    body = json.loads(output)
    assert (code, body["schema"]) == (0, "qcw.edit-commands.v1")
    assert "distance <atom>, <atom>[, <length in Å>]" in [c["usage"] for c in body["commands"]]
    assert "within" in body["selection_keywords"]


def test_edit_run_replays_a_saved_log_before_its_commands(cli_client, water_file, tmp_path):
    log = tmp_path / "saved.log"
    log.write_text(f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3  # typed\n",
                   encoding="utf-8")
    code, output = _invoke("run", str(water_file), "--replay", str(log), "-c", "charge -1",
                           "--json")
    body = json.loads(output)
    assert (code, body["molecule"]["elements"], body["molecule"]["charge"]) == (0, ["O", "H"], -1)


def test_a_log_from_another_structure_stops_the_run_with_exit_2(cli_client, water_file,
                                                                tmp_path):
    log = tmp_path / "other.log"
    log.write_text("# qcw editor log 1\n# start sha256:" + "0" * 64 + "\ndelete 3\n",
                   encoding="utf-8")
    code, output = _invoke("run", str(water_file), "--replay", str(log), "--json")
    assert code == 2 and json.loads(output)["error"].startswith("other.log: the log starts from")


def test_edit_run_records_the_actor_in_the_log(cli_client, water_file):
    code, output = _invoke("run", str(water_file), "-c", "charge 2", "--actor", "agent-1",
                           "--json")
    assert (code, json.loads(output)["log"].splitlines()[2]) == (
        0, "charge 2  # script cli actor agent-1")


def test_an_actor_that_is_not_printable_ascii_exits_2(cli_client, water_file):
    code, output = _invoke("run", str(water_file), "-c", "charge 2", "--actor", "a\tb", "--json")
    assert (code, json.loads(output)["code"]) == (2, 2)


def test_a_structure_file_that_is_not_utf8_exits_2_without_opening_a_session(cli_client,
                                                                            tmp_path):
    bad = tmp_path / "bad.xyz"
    bad.write_bytes(b"\xff\xfe\x00")
    code, output = _invoke("run", str(bad), "--json")
    assert (code, json.loads(output)["schema"]) == (2, "qcw.error.v1")
    assert len(cli_client.ctx.editor_sessions) == 0


def test_a_file_the_editor_cannot_read_exits_2_with_its_reason(cli_client, tmp_path):
    bad = tmp_path / "bad.xyz"
    bad.write_text("4\n\nH 0 0 0\n", encoding="utf-8")
    code, output = _invoke("run", str(bad), "--json")
    assert (code, json.loads(output)["error"]) == (2, "XYZ header says 4 atoms but 1 were found")


def test_edit_run_without_json_prints_each_line_and_the_result(cli_client, water_file):
    code, output = _invoke("run", str(water_file), "-c", "del 3")
    assert code == 0
    assert output.splitlines()[:2] == ["> delete 3", "1 atom deleted"]


def test_edit_run_reports_what_undo_reverses(cli_client, water_file):
    code, output = _invoke("run", str(water_file), "-c", "del 3", "-c", "undo", "--json")
    assert (code, [line["message"] for line in json.loads(output)["lines"]]) == (
        0, ["1 atom deleted", "undid: delete 3"])


def test_edit_run_with_charge_replays_a_log_that_started_from_a_charged_structure(
        cli_client, water_file, tmp_path):
    first = json.loads(_invoke("run", str(water_file), "--charge", "2", "-c",
                               "distance 1, 2, 0.96", "--json")[1])
    log = tmp_path / "edits.log"
    log.write_text(first["log"], encoding="utf-8")
    code, output = _invoke("run", str(water_file), "--charge", "2", "--replay", str(log),
                           "--json")
    body = json.loads(output)
    assert (code, body["error"], body["molecule"]["charge"]) == (0, None, 2)
    assert body["structures"][0]["content_hash"] == first["structures"][0]["content_hash"]


def test_edit_run_opens_a_molecule_record_with_its_charge_and_bond_orders(cli_client, tmp_path):
    record = tmp_path / "start.json"
    record.write_text(json.dumps({
        "elements": ["C", "O", "H", "H"],
        "coordinates_angstrom": [[0, 0, 0], [0, 0, 1.21], [0, 0.94, -0.59], [0, -0.94, -0.59]],
        "bonds": [[0, 1, 2.0], [0, 2, 1.0], [0, 3, 1.0]], "charge": 1}), encoding="utf-8")
    code, output = _invoke("run", str(record), "--json")
    active = json.loads(output)["structures"][0]
    assert (code, active["charge"], active["bonds"]) == (
        0, 1, [[0, 1, 2.0], [0, 2, 1.0], [0, 3, 1.0]])


def test_edit_fetch_writes_the_mmcif_the_service_downloads(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from qchem_workbench.cli import common
    from qchem_workbench.cli.main import app

    class Client:
        def get(self, path, **params):
            assert (path, params) == ("/editor/fetch", {"pdb_id": "1l2y"})
            return {"file_name": "1L2Y.cif", "text": "data_1L2Y\n"}

    monkeypatch.setattr(common, "service", lambda actor, as_json: Client())
    out = tmp_path / "x.cif"
    result = CliRunner().invoke(app, ["edit", "fetch", "1l2y", "--out", str(out), "--json"])
    assert result.exit_code == 0, result.output
    assert out.read_text(encoding="utf-8") == "data_1L2Y\n"
