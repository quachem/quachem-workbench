import json
import zipfile

from typer.testing import CliRunner

from qchem_workbench.cli import main as cli

runner = CliRunner()


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def test_molecule_prepare_builds_the_structure_from_smiles_and_writes_its_xyz_file(
        cli_client, tmp_path):
    out = tmp_path / "acetaldehyde.xyz"
    code, body = _invoke("molecule", "prepare", "--smiles", "CC=O", "--name", "acetaldehyde",
                         "--out", str(out))
    assert (code, body["formula"], body["out"]) == (0, "C2H4O", str(out))
    assert out.read_text(encoding="utf-8").startswith("7\nacetaldehyde\n")


def test_molecule_prepare_reads_a_file_by_its_extension(cli_client, tmp_path):
    water = tmp_path / "water.xyz"
    water.write_text("3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
    code, body = _invoke("molecule", "prepare", "--file", str(water))
    assert (code, body["formula"], body["warnings"]) == (0, "H2O", [])


def test_molecule_prepare_needs_exactly_one_source_and_a_known_extension(cli_client, tmp_path):
    assert _invoke("molecule", "prepare")[0] == 2
    assert _invoke("molecule", "prepare", "--smiles", "O", "--file", "x.xyz")[0] == 2
    other = tmp_path / "water.cif"
    other.write_text("x")
    code, body = _invoke("molecule", "prepare", "--file", str(other))
    assert code == 2 and "extension" in body["error"]


def test_molecule_prepare_refuses_a_structure_the_service_cannot_read_with_exit_2(cli_client):
    code, body = _invoke("molecule", "prepare", "--smiles", "not a smiles")
    assert code == 2 and "one line without spaces" in body["error"]


def test_molecule_prepare_does_not_replace_an_existing_file_without_force(cli_client, tmp_path):
    out = tmp_path / "x.xyz"
    out.write_text("keep")
    assert _invoke("molecule", "prepare", "--smiles", "O", "--out", str(out))[0] == 2
    assert out.read_text() == "keep"
    assert _invoke("molecule", "prepare", "--smiles", "O", "--out", str(out), "--force")[0] == 0


def test_project_export_writes_the_archive_with_its_methods_document(cli_client, tmp_path):
    out = tmp_path / "project.zip"
    code, body = _invoke("project", "export", "Test", "--out", str(out))
    assert (code, body["path"], body["bytes"]) == (0, str(out), out.stat().st_size)
    assert "project/METHODS.md" in zipfile.ZipFile(out).namelist()


def test_project_export_of_an_unknown_project_exits_2_and_writes_nothing(cli_client, tmp_path):
    out = tmp_path / "x.zip"
    code, _ = _invoke("project", "export", "Nope", "--out", str(out))
    assert code == 2 and not out.exists() and not (tmp_path / "x.zip.part").exists()


def test_project_export_does_not_replace_an_existing_file_without_force(cli_client, tmp_path):
    out = tmp_path / "x.zip"
    out.write_text("keep")
    assert _invoke("project", "export", "Test", "--out", str(out))[0] == 2
    assert out.read_text() == "keep"
    assert _invoke("project", "export", "Test", "--out", str(out), "--force")[0] == 0


def _fake_pubchem(cli_client, tmp_path, handler=None):
    import httpx

    from qchem_workbench.chem.pubchem import PubChemClient

    sent = []
    answer = {"PropertyTable": {"Properties": [{"CID": 177, "MolecularFormula": "C2H4O",
                                                "SMILES": "CC=O", "Charge": 0,
                                                "Title": "Acetaldehyde"}]}}
    cli_client.ctx.pubchem = PubChemClient(tmp_path / "c.json", transport=httpx.MockTransport(
        handler or (lambda r: sent.append(r.content) or httpx.Response(200, json=answer))))
    return sent


def test_molecule_lookup_prints_the_smiles_and_attributes_pubchem(cli_client, tmp_path):
    sent = _fake_pubchem(cli_client, tmp_path)
    code, body = _invoke("molecule", "lookup", "acetaldehyde")
    assert (code, body["smiles"], body["cid"]) == (0, "CC=O", 177)
    assert "PubChem" in body["attribution"] and sent == [b"name=acetaldehyde"]
    text = runner.invoke(cli.app, ["molecule", "lookup", "acetaldehyde"]).stdout
    assert "CC=O" in text and "https://pubchem.ncbi.nlm.nih.gov/compound/177" in text


def test_molecule_lookup_exits_2_without_sending_anything_while_lookup_is_off(cli_client, tmp_path):
    sent = _fake_pubchem(cli_client, tmp_path)
    assert _invoke("settings", "set", "--name-lookup", "off")[1]["settings"]["name_lookup"] is False
    code, body = _invoke("molecule", "lookup", "acetaldehyde")
    assert code == 2 and "turned off" in body["error"] and sent == []
    assert _invoke("settings", "set", "--name-lookup", "on")[1]["settings"]["name_lookup"] is True


def test_settings_set_refuses_a_name_lookup_value_that_is_not_on_or_off(cli_client):
    code, body = _invoke("settings", "set", "--name-lookup", "maybe")
    assert code == 2 and "--name-lookup must be on or off" in body["error"]
    assert "molecule name lookup" in runner.invoke(cli.app, ["settings", "show"]).stdout


def test_project_export_interrupted_with_ctrl_c_leaves_no_part_file(
        cli_client, tmp_path, monkeypatch):
    from qchem_workbench.cli.client import ServiceClient

    def interrupted(self, path, sink):
        sink.write(b"PK\x03\x04 the start of an archive")
        raise KeyboardInterrupt

    monkeypatch.setattr(ServiceClient, "download", interrupted)
    out = tmp_path / "x.zip"
    result = runner.invoke(cli.app, ["project", "export", "Test", "--out", str(out)])
    assert result.exit_code != 0
    assert not out.exists() and not (tmp_path / "x.zip.part").exists()


def test_molecule_prepare_names_each_separate_molecule_of_a_dotted_smiles_string(cli_client):
    result = runner.invoke(cli.app, ["molecule", "prepare", "--smiles", "O.C"])
    assert result.exit_code == 0
    assert "2 separate molecules: H2O, CH4; give each its own [[molecule]] entry" in result.stdout


def test_molecule_prepare_writes_one_file_per_molecule_without_a_shared_3d_frame(
        cli_client, tmp_path):
    out = tmp_path / "pair.xyz"
    code, body = _invoke("molecule", "prepare", "--smiles", "O.C", "--out", str(out))
    assert (body["formula"], body["xyz"], body["molecule"]) == ("CH6O", None, None)
    assert (code, body["out"], body["files"]) == (
        0, None, [str(tmp_path / "pair-1.xyz"), str(tmp_path / "pair-2.xyz")])
    assert (tmp_path / "pair-1.xyz").read_text(encoding="utf-8").startswith("3\n")
    assert (tmp_path / "pair-2.xyz").read_text(encoding="utf-8").startswith("5\n")
    assert not out.exists()


def test_molecule_check_prints_the_formula_of_a_readable_string(cli_client):
    code, body = _invoke("molecule", "check", "CCO")
    assert (code, body["ok"], body["formula"], body["atoms"], body["problems"]) == (
        0, True, "C2H6O", 9, [])
    assert runner.invoke(cli.app, ["molecule", "check", "CCO.O"]).stdout.strip() == (
        "C2H8O2, 12 atoms, 2 separate molecules")


def test_molecule_check_explains_the_digit_zero_and_exits_2(cli_client):
    code, body = _invoke("molecule", "check", "0")
    assert (code, body["ok"]) == (2, False)
    text = runner.invoke(cli.app, ["molecule", "check", "0"]).stdout
    assert "0 is the digit zero" in text and "type the capital letter O" in text


def test_molecule_draw_writes_an_svg_image_and_a_mol_block(cli_client, tmp_path):
    svg = tmp_path / "ethanol.svg"
    code, body = _invoke("molecule", "draw", "--smiles", "CCO", "--out", str(svg))
    assert (code, body["kind"]) == (0, "svg")
    assert svg.read_text(encoding="utf-8").lstrip().startswith("<?xml")
    mol = tmp_path / "ethanol.mol"
    assert _invoke("molecule", "draw", "--smiles", "CCO", "--molblock", "--out", str(mol))[0] == 0
    assert mol.read_text(encoding="utf-8").splitlines()[3].split()[:2] == ["3", "2"]


def test_molecule_draw_refuses_to_replace_a_file_without_force(cli_client, tmp_path):
    out = tmp_path / "x.svg"
    out.write_text("old")
    code, body = _invoke("molecule", "draw", "--smiles", "CCO", "--out", str(out))
    assert code == 2 and "--force" in body["error"] and out.read_text() == "old"


def test_molecule_draw_reads_an_xyz_file_and_writes_its_mol_block(cli_client, tmp_path):
    pair = tmp_path / "co.xyz"
    pair.write_text("2\nC-O\nC 0.000 0.000 0.000\nO 1.430 0.000 0.000\n")
    out = tmp_path / "co.mol"
    code, body = _invoke("molecule", "draw", "--file", str(pair), "--molblock", "--out", str(out))
    assert (code, body["kind"]) == (0, "molblock")
    assert out.read_text(encoding="utf-8").splitlines()[3].split()[:2] == ["2", "1"]


def test_molecule_draw_dark_uses_light_ink_and_the_default_uses_dark_ink(cli_client, tmp_path):
    light, dark = tmp_path / "light.svg", tmp_path / "dark.svg"
    assert _invoke("molecule", "draw", "--smiles", "CCO", "--out", str(light))[0] == 0
    assert _invoke("molecule", "draw", "--smiles", "CCO", "--dark", "--out", str(dark))[0] == 0
    assert "#1E232B" in light.read_text(encoding="utf-8").upper()
    assert "#E0E5ED" in dark.read_text(encoding="utf-8").upper()


def test_molecule_draw_exits_2_with_the_services_reason_for_text_rdkit_cannot_read(
        cli_client, tmp_path):
    code, body = _invoke("molecule", "draw", "--smiles", "O2", "--out", str(tmp_path / "x.svg"))
    assert code == 2 and "could not read" in body["error"]
    assert not (tmp_path / "x.svg").exists()


def test_molecule_draw_refuses_a_file_with_an_unknown_extension(cli_client, tmp_path):
    other = tmp_path / "water.cif"
    other.write_text("x")
    code, body = _invoke("molecule", "draw", "--file", str(other), "--out", str(tmp_path / "x.svg"))
    assert code == 2 and ".mol, .xyz" in body["error"]


def test_molecule_lookup_prints_every_match_with_its_cid(cli_client, tmp_path):
    rows = [{"CID": 702, "Title": "Ethanol", "SMILES": "CCO", "MolecularFormula": "C2H6O",
             "Charge": 0},
            {"CID": 6432036, "Title": "Ethanol-d", "SMILES": "[2H]OCC",
             "MolecularFormula": "C2H6O", "Charge": 0}]
    import httpx

    _fake_pubchem(cli_client, tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": rows}}))
    text = runner.invoke(cli.app, ["molecule", "lookup", "ethanol"]).stdout
    assert "Ethanol  C2H6O  CCO  CID 702" in text
    assert "Ethanol-d  C2H6O  [2H]OCC  CID 6432036" in text


def test_basis_list_finds_a_basis_set_by_a_loose_name(cli_client):
    code, body = _invoke("basis", "list", "--query", "DEF2 tzvpp")
    assert (code, body["matches"][0]) == (0, {"name": "def2-tzvpp", "display": "def2-TZVPP"})
    assert runner.invoke(cli.app, ["basis", "list", "--query", "def2 tzvpp"]).stdout.splitlines()[
        1].startswith("Matches: def2-TZVPP")


def test_basis_check_names_the_missing_element_and_exits_2(cli_client):
    code, body = _invoke("basis", "check", "6-31g", "--elements", "C,H,I")
    assert (code, body["ok"], body["message"].startswith("6-31g does not cover I")) == (
        2, False, True)
    assert _invoke("basis", "check", "def2-tzvp", "--elements", "C,H")[0] == 0
