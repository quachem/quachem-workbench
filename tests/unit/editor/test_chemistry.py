import pytest

from qchem_workbench.chem.editing import add_hydrogens, chemistry_problems, clean
from qchem_workbench.chem.rdmol import formal_charges
from qchem_workbench.editor.errors import EditError
from qchem_workbench.editor.geometry import measure_angle, measure_distance
from qchem_workbench.editor.structure import Bond, Structure

AMMONIUM = Structure(
    elements=("N", "H", "H", "H", "H"),
    coordinates=((0, 0, 0), (0.59, 0.59, 0.59), (-0.59, -0.59, 0.59), (-0.59, 0.59, -0.59),
                 (0.59, -0.59, -0.59)),
    bonds=tuple(Bond(0, i) for i in range(1, 5)), charge=1)
METHYL = Structure(elements=("C", "H", "H", "H"),
                   coordinates=((0, 0, 0), (1.09, 0, 0), (-0.545, 0.944, 0), (-0.545, -0.944, 0)),
                   bonds=tuple(Bond(0, i) for i in range(1, 4)))
FIVE_BONDED_CARBON = Structure(
    elements=("C", "H", "H", "H", "H", "H"),
    coordinates=((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)),
    bonds=tuple(Bond(0, i) for i in range(1, 6)))


def test_a_four_bonded_nitrogen_carries_plus_1():
    assert formal_charges(AMMONIUM) == [1, 0, 0, 0, 0]


def test_the_oxygen_of_hydroxide_carries_its_charge_of_minus_1():
    hydroxide = Structure(elements=("O", "H"), coordinates=((0, 0, 0), (0.97, 0, 0)),
                          bonds=(Bond(0, 1),), charge=-1)
    assert formal_charges(hydroxide) == [-1, 0]


def test_a_three_bonded_carbon_of_charge_plus_1_is_a_carbocation():
    assert formal_charges(METHYL.derive(charge=1)) == [1, 0, 0, 0]


def test_clean_uses_mmff94_and_brings_waters_o_h_bonds_to_the_force_fields_length(water):
    result = clean(water)
    assert (result.force_field, result.converged) == ("MMFF94", True)
    assert round(measure_distance(result.structure, 0, 1), 3) == 0.969
    assert round(measure_angle(result.structure, 1, 0, 2), 1) == 104.0
    assert result.structure.parent_hash == water.content_hash


def test_clean_keeps_fixed_atoms_where_they_were(water):
    cleaned = clean(water, fixed=[0, 1]).structure
    assert cleaned.coordinates[:2] == water.coordinates[:2]


def test_clean_of_an_empty_structure_is_refused():
    with pytest.raises(EditError, match="there are no atoms to clean"):
        clean(Structure())


def test_addh_on_a_lone_oxygen_makes_water():
    s = add_hydrogens(Structure(elements=("O",), coordinates=((0, 0, 0),)))
    assert (s.elements, s.bonds) == (("O", "H", "H"), (Bond(0, 1, 1.0), Bond(0, 2, 1.0)))


def test_addh_on_a_methyl_adds_the_fourth_hydrogen():
    assert add_hydrogens(METHYL).elements == ("C", "H", "H", "H", "H")


def test_a_structure_rdkit_accepts_has_no_problems(water):
    assert chemistry_problems(water) == ()


def test_a_carbon_with_five_bonds_is_reported_with_its_valence():
    [problem] = chemistry_problems(FIVE_BONDED_CARBON)
    assert (problem.atoms, problem.message) == ((0,), "atom 1 (C) has a valence of 5, more than "
                                                      "C allows")


def test_a_carbon_with_three_bonds_is_reported_as_missing_a_bond():
    [problem] = chemistry_problems(METHYL)
    assert problem.message == ("atom 1 (C) has fewer bonds than its usual valence; add a bond "
                               "or hydrogens")


def test_a_missing_bond_offers_addh_as_its_fix():
    [problem] = chemistry_problems(METHYL)
    assert problem.fix == "addh"


def test_a_carbon_with_five_bonds_has_no_automatic_fix():
    [problem] = chemistry_problems(FIVE_BONDED_CARBON)
    assert problem.fix is None


