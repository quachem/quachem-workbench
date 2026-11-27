import json
from pathlib import Path

from helpers import EXAMPLE, runner, two_molecule_input

from qchem_workbench.cli.documents import DOCUMENTS, json_schemas

PUBLISHED = Path(__file__).parents[2] / "docs" / "schemas"


def test_every_published_schema_matches_the_models_that_produce_it():
    generated = json_schemas()
    on_disk = {str(p.relative_to(PUBLISHED).with_suffix("")).replace("\\", "/"):
               json.loads(p.read_text(encoding="utf-8"))
               for p in PUBLISHED.rglob("*.json")}
    assert on_disk == generated


def test_every_document_schema_names_its_own_schema_string():
    for name, model in DOCUMENTS.items():
        schema = model.model_json_schema(by_alias=True)
        assert schema["properties"]["schema"]["const"] == name
        assert name.startswith("qcw.") and name.endswith(".v1")


def test_the_run_document_of_a_timed_out_run_matches_its_published_schema(cli_client,
                                                                           tmp_path):
    from qchem_workbench.cli import main as cli

    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path / "results"),
                                     "--timeout", "0", "--json"])
    assert result.exit_code == 6
    document = json.loads(result.stdout)
    assert [j["status"] for j in document["jobs"]] == ["waiting"]
    DOCUMENTS["qcw.run.v1"].model_validate(document)


def test_the_run_document_of_an_interrupted_run_matches_its_published_schema(
        cli_client, tmp_path, monkeypatch):
    from qchem_workbench.cli import job_cmds
    from qchem_workbench.cli import main as cli

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(job_cmds, "wait_for", interrupt)
    result = runner.invoke(cli.app, ["run", str(two_molecule_input(tmp_path)),
                                     "--out", str(tmp_path / "out"), "--json"])
    assert result.exit_code == 130
    document = json.loads(result.stdout)
    assert [j["status"] for j in document["jobs"]] == ["cancelled", "cancelled"]
    DOCUMENTS["qcw.run.v1"].model_validate(document)
