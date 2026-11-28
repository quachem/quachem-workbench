from pathlib import Path

import pytest

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.edit_history import EditHistory
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import load_job_input, parse_job_input

EXAMPLE = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"


def write(tmp_path, text):
    path = tmp_path / "job.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_example_input_loads_one_water_molecule_for_opt_freq():
    job = load_job_input(EXAMPLE)
    assert job.calculation.task == Task.OPT_FREQ
    [mol] = build_molecules(job)
    assert mol.name == "water" and mol.elements == ("O", "H", "H")


def test_xyz_file_is_read_relative_to_the_input_file(tmp_path):
    (tmp_path / "h2.xyz").write_text("2\nH2\nH 0 0 0\nH 0 0 0.74\n", encoding="utf-8")
    job = load_job_input(write(tmp_path, '[calculation]\ntask = "single-point"\n'
                               '[[molecule]]\nname = "h2"\nxyz_file = "h2.xyz"\n'))
    [mol] = build_molecules(job)
    assert mol.coordinates_angstrom[1] == (0.0, 0.0, 0.74)


def test_molecule_with_two_sources_is_rejected(tmp_path):
    path = write(tmp_path, '[calculation]\ntask = "opt"\n'
                 '[[molecule]]\nname = "x"\nsmiles = "O"\nxyz = "H 0 0 0"\n')
    with pytest.raises(InputError, match="exactly one of xyz, xyz_file or smiles"):
        load_job_input(path)


def test_unknown_task_is_rejected_with_the_file_name(tmp_path):
    path = write(tmp_path, '[calculation]\ntask = "md"\n[[molecule]]\nname = "x"\nsmiles = "O"\n')
    with pytest.raises(InputError, match=r"job\.toml"):
        load_job_input(path)


def test_input_without_molecules_is_rejected(tmp_path):
    with pytest.raises(InputError, match="at least one"):
        load_job_input(write(tmp_path, '[calculation]\ntask = "opt"\n'))


def test_invalid_molecule_error_names_the_molecule(tmp_path):
    path = write(tmp_path, '[calculation]\ntask = "opt"\n'
                 '[[molecule]]\nname = "oh"\nxyz = "O 0 0 0\\nH 0 0 0.97"\n')
    with pytest.raises(InputError, match=r"job\.toml: molecule 'oh'.*odd number of electrons"):
        build_molecules(load_job_input(path))


def test_missing_input_file_is_reported(tmp_path):
    with pytest.raises(InputError, match="not found"):
        load_job_input(tmp_path / "missing.toml")


CALC = '[calculation]\ntask = "opt"\n'


def test_misspelled_top_level_section_is_rejected_with_its_name(tmp_path):
    path = write(tmp_path, '[calculations]\ntask = "opt"\n'
                 '[[molecule]]\nname = "x"\nsmiles = "O"\n')
    with pytest.raises(InputError, match=r"job\.toml has an unknown section \[calculations\]; "
                       r"a job input has \[calculation\] and \[\[molecule\]\]"):
        load_job_input(path)


def test_multiplicity_with_a_smiles_source_is_rejected(tmp_path):
    path = write(tmp_path, CALC + '[[molecule]]\nname = "x"\nsmiles = "O"\nmultiplicity = 3\n')
    with pytest.raises(InputError, match="multiplicity is taken from the SMILES string"):
        build_molecules(load_job_input(path))


def test_input_file_that_is_not_utf8_is_reported(tmp_path):
    path = tmp_path / "job.toml"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(InputError, match=r"job\.toml: .*UTF-8"):
        load_job_input(path)


def test_smiles_charge_that_contradicts_the_input_charge_is_rejected(tmp_path):
    path = write(tmp_path, CALC + '[[molecule]]\nname = "nh4"\nsmiles = "[NH4+]"\ncharge = 0\n')
    with pytest.raises(InputError, match="charge 0 contradicts the SMILES formal charge 1"):
        build_molecules(load_job_input(path))


def test_missing_xyz_file_is_reported(tmp_path):
    path = write(tmp_path, CALC + '[[molecule]]\nname = "h2"\nxyz_file = "absent.xyz"\n')
    with pytest.raises(InputError, match=r"job\.toml: molecule 'h2'.*absent\.xyz.*not found"):
        build_molecules(load_job_input(path))


def test_invalid_toml_is_reported(tmp_path):
    with pytest.raises(InputError, match=r"job\.toml.*not valid TOML"):
        load_job_input(write(tmp_path, "[calculation\n"))


def test_two_molecules_give_two_molecules_in_input_order(tmp_path):
    path = write(tmp_path, CALC + '[[molecule]]\nname = "h2"\nxyz = "H 0 0 0\\nH 0 0 0.74"\n'
                 '[[molecule]]\nname = "water"\nsmiles = "O"\n')
    mols = build_molecules(load_job_input(path))
    assert [m.name for m in mols] == ["h2", "water"]
    assert mols[0].elements == ("H", "H") and sorted(mols[1].elements) == ["H", "H", "O"]


def test_input_sent_as_text_reads_its_xyz_file_from_the_sent_files():
    from qchem_workbench.chem.materialise import build_molecules
    from qchem_workbench.core.inputfile import parse_job_input, referenced_files

    text = '[calculation]\ntask = "single-point"\n[[molecule]]\nname = "h2"\nxyz_file = "h2.xyz"\n'
    job = parse_job_input(text, Path("submitted input"),
                          files={"h2.xyz": "2\nh2\nH 0 0 0\nH 0 0 0.74\n"})
    assert referenced_files(job) == ["h2.xyz"]
    assert build_molecules(job)[0].elements == ("H", "H")


