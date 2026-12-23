"""Build the reference crystals from what their sources give: a lattice constant and a prototype,
or a cell with fractional coordinates."""

import math

import numpy as np

from ...core.crystal import PeriodicStructure

_FCC = ((0.0, 0.5, 0.5), (0.5, 0.0, 0.5), (0.5, 0.5, 0.0))
_CUBE = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_ANION_CUBE = [(i, j, k) for i, j, k in np.ndindex(2, 2, 2)]

# Each prototype: its lattice vectors in units of the cubic lattice constant a, and its sites as
# (index of the element, position in units of a).
PROTOTYPES: dict[str, tuple[tuple, tuple]] = {
    "diamond": (_FCC, ((0, (0, 0, 0)), (0, (0.25, 0.25, 0.25)))),
    "zincblende": (_FCC, ((0, (0, 0, 0)), (1, (0.25, 0.25, 0.25)))),
    "rocksalt": (_FCC, ((0, (0, 0, 0)), (1, (0.5, 0.5, 0.5)))),
    "cscl": (_CUBE, ((0, (0, 0, 0)), (1, (0.5, 0.5, 0.5)))),
    # The first element on the fcc sites, the second in the tetrahedral holes.
    "fluorite": (_FCC, ((0, (0, 0, 0)), (1, (0.25, 0.25, 0.25)), (1, (0.75, 0.75, 0.75)))),
}


def _structure(name: str, lattice, elements, cartesian) -> PeriodicStructure:
    return PeriodicStructure(
        name=name, elements=tuple(elements),
        lattice_vectors_angstrom=tuple(tuple(float(x) for x in row) for row in lattice),
        coordinates_angstrom=tuple(tuple(float(x) for x in row) for row in cartesian))


def from_prototype(name: str, prototype: str, elements, a: float) -> PeriodicStructure:
    vectors, sites = PROTOTYPES[prototype]
    if len(elements) != len({i for i, _ in sites}):
        raise ValueError(f"{name}: {prototype} needs {len({i for i, _ in sites})} elements")
    return _structure(name, a * np.array(vectors), [elements[i] for i, _ in sites],
                      [a * np.array(position) for _, position in sites])


def lattice_vectors(cell) -> np.ndarray:
    """The rows a, b and c of a cell given as three lengths in Å and three angles in degrees,
    with a along x and b in the xy plane."""
    a, b, c, alpha, beta, gamma = cell
    ca, cb, cg = (math.cos(math.radians(x)) for x in (alpha, beta, gamma))
    sg = math.sin(math.radians(gamma))
    cy = (ca - cb * cg) / sg
    rows = np.array([(a, 0, 0), (b * cg, b * sg, 0),
                     (c * cb, c * cy, c * math.sqrt(1 - cb**2 - cy**2))])
    rows[np.abs(rows) < 1e-12] = 0.0
    return rows


def from_cell(name: str, cell, atoms) -> PeriodicStructure:
    """atoms: (element, x, y, z) with fractional coordinates."""
    lattice = lattice_vectors(cell)
    return _structure(name, lattice, [atom[0] for atom in atoms],
                      np.array([atom[1:] for atom in atoms], float) @ lattice)


def from_entry(entry: dict) -> PeriodicStructure:
    """The structure of one entry of a data file."""
    if "prototype" in entry:
        return from_prototype(entry["id"], entry["prototype"], entry["elements"], entry["a"])
    return from_cell(entry["id"], entry["cell"], entry["atoms"])


def scaled(structure: PeriodicStructure, volume_ratio: float) -> PeriodicStructure:
    """The structure with its volume multiplied by volume_ratio at fixed fractional
    coordinates."""
    factor = volume_ratio ** (1 / 3)
    return structure.moved(factor * np.array(structure.coordinates_angstrom),
                           factor * np.array(structure.lattice_vectors_angstrom))
