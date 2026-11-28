"""Symmetry tools for the 3D editor: the point group of a structure, symmetrising it, and
building symmetric structures (spec section 4).

The operations come from the runner's own search (runner/symmetry.py, NumPy only), at the
tolerance the thermochemistry uses, so the editor reports the same group and symmetry number
as a frequency job. The runner names a group with PySCF, which the app does not install, so
this module names it from the operations themselves, in PySCF's spelling ("C2v", "Td",
"Dooh"); tests/engine/test_editor_point_groups.py checks that the two names agree.
"""

import math
import re
from dataclasses import dataclass

import numpy as np

from ..core.defaults import DEFAULTS
from ..editor.errors import EditError
from ..editor.structure import Bond, Structure, check_atom_limit
from ..runner.symmetry import (
    BOHR_IN_ANGSTROM,
    SymmetryUndetermined,
    _centred,
    _is_linear,
    _match,
    _sigma_of_group,
    symmetrise,
    symmetry_operations,
)

DEFAULT_TOLERANCE_BOHR: float = DEFAULTS["symmetry_tolerance_bohr"].value
# Operations of an exactly symmetrised structure are recounted at this tolerance (as the
# runner does), and images closer than this are one atom when a structure is replicated.
_EXACT_ANGSTROM = 1e-6
# A structure within this of a group's exact symmetry already has it, for the editor's messages.
EXACT_ANGSTROM = _EXACT_ANGSTROM
_MERGE_ANGSTROM = 1e-3
# Named symmetrisation tries tolerances up to this before it gives up.
MAX_SYMMETRIZE_TOLERANCE_BOHR = 1.0
# The smallest tolerance accepted. Below this the search compares coordinates at the rounding
# noise of double precision, and a tolerance of 0 or less would never widen to a group.
MIN_TOLERANCE_BOHR = 1e-6
# The most widening steps one symmetrize tries.
MAX_WIDENING_STEPS = 30
# The most atoms the symmetry tools accept. The operation search compares atoms pairwise, so
# its time grows with the square of the atom count: on the development machine a 216-atom cubic
# lattice took 1.2 s and a 1,000-atom one 20 s (docs/decisions.md, "Symmetry tools in the 3D
# editor"). Larger structures are refused before the search starts.
MAX_SYMMETRY_ATOMS = 300


@dataclass(frozen=True)
class PointGroup:
    name: str  # in PySCF's spelling
    symmetry_number: int
    tolerance_bohr: float
    max_deviation_angstrom: float  # how far the structure is from exact symmetry


def _check_size(s: Structure, what: str) -> None:
    if len(s.elements) > MAX_SYMMETRY_ATOMS:
        raise EditError(f"{what} works on at most {MAX_SYMMETRY_ATOMS} atoms, because the "
                        f"symmetry search compares atoms in pairs; this structure has "
                        f"{len(s.elements)}")


def check_tolerance(tolerance_bohr: float) -> float:
    """A tolerance the search accepts: finite and between MIN_TOLERANCE_BOHR and
    MAX_SYMMETRIZE_TOLERANCE_BOHR."""
    if not (math.isfinite(tolerance_bohr)
            and MIN_TOLERANCE_BOHR <= tolerance_bohr <= MAX_SYMMETRIZE_TOLERANCE_BOHR):
        raise EditError(f"the tolerance must be between {MIN_TOLERANCE_BOHR:g} and "
                        f"{MAX_SYMMETRIZE_TOLERANCE_BOHR:g} bohr, not {tolerance_bohr:g}")
    return float(tolerance_bohr)


def _masses(elements) -> np.ndarray:
    from rdkit import Chem

    table = Chem.GetPeriodicTable()
    return np.array([table.GetAtomicWeight(e) for e in elements])


def _axis_and_angle(m: np.ndarray) -> tuple[np.ndarray, float]:
    """The axis and angle of a proper rotation matrix."""
    angle = math.acos(max(-1.0, min(1.0, (np.trace(m) - 1) / 2)))
    values, vectors = np.linalg.eig(m)
    axis = np.real(vectors[:, np.argmin(np.abs(values - 1))])
    return axis / np.linalg.norm(axis), angle


