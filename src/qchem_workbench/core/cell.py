"""Cell arithmetic for structures with a lattice: fractional coordinates, wrapping, cell
parameters, the reciprocal lattice and neighbour search under periodic boundary conditions.

A lattice is three vectors a, b and c in Å, as rows, so a Cartesian position is its fractional
coordinates times the lattice (r = f @ L).
"""

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

# Fractional coordinates within this of 1 wrap to 0, so an atom on a face sits on one face only.
WRAP_TOLERANCE = 1e-9


def as_matrix(lattice: Sequence[Sequence[float]]) -> np.ndarray:
    return np.asarray(lattice, dtype=float).reshape(3, 3)


def to_fractional(coordinates, lattice) -> np.ndarray:
    xyz = np.asarray(coordinates, dtype=float).reshape(-1, 3)
    return xyz @ np.linalg.inv(as_matrix(lattice))


def to_cartesian(fractional, lattice) -> np.ndarray:
    return np.asarray(fractional, dtype=float).reshape(-1, 3) @ as_matrix(lattice)


def wrap_fractional(fractional, pbc=(True, True, True)) -> np.ndarray:
    """Fractional coordinates moved into [0, 1) along each periodic direction."""
    f = np.array(fractional, dtype=float).reshape(-1, 3)
    for k in range(3):
        if pbc[k]:
            f[:, k] -= np.floor(f[:, k])
            f[np.abs(f[:, k] - 1.0) < WRAP_TOLERANCE, k] = 0.0
    return f


@dataclass(frozen=True)
class CellParameters:
    a: float
    b: float
    c: float
    alpha: float
    beta: float
    gamma: float
    volume: float


def cell_parameters(lattice) -> CellParameters:
    """The lengths in Å, the angles in degrees and the volume in Å³."""
    m = as_matrix(lattice)
    a, b, c = (float(np.linalg.norm(v)) for v in m)

    def angle(u, v):
        cos = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))
        return math.degrees(math.acos(max(-1.0, min(1.0, cos))))

    return CellParameters(a, b, c, angle(m[1], m[2]), angle(m[0], m[2]), angle(m[0], m[1]),
                          abs(float(np.linalg.det(m))))


def lattice_from_parameters(a: float, b: float, c: float, alpha: float, beta: float,
                            gamma: float) -> tuple[tuple[float, float, float], ...]:
    """Lattice vectors for cell parameters in the standard orientation: a along x, b in the xy
    plane (the convention of the International Tables and of most CIF readers)."""
    al, be, ga = (math.radians(x) for x in (alpha, beta, gamma))
    if min(a, b, c) <= 0:
        raise ValueError("cell lengths must be positive")
    cx = c * math.cos(be)
    cy = c * (math.cos(al) - math.cos(be) * math.cos(ga)) / math.sin(ga)
    cz2 = c * c - cx * cx - cy * cy
    if cz2 <= 0:
        raise ValueError("these angles make no cell")
    rows = ((a, 0.0, 0.0), (b * math.cos(ga), b * math.sin(ga), 0.0), (cx, cy, math.sqrt(cz2)))
    return tuple(tuple(0.0 if abs(x) < 1e-12 else x for x in row) for row in rows)


def reciprocal_lengths(lattice) -> tuple[float, float, float]:
    """The lengths of the reciprocal lattice vectors in 1/Å, 2π included."""
    inv = np.linalg.inv(as_matrix(lattice)).T * 2 * math.pi
    return tuple(float(np.linalg.norm(v)) for v in inv)


def face_heights(lattice) -> np.ndarray:
    """The distance between opposite faces of the cell along each direction, in Å."""
    m = as_matrix(lattice)
    volume = abs(float(np.linalg.det(m)))
    return np.array([volume / float(np.linalg.norm(np.cross(m[(k + 1) % 3], m[(k + 2) % 3])))
                     for k in range(3)])


def periodic_pairs(coordinates, lattice, pbc, cutoff: float):
    """Every pair of atoms closer than `cutoff` Å in some periodic image, as (i, j, distance,
    image) with i <= j, where image is the cell translation, in whole lattice vectors, from atom
    j's own position to the image near atom i. A pair close in several images appears once for
    each, and an atom appears with its own images (i == j, image after (0, 0, 0) in sorted
    order, so each such pair is listed once). Atoms are binned on a grid, so the cost grows about
    linearly with the atom count times the images searched."""
    n = len(coordinates)
    if n == 0:
        return []
    m = as_matrix(lattice)
    raw = to_fractional(coordinates, m)
    wrapped = wrap_fractional(raw, pbc)
    base = np.rint(raw - wrapped).astype(int)
    home = wrapped @ m
    heights = face_heights(m)
    reach = [int(math.ceil(cutoff / heights[k])) if pbc[k] else 0 for k in range(3)]
    cell = max(cutoff, 1e-6)
    grid: dict[tuple[int, int, int], list[int]] = {}
    for p, key in enumerate(map(tuple, np.floor(home / cell).astype(int))):
        grid.setdefault(key, []).append(p)
    out = []
    for shift in itertools.product(*(range(-r, r + 1) for r in reach)):
        offset = np.array(shift, dtype=float) @ m
        for i in range(n):
            x = home[i] - offset  # atom j's image home[j] + offset lies near home[i]
            kx, ky, kz = (int(v) for v in np.floor(x / cell))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for j in grid.get((kx + dx, ky + dy, kz + dz), ()):
                            if j < i or (j == i and shift <= (0, 0, 0)):
                                continue
                            d = float(np.linalg.norm(home[j] + offset - home[i]))
                            if d < cutoff:
                                image = tuple(int(shift[k] - base[j][k] + base[i][k])
                                              for k in range(3))
                                out.append((i, j, d, image))
    return sorted(out)


def minimum_image(vector, lattice, pbc=(True, True, True)) -> np.ndarray:
    """The shortest periodic image of a Cartesian vector."""
    m = as_matrix(lattice)
    f = np.asarray(vector, dtype=float) @ np.linalg.inv(m)
    for k in range(3):
        if pbc[k]:
            f[k] -= round(f[k])
    return f @ m
