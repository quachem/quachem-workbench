"""Crystals the unit and engine tests of periodic jobs share."""

import numpy as np

from qchem_workbench.core.crystal import PeriodicStructure

# Silicon's primitive cell at the experimental a = 5.431 Å, as in the engine probe
# (docs/evidence/2026-12-08-periodic-probe).
SILICON = PeriodicStructure(
    name="silicon",
    lattice_vectors_angstrom=((0.0, 2.7155, 2.7155), (2.7155, 0.0, 2.7155),
                              (2.7155, 2.7155, 0.0)),
    elements=("Si", "Si"),
    coordinates_angstrom=((0.0, 0.0, 0.0), (1.35775, 1.35775, 1.35775)))

# Silicon with its second atom 0.1 Å off its site and a sheared, stretched cell, so that no force
# or stress component is zero by symmetry.
_SHEAR = np.eye(3) + np.array([[0.010, 0.004, 0.000], [0.004, -0.006, 0.003],
                               [0.000, 0.003, 0.002]])
DISTORTED_SILICON = SILICON.moved(
    (np.array(SILICON.coordinates_angstrom) + [[0, 0, 0], [0.10, -0.05, 0.03]]) @ _SHEAR,
    np.array(SILICON.lattice_vectors_angstrom) @ _SHEAR)


def cubic(a: float, atoms, **fields) -> PeriodicStructure:
    """A cubic cell of side a Å with atoms at fractional coordinates."""
    return PeriodicStructure(
        lattice_vectors_angstrom=((a, 0.0, 0.0), (0.0, a, 0.0), (0.0, 0.0, a)),
        elements=tuple(e for e, _ in atoms),
        coordinates_angstrom=tuple(tuple(a * x for x in f) for _, f in atoms), **fields)


def slab(c=(0.0, 0.0, 20.0), z=(0.0, 1.36), **fields) -> PeriodicStructure:
    """Two silicon atoms in a 3.84 Å square cell with vacuum along c."""
    return PeriodicStructure(
        lattice_vectors_angstrom=((3.84, 0.0, 0.0), (0.0, 3.84, 0.0), c),
        periodic=fields.pop("periodic", (True, True, False)), elements=("Si", "Si"),
        coordinates_angstrom=((0.0, 0.0, z[0]), (1.92, 1.92, z[1])), **fields)


# Aluminium's conventional cell: the primitive cell has 13 electrons, an odd number.
ALUMINIUM = cubic(4.05, [("Al", (0, 0, 0)), ("Al", (0, 0.5, 0.5)), ("Al", (0.5, 0, 0.5)),
                         ("Al", (0.5, 0.5, 0))], name="aluminium")

# Two AA' layers of hexagonal boron nitride (a = 2.504 Å, c = 6.661 Å).
_A = 2.504
HBN = PeriodicStructure(
    name="h-BN",
    lattice_vectors_angstrom=((_A, 0.0, 0.0), (-_A / 2, _A * 0.8660254037844386, 0.0),
                              (0.0, 0.0, 6.661)),
    elements=("B", "N", "B", "N"),
    coordinates_angstrom=((0.0, _A / 3**0.5, 1.66525), (_A / 2, _A / (2 * 3**0.5), 1.66525),
                          (_A / 2, _A / (2 * 3**0.5), 4.99575), (0.0, _A / 3**0.5, 4.99575)))