def _classify(matrices: list[np.ndarray]) -> str:
    """The Schoenflies symbol, in PySCF's spelling, of a nonlinear structure's group."""
    tol = 1e-4
    eye = np.eye(3)
    inversion = any(np.allclose(m, -eye, atol=tol) for m in matrices)
    axes: list[tuple[np.ndarray, int]] = []  # each rotation axis with its highest order
    mirrors: list[np.ndarray] = []  # mirror-plane normals
    impropers = []
    for m in matrices:
        det = np.linalg.det(m)
        if det > 0 and not np.allclose(m, eye, atol=tol):
            axis, angle = _axis_and_angle(m)
            order = round(2 * math.pi / angle)
            for k, (known, n) in enumerate(axes):
                if abs(abs(known @ axis) - 1) < tol:
                    axes[k] = (known, max(n, order))
                    break
            else:
                axes.append((axis, order))
        elif det < 0:
            impropers.append(m)
            if abs(np.trace(m) - 1) < tol:
                values, vectors = np.linalg.eig(m)
                normal = np.real(vectors[:, np.argmin(np.abs(values + 1))])
                mirrors.append(normal / np.linalg.norm(normal))
    count = {n: sum(1 for _, k in axes if k == n) for n in (2, 3, 4, 5)}
    if count[3] >= 2:
        if count[5]:
            return "Ih" if inversion else "I"
        if count[4]:
            return "Oh" if inversion else "O"
        return "Th" if inversion else "Td" if mirrors else "T"
    if not axes:
        return "Cs" if mirrors else "Ci" if inversion else "C1"
    principal, n = max(axes, key=lambda a: a[1])
    perpendicular_c2 = sum(1 for axis, k in axes if k >= 2 and abs(axis @ principal) < tol)
    horizontal = any(abs(abs(normal @ principal) - 1) < tol for normal in mirrors)
    vertical = sum(1 for normal in mirrors if abs(normal @ principal) < tol)
    if perpendicular_c2 >= n:
        return f"D{n}h" if horizontal else f"D{n}d" if vertical else f"D{n}"
    if horizontal:
        return f"C{n}h"
    if vertical:
        return f"C{n}v"
    if impropers:
        return f"S{2 * n}"
    return f"C{n}"


def _group_of(elements, coords, masses, tol_angstrom: float) -> tuple[str, np.ndarray]:
    """The group's name and the symmetrised coordinates."""
    if len(elements) == 1:
        return "SO3", coords.copy()
    sym = symmetrise(list(elements), coords, masses, tol_angstrom)
    x, _ = _centred(sym, masses)
    if _is_linear(x, _EXACT_ANGSTROM) is not None:
        return ("Dooh" if _match(x, -x, list(elements), _EXACT_ANGSTROM) is not None
                else "Coov"), sym
    ops = symmetry_operations(list(elements), sym, masses, _EXACT_ANGSTROM)
    return _classify([op.matrix for op in ops]), sym


def point_group(s: Structure, tolerance_bohr: float | None = None) -> PointGroup:
    """The point group and rotational symmetry number within the tolerance (the
    thermochemistry's default when it is None)."""
    tol_bohr = DEFAULT_TOLERANCE_BOHR if tolerance_bohr is None else tolerance_bohr
    if not s.elements:
        raise EditError("there are no atoms")
    _check_size(s, "pointgroup")
    check_tolerance(tol_bohr)
    coords = np.array(s.coordinates, dtype=float)
    try:
        name, sym = _group_of(s.elements, coords, _masses(s.elements),
                              tol_bohr * BOHR_IN_ANGSTROM)
    except SymmetryUndetermined as exc:
        raise EditError(str(exc)) from None
    deviation = float(np.linalg.norm(sym - coords, axis=1).max())
    return PointGroup(name, _sigma_of_group(name), tol_bohr, deviation)


