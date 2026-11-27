import pytest

from qchem_workbench.chem.prepare import (
    MAX_ATOMS,
    MAX_SMILES_CHARS,
    PREPARATION_DEFAULTS,
    prepare_molecule,
)
from qchem_workbench.core.errors import InputError

# Acetaldehyde as a 2D MOL block, as a sketch gives it (z = 0, no hydrogens).
ACETALDEHYDE_2D = """
  sketch

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2990    0.7500    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.5981    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  2  3  2  0
M  END
"""
WATER_PDB = """HETATM    1  O   HOH A   1       0.000   0.000   0.117  1.00  0.00           O
HETATM    2  H1  HOH A   1       0.000   0.757  -0.469  1.00  0.00           H
HETATM    3  H2  HOH A   1       0.000  -0.757  -0.469  1.00  0.00           H
END
"""


def test_a_2d_sketch_becomes_a_3d_structure_with_its_hydrogens():
    p = prepare_molecule("mol", ACETALDEHYDE_2D, name="acetaldehyde")
    assert p.formula == "C2H4O"
    assert any(abs(z) > 0.1 for _, _, z in p.molecule.coordinates_angstrom)
    assert p.warnings[0].startswith("The structure had no 3D coordinates")


def test_a_3d_pdb_file_keeps_its_coordinates():
    p = prepare_molecule("pdb", WATER_PDB, name="water")
    assert p.molecule.elements == ("O", "H", "H")
    assert p.molecule.coordinates_angstrom[1] == pytest.approx((0.0, 0.757, -0.469))
    assert p.warnings == []


def test_the_same_smiles_always_gives_the_same_structure():
    a = prepare_molecule("smiles", "CC=O").molecule.coordinates_angstrom
    b = prepare_molecule("smiles", "CC=O").molecule.coordinates_angstrom
    assert a == b


def test_a_charge_that_contradicts_the_structure_is_refused():
    with pytest.raises(InputError, match="charge 1 contradicts the SMILES formal charge 0"):
        prepare_molecule("smiles", "CC=O", charge=1)


