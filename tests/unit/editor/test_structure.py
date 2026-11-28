import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.editor.errors import EditError, FileError
from qchem_workbench.editor.files import read_structures, read_xyz
from qchem_workbench.editor.palette import DISPLAY_COLOUR, PALETTE, contrast_ratio, display_colour
from qchem_workbench.editor.structure import Bond, Structure, from_molecule, perceive_bonds

# Formaldehyde with explicit hydrogens, written in the V2000 column layout.
FORMALDEHYDE_V2000 = """formaldehyde
  hand-written

  4  3  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2050    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900    0.9400    0.0000 H   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900   -0.9400    0.0000 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  2  0
  1  3  1  0
  1  4  1  0
M  END
"""

AMMONIUM_V2000 = """ammonium


  5  4  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 N   0  0  0  0  0  0  0  0  0  0  0  0
    0.5900    0.5900    0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900   -0.5900    0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900    0.5900   -0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
    0.5900   -0.5900   -0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  1  3  1  0
  1  4  1  0
  1  5  1  0
M  CHG  1   1   1
M  END
"""

WATER_V3000 = """water


  0  0  0     0  0            999 V3000
M  V30 BEGIN CTAB
M  V30 COUNTS 3 2 0 0 0
M  V30 BEGIN ATOM
M  V30 1 O 0 0 0.1173 0
M  V30 2 H 0 0.7572 -0.4692 0
M  V30 3 H 0 -0.7572 -0.4692 0
M  V30 END ATOM
M  V30 BEGIN BOND
M  V30 1 1 1 2
M  V30 2 1 1 3
M  V30 END BOND
M  V30 END CTAB
M  END
"""


def test_the_water_structure_has_the_content_hash_of_the_python_molecule(water, water_xyz):
    assert water.content_hash == Molecule.from_xyz(water_xyz).content_hash
    assert water.content_hash == (
        "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac")


def test_derive_records_the_parent_hash(water):
    child = water.derive(charge=2)
    assert (child.charge, child.parent_hash) == (2, water.content_hash)


def test_the_name_bonds_and_parent_do_not_change_the_content_hash(water):
    other = Structure(elements=water.elements, coordinates=water.coordinates, name="other",
                      parent_hash="sha256:x")
    assert other.content_hash == water.content_hash


def test_bonds_are_stored_with_a_before_b_in_sorted_order():
    s = Structure(elements=("O", "H", "H"), coordinates=((0, 0, 0), (1, 0, 0), (0, 1, 0)),
                  bonds=(Bond(2, 0), Bond(1, 0)))
    assert s.bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_a_bond_to_a_missing_atom_is_refused():
    with pytest.raises(EditError, match="a bond names atom 2, but the structure has 1 atoms"):
        Structure(elements=("H",), coordinates=((0, 0, 0),), bonds=(Bond(0, 1),))


def test_an_empty_structure_is_allowed_while_drawing_and_reported_for_version_1():
    assert Structure().v1_issues() == ["a molecule needs at least one atom"]


def test_every_version_1_problem_is_reported_with_the_python_message():
    s = Structure(elements=("Fe", "H"), coordinates=((0, 0, 0), (1.5, 0, 0)), multiplicity=3)
    assert s.v1_issues() == [
        "Fe: transition metals and lanthanides are outside version 1",
        "open-shell molecules (multiplicity other than 1) are outside version 1",
        "an odd number of electrons (27) cannot be closed-shell; check the charge",
    ]


def test_a_structure_with_an_issue_cannot_become_a_molecule(water):
    with pytest.raises(ValueError, match=r"an odd number of electrons \(9\)"):
        water.derive(charge=1).to_molecule()


def test_a_molecule_without_bonds_gets_its_bonds_perceived(water_xyz):
    molecule = Molecule.from_xyz(water_xyz)
    assert from_molecule(molecule).bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_bond_perception_joins_the_o_h_pairs_of_water_and_not_h_h(water):
    assert perceive_bonds(water.elements, water.coordinates) == (Bond(0, 1), Bond(0, 2))


def test_xyz_text_is_written_with_the_nine_decimals_of_the_content_hash(water):
    assert water.to_xyz() == ("3\nwater\nO 0.000000000 0.000000000 0.117300000\n"
                              "H 0.000000000 0.757200000 -0.469200000\n"
                              "H 0.000000000 -0.757200000 -0.469200000\n")


def test_xyz_text_read_back_gives_the_structures_content_hash():
    # 0.75720000045 rounds to 0.7572 at 9 decimals, but 10 decimals write 0.7572000005, which
    # rounds to 0.757200001.
    edge = Structure(elements=("O", "H", "H"),
                     coordinates=((0, 0, 0.1173), (0, 0.75720000045, -0.4692),
                                  (0, -0.7572, -0.4692)))
    assert Molecule.from_xyz(edge.to_xyz()).content_hash == edge.content_hash


def test_a_structure_record_read_back_has_the_same_coordinates_and_bond_orders():
    structure = Structure(elements=("C", "O"),
                          coordinates=((0, 0, 0.00001), (0, 0.75720000045, 1.2)),
                          bonds=(Bond(0, 1, 2.0),), charge=1, name="CO+")
    back = read_structures("start.json", structure.to_record().model_dump_json())[0]
    assert (back.coordinates, back.bonds, back.charge, back.name) == (
        ((0.0, 0.0, 0.00001), (0.0, 0.75720000045, 1.2)), (Bond(0, 1, 2.0),), 1, "CO+")


