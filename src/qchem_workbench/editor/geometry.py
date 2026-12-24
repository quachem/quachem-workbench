"""Measuring and setting distances, angles and dihedrals, and the vector arithmetic they use.

Setting a value moves a whole side of the structure: the atoms reachable from one end without
passing through the other. The smaller side moves, and the side of the last atom named moves
when the two are the same size, as ChimeraX's `bond length` and `torsion` do by default
(docs/decisions.md, "Which side moves"). Each setter is built from a Motion, the rigid motion
of one side; the service sends the same Motion to the browser, which previews a drag with it
(api/editor.py, PreviewOut). Indices are 0-based and angles are in degrees.
"""

import math
from dataclasses import dataclass

from .errors import GeometryError
from .structure import Structure, Vec3

# The largest distance or displacement the editor accepts, in Å (docs/decisions.md, "Editor
# limits"). It keeps every coordinate far from overflow.
MAX_LENGTH_ANGSTROM = 1e4
# Three atoms count as collinear when the sine of their angle is below this.
COLLINEAR_SINE = 1e-9


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a: Vec3) -> float:
    return math.hypot(a[0], a[1], a[2])


def unit(a: Vec3) -> Vec3:
    n = norm(a)
    if n == 0:
        raise GeometryError("cannot take the direction of a zero vector")
    return scale(a, 1 / n)


def perpendicular(a: Vec3) -> Vec3:
    """A unit vector perpendicular to a, chosen the same way every time."""
    trial = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 * norm(a) else (0.0, 1.0, 0.0)
    return unit(cross(a, trial))


def rotate_about(p: Vec3, origin: Vec3, axis: Vec3, angle: float) -> Vec3:
    """Rotates p by angle (radians, right-hand rule) about the line through origin along axis,
    with Rodrigues' rotation formula."""
    k = unit(axis)
    v = sub(p, origin)
    c, s = math.cos(angle), math.sin(angle)
    rotated = add(add(scale(v, c), scale(cross(k, v), s)), scale(k, dot(k, v) * (1 - c)))
    return add(rotated, origin)


def wrap_degrees(value: float) -> float:
    """An angle in degrees wrapped into (-180, 180]."""
    x = math.fmod(value, 360.0)
    if x <= -180:
        x += 360
    if x > 180:
        x -= 360
    return x


def neighbours(s: Structure) -> tuple[tuple[int, ...], ...]:
    """The bonded neighbours of each atom; built once for each structure."""
    return s.adjacency


def side(s: Structure, start: int, blocked: int) -> set[int]:
    """The atoms reachable from start through bonds without visiting blocked, start included."""
    adjacent = neighbours(s)
    seen, queue = {start}, [start]
    while queue:
        atom = queue.pop()
        for nxt in adjacent[atom]:
            if nxt != blocked and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def fragment(s: Structure, atom: int) -> set[int]:
    """The atoms bonded, directly or through others, to atom: its molecule within a scene."""
    return side(s, atom, -1)


def check_atoms(s: Structure, atoms) -> None:
    for atom in atoms:
        if not 0 <= atom < len(s.elements):
            raise GeometryError(f"there is no atom {atom + 1}")
    if len(set(atoms)) != len(atoms):
        raise GeometryError("the atoms must be different")


def _moving_side(s: Structure, fixed: int, moving: int, what: str) -> tuple[set[int], bool]:
    """The atoms that move when the bond fixed-moving changes, and whether they are the moving
    end's side (True) or the fixed end's side (False)."""
    moving_set = side(s, moving, fixed)
    fixed_set = side(s, fixed, moving)
    if moving_set & fixed_set:
        if moving not in s.adjacency[fixed]:
            raise GeometryError(
                f"atoms {fixed + 1} and {moving + 1} are not bonded to each other but are in the "
                f"same molecule, so one side cannot move alone to change the {what}")
        raise GeometryError(
            f"atoms {fixed + 1} and {moving + 1} are also joined through other atoms (for example "
            f"in a ring), so one side cannot move alone to change the {what}")
    return (moving_set, True) if len(moving_set) <= len(fixed_set) else (fixed_set, False)


