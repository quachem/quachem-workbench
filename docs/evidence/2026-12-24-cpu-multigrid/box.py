"""The boxes of PySCF's CPU multigrid, from its formulas in plain NumPy. It needs no engine:

    python box.py <PySCF 2.15.1's folder pyscf/pbc/gto/basis>

For each group of functions that _eval_rho_bra handles atom by atom (pyscf/pbc/dft/multigrid/
multigrid.py), it prints whether the atom gets the small box, the width of the box against the one
that holds the group's functions, and the electrons outside it. The electrons are a rough number:
the atom has 2 electrons in its first s and 6 in its first p contraction.
"""

import math
import sys
from pathlib import Path

import numpy as np

BOHR = 0.529177210903
STEP = 1.3  # KE_RATIO
FIRST_MESH = 32  # INIT_MESH_NONORTH
LARGEST = 0.6  # R_RATIO_SUBLOOP


def integral(n, alpha):
    """The integral of r^n exp(-alpha r^2) from 0 to infinity."""
    return math.gamma((n + 1) / 2) / (2 * alpha ** ((n + 1) / 2))


def shells(folder: Path, element: str):
    """(l, exponents, normalised contractions) of an element of DZVP-MOLOPT-SR."""
    lines = (folder / "gth-dzvp-molopt-sr.dat").read_text(encoding="utf-8").splitlines()
    start = next(i for i, x in enumerate(lines) if x.split()[:1] == [element])
    _, low, high, count, *columns = map(int, lines[start + 2].split())
    table = np.array([x.split() for x in lines[start + 3:start + 3 + count]], float)
    first = 1
    for angular, n in zip(range(low, high + 1), columns, strict=True):
        e, c = table[:, 0], table[:, first:first + n]
        first += n
        c = c / np.sqrt(integral(2 * angular + 2, 2 * e))[:, None]
        overlap = integral(2 * angular + 2, e[:, None] + e[None])
        yield angular, e, c / np.sqrt(np.einsum("pi,pq,qi->i", c, overlap, c))


def cutoffs_and_radii(angular, e, c, volume, precision):
    """_primitive_gto_cutoff and _estimate_ke_cutoff for the primitives of a shell."""
    c = abs(c).max(axis=1)
    norm = (2 * angular + 1) / (4 * np.pi)
    factor = (32 * np.pi**2 * (2 * np.pi)**1.5 * c**2 * norm
              / (2 * e)**(2 * angular + .5) / precision)
    cutoff, radius = 20.0, 20.0
    for _ in range(2):
        cutoff = np.log(factor * (2 * cutoff)**(angular - .5) + 1) * 4 * e
    factor = 2 * np.pi / volume * c * norm**.5 / e / precision
    for _ in range(2):
        radius = (np.log(factor * radius**(angular + 1) + 1) / e)**.5
    return cutoff, radius


def lost(shell, chosen, outside_r2, weight) -> float:
    """The electrons that a group (chosen primitives) puts on the points outside the box."""
    angular, e, c, cutoff = shell
    dense, sparse = (c[m, 0] @ np.exp(-np.outer(e[m], outside_r2))
                     for m in (chosen, cutoff <= cutoff[chosen].min() - 1e-9))
    occupation = {0: 2, 1: 6}.get(angular, 0)
    return occupation * weight / (4 * np.pi) * float(
        ((dense**2 + 2 * dense * sparse) * outside_r2**angular).sum())


def report(folder: Path, name: str, lattice, atoms, mesh) -> None:
    lattice = np.array(lattice, float) / BOHR
    volume = abs(np.linalg.det(lattice))
    b = np.linalg.inv(lattice.T)
    lengths = np.linalg.norm(b, axis=1)
    precision = 1e-8 / max(volume, 1)
    print(f"{name}: the box's width against the needed one {(b.sum(axis=1) / lengths).round(3)}")

    def cutoff_of(points):
        return ((np.pi * np.array(points) * lengths)**2 / 2).min()

    basis = [[(angular, e, c, *cutoffs_and_radii(angular, e, c, volume, precision))
              for angular, e, c in shells(folder, element)] for element, _ in atoms]
    low, high = 0.0, cutoff_of([FIRST_MESH] * 3)
    whole = cutoff_of(mesh)
    side = np.linspace(-1, 1, 121)
    while True:
        last = high >= whole
        chosen = [[(s[3] > low) & ((s[3] <= high) | last) for s in shell] for shell in basis]
        radii = [max((s[4][m].max() for s, m in zip(shell, masks, strict=True) if m.any()),
                     default=0.0) for shell, masks in zip(basis, chosen, strict=True)]
        radius = max(radii)
        if low and 0 < radius <= LARGEST * lattice.max():
            cube = np.stack(np.meshgrid(side, side, side, indexing="ij"), -1).reshape(-1, 3)
            points = cube * radius * lengths  # fractions of the cell, from the atom
            r2 = ((points @ lattice)**2).sum(axis=1)
            weight = volume * np.prod((side[1] - side[0]) * radius * lengths)
            for (element, place), shell, masks, own in zip(atoms, basis, chosen, radii,
                                                           strict=True):
                if not own:
                    continue
                half = b.sum(axis=1) * radius
                place = np.array(place)
                small = (place - half > 0).all() and (place + half < 1).all()
                text = f"  cutoff {low:5.0f} to {high:5.0f}, radius {radius:.2f} bohr, {element}: "
                if small:
                    outside = (abs(points) > half).any(axis=1)
                    electrons = sum(lost(s[:4], m, r2[outside], weight)
                                    for s, m in zip(shell, masks, strict=True) if m.any())
                    text += f"small box, {electrons:.1e} electrons outside it"
                else:
                    text += "whole mesh"
                print(text)
        if last:
            return
        low, high = high, high * STEP


def main(folder: Path) -> None:
    h = 4.21 / 2
    report(folder, "MgO", [(0, h, h), (h, 0, h), (h, h, 0)],
           [("Mg", (0, 0, 0)), ("O", (.5, .5, .5))], (99, 99, 99))
    h = 5.41 / 2
    report(folder, "ZnS", [(0, h, h), (h, 0, h), (h, h, 0)],
           [("Zn", (0, 0, 0)), ("S", (.25, .25, .25))], (97, 97, 97))
    h = 5.431 / 2
    report(folder, "Si", [(0, h, h), (h, 0, h), (h, h, 0)],
           [("Si", (0, 0, 0)), ("Si", (.25, .25, .25))], (27, 27, 27))
    a = 4.913
    report(folder, "quartz's lattice with one oxygen",
           [(a, 0, 0), (-a / 2, a * 3**.5 / 2, 0), (0, 0, 5.405)], [("O", (.41, .27, .45))],
           (99, 99, 109))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