def symmetrize(s: Structure, group: str | None = None,
               tolerance_bohr: float | None = None) -> tuple[Structure, PointGroup]:
    """Moves the atoms onto exact symmetry. Without a group, the structure takes the symmetry
    found within the tolerance. With a group, the tolerance grows from the default, doubling
    each time up to 1 bohr, until the structure has that group."""
    _check_size(s, "symmetrize")
    if tolerance_bohr is not None:
        check_tolerance(tolerance_bohr)
    if group is None:
        found = point_group(s, tolerance_bohr)
        tolerances = [found.tolerance_bohr]
    else:
        tol = DEFAULT_TOLERANCE_BOHR if tolerance_bohr is None else tolerance_bohr
        tolerances = []
        while tol <= MAX_SYMMETRIZE_TOLERANCE_BOHR and len(tolerances) < MAX_WIDENING_STEPS:
            tolerances.append(tol)
            tol *= 2
    coords = np.array(s.coordinates, dtype=float)
    masses = _masses(s.elements)
    seen = []
    for tol in tolerances:
        try:
            name, sym = _group_of(s.elements, coords, masses, tol * BOHR_IN_ANGSTROM)
        except SymmetryUndetermined:
            continue
        seen.append(name)
        if group is None or name.lower() == group.lower():
            deviation = float(np.linalg.norm(sym - coords, axis=1).max())
            result = s.derive(coordinates=tuple(tuple(float(c) for c in row) for row in sym))
            return result, PointGroup(name, _sigma_of_group(name), tol, deviation)
    raise EditError(f"no tolerance up to {MAX_SYMMETRIZE_TOLERANCE_BOHR:g} bohr gives this "
                    f"structure {group} symmetry; it was found to have "
                    f"{', '.join(dict.fromkeys(seen)) or 'no definite'} symmetry")


def _rotation(axis, angle: float) -> np.ndarray:
    k = np.asarray(axis, dtype=float)
    k = k / np.linalg.norm(k)
    c, s = math.cos(angle), math.sin(angle)
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return c * np.eye(3) + s * kx + (1 - c) * np.outer(k, k)


def _reflection(normal) -> np.ndarray:
    n = np.asarray(normal, dtype=float)
    n = n / np.linalg.norm(n)
    return np.eye(3) - 2 * np.outer(n, n)


# The highest rotation order the editor builds, and the most operations of a group it closes.
MAX_ORDER = 240
MAX_OPERATIONS = 240
# The most bonds a replicated structure may have, so that copying the bonds of many atoms under
# a large group cannot take long or fill memory (docs/decisions.md, "Symmetry tools in the 3D
# editor").
MAX_REPLICATE_BONDS = 200_000
_NAMED = {"c1": "C1", "ci": "Ci", "cs": "Cs", "t": "T", "td": "Td", "th": "Th", "o": "O",
          "oh": "Oh", "i": "I", "ih": "Ih"}


def generators(group: str) -> list[np.ndarray]:
    """Generators of a point group in the standard orientation: the principal axis along z, a
    C2 axis of the D groups along x, the vertical mirror planes of the Cnv groups containing x,
    and for the cubic groups the C2 axes along x, y and z."""
    g = _NAMED.get(group.strip().lower(), group.strip())
    z, x = (0, 0, 1), (1, 0, 0)
    inversion = -np.eye(3)
    fixed = {
        "C1": [], "Ci": [inversion], "Cs": [_reflection(z)],
        "T": [_rotation(z, math.pi), _rotation((1, 1, 1), 2 * math.pi / 3)],
        "O": [_rotation(z, math.pi / 2), _rotation((1, 1, 1), 2 * math.pi / 3)],
        "I": [_rotation(z, 2 * math.pi / 5), _rotation((0, 1, 1.618033988749895), math.pi)],
    }
    fixed["Td"] = fixed["T"] + [_reflection((1, -1, 0))]
    fixed["Th"] = fixed["T"] + [inversion]
    fixed["Oh"] = fixed["O"] + [inversion]
    fixed["Ih"] = fixed["I"] + [inversion]
    if g in fixed:
        return fixed[g]
    match = re.fullmatch(r"([cds])(\d{1,4})([hvd]?)", g, re.IGNORECASE)
    if not match or int(match.group(2)) < 1:
        raise EditError(f"{group} is not a point group the editor can build; use Cn, Cnv, Cnh, "
                        "Dn, Dnh, Dnd, S2n, Ci, Cs, T, Td, Th, O, Oh, I or Ih")
    kind, n, suffix = match.group(1).upper(), int(match.group(2)), match.group(3).lower()
    if n > MAX_ORDER:
        raise EditError(f"{group} has a rotation order above {MAX_ORDER}, the most the editor "
                        "builds")
    cn = _rotation(z, 2 * math.pi / n)
    if kind == "S":
        if n % 2 or suffix:
            raise EditError(f"{group}: an S group has an even order, for example S4")
        return [_reflection(z) @ _rotation(z, 2 * math.pi / n)]
    out = [cn]
    if kind == "D":
        out.append(_rotation(x, math.pi))
    if suffix == "h":
        out.append(_reflection(z))
    elif suffix == "v":
        if kind == "D":
            raise EditError(f"{group} is not a point group; D groups take h or d")
        out.append(_reflection((0, 1, 0)))
    elif suffix == "d":
        if kind != "D":
            raise EditError(f"{group} is not a point group; only D groups take d")
        out.append(_reflection((math.sin(math.pi / (2 * n)), -math.cos(math.pi / (2 * n)), 0)))
    return out


