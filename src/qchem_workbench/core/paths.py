"""Reaction paths and relaxed-scan grids: mass-weighted IRC path lengths, internal coordinates,
scan values, the visiting order of a scan grid and the guesses a scan gives.

Pure Python without numpy, so the host and the runner share it. Atom numbers in measure() are
1-based, as in job files and geomeTRIC's constraint files.
"""

import math
from collections.abc import Sequence
from typing import Literal

Vector = tuple[float, float, float]
CoordinateKind = Literal["distance", "angle", "dihedral"]

HIGHEST_AT_END_WARNING = (
    "The highest point is at the end of the scan range, so the barrier may lie outside it. "
    "Extend the range and scan again."
)
NO_POINT_CONVERGED = "No point of the scan converged."


def _sub(a, b) -> Vector:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b) -> Vector:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def distance(a, b) -> float:
    return math.dist(a, b)


def angle_degrees(a, b, c) -> float:
    """The angle a-b-c in degrees."""
    u, v = _sub(a, b), _sub(c, b)
    cosine = _dot(u, v) / math.sqrt(_dot(u, u) * _dot(v, v))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def dihedral_degrees(a, b, c, d) -> float:
    """The signed dihedral a-b-c-d in degrees, between -180 and 180."""
    b0, b1, b2 = _sub(a, b), _sub(c, b), _sub(d, c)
    norm = math.sqrt(_dot(b1, b1))
    axis = (b1[0] / norm, b1[1] / norm, b1[2] / norm)
    v = _sub(b0, tuple(_dot(b0, axis) * x for x in axis))
    w = _sub(b2, tuple(_dot(b2, axis) * x for x in axis))
    return math.degrees(math.atan2(_dot(_cross(axis, v), w), _dot(v, w)))


_MEASURE = {
    "distance": (2, distance),
    "angle": (3, angle_degrees),
    "dihedral": (4, dihedral_degrees),
}


def measure(kind: str, atoms_1based: Sequence[int], coordinates_angstrom) -> float:
    """A distance in ångström, or an angle or dihedral in degrees, by 1-based atom numbers."""
    count, function = _MEASURE[kind]
    if len(atoms_1based) != count:
        raise ValueError(f"a {kind} needs {count} atoms, not {len(atoms_1based)}")
    return function(*(coordinates_angstrom[a - 1] for a in atoms_1based))


def mass_weighted_step(a_bohr, b_bohr, masses_amu: Sequence[float]) -> float:
    """sqrt(sum_i m_i |b_i - a_i|^2), in bohr amu^(1/2)."""
    total = 0.0
    for m, p, q in zip(masses_amu, a_bohr, b_bohr, strict=True):
        d = _sub(q, p)
        total += m * _dot(d, d)
    return math.sqrt(total)


def cumulative_path(frames_bohr, masses_amu: Sequence[float]) -> list[float]:
    """The mass-weighted path length at each frame, starting at 0."""
    out = [0.0] if frames_bohr else []
    for previous, frame in zip(frames_bohr, frames_bohr[1:], strict=False):
        out.append(out[-1] + mass_weighted_step(previous, frame, masses_amu))
    return out


def wrap_degrees(value: float) -> float:
    """An angle wrapped into (-180, 180]."""
    return 180.0 - (180.0 - value) % 360.0


def scan_values(start: float, stop: float, points: int, kind: CoordinateKind) -> tuple[float, ...]:
    """Evenly spaced values from start to stop; dihedral values are wrapped into (-180, 180]."""
    if points < 2:
        raise ValueError("a scan coordinate needs at least 2 points")
    step = (stop - start) / (points - 1)
    values = [start + i * step for i in range(points)]
    values[-1] = stop
    if kind == "dihedral":
        values = [wrap_degrees(v) for v in values]
    return tuple(values)


def serpentine(shape: tuple[int, ...]) -> tuple[tuple[int, ...], ...]:
    """The visiting order of a one- or two-coordinate grid: the second index runs forward on
    even rows and backward on odd rows, so each point follows a neighbour."""
    if len(shape) == 1:
        return tuple((i,) for i in range(shape[0]))
    if len(shape) != 2:
        raise ValueError("a scan has one or two coordinates")
    rows, cols = shape
    order = []
    for i in range(rows):
        columns = range(cols) if i % 2 == 0 else range(cols - 1, -1, -1)
        order.extend((i, j) for j in columns)
    return tuple(order)


def scan_guess_1d(energies: Sequence[float | None]) -> tuple[int | None, str | None]:
    """The index of the highest converged point and a warning when it is at either end."""
    converged = [(e, i) for i, e in enumerate(energies) if e is not None]
    if not converged:
        return None, NO_POINT_CONVERGED
    _e, index = max(converged)
    warning = HIGHEST_AT_END_WARNING if index in (0, len(energies) - 1) else None
    return index, warning


def scan_saddles_2d(energies: Sequence[Sequence[float | None]]) -> tuple[tuple[int, int], ...]:
    """Interior grid points whose four neighbours have energies and that are a maximum along one
    coordinate and a minimum along the other, lowest first."""
    found = []
    for i in range(1, len(energies) - 1):
        for j in range(1, len(energies[i]) - 1):
            e = energies[i][j]
            up, down = energies[i - 1][j], energies[i + 1][j]
            left, right = energies[i][j - 1], energies[i][j + 1]
            if e is None or None in (up, down, left, right):
                continue
            first_max = e > up and e > down
            first_min = e < up and e < down
            second_max = e > left and e > right
            second_min = e < left and e < right
            if (first_max and second_min) or (first_min and second_max):
                found.append((e, (i, j)))
    return tuple(point for _e, point in sorted(found))
