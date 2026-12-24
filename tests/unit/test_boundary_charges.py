"""Z1 and RCD boundary charges and the cut residue's fractional charge (core/boundary.py).

The small case: Q1 is atom 0, M1 atom 1 with charge 0.1, and M2 atoms 2, 3 and 4 with charge
-0.05 each, bonded to M1."""

import numpy as np
import pytest

from qchem_workbench.core.boundary import (
    balance_cut_residues,
    boundary_charges,
    distribute_charge_gradient,
)

CHARGES = np.array([0.3, 0.1, -0.05, -0.05, -0.05])
COORDS = np.array([[0.0, 0, 0], [1.5, 0, 0], [2.0, 1.4, 0], [2.0, -0.7, 1.2],
                   [2.0, -0.7, -1.2]])
NEIGHBOURS = [[1], [0, 2, 3, 4], [1], [1], [1]]
QUANTUM = {0}
BOUNDARY = [(0, 1)]


def embed(scheme):
    return boundary_charges(CHARGES, COORDS, QUANTUM, BOUNDARY, NEIGHBOURS, scheme)


def test_z1_removes_m1_charge_and_keeps_m2_charges():
    e = embed("z1")
    assert e.charges.tolist() == [0.0, -0.05, -0.05, -0.05]
    assert len(e.positions) == 4


def test_rcd_puts_two_thirds_of_m1_charge_at_each_bond_midpoint():
    e = embed("rcd")
    assert e.charges[4:] == pytest.approx([0.0666667] * 3, abs=1e-7)
    assert e.positions[4] == pytest.approx([1.75, 0.7, 0.0])


def test_rcd_lowers_each_m2_charge_by_one_third_of_m1_charge():
    e = embed("rcd")
    assert e.charges[0] == 0.0
    assert e.charges[1:4] == pytest.approx([-0.0833333] * 3, abs=1e-7)


def test_rcd_keeps_the_total_classical_charge():
    assert embed("rcd").charges.sum() == pytest.approx(CHARGES[1:].sum(), abs=1e-12)


def test_cut_residue_fraction_is_added_to_m1_before_redistribution():
    # Alanine in Amber ff14SB (amber14/protein.ff14SB.xml in OpenMM 8.6.1): N, H, CA, HA, CB,
    # HB1, HB2, HB3, C, O. With the side chain (CB and its hydrogens) quantum, the backbone's
    # charges add up to 0.0016, which goes onto CA (M1) so the classical part adds up to 0.
    ala = np.array([-0.4157, 0.2719, 0.0337, 0.0823, -0.1825, 0.0603, 0.0603, 0.0603, 0.5973,
                    -0.5679])
    quantum = {4, 5, 6, 7}
    backbone = [0, 1, 2, 3, 8, 9]
    assert ala[backbone].sum() == pytest.approx(0.0016, abs=1e-12)
    balanced = balance_cut_residues(ala, quantum, [(4, 2)], [0] * 10, [0] * 10)
    assert balanced[2] == pytest.approx(0.0321, abs=1e-12)
    assert balanced[backbone].sum() == pytest.approx(0.0, abs=1e-12)


def test_rcd_midpoint_gradient_splits_half_to_m1_and_half_to_m2():
    e = embed("rcd")
    gradient = np.zeros((len(e.charges), 3))
    gradient[4] = [0.2, -0.4, 0.6]  # the midpoint of M1 and M2 atom 2
    atoms = distribute_charge_gradient(gradient, e, 5)
    assert atoms[1] == pytest.approx([0.1, -0.2, 0.3])
    assert atoms[2] == pytest.approx([0.1, -0.2, 0.3])
    assert atoms[[0, 3, 4]] == pytest.approx(np.zeros((3, 3)))
