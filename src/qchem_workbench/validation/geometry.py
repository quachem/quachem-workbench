"""Internal coordinates of a computed structure, compared with CCCBDB's experimental values."""

import math
from dataclasses import dataclass

from ..core.molecule import Molecule
from .cccbdb import ExperimentalGeometry, structure_type

Vector = tuple[float, float, float]
DUMMY_ATOM_INDEX = 255  # CCCBDB's index for a dummy atom on a symmetry axis


def _sub(a: Vector, b: Vector) -> Vector:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vector, b: Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vector, b: Vector) -> Vector:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def distance(a: Vector, b: Vector) -> float:
    return math.dist(a, b)


def angle_degrees(a: Vector, b: Vector, c: Vector) -> float:
    """The angle a-b-c in degrees."""
    u, v = _sub(a, b), _sub(c, b)
    cosine = _dot(u, v) / math.sqrt(_dot(u, u) * _dot(v, v))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def dihedral_degrees(a: Vector, b: Vector, c: Vector, d: Vector) -> float:
    """The signed dihedral a-b-c-d in degrees, between -180 and 180."""
    b0, b1, b2 = _sub(a, b), _sub(c, b), _sub(d, c)
    norm = math.sqrt(_dot(b1, b1))
    axis = (b1[0] / norm, b1[1] / norm, b1[2] / norm)
    v = _sub(b0, tuple(_dot(b0, axis) * x for x in axis))
    w = _sub(b2, tuple(_dot(b2, axis) * x for x in axis))
    return math.degrees(math.atan2(_dot(_cross(axis, v), w), _dot(v, w)))


@dataclass(frozen=True)
class GeometryComparison:
    label: str
    kind: str
    atoms: tuple[int, ...]  # 1-based
    reference: float
    computed: float
    structure_type: str
    reference_source: str

    @property
    def deviation(self) -> float:
        """computed - reference. A dihedral's deviation is wrapped into (-180, 180], so two
        angles 360 degrees apart, or a reference and its mirror image across the 180-degree
        seam, give the small difference between them."""
        difference = self.computed - self.reference
        if self.kind == "dihedral":
            return 180.0 - (180.0 - difference) % 360.0
        return difference


def compare_geometry(reference: ExperimentalGeometry,
                     molecule: Molecule) -> list[GeometryComparison]:
    """Measure each of CCCBDB's internal coordinates on ``molecule``, which must list the same
    atoms in the same order as the CCCBDB page (the suite starts each optimisation from the
    page's coordinates). A coordinate that names the dummy atom (index 255, on a symmetry axis)
    is skipped. Any other index outside the structure raises ValueError. Dihedrals keep their
    sign, and their deviation is wrapped (see GeometryComparison.deviation)."""
    if tuple(molecule.elements) != reference.elements:
        raise ValueError(f"the structure's atoms {molecule.elements} differ from the CCCBDB "
                         f"page's atoms {reference.elements}")
    xyz = molecule.coordinates_angstrom
    out = []
    for coordinate in reference.internal_coordinates:
        if DUMMY_ATOM_INDEX in coordinate.atoms:
            continue
        for i in coordinate.atoms:
            if not 1 <= i <= len(xyz):
                raise ValueError(f"{coordinate.label} names atom {i}, but the structure has "
                                 f"{len(xyz)} atoms")
        points = [xyz[i - 1] for i in coordinate.atoms]
        if coordinate.kind == "distance":
            computed, ref = distance(*points), coordinate.value
        elif coordinate.kind == "angle":
            computed, ref = angle_degrees(*points), coordinate.value
        else:
            computed, ref = dihedral_degrees(*points), coordinate.value
        out.append(GeometryComparison(coordinate.label, coordinate.kind, coordinate.atoms, ref,
                                      computed, structure_type(coordinate.comment),
                                      coordinate.reference))
    return out


def is_linear(coordinates: tuple[Vector, ...], tolerance_angstrom: float = 1e-3) -> bool:
    """True when every atom lies within ``tolerance_angstrom`` of one line."""
    if len(coordinates) <= 2:
        return True
    origin = coordinates[0]
    far = max(coordinates, key=lambda p: distance(origin, p))
    axis = _sub(far, origin)
    length = math.sqrt(_dot(axis, axis))
    if length == 0.0:
        return True
    for point in coordinates:
        offset = _cross(axis, _sub(point, origin))
        if math.sqrt(_dot(offset, offset)) / length > tolerance_angstrom:
            return False
    return True
