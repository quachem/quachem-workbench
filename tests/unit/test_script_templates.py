"""The starter templates of a script job: their declared header, that each compiles and reports
through qcw_script, the route that lists them and the command that writes one. Engine tests
run each template in the engine image (tests/engine)."""

import json

from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.script_templates import list_templates

runner = CliRunner()


def test_every_template_compiles_and_declares_its_title_description_and_device():
    for t in list_templates():
        compile(t.text, t.file_name, "exec")
        assert t.title and t.description.endswith(".") and t.device in ("cpu", "gpu"), t.id


def test_every_template_reports_through_qcw_script():
    assert all("qcw.report_energy(" in t.text for t in list_templates())


def test_every_template_reads_the_jobs_structure():
    assert [(t.id, t.needs_structure, "qcw.structure()" in t.text) for t in list_templates()] == [
        ("single-point", True, True), ("optimisation", True, True), ("opt-freq", True, True),
        ("uv-vis", True, True)]


def test_every_template_says_its_method_and_basis_are_examples():
    assert all("The method and basis set are examples" in t.text for t in list_templates())


def test_the_templates_use_the_presets_levels_of_theory():
    levels = {t.id: ('"b3lyp-d3bj"' in t.text, '"camb3lyp"' in t.text, '"def2-svp"' in t.text)
              for t in list_templates()}
    assert levels == {"single-point": (True, False, True), "optimisation": (True, False, True),
                      "opt-freq": (True, False, True), "uv-vis": (False, True, True)}


def test_the_templates_are_listed_in_the_order_of_the_presets():
    assert [t.id for t in list_templates()] == ["single-point", "optimisation", "opt-freq",
                                                "uv-vis"]


def test_the_template_route_lists_the_four_templates(api_env):
    out = api_env.client.get("/api/v1/script-templates", headers=api_env.auth()).json()
    assert [(t["id"], t["file_name"], t["device"]) for t in out] == [
        ("single-point", "single_point.py", "cpu"), ("optimisation", "optimisation.py", "cpu"),
        ("opt-freq", "opt_freq.py", "cpu"), ("uv-vis", "uv_vis.py", "cpu")]
    assert out[0]["text"] == list_templates()[0].text


def test_qcw_scripts_templates_writes_the_chosen_template(tmp_path):
    result = runner.invoke(cli.app, ["scripts", "templates", "--write", "single-point",
                                     "--out", str(tmp_path / "sp.py")])
    assert result.exit_code == 0, result.output
    assert "qcw.report_energy(" in (tmp_path / "sp.py").read_text(encoding="utf-8")


def test_qcw_scripts_templates_refuses_to_replace_a_file_without_force(tmp_path):
    (tmp_path / "sp.py").write_text("mine", encoding="utf-8")
    args = ["scripts", "templates", "--write", "single-point", "--out", str(tmp_path / "sp.py")]
    assert runner.invoke(cli.app, args).exit_code != 0
    assert (tmp_path / "sp.py").read_text(encoding="utf-8") == "mine"
    assert runner.invoke(cli.app, [*args, "--force"]).exit_code == 0


def test_qcw_scripts_templates_refuses_an_unknown_template(tmp_path):
    result = runner.invoke(cli.app, ["scripts", "templates", "--write", "nmr", "--json"])
    assert result.exit_code != 0 and "single-point" in json.loads(result.stdout)["error"]


def test_qcw_scripts_templates_lists_them_as_json():
    result = runner.invoke(cli.app, ["scripts", "templates", "--json"])
    body = json.loads(result.stdout)
    assert (body["schema"], [t["id"] for t in body["templates"]], body["written"]) == (
        "qcw.templates.v1", ["single-point", "optimisation", "opt-freq", "uv-vis"], None)