def test_input_sent_as_text_without_its_xyz_file_never_reads_the_disk(tmp_path, monkeypatch):
    from qchem_workbench.chem.materialise import build_molecules
    from qchem_workbench.core.inputfile import parse_job_input

    (tmp_path / "h2.xyz").write_text("2\nh2\nH 0 0 0\nH 0 0 0.74\n")
    monkeypatch.chdir(tmp_path)
    text = '[calculation]\ntask = "single-point"\n[[molecule]]\nname = "h2"\nxyz_file = "h2.xyz"\n'
    job = parse_job_input(text, Path("submitted input"))
    with pytest.raises(InputError, match="the XYZ file h2.xyz was not sent with the input"):
        build_molecules(job)


def test_a_job_whose_molecule_has_overlapping_atoms_is_refused_naming_both_atoms(tmp_path):
    job = load_job_input(write(tmp_path, '[calculation]\ntask = "single-point"\n'
                               '[[molecule]]\nname = "squashed"\nxyz = "O 0 0 0\\nC 0.4 0 0"\n'))
    with pytest.raises(InputError,
                       match=r"squashed: atom 1 \(O\) and atom 2 \(C\) are 0.40 angstrom"):
        build_molecules(job)


@pytest.mark.parametrize("smiles", ["O.C", "c1ccccc1.O", "CC(=O)[O-].[NH4+]"])
def test_a_smiles_string_with_a_dot_is_refused_with_the_way_to_run_its_molecules(tmp_path, smiles):
    toml = CALC + '[[molecule]]\nname = "pair"\nsmiles = "' + smiles + '"\n'
    job = load_job_input(write(tmp_path, toml))
    with pytest.raises(InputError, match=r"molecule 'pair': a SMILES string with a dot.*"
                       r"give each its own \[\[molecule\]\] entry, or an XYZ file"):
        build_molecules(job)


def test_a_molecule_entry_keeps_its_edit_history_from_the_3d_editor():
    job = parse_job_input('[calculation]\ntask = "opt"\n\n[[molecule]]\nname = "w"\n'
                          'xyz = "1\\n\\nO 0 0 0"\nedit_log = "distance 1, 2, 0.96\\n"\n'
                          'edit_start = "1\\n\\nO 0 0 0"\nedit_start_charge = 0\n'
                          'edit_end_charge = -2\n', Path("job.toml"))
    assert job.molecules[0].edit_history() == EditHistory(
        log="distance 1, 2, 0.96\n", start_xyz="1\n\nO 0 0 0", start_charge=0, end_charge=-2)


def test_a_molecule_entry_reads_its_starting_structure_as_a_record_with_bond_orders():
    job = parse_job_input('[calculation]\ntask = "opt"\n\n[[molecule]]\nname = "w"\n'
                          'xyz = "1\\n\\nO 0 0 0"\nedit_log = "delete 3\\n"\n'
                          'edit_start = { elements = ["C", "O"], coordinates_angstrom = '
                          '[[0, 0, 0], [0, 0, 1.21]], bonds = [[0, 1, 2.0]] }\n'
                          'edit_start_charge = 0\nedit_end_charge = 0\n', Path("job.toml"))
    start = job.molecules[0].edit_history().start
    assert (start.elements, start.coordinates_angstrom, start.bonds) == (
        ("C", "O"), ((0.0, 0.0, 0.0), (0.0, 0.0, 1.21)), ((0, 1, 2.0),))


def test_a_molecule_entry_with_an_edit_end_charge_below_minus_1000_is_refused():
    text = ('[calculation]\ntask = "opt"\n\n[[molecule]]\nname = "w"\n'
            'xyz = "1\\n\\nO 0 0 0"\nedit_log = "delete 3\\n"\nedit_start = "1\\n\\nO 0 0 0"\n'
            'edit_start_charge = 0\nedit_end_charge = -1001\n')
    with pytest.raises(InputError, match="edit_end_charge"):
        parse_job_input(text, Path("job.toml"))


def test_a_molecule_entry_with_an_edit_log_and_no_starting_structure_is_refused():
    text = ('[calculation]\ntask = "opt"\n\n[[molecule]]\nname = "w"\n'
            'xyz = "1\\n\\nO 0 0 0"\nedit_log = "distance 1, 2, 0.96\\n"\n')
    with pytest.raises(InputError, match="molecule 'w' has part of an edit history from the 3D "
                                         "editor; add edit_start, edit_start_charge, "
                                         "edit_end_charge, or leave out every edit_ field"):
        parse_job_input(text, Path("job.toml"))


def test_a_molecule_entry_without_an_edit_log_has_none():
    job = parse_job_input('[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "w"\n'
                          'xyz = "1\\n\\nO 0 0 0"\n', Path("job.toml"))
    assert job.molecules[0].edit_history() is None


def test_an_edit_log_longer_than_1000000_characters_is_refused():
    text = ('[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "w"\n'
            'xyz = "1\\n\\nO 0 0 0"\n'
            f'edit_log = "{"x" * 1_000_001}"\n')
    with pytest.raises(InputError, match="molecules.0.edit_log: String should have at most "
                                         "1000000 characters"):
        parse_job_input(text, Path("job.toml"))


def test_an_edit_history_stored_before_the_start_record_reads_with_its_xyz_start():
    stored = ('{"log": "delete 3\\n", "start_xyz": "1\\n\\nO 0 0 0\\n", "start_charge": 0, '
              '"end_charge": 0}')
    history = EditHistory.model_validate_json(stored)
    assert (history.start, history.start_xyz) == (None, "1\n\nO 0 0 0\n")
