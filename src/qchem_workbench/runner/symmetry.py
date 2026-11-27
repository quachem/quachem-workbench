"""Point group and rotational symmetry number of a molecule, found within a distance tolerance.

PySCF's ``thermo.thermo`` detects the symmetry number with ``symm.detect_symm`` at its own
tolerance of 1e-5 bohr (``pyscf.symm.geom.TOLERANCE``), so a structure that is symmetric
to within the noise of an imported file is treated as having no symmetry. The workbench finds
every symmetry operation that maps the structure onto itself within the tolerance of the
``symmetry_tolerance_bohr`` setting (0.01 bohr by default, a provisional chemistry default,
see core/defaults.py; the runner converts it to Å), symmetrises the structure over those
operations, and names the point group of the symmetrised structure with PySCF. The symmetry
number is the number of proper rotations in the group (CCCBDB's definition, which PySCF's
``rotational_symmetry_number`` also cites).

The functions here use only NumPy, so the 3D editor (chem/symmetry.py) shares them;
``point_group_of`` imports PySCF to name the group, and frequency jobs call it.
"""

from dataclasses import dataclass

import numpy as np


class SymmetryUndetermined(ValueError):
    """The point group or symmetry number of a structure cannot be determined reliably within
    the tolerance, for example for a structure that is nearly but not quite linear."""


@dataclass(frozen=True)
class SymmetryOperation:
    """An orthogonal matrix ``matrix`` about the centre of mass with ``matrix @ x[i]`` close to
    ``x[permutation[i]]``; ``deviation_angstrom`` is the largest such distance."""

    matrix: np.ndarray
    permutation: tuple[int, ...]
    deviation_angstrom: float

    @property
    def proper(self) -> bool:
        return bool(np.linalg.det(self.matrix) > 0)


@dataclass(frozen=True)
class Symmetry:
    point_group: str  # Schoenflies symbol as PySCF writes it, for example "Td", "C2v", "Dooh"
    symmetry_number: int
    tolerance_angstrom: float
    # Largest distance between an atom of the input structure and its symmetrised position.
    max_deviation_angstrom: float


