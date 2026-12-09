"""qcw_script, the helper a script uses to read its structure and inputs and to report values,
inside the workbench and outside it."""

import json

import pytest

import qcw_script as qcw

WATER_XYZ = "3\nwater charge=0 multiplicity=1\nO 0 0 0.117\nH 0 0.757 -0.467\nH 0 -0.757 -0.467\n"


@pytest.fixture(autouse=True)
def outside_the_workbench(monkeypatch):
    for name in (qcw.REPORT_VAR, qcw.INPUTS_VAR, qcw.STRUCTURE_VAR, qcw.PROGRESS_VAR):
        monkeypatch.delenv(name, raising=False)


def test_report_energy_appends_one_json_line_to_the_report_file(tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_REPORT", str(tmp_path / "r.jsonl"))
    qcw.report_energy(-76.4, label="SCF energy", method="HF/STO-3G")
    assert json.loads((tmp_path / "r.jsonl").read_text()) == {
        "type": "energy", "label": "SCF energy", "energy_hartree": -76.4, "method": "HF/STO-3G"}


def test_each_report_is_appended_as_its_own_line(tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_REPORT", str(tmp_path / "r.jsonl"))
    qcw.report_value("converged", True)
    qcw.report_value("steps", 12)
    lines = [json.loads(line) for line in (tmp_path / "r.jsonl").read_text().splitlines()]
    assert lines == [{"type": "value", "label": "converged", "value": True, "unit": None},
                     {"type": "value", "label": "steps", "value": 12, "unit": None}]


def test_outside_the_workbench_a_report_is_printed(capsys):
    qcw.report_value("gap", 0.21, unit="hartree")
    assert capsys.readouterr().out == "qcw_script: value gap = 0.21 hartree\n"


def test_structure_reads_the_jobs_structure_file(tmp_path, monkeypatch):
    (tmp_path / "structure.xyz").write_text(WATER_XYZ)
    monkeypatch.setenv("QCW_SCRIPT_STRUCTURE", str(tmp_path / "structure.xyz"))
    s = qcw.structure()
    assert (s.elements, s.charge, s.spin, s.atom[1]) == (
        ("O", "H", "H"), 0, 0, ("H", (0.0, 0.757, -0.467)))


def test_structure_takes_the_charge_and_multiplicity_from_the_comment_line(tmp_path,
                                                                         monkeypatch):
    (tmp_path / "structure.xyz").write_text("1\noxygen cation charge=1 multiplicity=2\n"
                                            "O 0 0 0\n")
    monkeypatch.setenv("QCW_SCRIPT_STRUCTURE", str(tmp_path / "structure.xyz"))
    s = qcw.structure()
    assert (s.name, s.charge, s.multiplicity, s.spin) == ("oxygen cation", 1, 2, 1)


def test_outside_the_workbench_structure_reads_structure_xyz_in_the_working_folder(
        tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "structure.xyz").write_text(WATER_XYZ)
    assert qcw.structure().name == "water"


def test_outside_the_workbench_without_structure_xyz_the_error_says_how_to_add_one(
        tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="write one there"):
        qcw.structure()


def test_a_job_without_a_molecule_says_so_when_the_script_asks_for_one(monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_STRUCTURE", "")
    with pytest.raises(FileNotFoundError, match="has no molecule"):
        qcw.structure()


def test_input_path_points_into_the_jobs_inputs_folder(monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_INPUTS", "/bundle/inputs")
    assert qcw.input_path("a.csv").as_posix() == "/bundle/inputs/a.csv"


def test_outside_the_workbench_input_path_is_the_name_in_the_working_folder():
    assert qcw.input_path("a.csv").as_posix() == "a.csv"


def test_report_structure_takes_a_pyscf_like_molecule(tmp_path, monkeypatch):
    class Mol:
        elements, charge, spin = ["O", "H", "H"], 0, 0

        def atom_coords(self, unit):
            assert unit == "Angstrom"
            return [[0, 0, 0.1], [0, 0.7, -0.4], [0, -0.7, -0.4]]
    monkeypatch.setenv("QCW_SCRIPT_REPORT", str(tmp_path / "r.jsonl"))
    qcw.report_structure(Mol(), label="opt")
    line = json.loads((tmp_path / "r.jsonl").read_text())
    assert (line["elements"], line["multiplicity"], line["coordinates_angstrom"][1]) == (
        ["O", "H", "H"], 1, [0.0, 0.7, -0.4])


def test_report_structure_takes_a_list_of_atoms_with_its_charge(tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_REPORT", str(tmp_path / "r.jsonl"))
    qcw.report_structure([("O", (0, 0, 0)), ("H", (0, 0, 0.97))], label="OH-", charge=-1)
    line = json.loads((tmp_path / "r.jsonl").read_text())
    assert (line["charge"], line["multiplicity"], line["elements"]) == (-1, 1, ["O", "H"])


def test_a_label_over_120_characters_is_refused_in_the_script():
    with pytest.raises(ValueError, match="120"):
        qcw.report_energy(-1.0, label="x" * 121)


def test_an_energy_that_is_not_a_finite_number_is_refused_in_the_script():
    with pytest.raises(ValueError, match="finite"):
        qcw.report_energy(float("nan"), label="E")


def test_the_helper_imports_only_the_standard_library():
    import ast
    import sys
    tree = ast.parse(open(qcw.__file__, encoding="utf-8").read())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)
             for a in n.names}
    names |= {n.module.split(".")[0] for n in ast.walk(tree)
              if isinstance(n, ast.ImportFrom) and n.module}
    assert names <= set(sys.stdlib_module_names) | {"__future__"}


def test_in_a_job_structure_reads_the_charge_and_multiplicity_from_structure_json(
        tmp_path, monkeypatch):
    (tmp_path / "structure.xyz").write_text("2\nhydroxide\nO 0 0 0\nH 0 0 0.97\n")
    (tmp_path / "structure.json").write_text(json.dumps({
        "elements": ["O", "H"], "coordinates_angstrom": [[0, 0, 0], [0, 0, 0.97]],
        "charge": -1, "multiplicity": 1, "name": "hydroxide"}))
    monkeypatch.setenv("QCW_SCRIPT_STRUCTURE", str(tmp_path / "structure.xyz"))
    s = qcw.structure()
    assert (s.name, s.elements, s.charge, s.spin, s.atom[1]) == (
        "hydroxide", ("O", "H"), -1, 0, ("H", (0.0, 0.0, 0.97)))
