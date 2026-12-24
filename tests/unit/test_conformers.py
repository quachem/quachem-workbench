import pytest

from qchem_workbench.chem.conformers import (
    ConformerSettings,
    check_same_molecule,
    heavy_atom_rmsd,
    same_conformer,
    search_conformers,
)
from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.errors import InputError


def test_benzene_has_no_rotatable_bonds_and_gives_one_conformer():
    s = search_conformers(molecule_from_smiles("c1ccccc1"))
    assert (s.rotatable_bonds, len(s.conformers)) == (0, 1)


def test_butane_gives_its_anti_and_gauche_conformers_within_the_window():
    s = search_conformers(molecule_from_smiles("CCCC"))
    assert s.rotatable_bonds == 1 and 2 <= len(s.conformers) <= 3
    assert s.conformers[0].relative_energy_kj_mol == 0.0
    assert all(c.relative_energy_kj_mol <= 25.0 for c in s.conformers)


def test_a_molecule_with_two_rotatable_bonds_gets_fifty_embeddings():
    # 1-butanol: RDKit's strict definition counts C1-C2 and C2-C3; bonds to terminal heavy
    # atoms do not count.
    s = search_conformers(molecule_from_smiles("CCCCO"))
    assert (s.rotatable_bonds, s.settings["embeddings"].value) == (2, 50)


def test_the_conformers_keep_the_input_atom_order_and_bonds():
    m = molecule_from_smiles("CCCO")
    s = search_conformers(m)
    for c in s.conformers:
        assert c.molecule.elements == m.elements and c.molecule.bonds == m.bonds


def test_the_same_input_gives_the_same_conformers():
    a = search_conformers(molecule_from_smiles("CCCCO"))
    b = search_conformers(molecule_from_smiles("CCCCO"))
    assert [c.molecule.content_hash for c in a.conformers] == [
        c.molecule.content_hash for c in b.conformers
    ]


def test_max_conformers_keeps_the_lowest_by_force_field_energy():
    s = search_conformers(molecule_from_smiles("CCCCCCO"), ConformerSettings(max_conformers=3))
    assert len(s.conformers) == 3 and s.found_in_window >= 3
    assert [c.index for c in s.conformers] == [1, 2, 3]
    assert s.conformers[0].relative_energy_kj_mol <= s.conformers[2].relative_energy_kj_mol


def test_a_conformer_is_the_same_as_itself_and_differs_from_a_rotamer():
    s = search_conformers(molecule_from_smiles("CCCC"))
    first, other = s.conformers[0].molecule, s.conformers[1].molecule
    assert heavy_atom_rmsd(first, first) == pytest.approx(0.0, abs=1e-6)
    assert same_conformer(first, first, 0.0) and not same_conformer(first, other, 0.0)


def test_two_structures_with_different_atom_orders_are_refused_as_conformers():
    with pytest.raises(InputError, match="same atoms in the same order"):
        check_same_molecule(molecule_from_smiles("CCO"), molecule_from_smiles("OCC"))


def test_every_conformer_keeps_the_inputs_stereocentre():
    from rdkit import Chem

    from qchem_workbench.chem.conformers import _force_field_molecule

    def cip(molecule):
        mol = _force_field_molecule(molecule)
        Chem.AssignStereochemistryFrom3D(mol)
        return Chem.FindMolChiralCenters(mol)

    m = molecule_from_smiles("C[C@@H](O)CC")
    assert {tuple(cip(c.molecule)) for c in search_conformers(m).conformers} == {tuple(cip(m))}


def test_a_nitro_group_gets_its_formal_charges_without_an_rdkit_error_message(capfd):
    from qchem_workbench.chem.conformers import _force_field_molecule
    from qchem_workbench.chem.smiles import molecule_from_smiles

    capfd.readouterr()
    mol = _force_field_molecule(molecule_from_smiles("C[N+](=O)[O-]", name="nitromethane"))
    charges = sorted(a.GetFormalCharge() for a in mol.GetAtoms() if a.GetSymbol() in "NO")
    assert charges == [-1, 0, 1]
    assert "valence" not in capfd.readouterr().err
