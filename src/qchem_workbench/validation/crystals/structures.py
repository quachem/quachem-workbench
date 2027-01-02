"""Build the reference crystals from what their sources give: a lattice constant and a prototype,
or a cell with fractional coordinates."""

import math

import numpy as np

from ...core.cell import periodic_pairs
from ...core.crystal import BULK, PeriodicStructure
from ...core.molecule import hill_formula
from ...editor.elements import COVALENT_RADIUS

_FCC = ((0.0, 0.5, 0.5), (0.5, 0.0, 0.5), (0.5, 0.5, 0.0))
_CUBE = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_EDGES = ((0.5, 0, 0), (0, 0.5, 0), (0, 0, 0.5))
_FACES = ((0.5, 0.5, 0), (0.5, 0, 0.5), (0, 0.5, 0.5))
_QUARTERS = ((0.75, 0.75, 0.25), (0.75, 0.25, 0.75), (0.25, 0.75, 0.75))
# Two atoms of a molecule are bonded below this multiple of the sum of their covalent radii.
BOND_FACTOR = 1.25

# Each prototype: its lattice vectors in units of the cubic lattice constant a, and its sites as
# (index of the element, position in units of a).
PROTOTYPES: dict[str, tuple[tuple, tuple]] = {
    "diamond": (_FCC, ((0, (0, 0, 0)), (0, (0.25, 0.25, 0.25)))),
    "zincblende": (_FCC, ((0, (0, 0, 0)), (1, (0.25, 0.25, 0.25)))),
    "rocksalt": (_FCC, ((0, (0, 0, 0)), (1, (0.5, 0.5, 0.5)))),
    "cscl": (_CUBE, ((0, (0, 0, 0)), (1, (0.5, 0.5, 0.5)))),
    # The first element on the fcc sites, the second in the tetrahedral holes.
    "fluorite": (_FCC, ((0, (0, 0, 0)), (1, (0.25, 0.25, 0.25)), (1, (0.75, 0.75, 0.75)))),
    "fcc": (_FCC, ((0, (0, 0, 0)),)),
    # The oxides XO3, X2O3 and X2O5 of the all-electron verification set (Bosoni et al., Nat. Rev.
    # Phys. 2024, 6, 45), read from its structure files.
    "reo3": (_CUBE, ((0, (0, 0, 0)), *((1, p) for p in _EDGES))),
    "x2o3": (_CUBE, (*((0, p) for p in ((0.25, 0.25, 0.25), *_QUARTERS)),
                     *((1, p) for p in (*_EDGES, *_FACES)))),
    "x2o5": (_CUBE, (*((0, p) for p in ((0, 0, 0), *_FACES)),
                     *((1, p) for p in (*_EDGES, (0.5, 0.5, 0.5), *_QUARTERS, (0.75, 0.25, 0.25),
                                        (0.25, 0.75, 0.25), (0.25, 0.25, 0.75))))),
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


def from_volume(name: str, prototype: str, elements, volume: float) -> PeriodicStructure:
    """The prototype whose primitive cell has this volume in Å³."""
    vectors, _ = PROTOTYPES[prototype]
    return from_prototype(name, prototype, elements,
                          (volume / abs(np.linalg.det(np.array(vectors)))) ** (1 / 3))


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


def first_molecule(crystal: PeriodicStructure,
                   molecules: int, formula: str) -> tuple[list[str], np.ndarray]:
    """The elements and coordinates of the molecule of the crystal's first atom, put together
    across the cell's faces. Raises ValueError when it does not have the formula or does not hold
    one part in `molecules` of the cell's atoms."""
    lattice, xyz = np.array(crystal.lattice_vectors_angstrom), crystal.coordinates_angstrom
    radius = [COVALENT_RADIUS[e] for e in crystal.elements]
    neighbours: dict[int, list[tuple[int, np.ndarray]]] = {i: [] for i in range(len(radius))}
    for i, j, distance, image in periodic_pairs(xyz, lattice, BULK,
                                                2 * BOND_FACTOR * max(radius)):
        if distance < BOND_FACTOR * (radius[i] + radius[j]):
            shift = np.array(image, float)
            neighbours[i].append((j, shift))
            neighbours[j].append((i, -shift))
    images = {0: np.zeros(3)}
    waiting = [0]
    while waiting:
        i = waiting.pop()
        for j, shift in neighbours[i]:
            if j not in images:
                images[j] = images[i] + shift
                waiting.append(j)
    atoms = sorted(images)
    if len(atoms) * molecules != len(radius):
        raise ValueError(f"{crystal.name}: found a molecule of {len(atoms)} atoms, but the cell "
                         f"holds {len(radius)} atoms in {molecules} molecules")
    elements = [crystal.elements[i] for i in atoms]
    if hill_formula(elements) != formula:
        raise ValueError(f"{crystal.name}: the structure holds {hill_formula(elements)} and not "
                         f"{formula}")
    return (elements,
            np.array([np.array(xyz[i]) + images[i] @ lattice for i in atoms]))


def in_box(name: str, elements, coordinates, gap: float, smallest: float) -> PeriodicStructure:
    """A molecule in the middle of a cubic cell whose side is the molecule's longest extent plus
    `gap` Å, and at least `smallest` Å."""
    xyz = np.array(coordinates)
    side = max(smallest, float(np.ptp(xyz, axis=0).max()) + gap)
    xyz += side / 2 - (xyz.max(axis=0) + xyz.min(axis=0)) / 2
    return _structure(name, side * np.eye(3), elements, xyz)