def group_matrices(group: str) -> list[np.ndarray]:
    """Every operation of the group, closed from its generators."""
    def key(m: np.ndarray) -> tuple:
        return tuple((np.round(m, 6) + 0.0).ravel().tolist())

    found = [np.eye(3)]
    seen = {key(found[0])}
    frontier = list(found)
    gens = generators(group)
    while frontier:
        new = []
        for a in frontier:
            for g in gens:
                m = g @ a
                if key(m) not in seen:
                    seen.add(key(m))
                    found.append(m)
                    new.append(m)
        frontier = new
        if len(found) > MAX_OPERATIONS:
            raise EditError(f"{group} has more than {MAX_OPERATIONS} operations, the most the "
                            "editor builds")
    return found


def replicate(s: Structure, group: str, atoms) -> Structure:
    """Adds the images of the given atoms under every operation of the group, about the
    origin in the standard orientation (generators()). An image that falls on an existing atom
    of the same element is not added. A bond of a replicated atom is copied to its images when
    the atom at its other end has an image too, such as an atom on the axis."""
    if not atoms:
        raise EditError("the selection names no atoms")
    _check_size(s, "replicate")
    matrices = group_matrices(group)
    elements, coords = list(s.elements), [np.array(c) for c in s.coordinates]
    bonds = list(s.bonds)
    pairs = {(x.a, x.b) for x in bonds}
    chosen = set(atoms)

    cells: dict[tuple, list[int]] = {}

    def cell_of(p: np.ndarray) -> tuple[int, int, int]:
        return tuple(int(math.floor(c / (2 * _MERGE_ANGSTROM))) for c in p)

    def register(j: int) -> None:
        cells.setdefault(cell_of(coords[j]), []).append(j)

    def existing(symbol: str, p: np.ndarray) -> int | None:
        cx, cy, cz = cell_of(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in cells.get((cx + dx, cy + dy, cz + dz), ()):
                        if (elements[j] == symbol
                                and np.linalg.norm(coords[j] - p) < _MERGE_ANGSTROM):
                            return j
        return None

    for j in range(len(coords)):
        register(j)
    for m in matrices[1:]:
        image_of = {}
        for i in range(len(s.elements)):
            p = m @ np.array(s.coordinates[i])
            match = existing(s.elements[i], p)
            if match is None and i in chosen:
                check_atom_limit(len(elements) + 1)
                elements.append(s.elements[i])
                coords.append(p)
                match = len(elements) - 1
                register(match)
            if match is not None:
                image_of[i] = match
        for bond in s.bonds:
            if (bond.a in chosen or bond.b in chosen) and bond.a in image_of and bond.b in image_of:
                a, b = sorted((image_of[bond.a], image_of[bond.b]))
                if a != b and (a, b) not in pairs:
                    if len(bonds) >= MAX_REPLICATE_BONDS:
                        raise EditError(f"the replicated structure would have more than "
                                        f"{MAX_REPLICATE_BONDS:,} bonds, the most replicate builds")
                    pairs.add((a, b))
                    bonds.append(Bond(a, b, bond.order))
    return s.derive(elements=tuple(elements),
                    coordinates=tuple(tuple(float(c) for c in p) for p in coords),
                    bonds=tuple(bonds))
