from pathlib import Path

import pytest

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.edit_history import EditHistory
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import load_job_input, parse_job_input, script_payload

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
                       r"a job input has \[calculation\], \[script\], \[qmmm\], "
                       r"\[prepare\] or \[periodic\], and "
                       r"\[\[molecule\]\] or \[\[crystal\]\]"):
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


# A starting record that the 3D editor could not open again is refused at submission ----------

_EDITED = ('[calculation]\ntask = "opt"\n\n[[molecule]]\nname = "w"\nxyz = "1\\n\\nO 0 0 0"\n'
           'edit_log = "delete 3\\n"\nedit_start_charge = 0\nedit_end_charge = 0\n')
_REFUSED = ("job.toml: molecules.0.edit_start: the starting structure is not one the 3D editor "
            "can open: ")


def _start_refusal(start: str) -> str:
    with pytest.raises(InputError) as caught:
        parse_job_input(_EDITED + f"edit_start = {start}\n", Path("job.toml"))
    return str(caught.value)


def test_a_starting_record_with_an_unknown_element_symbol_is_refused():
    assert _start_refusal('{ elements = ["O", "Xx"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1]] }') == (
        _REFUSED + "elements[1] is 'Xx', which is not an element symbol")


def test_a_starting_record_with_a_coordinate_that_is_not_finite_is_refused():
    assert _start_refusal('{ elements = ["O"], coordinates_angstrom = [[0, nan, 0]] }') == (
        _REFUSED + "coordinates_angstrom[0] holds nan, which is not a finite number")


def test_a_starting_record_with_a_coordinate_beyond_1000000_angstrom_is_refused():
    assert _start_refusal('{ elements = ["O"], coordinates_angstrom = [[0, 0, 1e300]] }') == (
        _REFUSED + "coordinates_angstrom[0] holds 1e+300 Å; every coordinate must be between "
        "-1000000 and 1000000 Å")


def test_a_starting_record_with_a_bond_to_an_atom_it_does_not_have_is_refused():
    assert _start_refusal('{ elements = ["O", "H"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1]], bonds = [[0, 99, 1.0]] }') == (
        _REFUSED + "bonds[0] is [0, 99, 1], and atom index 99 is outside 0 to 1 for a "
        "structure of 2 atoms")


def test_a_starting_record_with_a_negative_bond_index_is_refused():
    assert _start_refusal('{ elements = ["O", "H"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1]], bonds = [[-1, 1, 1.0]] }') == (
        _REFUSED + "bonds[0] is [-1, 1, 1], and atom index -1 is outside 0 to 1 for a "
        "structure of 2 atoms")


def test_a_starting_record_with_a_bond_from_an_atom_to_itself_is_refused():
    assert _start_refusal('{ elements = ["O", "H"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1]], bonds = [[0, 1, 1.0], [1, 1, 1.0]] }') == (
        _REFUSED + "bonds[1] is [1, 1, 1], which bonds atom 1 to itself")


def test_a_starting_record_that_bonds_two_atoms_twice_in_reverse_order_is_refused():
    assert _start_refusal('{ elements = ["O", "H"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1]], bonds = [[0, 1, 1.0], [1, 0, 2.0]] }') == (
        _REFUSED + "bonds[1] is [1, 0, 2], and atoms 0 and 1 are bonded twice: bonds[0] joins "
        "them too")


def test_a_starting_record_that_repeats_a_bond_is_refused():
    assert _start_refusal('{ elements = ["O", "H", "H"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1], [0, 1, 0]], bonds = [[0, 1, 1.0], [0, 2, 1.0], '
                          '[0, 1, 1.0]] }') == (
        _REFUSED + "bonds[2] is [0, 1, 1], and atoms 0 and 1 are bonded twice: bonds[0] joins "
        "them too")


def test_a_starting_record_with_a_bond_order_the_record_does_not_allow_is_refused():
    assert _start_refusal('{ elements = ["O", "H"], coordinates_angstrom = [[0, 0, 0], '
                          '[0, 0, 1]], bonds = [[0, 1, 4.0]] }') == (
        _REFUSED + "bonds[0] is [0, 1, 4], and 4 is not a bond order the record allows "
        "(1, 1.5, 2, 3)")


def test_a_starting_record_with_more_elements_than_coordinate_rows_is_refused():
    assert _start_refusal('{ elements = ["O", "H"], coordinates_angstrom = [[0, 0, 0]] }') == (
        _REFUSED + "it has 2 elements and 1 coordinate row")


def test_a_starting_record_above_20000_atoms_is_refused():
    elements = ", ".join(['"H"'] * 20_001)
    rows = ", ".join(["[0, 0, 0]"] * 20_001)
    assert _start_refusal(f"{{ elements = [{elements}], coordinates_angstrom = [{rows}] }}") == (
        _REFUSED + "elements has 20001 entries, and a starting structure holds at most 20000 "
        "atoms")


def test_a_starting_record_with_aromatic_bonds_in_range_is_accepted():
    job = parse_job_input(_EDITED + 'edit_start = { elements = ["C", "C"], coordinates_angstrom '
                          '= [[0, 0, 0], [0, 0, 1.4]], bonds = [[0, 1, 1.5]] }\n',
                          Path("job.toml"))
    assert job.molecules[0].edit_history().start.bonds == ((0, 1, 1.5),)


# A reaction set's file is read by the reaction-set route (tests/unit/test_api_reaction_sets.py).
@pytest.mark.parametrize("path", sorted(
    p for p in EXAMPLE.parent.glob("*.toml") if p.name != "ts-hcn-isomerisation.toml"),
    ids=lambda p: p.name)
def test_every_example_job_file_parses(path):
    job = load_job_input(path)
    assert job.crystals if job.periodic is not None else job.molecules


