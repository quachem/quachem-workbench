import pytest

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.errors import InputError


def test_ethanol_smiles_gives_nine_atoms_with_hydrogens():
    mol = molecule_from_smiles("CCO", name="ethanol")
    assert sorted(mol.elements) == ["C", "C", "H", "H", "H", "H", "H", "H", "O"]
    assert mol.charge == 0 and mol.multiplicity == 1


def test_smiles_embedding_is_reproducible():
    assert molecule_from_smiles("CCO").content_hash == molecule_from_smiles("CCO").content_hash


def test_ammonium_smiles_carries_a_plus_one_charge():
    assert molecule_from_smiles("[NH4+]").charge == 1


def test_smiles_bonds_are_recorded():
    mol = molecule_from_smiles("C=O")
    assert (0, 1, 2.0) in mol.bonds


def test_radical_smiles_is_rejected_as_open_shell():
    with pytest.raises(InputError, match="open-shell"):
        molecule_from_smiles("[CH3]")


def test_unparseable_smiles_is_rejected():
    with pytest.raises(InputError, match="could not parse"):
        molecule_from_smiles("C1CC")


# This value changes when RDKit's embedding changes (locked version: RDKit 2026.09.2).
# A change means results from different RDKit versions start from different geometries.
def test_ethanol_embedding_matches_the_locked_rdkit_version():
    assert molecule_from_smiles("CCO").content_hash == (
        "sha256:3e7dd8b32ee177e8c294971e91e03532df66234a6f1dcee6cda591584fff3512"
    )
