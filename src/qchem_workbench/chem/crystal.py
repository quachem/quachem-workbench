"""Crystal tools for the 3D editor: the space group and the primitive and conventional cells
from spglib (BSD-3-Clause; docs/decisions.md, "Dependency licences"), and the workbench's own
supercells, slabs, wrapping and k-point meshes.

The symmetry tolerance is provisional until the chemist collaborator's review: 1e-3 Å, spglib's
symprec, tight enough that a structure read from a CIF or POSCAR keeps the symmetry its file
states and loose enough for coordinates written with five decimals.
"""

import itertools
import math
from dataclasses import dataclass

import numpy as np

from ..core.annotations import Annotations
from ..core.cell import (
    as_matrix,
    periodic_pairs,
    reciprocal_lengths,
    to_cartesian,
    to_fractional,
    wrap_fractional,
)
from ..core.elements import ATOMIC_NUMBER, ELEMENTS
from ..core.spacing import MIN_ATOM_DISTANCE_ANGSTROM
from ..editor.errors import EditError
from ..editor.structure import Structure, check_atom_limit, perceive_bonds

SYMPREC_ANGSTROM = 1e-3  # provisional; see the module's description
MAX_MILLER = 20


def _spglib_call(function, *args, **kwargs):
    """A spglib function with its errors raised as exceptions (its documented new behaviour;
    the old one returned None and is deprecated)."""
    import spglib
    import spglib.error

    spglib.error.OLD_ERROR_HANDLING = False
    try:
        return getattr(spglib, function)(*args, **kwargs)
    except spglib.SpglibError as exc:
        raise EditError(f"spglib could not do this: {exc}") from None


def _need_lattice(s: Structure, what: str) -> None:
    if s.lattice is None:
        raise EditError(f"{what} needs a lattice; set one with cell a, b, c, alpha, beta, gamma")
    if not s.elements:
        raise EditError(f"{what} needs atoms")


def _spglib_cell(s: Structure):
    return (as_matrix(s.lattice), to_fractional(s.coordinates, s.lattice),
            [ATOMIC_NUMBER[e] for e in s.elements])


@dataclass(frozen=True)
class SpaceGroup:
    symbol: str
    number: int
    tolerance_angstrom: float


def space_group(s: Structure, tolerance: float = SYMPREC_ANGSTROM) -> SpaceGroup:
    """The space group spglib finds within the tolerance, for a structure periodic in three
    directions."""
    _need_lattice(s, "the space group")
    if not all(s.pbc):
        raise EditError("the space group needs a structure periodic in three directions; a "
                        "slab has a layer group, which the editor does not find")
    dataset = _spglib_call("get_symmetry_dataset", _spglib_cell(s), symprec=tolerance)
    return SpaceGroup(dataset.international, int(dataset.number), tolerance)


def _from_cell(s: Structure, lattice, fractional, numbers) -> Structure:
    lattice = tuple(tuple(float(x) for x in row) for row in np.asarray(lattice))
    elements = tuple(ELEMENTS[int(n) - 1] for n in numbers)
    check_atom_limit(len(elements))
    coordinates = tuple(tuple(float(x) for x in row)
                        for row in to_cartesian(wrap_fractional(fractional), lattice))
    bonds = perceive_bonds(elements, coordinates, lattice=lattice, pbc=s.pbc)
    return s.derive(elements=elements, coordinates=coordinates, bonds=bonds, lattice=lattice,
                    annotations=Annotations())


def standard_cell(s: Structure, primitive: bool,
                  tolerance: float = SYMPREC_ANGSTROM) -> Structure:
    """spglib's standardised primitive or conventional cell. The atoms are spglib's, so atom
    names, residues and groups are dropped."""
    _need_lattice(s, "primitive" if primitive else "conventional")
    if not all(s.pbc):
        raise EditError("primitive and conventional cells need a structure periodic in three "
                        "directions")
    cell = _spglib_call("standardize_cell", _spglib_cell(s), to_primitive=primitive,
                        no_idealize=False, symprec=tolerance)
    return _from_cell(s, *cell)