def test_the_uv_vis_example_computes_its_spectrum_in_ethanol_down_to_200_nm():
    job = load_job_input(EXAMPLE.parent / "uv-vis-acetophenone-ethanol.toml")
    step = job.calculation.uv_vis
    assert (job.calculation.task, step.solvent, step.min_wavelength_nm) == (
        Task.OPT_FREQ, "ethanol", 200)


# Script jobs ---------------------------------------------------------------------------------

def test_a_job_file_with_a_script_table_and_no_molecule_is_read(tmp_path):
    (tmp_path / "run.py").write_text("print(1)\n")
    job = load_job_input(write(tmp_path, '[script]\nfile = "run.py"\n'))
    assert (job.script.file, job.calculation, job.molecules) == ("run.py", None, [])


def test_a_job_file_with_both_calculation_and_script_is_refused(tmp_path):
    with pytest.raises(InputError, match=r"has more than one of \[calculation\], \[script\], "
                       r"\[qmmm\], \[prepare\] and \[periodic\]"):
        load_job_input(write(tmp_path, '[calculation]\ntask = "opt"\n[script]\nfile = "r.py"\n'
                                       '[[molecule]]\nname = "w"\nsmiles = "O"\n'))


def test_a_calculation_still_needs_a_molecule(tmp_path):
    with pytest.raises(InputError, match="at least one"):
        load_job_input(write(tmp_path, '[calculation]\ntask = "opt"\n'))


def test_a_job_file_with_molecules_and_neither_table_is_refused_asking_for_the_task(tmp_path):
    with pytest.raises(InputError, match="calculation.task: Field required"):
        load_job_input(write(tmp_path, '[[molecule]]\nname = "w"\nsmiles = "O"\n'))


def test_a_script_job_with_a_molecule_keeps_the_molecule(tmp_path):
    job = load_job_input(write(tmp_path, '[script]\nfile = "run.py"\n'
                                         '[[molecule]]\nname = "w"\nsmiles = "O"\n'))
    assert [m.name for m in job.molecules] == ["w"]


def test_an_unknown_key_in_the_script_table_is_refused_with_its_name(tmp_path):
    with pytest.raises(InputError, match="script.timeout"):
        load_job_input(write(tmp_path, '[script]\nfile = "run.py"\ntimeout = 5\n'))


def test_the_script_and_its_inputs_are_read_from_the_job_files_folder(tmp_path):
    (tmp_path / "run.py").write_bytes(b"print(1)\n")
    (tmp_path / "a.csv").write_bytes(b"1\n")
    job = load_job_input(write(tmp_path, '[script]\nfile = "run.py"\ninputs = ["a.csv"]\n'))
    assert script_payload(job) == ("print(1)\n", {"a.csv": b"1\n"})


def test_a_script_missing_from_the_job_files_folder_is_reported_with_its_path(tmp_path):
    job = load_job_input(write(tmp_path, '[script]\nfile = "run.py"\n'))
    with pytest.raises(InputError, match="cannot read the script"):
        script_payload(job)


def test_a_script_input_outside_the_job_files_folder_is_never_read(tmp_path):
    (tmp_path / "run.py").write_text("print(1)\n")
    job = load_job_input(write(tmp_path, '[script]\nfile = "run.py"\ninputs = ["../secret"]\n'))
    with pytest.raises(InputError, match="letters, digits"):
        script_payload(job)


def test_a_script_sent_as_text_is_never_read_from_disk(tmp_path):
    (tmp_path / "run.py").write_text("print('disk')\n")
    job = parse_job_input('[script]\nfile = "run.py"\n', Path("the job input"),
                          script_files={"run.py": b"print('sent')\n"})
    assert script_payload(job)[0] == "print('sent')\n"


def test_a_script_sent_as_text_without_its_input_is_refused_with_the_input_named():
    job = parse_job_input('[script]\nfile = "run.py"\ninputs = ["a.csv"]\n', Path("x"),
                          script_files={"run.py": b""})
    with pytest.raises(InputError, match="a.csv was not sent"):
        script_payload(job)


def test_a_file_sent_with_a_script_but_not_named_in_its_table_is_refused():
    job = parse_job_input('[script]\nfile = "run.py"\n', Path("x"),
                          script_files={"run.py": b"", "b.csv": b""})
    with pytest.raises(InputError, match="b.csv was sent"):
        script_payload(job)


def test_a_script_that_is_not_utf8_is_refused_with_its_name(tmp_path):
    job = parse_job_input('[script]\nfile = "run.py"\n', Path("x"),
                          script_files={"run.py": b"\xff\xfe"})
    with pytest.raises(InputError, match="run.py is not UTF-8"):
        script_payload(job)


@pytest.mark.parametrize("name", ["ts-hcn.toml", "scan-water.toml"])
def test_the_transition_state_and_scan_examples_parse_and_resolve(name):
    from qchem_workbench.chem.materialise import build_molecules
    from qchem_workbench.core.calculation import resolve
    from qchem_workbench.core.inputfile import load_job_input
    from qchem_workbench.core.ts_settings import check_scan_atoms

    job = load_job_input(EXAMPLE.parent / name)
    calc = resolve(job.calculation)
    [molecule] = build_molecules(job)
    if calc.scan is not None:
        check_scan_atoms(molecule, calc.scan)
    assert calc.task.value == name.split("-")[0]


@pytest.mark.parametrize("name", ["nmr-2-butanol.toml", "nmr-candidates.toml"])
def test_the_nmr_example_job_files_parse_with_their_nmr_step(name):
    job = load_job_input(EXAMPLE.parent / name)
    assert job.calculation.nmr is not None and job.molecules