@dataclass(frozen=True)
class Motion:
    """How one side moves when a measured value changes by delta. For a distance the atoms
    translate by axis * sign * delta (Å); for an angle or dihedral they rotate by
    sign * delta degrees about the line through origin along axis."""

    kind: str  # "distance", "angle" or "dihedral"
    current: float
    atoms: frozenset[int]
    origin: Vec3
    axis: Vec3
    sign: float

    def apply(self, s: Structure, delta: float) -> Structure:
        if self.kind == "distance":
            shift = scale(self.axis, self.sign * delta)
            move = lambda p: add(p, shift)  # noqa: E731
        else:
            angle = math.radians(self.sign * delta)
            move = lambda p: rotate_about(p, self.origin, self.axis, angle)  # noqa: E731
        return s.derive(coordinates=tuple(move(p) if i in self.atoms else p
                                          for i, p in enumerate(s.coordinates)))


def measure_distance(s: Structure, i: int, j: int) -> float:
    check_atoms(s, [i, j])
    return math.dist(s.coordinates[i], s.coordinates[j])


def measure_angle(s: Structure, i: int, j: int, k: int) -> float:
    """The angle i-j-k in degrees, with j at the vertex."""
    check_atoms(s, [i, j, k])
    u = sub(s.coordinates[i], s.coordinates[j])
    w = sub(s.coordinates[k], s.coordinates[j])
    if norm(u) == 0 or norm(w) == 0:
        raise GeometryError("two of the atoms are at the same place")
    return math.degrees(math.atan2(norm(cross(u, w)), dot(u, w)))


def measure_dihedral(s: Structure, i: int, j: int, k: int, l: int) -> float:  # noqa: E741
    """The dihedral i-j-k-l in degrees, in (-180, 180], with the IUPAC sign convention."""
    check_atoms(s, [i, j, k, l])
    a, b, c, d = (s.coordinates[n] for n in (i, j, k, l))
    b1, b2, b3 = sub(b, a), sub(c, b), sub(d, c)
    n1, n2 = cross(b1, b2), cross(b2, b3)
    lengths = (norm(b1), norm(b2), norm(b3))
    if (min(lengths) == 0 or norm(n1) < COLLINEAR_SINE * lengths[0] * lengths[1]
            or norm(n2) < COLLINEAR_SINE * lengths[1] * lengths[2]):
        raise GeometryError("three of the atoms are in a straight line, so the dihedral is "
                            "undefined")
    return wrap_degrees(math.degrees(math.atan2(norm(b2) * dot(b1, n2), dot(n1, n2))))


def distance_motion(s: Structure, i: int, j: int) -> Motion:
    current = measure_distance(s, i, j)
    if current == 0:
        raise GeometryError("the two atoms are at the same place")
    atoms, moves_j = _moving_side(s, i, j, "distance")
    axis = unit(sub(s.coordinates[j], s.coordinates[i]))
    return Motion("distance", current, frozenset(atoms), s.coordinates[i], axis,
                  1.0 if moves_j else -1.0)


def angle_motion(s: Structure, i: int, j: int, k: int) -> Motion:
    current = measure_angle(s, i, j, k)
    # The side of k, or everything else (which holds i), turns rigidly about the vertex j.
    atoms, moves_k = _moving_side(s, j, k, "angle")
    u = sub(s.coordinates[i], s.coordinates[j])
    w = sub(s.coordinates[k], s.coordinates[j])
    axis = cross(u, w)
    axis = unit(axis) if norm(axis) >= COLLINEAR_SINE * norm(u) * norm(w) else perpendicular(u)
    return Motion("angle", current, frozenset(atoms), s.coordinates[j], axis,
                  1.0 if moves_k else -1.0)