def _matrix(spec) -> np.ndarray:
    m = np.array(spec, dtype=int)
    if m.shape == (3,):
        m = np.diag(m)
    if m.shape != (3, 3):
        raise EditError("a supercell takes three repeats, such as 2 2 1, or a 3x3 integer matrix")
    return m


def supercell(s: Structure, spec) -> Structure:
    """The structure repeated by an integer matrix M with a positive determinant: the new
    lattice is M times the old one, and every atom appears once for each old cell inside the
    new one. Atom names, residues and B-factors repeat, and each group holds every copy of its
    atoms. A non-periodic direction must have a repeat of 1."""
    _need_lattice(s, "supercell")
    m = _matrix(spec)
    det = int(round(np.linalg.det(m)))
    if det <= 0:
        raise EditError("the supercell matrix must have a positive determinant")
    for k in range(3):
        if not s.pbc[k] and (m[k, k] != 1 or np.count_nonzero(m[k]) != 1
                             or np.count_nonzero(m[:, k]) != 1):
            raise EditError(f"direction {'abc'[k]} is not periodic, so it repeats once")
    check_atom_limit(len(s.elements) * det)
    old = as_matrix(s.lattice)
    new = m @ old
    inverse = np.linalg.inv(m)
    # The old-cell translations inside the new cell: integer vectors whose coordinates in the
    # new basis lie in [0, 1).
    corners = np.array(list(itertools.product((0, 1), repeat=3))) @ m
    lo, hi = corners.min(axis=0), corners.max(axis=0)
    shifts = []
    for t in itertools.product(*(range(lo[k], hi[k] + 1) for k in range(3))):
        f = np.array(t) @ inverse
        if np.all(f >= -1e-9) and np.all(f < 1 - 1e-9):
            shifts.append(t)
    if len(shifts) != det:
        raise EditError("the supercell matrix did not give a whole number of cells")
    frac = to_fractional(s.coordinates, old)
    elements, coordinates = [], []
    for t in shifts:
        for i in range(len(s.elements)):
            elements.append(s.elements[i])
            coordinates.append((frac[i] + np.array(t)) @ old)
    count = len(s.elements)
    a = s.annotations
    annotations = Annotations(
        atom_names=None if a.atom_names is None else a.atom_names * det,
        residue_index=None if a.residue_index is None else a.residue_index * det,
        residues=a.residues,
        b_factors=None if a.b_factors is None else a.b_factors * det,
        groups=tuple((n, tuple(sorted(i + c * count for c in range(det) for i in atoms)))
                     for n, atoms in a.groups))
    lattice = tuple(tuple(float(x) for x in row) for row in new)
    coords = tuple(tuple(float(x) for x in row) for row in coordinates)
    bonds = perceive_bonds(tuple(elements), coords, lattice=lattice, pbc=s.pbc)
    return s.derive(elements=tuple(elements), coordinates=coords, bonds=bonds, lattice=lattice,
                    annotations=annotations)


def wrap(s: Structure) -> Structure:
    """Every atom moved by whole lattice vectors into the cell along each periodic direction.
    Bonds keep their atoms and move their images to match."""
    _need_lattice(s, "wrap")
    raw = to_fractional(s.coordinates, s.lattice)
    wrapped = wrap_fractional(raw, s.pbc)
    moved = np.rint(raw - wrapped).astype(int)
    coordinates = tuple(tuple(float(x) for x in row) for row in to_cartesian(wrapped, s.lattice))
    bonds = tuple(type(b)(b.a, b.b, b.order, tuple(int(b.image[k] + moved[b.b][k]
                                                       - moved[b.a][k]) for k in range(3)))
                  for b in s.bonds)
    return s.derive(coordinates=coordinates, bonds=bonds)