def test_an_xyz_file_is_read_as_it_is():
    p = prepare_molecule("xyz", "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
    assert (p.formula, p.warnings) == ("H2O", [])


def test_a_file_rdkit_cannot_read_is_refused_with_its_format():
    with pytest.raises(InputError, match="could not read the structure in this MOL or SDF file"):
        prepare_molecule("mol", "not a mol block")


def test_a_smiles_string_longer_than_the_limit_is_refused_before_it_is_parsed():
    with pytest.raises(InputError, match=f"longer than {MAX_SMILES_CHARS} characters"):
        prepare_molecule("smiles", "C" * (MAX_SMILES_CHARS + 1))


def test_a_smiles_string_with_a_line_break_or_a_space_is_refused():
    for text in ("CC\nO", "CC O"):
        with pytest.raises(InputError, match="one line without spaces"):
            prepare_molecule("smiles", text)


def test_a_structure_with_more_atoms_than_the_limit_is_refused_before_it_is_embedded():
    smiles = "C" * (MAX_ATOMS // 3 + 1)  # an alkane chain: 3n+2 atoms with its hydrogens
    with pytest.raises(InputError, match=f"more than {MAX_ATOMS} atoms"):
        prepare_molecule("smiles", smiles)


def test_an_xyz_file_with_more_atoms_than_the_limit_is_refused():
    text = "\n".join([f"H 0 0 {i}" for i in range(MAX_ATOMS + 1)])
    with pytest.raises(InputError, match=f"more than {MAX_ATOMS} atoms"):
        prepare_molecule("xyz", text)


def test_an_open_shell_structure_is_refused_with_the_reason():
    with pytest.raises(InputError, match="open-shell"):
        prepare_molecule("smiles", "[CH3]")


def test_every_preparation_default_is_provisional_and_has_a_source():
    assert set(PREPARATION_DEFAULTS) == {"embedding", "force_field_cleanup", "conformer",
                                         "atom_limit", "embedding_time_limit_seconds",
                                         "minimum_atom_distance_angstrom"}
    for default in PREPARATION_DEFAULTS.values():
        assert default.provisional is True and len(default.source) > 20


# Ketcher's empty canvas, as the sketcher page sends it.
EMPTY_V2000 = """
  Ketcher 11252612212D 1   1.00000     0.00000     0

  0  0  0  0  0  0  0  0  0  0999 V2000
M  END
"""


def test_the_empty_mol_block_of_an_empty_sketch_is_refused_with_a_plain_reason():
    with pytest.raises(InputError, match="the structure has no atoms"):
        prepare_molecule("mol", EMPTY_V2000)
    with pytest.raises(InputError, match="the structure has no atoms"):
        prepare_molecule("sdf", EMPTY_V2000 + "$$$$\n")


def test_an_unexpected_error_inside_preparation_is_an_input_error_with_the_reason(monkeypatch):
    from qchem_workbench.chem import prepare

    for error in (ValueError("bad valence on atom 3"), RuntimeError("Pre-condition Violation")):
        def boom(*args, error=error, **kwargs):
            raise error

        monkeypatch.setattr(prepare, "_from_rdkit", boom)
        with pytest.raises(InputError, match="RDKit could not prepare this structure") as info:
            prepare_molecule("smiles", "CC=O")
        assert type(error).__name__ in str(info.value) and str(error) in str(info.value)


def test_the_timeout_message_appears_only_when_the_embedding_timed_out(monkeypatch):
    from rdkit.Chem import AllChem

    from qchem_workbench.chem import prepare

    monkeypatch.setattr(AllChem, "EmbedMolecule", lambda mol, params: -1)
    quick = iter([0.0, 0.5])
    monkeypatch.setattr(prepare, "_monotonic", lambda: next(quick))
    with pytest.raises(InputError) as info:
        prepare_molecule("smiles", "CC=O")
    assert "within" not in str(info.value) and "may not fit together in space" in str(info.value)
    slow = iter([0.0, 10.5])
    monkeypatch.setattr(prepare, "_monotonic", lambda: next(slow))
    with pytest.raises(InputError, match="within 10 seconds"):
        prepare_molecule("smiles", "CC=O")


WATER_AND_METHANE_MOL = """
  Ketcher 11272612002D 1   1.00000     0.00000     0

  2  0  0  0  0  0  0  0  0  0999 V2000
    1.0000   -1.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
    4.0000   -1.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
M  END
"""


def test_a_drawing_of_two_separate_molecules_is_prepared_as_two_fragments():
    p = prepare_molecule("mol", WATER_AND_METHANE_MOL)
    assert [f.formula for f in p.fragments] == ["H2O", "CH4"]
    assert (p.together_geometry, p.formula) == (False, "CH6O")  # a flat drawing has no shared frame


def test_a_smiles_string_with_a_dot_is_prepared_as_two_fragments():
    p = prepare_molecule("smiles", "O.C")
    assert [(f.formula, f.smiles) for f in p.fragments] == [("H2O", "O"), ("CH4", "C")]


def test_the_larger_molecule_of_a_structure_comes_first():
    p = prepare_molecule("smiles", "O.CCO")
    assert [f.formula for f in p.fragments] == ["C2H6O", "H2O"]


def test_one_molecule_has_no_fragment_list():
    assert prepare_molecule("smiles", "CCO").fragments == ()


def test_each_record_of_an_sdf_file_becomes_a_fragment():
    one = (WATER_AND_METHANE_MOL.replace("  2  0", "  1  0").split("    4.0000")[0]
           + "M  END\n$$$$\n")
    sdf = one + one.replace(" O ", " N ")
    p = prepare_molecule("sdf", sdf)
    assert [f.formula for f in p.fragments] == ["H2O", "H3N"]
    assert "only the first is used" not in " ".join(p.warnings)
    assert (p.together_geometry, p.formula) == (False, "H5NO")


def test_a_smiles_string_with_a_dot_has_no_shared_3d_frame():
    assert prepare_molecule("smiles", "O.C").together_geometry is False


TWO_MOLECULES_3D_MOL = """two molecules in one frame
  hand

  7  5  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.1173 O   0  0  0  0  0  0  0  0  0  0  0  0
    0.0000    0.7572   -0.4692 H   0  0  0  0  0  0  0  0  0  0  0  0
    0.0000   -0.7572   -0.4692 H   0  0  0  0  0  0  0  0  0  0  0  0
    5.0000    0.0000    0.0000 N   0  0  0  0  0  0  0  0  0  0  0  0
    5.0000    0.9400   -0.3300 H   0  0  0  0  0  0  0  0  0  0  0  0
    5.8100   -0.4700   -0.3300 H   0  0  0  0  0  0  0  0  0  0  0  0
    4.1900   -0.4700   -0.3300 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  1  3  1  0
  4  5  1  0
  4  6  1  0
  4  7  1  0
M  END
"""
ONE_WATER_RECORD = (WATER_AND_METHANE_MOL.replace("  2  0", "  1  0").split("    4.0000")[0]
                    + "M  END" + '\n' + "$$$$" + '\n')


def test_a_3d_structure_file_of_two_molecules_keeps_its_own_frame_for_keeping_them_together():
    p = prepare_molecule("sdf", TWO_MOLECULES_3D_MOL + "$$$$" + '\n')
    assert (p.together_geometry, [f.formula for f in p.fragments]) == (True, ["H2O", "H3N"])
    assert p.molecule.coordinates_angstrom[3] == (5.0, 0.0, 0.0)


def test_a_structure_of_several_sdf_records_has_no_whole_structure_geometry():
    p = prepare_molecule("sdf", ONE_WATER_RECORD + ONE_WATER_RECORD.replace(" O ", " N "))
    assert p.together_geometry is False


def test_an_unreadable_sdf_record_is_named_by_its_number():
    with pytest.raises(InputError, match="record 2 of this SDF file"):
        counts = "  9  9  0  0  0  0  0  0  0  0999 V2000"
        prepare_molecule("sdf", ONE_WATER_RECORD + "bad" + '\n\n' + counts
                         + '\n' + "M  END" + '\n' + "$$$$" + '\n')


def test_a_structure_with_atoms_on_top_of_each_other_is_refused_naming_both():
    xyz = "2" + '\n' + "overlap" + '\n' + "O 0 0 0" + '\n' + "C 0.4 0 0" + '\n'
    with pytest.raises(InputError, match=r"atom 1 \(O\) and atom 2 \(C\) are 0.40 angstrom apart"):
        prepare_molecule("xyz", xyz)


def test_a_charge_cannot_be_given_for_an_sdf_file_of_several_records():
    with pytest.raises(InputError, match="a charge belongs to one molecule"):
        prepare_molecule("sdf", ONE_WATER_RECORD + ONE_WATER_RECORD, charge=0)


def test_a_bonded_pair_of_atoms_closer_than_half_an_angstrom_is_refused_and_h2_is_accepted():
    from qchem_workbench.core.spacing import check_atom_spacing

    h2 = prepare_molecule("xyz", "2" + "\n" + "h2" + "\n" + "H 0 0 0" + "\n" + "H 0 0 0.741" + "\n")
    check_atom_spacing(h2.molecule)
    squashed = h2.molecule.model_copy(update={
        "coordinates_angstrom": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.4)), "bonds": ((0, 1, 1.0),)})
    with pytest.raises(InputError, match="atom 1 .H. and atom 2 .H. are 0.40 angstrom apart"):
        check_atom_spacing(squashed)