def _centred(coords: np.ndarray, masses: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    centre = masses @ coords / masses.sum()
    return coords - centre, centre


def _frame(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    e1 = u / np.linalg.norm(u)
    w = v - (v @ e1) * e1
    e2 = w / np.linalg.norm(w)
    return np.column_stack([e1, e2, np.cross(e1, e2)])


def _match(x: np.ndarray, y: np.ndarray, elements: list[str], limit: float):
    """The permutation p with y[i] close to x[p[i]] for atoms of the same element, or None."""
    perm = []
    for i, yi in enumerate(y):
        same = [j for j, e in enumerate(elements) if e == elements[i]]
        d = np.linalg.norm(x[same] - yi, axis=1)
        k = int(np.argmin(d))
        if d[k] > limit:
            return None
        perm.append(same[k])
    if len(set(perm)) != len(perm):
        return None
    return tuple(perm)


def _procrustes(x: np.ndarray, target: np.ndarray, masses: np.ndarray, proper: bool):
    """The orthogonal matrix R of the given handedness minimising sum m |R x - target|^2."""
    h = (target * masses[:, None]).T @ x
    u, _, vt = np.linalg.svd(h)
    d = np.sign(np.linalg.det(u @ vt)) * (1 if proper else -1)
    return u @ np.diag([1.0, 1.0, d]) @ vt


def _is_linear(x: np.ndarray, tol: float) -> np.ndarray | None:
    """The molecular axis if every atom lies within tol of one line through the centre."""
    far = int(np.argmax(np.linalg.norm(x, axis=1)))
    if np.linalg.norm(x[far]) <= tol:
        return None
    axis = x[far] / np.linalg.norm(x[far])
    off = x - np.outer(x @ axis, axis)
    return axis if np.linalg.norm(off, axis=1).max() <= tol else None


def symmetry_operations(elements: list[str], coords: np.ndarray, masses: np.ndarray,
                        tol: float) -> list[SymmetryOperation]:
    """Every operation of a nonlinear molecule that maps it onto itself within ``tol`` (Å).

    An orthogonal operation about the centre of mass is fixed by the images of two
    non-collinear atom positions and its handedness, so the search tries every image pair of
    two reference atoms among atoms of the same elements, refines each candidate by a
    mass-weighted orthogonal Procrustes fit to the full permutation, and keeps it when every
    atom lands within ``tol`` of an atom of the same element.
    """
    coords = np.asarray(coords, dtype=float)
    masses = np.asarray(masses, dtype=float)
    x, _ = _centred(coords, masses)
    norms = np.linalg.norm(x, axis=1)
    counts = {e: elements.count(e) for e in elements}
    # Reference atom a: in the rarest element, as far from the centre as possible.
    order = sorted(range(len(x)), key=lambda i: (counts[elements[i]], -norms[i]))
    a = next((i for i in order if norms[i] > tol), None)
    if a is None:
        raise SymmetryUndetermined(f"every atom lies within {tol:.3g} Å of the centre of mass")
    # Reference atom b must lie clearly off the line through the centre and atom a, because
    # each candidate image of b must lie at least tol off the line through a's image (below).
    cross = [np.linalg.norm(np.cross(x[a], x[i])) / norms[a] for i in range(len(x))]
    b = next((i for i in sorted(range(len(x)), key=lambda i: (counts[elements[i]], -cross[i]))
              if cross[i] > 2 * tol), None)
    if b is None:
        raise SymmetryUndetermined(
            f"the structure is nearly linear: no atom is more than {2 * tol:.3g} Å from the "
            f"line through the centre of mass and atom {a + 1}, but not every atom is within "
            f"{tol:.3g} Å of a line, so it is neither linear nor clearly nonlinear at this "
            "tolerance")
    frame = _frame(x[a], x[b])
    found: dict[tuple[tuple[int, ...], bool], SymmetryOperation] = {}
    for a2 in range(len(x)):
        if elements[a2] != elements[a] or abs(norms[a2] - norms[a]) > 2 * tol:
            continue
        for b2 in range(len(x)):
            if (b2 == a2 or elements[b2] != elements[b] or abs(norms[b2] - norms[b]) > 2 * tol
                    or abs(x[a2] @ x[b2] - x[a] @ x[b]) > 2 * tol * (norms[a] + norms[b])):
                continue
            cross2 = np.linalg.norm(np.cross(x[a2], x[b2])) / norms[a2]
            if cross2 <= tol:
                continue
            image = _frame(x[a2], x[b2])
            for proper in (True, False):
                guess = image @ np.diag([1.0, 1.0, 1.0 if proper else -1.0]) @ frame.T
                perm = _match(x, x @ guess.T, elements, 3 * tol)
                if perm is None or (perm, proper) in found:
                    continue
                r = _procrustes(x, x[list(perm)], masses, proper)
                deviation = float(np.linalg.norm(x @ r.T - x[list(perm)], axis=1).max())
                if deviation <= tol:
                    found[(perm, proper)] = SymmetryOperation(r, perm, deviation)
    return list(found.values())


def symmetrise(elements: list[str], coords: np.ndarray, masses: np.ndarray,
               tol: float) -> np.ndarray:
    """The structure averaged over its symmetry operations within ``tol`` (Å), about the
    centre of mass of ``coords``."""
    coords = np.asarray(coords, dtype=float)
    masses = np.asarray(masses, dtype=float)
    x, centre = _centred(coords, masses)
    axis = _is_linear(x, tol)
    if len(x) == 1:
        return coords.copy()
    if axis is not None:
        line = np.outer(x @ axis, axis)
        flipped = _match(line, -line, elements, 2 * tol)
        if flipped is not None:
            line = 0.5 * (line - line[list(flipped)])
        return line + centre
    ops = symmetry_operations(elements, coords, masses, tol)
    # x_sym[i] = mean over g of g^T x[p_g(i)], the projection onto the symmetric structures.
    total = np.zeros_like(x)
    for op in ops:
        total += x[list(op.permutation)] @ op.matrix
    return total / len(ops) + centre


def symmetry_number_of(elements: list[str], coords: np.ndarray, masses: np.ndarray,
                       tol: float) -> int:
    """The number of proper rotations that map the structure onto itself within ``tol``."""
    x, _ = _centred(np.asarray(coords, dtype=float), np.asarray(masses, dtype=float))
    if len(x) == 1:
        return 1
    if _is_linear(x, tol) is not None:
        return 2 if _match(x, -x, elements, tol) is not None else 1
    return sum(1 for op in symmetry_operations(elements, coords, masses, tol) if op.proper)


# The symmetry number of each point group (CCCBDB, "symmetry number"), in PySCF's spelling.
def _sigma_of_group(group: str) -> int:
    if group in ("SO3", "C1", "Ci", "Cs", "Coov"):
        return 1
    if group == "Dooh":
        return 2
    fixed = {"T": 12, "Td": 12, "Th": 12, "O": 24, "Oh": 24, "I": 60, "Ih": 60}
    if group in fixed:
        return fixed[group]
    n = int("".join(c for c in group if c.isdigit()))
    if group[0] == "C":
        return n
    if group[0] == "D":
        return 2 * n
    if group[0] == "S":
        return n // 2
    raise SymmetryUndetermined(f"unknown point group {group!r}")


# The symmetrised structure is exact to rounding, so its operations are recounted at this
# tolerance: an operation set that was not closed under the loose tolerance then leaves only
# the subgroup the symmetrised structure really has.
_RECOUNT_TOLERANCE_ANGSTROM = 1e-6
BOHR_IN_ANGSTROM = 0.52917721092


def point_group_of(elements: list[str], coords_angstrom, masses, tol: float) -> Symmetry:
    """The point group and symmetry number of the structure, within ``tol`` (Å)."""
    from pyscf import symm

    coords = np.asarray(coords_angstrom, dtype=float)
    masses = np.asarray(masses, dtype=float)
    sym = symmetrise(elements, coords, masses, tol)
    sigma = symmetry_number_of(elements, sym, masses, _RECOUNT_TOLERANCE_ANGSTROM)
    atoms = [(e, tuple(xyz / BOHR_IN_ANGSTROM)) for e, xyz in zip(elements, sym, strict=True)]
    group = symm.detect_symm(atoms)[0]
    if _sigma_of_group(group) != sigma:
        raise SymmetryUndetermined(
            f"PySCF names the symmetrised structure {group} (symmetry number "
            f"{_sigma_of_group(group)}), but {sigma} proper rotations map it onto itself"
        )
    deviation = float(np.linalg.norm(sym - coords, axis=1).max())
    return Symmetry(group, sigma, tol, deviation)