def test_a_structure_record_without_bonds_gets_them_from_the_distances():
    text = ('{"elements": ["O", "H", "H"], "coordinates_angstrom": [[0, 0, 0.1173], '
            '[0, 0.7572, -0.4692], [0, -0.7572, -0.4692]]}')
    assert read_structures("water.json", text)[0].bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_a_json_file_that_is_not_a_molecule_record_is_refused_with_the_field_that_fails():
    with pytest.raises(FileError,
                       match="the file is not a molecule record: elements: Field required"):
        read_structures("start.json", '{"coordinates_angstrom": []}')


def test_an_xyz_header_that_disagrees_is_refused_with_the_python_message():
    with pytest.raises(FileError, match="XYZ header says 4 atoms but 2 were found"):
        read_xyz("4\n\nH 0 0 0\nH 0 0 0.74\n")


def test_a_v2000_molfile_gives_elements_coordinates_bond_orders_and_the_name():
    [s] = read_structures("formaldehyde.mol", FORMALDEHYDE_V2000)
    assert (s.name, s.elements, s.charge) == ("formaldehyde", ("C", "O", "H", "H"), 0)
    assert s.coordinates[1] == (1.205, 0.0, 0.0)
    assert s.bonds == (Bond(0, 1, 2.0), Bond(0, 2, 1.0), Bond(0, 3, 1.0))


def test_an_m_chg_line_gives_the_total_charge():
    assert read_structures("ammonium.mol", AMMONIUM_V2000)[0].charge == 1


def test_a_v3000_molfile_reads_the_same_way():
    [s] = read_structures("water.mol", WATER_V3000)
    assert s.elements == ("O", "H", "H")
    assert s.coordinates[2] == (0.0, -0.7572, -0.4692)
    assert s.bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_an_sd_file_with_two_records_gives_two_structures():
    sdf = f"{FORMALDEHYDE_V2000}> <note>\nfirst\n\n$$$$\n{AMMONIUM_V2000}$$$$\n"
    assert [s.name for s in read_structures("two.sdf", sdf)] == ["formaldehyde", "ammonium"]


def test_a_bond_type_the_editor_cannot_hold_is_refused_with_its_atoms():
    text = FORMALDEHYDE_V2000.replace("  1  2  2  0", "  1  2  8  0")
    with pytest.raises(FileError, match="the bond between atoms 1 and 2 is not single, double, "
                                        "triple or aromatic"):
        read_structures("bad.mol", text)


def test_a_file_that_is_not_a_molfile_is_refused():
    with pytest.raises(FileError, match="record 1 cannot be read as a molfile"):
        read_structures("bad.sdf", "bad\n\n\nnot a counts line\nM  END\n$$$$\n")


def test_a_file_with_another_suffix_is_refused():
    with pytest.raises(FileError, match="the editor opens .xyz, .json, .sdf and .mol files"):
        read_structures("water.pdb", "")


def test_every_element_is_drawn_at_3_to_1_or_more_against_the_viewer_background():
    weak = [s for s, c in DISPLAY_COLOUR.items() if contrast_ratio(c, PALETTE["background"]) < 3]
    assert weak == []


def test_nitrogens_blue_is_lightened_to_4a4aff_and_oxygens_red_is_kept():
    assert (DISPLAY_COLOUR["N"], DISPLAY_COLOUR["O"]) == ("#4a4aff", "#ff0d0d")


def test_the_selection_focus_and_bond_marks_reach_3_to_1_and_labels_4_5_to_1():
    background = PALETTE["background"]
    marks = {k: round(contrast_ratio(PALETTE[k], background), 2)
             for k in ("selection", "focus", "bond")}
    assert all(ratio >= 3 for ratio in marks.values()), marks
    assert contrast_ratio(PALETTE["label"], background) >= 4.5


def test_black_on_white_has_the_wcag_maximum_ratio_of_21():
    assert round(contrast_ratio("#000000", "#ffffff"), 10) == 21
    assert display_colour("#ffffff") == "#ffffff"


def test_every_named_display_colour_reaches_3_to_1_against_the_viewer_background():
    from qchem_workbench.editor.builtin.view import NAMED_COLOURS

    weak = {n: round(contrast_ratio(c, PALETTE["background"]), 2) for n, c in NAMED_COLOURS.items()
            if contrast_ratio(c, PALETTE["background"]) < 3}
    assert weak == {}


def test_an_atom_label_is_drawn_on_the_viewer_background_so_its_text_reads_over_every_element():
    """Labels sit on a chip of the viewer's background, offset from the atom, so the text is
    judged against the chip (4.5:1) and the chip's edge against every element colour (3:1)."""
    from qchem_workbench.editor.builtin.view import NAMED_COLOURS

    chip, text = PALETTE["background"], PALETTE["label"]
    assert contrast_ratio(text, chip) >= 4.5
    atoms = {**DISPLAY_COLOUR, **{f"colour {n}": c for n, c in NAMED_COLOURS.items()}}
    weak = {n: round(contrast_ratio(c, chip), 2) for n, c in atoms.items()
            if contrast_ratio(c, chip) < 3}
    assert weak == {}
    # Without the chip, white hydrogen would put #e8eaed text on #ffffff at 1.21:1.
    assert round(contrast_ratio(text, DISPLAY_COLOUR["H"]), 2) == 1.21
