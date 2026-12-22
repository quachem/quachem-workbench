# tests/unit/test_compare.py
import pytest

from qchem_workbench.chem.compare import bond_set, compare_end, fragments
from qchem_workbench.core.molecule import Molecule


def mol(elements, coords):
    return Molecule(
        elements=tuple(elements),
        coordinates_angstrom=tuple(tuple(map(float, c)) for c in coords),
        charge=0,
        multiplicity=1,
    )


HCN = mol("CNH", [(0, 0, 0), (1.156, 0, 0), (-1.065, 0, 0)])
HNC = mol("CNH", [(1.17, 0, 0), (0, 0, 0), (-0.995, 0, 0)])
H2_A = mol("HH", [(0, 0, 0), (0.74, 0, 0)])
H2_B = mol("HH", [(0, 0, 0), (0.84, 0, 0)])


def test_hcn_and_hnc_have_different_bonds_with_the_same_atom_order():
    assert bond_set(HCN.elements, HCN.coordinates_angstrom) == frozenset({(0, 1), (0, 2)})
    assert bond_set(HNC.elements, HNC.coordinates_angstrom) == frozenset({(0, 1), (1, 2)})


def test_an_end_that_is_hnc_matches_an_hnc_product_and_not_an_hcn_reactant():
    assert compare_end(HNC, [("job-p", HNC, 1)], "product").same_bonding is True
    c = compare_end(HNC, [("job-r", HCN, 1)], "reactant")
    assert (
        c.same_bonding is False
        and c.unmatched_end == ("CHN",)
        and c.unmatched_reference == ("CHN",)
    )


def test_two_hydrogen_molecules_0_1_angstrom_apart_in_length_have_an_rmsd_of_0_05_angstrom():
    c = compare_end(H2_A, [("job-h2", H2_B, 1)], "reactant")
    assert c.same_bonding is True and c.rmsd_angstrom == pytest.approx((0.05,), abs=1e-6)


def test_an_end_with_two_fragments_matches_two_reactant_jobs_in_any_order():
    far = mol("CNHHH", [(0, 0, 0), (1.156, 0, 0), (-1.065, 0, 0), (10, 0, 0), (10.74, 0, 0)])
    assert [f.formula for f in fragments(far.elements, far.coordinates_angstrom)] == ["CHN", "H2"]
    assert (
        compare_end(far, [("job-h2", H2_A, 1), ("job-hcn", HCN, 1)], "reactant").same_bonding
        is True
    )


def test_a_reference_counted_twice_needs_two_matching_fragments():
    two_h2 = mol("HHHH", [(0, 0, 0), (0.74, 0, 0), (10, 0, 0), (10.74, 0, 0)])
    assert compare_end(two_h2, [("job-h2", H2_A, 2)], "reactant").same_bonding is True
    assert compare_end(two_h2, [("job-h2", H2_A, 1)], "reactant").same_bonding is False


def test_the_fragments_of_two_far_apart_molecules_have_their_formulas_without_rdkit():
    from qchem_workbench.chem.compare import components, fragment_formulas

    far = mol("CNHHH", [(0, 0, 0), (1.156, 0, 0), (-1.065, 0, 0), (10, 0, 0), (10.74, 0, 0)])
    assert components(far.elements, far.coordinates_angstrom) == ((0, 1, 2), (3, 4))
    assert fragment_formulas(far.elements, far.coordinates_angstrom) == ("CHN", "H2")