def test_a_charge_the_atoms_do_not_carry_is_reported():
    [problem] = chemistry_problems(AMMONIUM.derive(charge=0))
    assert problem.message == "the atoms' charges add up to 1, but the structure's charge is 0"


def test_clean_refuses_a_structure_of_501_atoms_before_calling_rdkit():
    big = Structure(elements=("He",) * 501, coordinates=tuple((3.0 * i, 0, 0) for i in range(501)))
    with pytest.raises(EditError, match="clean works on at most 500 atoms, .* this structure has "
                                        "501"):
        clean(big)


def test_addh_refuses_a_structure_of_501_atoms_before_calling_rdkit():
    big = Structure(elements=("C",) * 501, coordinates=tuple((3.0 * i, 0, 0) for i in range(501)))
    with pytest.raises(EditError, match="addh works on at most 500 atoms; this structure has 501"):
        add_hydrogens(big)


def test_clean_of_a_structure_rdkit_cannot_sanitise_is_refused_with_the_reason():
    with pytest.raises(EditError, match="RDKit cannot read the bonds and charges"):
        clean(FIVE_BONDED_CARBON)


def test_rdkits_messages_number_atoms_from_1_like_the_editor():
    ring = Structure(elements=("C", "C", "C"), coordinates=((0, 0, 0), (1.4, 0, 0), (0.7, 1.2, 0)),
                     bonds=(Bond(0, 1, 1.5), Bond(1, 2, 1.5), Bond(0, 2, 1.5)))
    [problem] = chemistry_problems(ring)
    assert (problem.atoms, problem.message) == (
        (0, 1, 2), "Can't kekulize mol.  Unkekulized atoms: 1 2 3")


def test_a_triplet_methylene_with_multiplicity_3_is_not_reported_as_missing_bonds():
    carbene = Structure(elements=("C", "H", "H"),
                        coordinates=((0, 0, 0), (0.9, 0.6, 0), (-0.9, 0.6, 0)),
                        bonds=(Bond(0, 1), Bond(0, 2)), multiplicity=3)
    assert chemistry_problems(carbene) == ()


def test_methylene_with_multiplicity_1_is_reported_with_the_unpaired_electrons():
    carbene = Structure(elements=("C", "H", "H"),
                        coordinates=((0, 0, 0), (0.9, 0.6, 0), (-0.9, 0.6, 0)),
                        bonds=(Bond(0, 1), Bond(0, 2)))
    [problem] = chemistry_problems(carbene)
    assert problem.message == ("atom 1 (C) has fewer bonds than its usual valence; add a bond or "
                               "hydrogens")


def test_a_radical_with_multiplicity_3_but_two_unpaired_electrons_missing_is_reported():
    lone = Structure(elements=("C", "H"), coordinates=((0, 0, 0), (1.09, 0, 0)),
                     bonds=(Bond(0, 1),), multiplicity=2)
    messages = [p.message for p in chemistry_problems(lone)]
    assert messages == ["atom 1 (C) has fewer bonds than its usual valence; add a bond or "
                        "hydrogens", "the atoms have 3 unpaired electrons, but multiplicity 2 "
                        "means 1"]


def test_chemistry_checks_on_eight_threads_at_once_all_give_the_same_answer(water):
    from concurrent.futures import ThreadPoolExecutor

    bad = water.derive(coordinates=water.coordinates).derive(charge=0)
    over = Structure(elements=("C", "H", "H", "H", "H", "H"),
                     coordinates=((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
                                  (0, 0, 1)), bonds=tuple(Bond(0, i) for i in range(1, 6)))
    # Each call checks a different structure (moved by k tenths of an ångström), so none is cached.
    shifted = [over.derive(coordinates=tuple((x + k / 10, y, z) for x, y, z in over.coordinates))
               for k in range(32)]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda s: [p.message for p in chemistry_problems(s)], shifted))
    assert answers == [["atom 1 (C) has a valence of 5, more than C allows"]] * 32
    assert chemistry_problems(bad) == ()