def set_cell(s: Structure, lattice, scale_atoms: bool) -> Structure:
    """The structure with a new lattice. With scale_atoms the atoms keep their fractional
    coordinates; without it they keep their Cartesian ones. Bonds are found again."""
    lattice = tuple(tuple(float(x) for x in row) for row in lattice)
    pbc = s.pbc or (True, True, True)
    if scale_atoms and s.lattice is not None:
        frac = to_fractional(s.coordinates, s.lattice)
        coordinates = tuple(tuple(float(x) for x in row) for row in to_cartesian(frac, lattice))
    else:
        coordinates = s.coordinates
    bonds = perceive_bonds(s.elements, coordinates, lattice=lattice, pbc=pbc)
    return s.derive(coordinates=coordinates, bonds=bonds, lattice=lattice, pbc=pbc)


def remove_cell(s: Structure) -> Structure:
    """The structure as a molecule: the lattice goes, and bonds are found within the cell."""
    if s.lattice is None:
        raise EditError("the structure has no lattice to remove")
    return s.derive(lattice=None, pbc=None, bonds=perceive_bonds(s.elements, s.coordinates))


def _ext_gcd(a: int, b: int) -> tuple[int, int]:
    """x, y with a x + b y = gcd(a, b)."""
    if b == 0:
        return (1, 0) if a >= 0 else (-1, 0)
    if a % b == 0:
        return 0, (1 if b > 0 else -1)
    x, y = _ext_gcd(b, a % b)
    return y, x - y * (a // b)


def _surface_basis(h: int, k: int, l: int, lattice: np.ndarray) -> np.ndarray:  # noqa: E741
    """Integer rows c1, c2, c3 with determinant ±1 such that c1 and c2 span the (hkl) plane of
    the lattice, by the extended Euclidean construction (as ASE's ase.build.surface does)."""
    a1, a2, a3 = lattice
    if h == 0 and k == 0:
        return np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]])
    if h == 0 and l == 0:
        return np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]])
    if k == 0 and l == 0:
        return np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]])
    p, q = _ext_gcd(k, l)
    k1 = np.dot(p * (k * a1 - h * a2) + q * (l * a1 - h * a3), l * a2 - k * a3)
    k2 = np.dot(l * (k * a1 - h * a2) - k * (l * a1 - h * a3), l * a2 - k * a3)
    if abs(k2) > 1e-10:
        i = -int(round(k1 / k2))
        p, q = p + i * l, q - i * k
    a, b = _ext_gcd(p * k + q * l, h)
    c1 = (p * k + q * l, -p * h, -q * h)
    c2 = np.array((0, l, -k)) // abs(math.gcd(l, k))
    c3 = (b, a * p, a * q)
    return np.array([c1, c2, c3])


