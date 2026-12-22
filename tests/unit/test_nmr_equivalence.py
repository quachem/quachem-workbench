from qchem_workbench.chem.nmr_equivalence import apply_overrides, equivalence_groups
from qchem_workbench.chem.smiles import molecule_from_smiles


def h_groups_on(molecule, heavy_index):
    """The hydrogen groups that contain the hydrogens bonded to heavy_index."""
    bonded = {j if i == heavy_index else i for i, j, _ in molecule.bonds if heavy_index in (i, j)}
    hs = {a for a in bonded if molecule.elements[a] == "H"}
    return [g for g in equivalence_groups(molecule).groups if set(g.atoms) & hs]


def test_the_three_methyl_hydrogens_of_ethanol_form_one_group():
    m = molecule_from_smiles("CCO")
    [g] = h_groups_on(m, 0)
    assert len(g.atoms) == 3 and g.reason == "methyl"


def test_the_enantiotopic_ch2_hydrogens_of_ethanol_form_one_group():
    m = molecule_from_smiles("CCO")
    [g] = h_groups_on(m, 1)
    assert len(g.atoms) == 2


def test_the_diastereotopic_ch2_hydrogens_of_2_butanol_are_kept_apart():
    m = molecule_from_smiles("C[C@@H](O)CC")
    groups = h_groups_on(m, 3)
    assert sorted(len(g.atoms) for g in groups) == [1, 1]


def test_the_diastereotopic_methyl_carbons_of_3_methyl_2_butanol_are_kept_apart():
    m = molecule_from_smiles("CC(C)[C@@H](C)O")
    groups = {g.key: g for g in equivalence_groups(m).groups}
    assert groups["C1"].atoms == (0,) and groups["C3"].atoms == (2,)


def test_the_four_ring_hydrogens_of_p_xylene_form_one_group_and_its_six_methyl_hydrogens_another():
    m = molecule_from_smiles("Cc1ccc(C)cc1")
    hs = [g for g in equivalence_groups(m).groups if g.element == "H"]
    assert sorted(len(g.atoms) for g in hs) == [4, 6]


def test_4_chlorotoluene_has_two_ring_hydrogen_groups_of_two():
    m = molecule_from_smiles("Cc1ccc(Cl)cc1")
    ring = [g for g in equivalence_groups(m).groups if g.element == "H" and g.reason == "symmetry"]
    assert sorted(len(g.atoms) for g in ring) == [2, 2]


def test_the_two_carboxylate_oxygens_of_acetate_form_one_group():
    m = molecule_from_smiles("CC(=O)[O-]")
    [o] = [g for g in equivalence_groups(m).groups if g.element == "O"]
    assert o.atoms == (2, 3)


def test_without_the_diastereotopic_split_the_ch2_hydrogens_of_2_butanol_are_one_group():
    m = molecule_from_smiles("C[C@@H](O)CC")
    hs3 = {a for i, j, _ in m.bonds for a in (i, j) if 3 in (i, j) and m.elements[a] == "H"}
    groups = [
        g for g in equivalence_groups(m, split_diastereotopic=False).groups if set(g.atoms) & hs3
    ]
    assert [len(g.atoms) for g in groups] == [2]


def test_every_atom_is_in_exactly_one_group():
    m = molecule_from_smiles("CC(C)[C@@H](C)O")
    atoms = sorted(a for g in equivalence_groups(m).groups for a in g.atoms)
    assert atoms == list(range(len(m.elements)))


def test_a_structure_without_bonds_is_grouped_from_its_coordinates():
    m = molecule_from_smiles("CCO")
    bare = m.model_copy(update={"bonds": None})
    assert [len(g.atoms) for g in h_groups_on(m, 0)] == [3]
    assert sorted(len(g.atoms) for g in equivalence_groups(bare).groups) == sorted(
        len(g.atoms) for g in equivalence_groups(m).groups
    )


def test_merging_two_diastereotopic_hydrogens_gives_one_group():
    m = molecule_from_smiles("C[C@@H](O)CC")
    split = [g for g in h_groups_on(m, 3)]
    merged = apply_overrides(
        equivalence_groups(m).groups, merges=[[split[0].atoms[0], split[1].atoms[0]]], splits=[]
    )
    assert any(set(g.atoms) == {split[0].atoms[0], split[1].atoms[0]} for g in merged)


def test_merging_atoms_of_two_elements_is_refused():
    m = molecule_from_smiles("CCO")
    import pytest

    with pytest.raises(ValueError, match="one element"):
        apply_overrides(equivalence_groups(m).groups, merges=[[0, 3]], splits=[])


def test_the_two_terminal_ch2_hydrogens_of_propene_are_kept_apart_by_e_z_geometry():
    m = molecule_from_smiles("C=CC")
    assert sorted(len(g.atoms) for g in h_groups_on(m, 0)) == [1, 1]
