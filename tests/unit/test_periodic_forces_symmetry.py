import numpy as np
import pytest
from periodic_cases import DISTORTED_SILICON, HBN, MGO, SILICON, UREA

spglib = pytest.importorskip("spglib")

from qchem_workbench.runner.periodic.symmetry import forces_vanish  # noqa: E402


def still(structure) -> bool:
    return forces_vanish(np.array(structure.lattice_vectors_angstrom),
                         structure.fractional_coordinates(),
                         [ord(e[0]) * 256 + ord(e[-1]) for e in structure.elements])


def test_every_atom_of_diamond_rock_salt_and_hexagonal_boron_nitride_has_no_force():
    assert [still(s) for s in (SILICON, MGO, HBN)] == [True, True, True]


def test_the_atoms_of_urea_and_of_a_distorted_cell_can_have_forces():
    assert [still(s) for s in (UREA, DISTORTED_SILICON)] == [False, False]