def _primitive_indices(h: int, k: int, l: int, conventional: np.ndarray,  # noqa: E741
                       primitive: np.ndarray) -> tuple[int, int, int]:
    """The Miller indices, in the primitive cell's basis, of the plane (hkl) of the
    conventional cell: the smallest integers proportional to a_i . G."""
    g = np.array([h, k, l]) @ np.linalg.inv(conventional).T
    m = primitive @ g
    for scale in range(1, 13):
        scaled = m * scale
        if np.allclose(scaled, np.round(scaled), atol=1e-6):
            ints = [int(round(x)) for x in scaled]
            d = math.gcd(math.gcd(abs(ints[0]), abs(ints[1])), abs(ints[2])) or 1
            return tuple(x // d for x in ints)
    raise EditError("the Miller indices do not name a lattice plane of the primitive cell")


def slab(s: Structure, miller: tuple[int, int, int], layers: int, vacuum: float,
         tolerance: float = SYMPREC_ANGSTROM) -> Structure:
    """A slab cut along the plane (hkl) of the conventional cell: the primitive cell is turned
    so its first two vectors span the plane, `layers` copies of it are stacked along the third,
    which is then set along the surface normal with the length of the slab's thickness plus
    `vacuum` Å, so the top atoms of one slab are `vacuum` Å from the bottom atoms of the next
    image. The structure becomes periodic in the first two
    directions only. Atom names and groups are dropped."""
    _need_lattice(s, "slab")
    if not all(s.pbc):
        raise EditError("slab cuts a structure periodic in three directions")
    h, k, l = miller  # noqa: E741
    if (h, k, l) == (0, 0, 0) or max(abs(h), abs(k), abs(l)) > MAX_MILLER:
        raise EditError(f"Miller indices must not all be 0, and each is at most {MAX_MILLER}")
    if not 1 <= layers <= 100:
        raise EditError("a slab has 1 to 100 layers")
    if not 0 <= vacuum <= 1000:
        raise EditError("the vacuum is 0 to 1000 Å")
    cell = _spglib_cell(s)
    conventional = _spglib_call("standardize_cell", cell, to_primitive=False, symprec=tolerance)
    primitive = _spglib_call("standardize_cell", cell, to_primitive=True, symprec=tolerance)
    c_lat = np.asarray(conventional[0])
    p_lat, p_frac, p_num = (np.asarray(x) for x in primitive)
    indices = _primitive_indices(h, k, l, c_lat, p_lat)
    basis = _surface_basis(*indices, p_lat)
    surface = basis @ p_lat
    frac = wrap_fractional(to_fractional(to_cartesian(p_frac, p_lat), surface))
    check_atom_limit(len(p_num) * layers)
    elements, positions = [], []
    for n in range(layers):
        for f, z in zip(frac, p_num, strict=True):
            elements.append(ELEMENTS[int(z) - 1])
            positions.append((f + np.array([0, 0, n])) @ surface)
    a1, a2, a3 = surface
    normal = np.cross(a1, a2)
    normal /= np.linalg.norm(normal)
    if np.dot(a3, normal) < 0:
        normal = -normal
    xyz = np.array(positions)
    heights = xyz @ normal
    thickness = float(heights.max() - heights.min())
    if thickness + vacuum < 1e-3:
        raise EditError("a slab one atom thick needs some vacuum")
    c = normal * (thickness + vacuum)
    xyz = xyz - np.outer(np.full(len(xyz), heights.min()), normal)
    lattice = (tuple(float(x) for x in a1), tuple(float(x) for x in a2),
               tuple(float(x) for x in c))
    pbc = (True, True, False)
    frac2 = to_fractional(xyz, lattice)
    frac2[:, :2] -= np.floor(frac2[:, :2] + 1e-9)
    coords = tuple(tuple(float(x) for x in row) for row in to_cartesian(frac2, lattice))
    bonds = perceive_bonds(tuple(elements), coords, lattice=lattice, pbc=pbc)
    return s.derive(elements=tuple(elements), coordinates=coords, bonds=bonds, lattice=lattice,
                    pbc=pbc, annotations=Annotations())


def surface_area(s: Structure) -> float:
    a1, a2, _ = as_matrix(s.lattice)
    return float(np.linalg.norm(np.cross(a1, a2)))


def kpoint_mesh(s: Structure, spacing: float) -> tuple[int, int, int]:
    """The Monkhorst-Pack mesh that a k-point spacing in 1/Å (2π included) gives: along each
    periodic direction the reciprocal length divided by the spacing, rounded up, and 1 along a
    non-periodic direction."""
    _need_lattice(s, "a k-point mesh")
    if not spacing > 0:
        raise EditError("the k-point spacing must be a positive number in 1/Å")
    lengths = reciprocal_lengths(s.lattice)
    return tuple(max(1, math.ceil(length / spacing - 1e-9)) if s.pbc[k] else 1
                 for k, length in enumerate(lengths))


def close_contacts(s: Structure) -> list[tuple[int, int, float]]:
    """Pairs of atoms closer than the spacing rule (core/spacing.py) in any periodic image."""
    if s.lattice is None or not s.elements:
        return []
    return [(i, j, d) for i, j, d, _ in
            periodic_pairs(s.coordinates, s.lattice, s.pbc, MIN_ATOM_DISTANCE_ANGSTROM)]