def bond_rotation(s: Structure, j: int, k: int, current: float = 0.0) -> Motion:
    """The rotation of the side of k about the bond j-k (or of the side of j the other way)."""
    check_atoms(s, [j, k])
    axis = sub(s.coordinates[k], s.coordinates[j])
    if norm(axis) == 0:
        raise GeometryError("the two atoms are at the same place")
    if k not in s.adjacency[j]:
        raise GeometryError(f"atoms {j + 1} and {k + 1} are not bonded, so there is no bond to "
                            "rotate about")
    atoms, moves_k = _moving_side(s, j, k, "dihedral")
    return Motion("dihedral", current, frozenset(atoms), s.coordinates[j], unit(axis),
                  1.0 if moves_k else -1.0)


def dihedral_motion(s: Structure, i: int, j: int, k: int, l: int) -> Motion:  # noqa: E741
    return bond_rotation(s, j, k, measure_dihedral(s, i, j, k, l))


def set_distance(s: Structure, i: int, j: int, value: float) -> Structure:
    check_atoms(s, [i, j])
    if not value > 0:
        raise GeometryError("a distance must be greater than 0 Å")
    if value > MAX_LENGTH_ANGSTROM:
        raise GeometryError(f"a distance can be at most {MAX_LENGTH_ANGSTROM:g} Å")
    motion = distance_motion(s, i, j)
    return motion.apply(s, value - motion.current)


def set_angle(s: Structure, i: int, j: int, k: int, value: float) -> Structure:
    check_atoms(s, [i, j, k])
    if not 0 < value <= 180:
        raise GeometryError("an angle must be greater than 0° and at most 180°")
    motion = angle_motion(s, i, j, k)
    return motion.apply(s, value - motion.current)


def set_dihedral(s: Structure, i: int, j: int, k: int, l: int, value: float) -> Structure:  # noqa: E741
    motion = dihedral_motion(s, i, j, k, l)
    return motion.apply(s, wrap_degrees(value - motion.current))


def rotate_about_bond(s: Structure, j: int, k: int, angle: float) -> Structure:
    return bond_rotation(s, j, k).apply(s, angle)


def translate_atoms(s: Structure, atoms, by: Vec3) -> Structure:
    """Moves the given atoms by a displacement in Å."""
    check_atoms(s, list(atoms))
    if not all(math.isfinite(c) and abs(c) <= MAX_LENGTH_ANGSTROM for c in by):
        raise GeometryError(f"a displacement can be at most {MAX_LENGTH_ANGSTROM:g} Å along each "
                            "axis")
    moved = set(atoms)
    return s.derive(coordinates=tuple(add(p, by) if i in moved else p
                                      for i, p in enumerate(s.coordinates)))


def pivot_atoms(s: Structure, atoms, axis: Vec3, degrees: float) -> Structure:
    """Turns the given atoms as one rigid body about the line through their centre along `axis`
    by `degrees` (right-handed). A proper rotation, so bond lengths, angles and the handedness of
    every stereocentre among the atoms are kept; the other atoms stay where they are."""
    chosen = sorted(set(atoms))
    check_atoms(s, chosen)
    if not chosen:
        raise GeometryError("the selection names no atoms")
    if not math.isfinite(degrees) or abs(degrees) > 36000:
        raise GeometryError("the angle must be a finite number of degrees, at most 36000")
    if not all(math.isfinite(c) for c in axis) or norm(axis) < 1e-9:
        raise GeometryError("the axis must be a direction, such as y or 0 0 1")
    n = len(chosen)
    centre = tuple(sum(s.coordinates[i][k] for i in chosen) / n for k in range(3))
    angle = math.radians(degrees)
    moved = set(chosen)
    return s.derive(coordinates=tuple(rotate_about(p, centre, axis, angle) if i in moved else p
                                      for i, p in enumerate(s.coordinates)))
