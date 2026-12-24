"""Common groups to attach. Each template has its attachment atom at the origin with the bond to
the rest of the structure pointing along -x, so the group extends along +x. The geometries are
idealised (tetrahedral and trigonal angles, typical bond lengths) and are a starting point for
the force-field clean-up, which refines them (provisional; docs/decisions.md, "Fragments")."""

import math
from dataclasses import dataclass

from .edits import bonded_position, check_atom
from .elements import COVALENT_RADIUS
from .errors import EditError
from .geometry import add, cross, dot, neighbours, norm, rotate_about, scale, sub, unit
from .structure import Bond, Structure, Vec3


@dataclass(frozen=True)
class Fragment:
    name: str
    label: str
    elements: tuple[str, ...]
    coordinates: tuple[Vec3, ...]
    bonds: tuple[Bond, ...]


def _bonds(*pairs) -> tuple[Bond, ...]:
    return tuple(Bond(a, b, order) for a, b, order in pairs)


FRAGMENTS: tuple[Fragment, ...] = (
    Fragment("methyl", "methyl, CH3", ("C", "H", "H", "H"),
             ((0, 0, 0), (0.3633, 1.0277, 0), (0.3633, -0.5138, 0.89), (0.3633, -0.5138, -0.89)),
             _bonds((0, 1, 1), (0, 2, 1), (0, 3, 1))),
    Fragment("trifluoromethyl", "trifluoromethyl, CF3", ("C", "F", "F", "F"),
             ((0, 0, 0), (0.45, 1.2728, 0), (0.45, -0.6364, 1.1023), (0.45, -0.6364, -1.1023)),
             _bonds((0, 1, 1), (0, 2, 1), (0, 3, 1))),
    Fragment("hydroxyl", "hydroxyl, OH", ("O", "H"), ((0, 0, 0), (0.3046, 0.9104, 0)),
             _bonds((0, 1, 1))),
    Fragment("amino", "amino, NH2", ("N", "H", "H"),
             ((0, 0, 0), (0.3367, -0.4761, 0.8246), (0.3367, -0.4761, -0.8246)),
             _bonds((0, 1, 1), (0, 2, 1))),
    Fragment("phenyl", "phenyl, C6H5", ("C",) * 6 + ("H",) * 5,
             ((0, 0, 0), (0.695, 1.2038, 0), (2.085, 1.2038, 0), (2.78, 0, 0),
              (2.085, -1.2038, 0), (0.695, -1.2038, 0), (0.155, 2.1391, 0), (2.625, 2.1391, 0),
              (3.86, 0, 0), (2.625, -2.1391, 0), (0.155, -2.1391, 0)),
             _bonds((0, 1, 2), (1, 2, 1), (2, 3, 2), (3, 4, 1), (4, 5, 2), (0, 5, 1), (1, 6, 1),
                    (2, 7, 1), (3, 8, 1), (4, 9, 1), (5, 10, 1))),
    Fragment("carboxyl", "carboxylic acid, COOH", ("C", "O", "O", "H"),
             ((0, 0, 0), (0.605, 1.0479, 0), (0.67, -1.1605, 0), (1.64, -1.1605, 0)),
             _bonds((0, 1, 2), (0, 2, 1), (2, 3, 1))),
    Fragment("nitrile", "nitrile, CN", ("C", "N"), ((0, 0, 0), (1.16, 0, 0)), _bonds((0, 1, 3))),
)
FRAGMENT_NAMES = tuple(f.name for f in FRAGMENTS)


def _align_x(p: Vec3, d: Vec3) -> Vec3:
    """Rotates +x onto the unit vector d."""
    x = (1.0, 0.0, 0.0)
    axis = cross(x, d)
    if norm(axis) < 1e-12:
        return p if dot(x, d) > 0 else rotate_about(p, (0, 0, 0), (0, 0, 1), math.pi)
    return rotate_about(p, (0, 0, 0), axis, math.acos(max(-1.0, min(1.0, dot(x, d)))))


def attach_fragment(s: Structure, name: str, atom: int) -> Structure:
    """Attaches a fragment at an atom. On a hydrogen with one bond the fragment replaces the
    hydrogen and bonds to its neighbour, as PyMOL's fuse does with a picked hydrogen; on any
    other atom the fragment bonds to that atom, pointing away from its other bonds."""
    fragment = next((f for f in FRAGMENTS if f.name == name.lower()), None)
    if fragment is None:
        raise EditError(f'there is no fragment "{name}"; type help fragment for the list')
    check_atom(s, atom)
    adjacent = neighbours(s)[atom]
    replacing = s.elements[atom] == "H" and len(adjacent) == 1
    parent = adjacent[0] if replacing else atom
    towards = s.coordinates[atom] if replacing else bonded_position(s, atom, fragment.elements[0])
    direction = unit(sub(towards, s.coordinates[parent]))
    length = (COVALENT_RADIUS.get(s.elements[parent], 0.75)
              + COVALENT_RADIUS.get(fragment.elements[0], 0.75))
    origin = add(s.coordinates[parent], scale(direction, length))
    placed = tuple(add(origin, _align_x(p, direction)) for p in fragment.coordinates)

    keep = [not (replacing and i == atom) for i in range(len(s.elements))]
    new_index, kept = {}, 0
    for i, k in enumerate(keep):
        if k:
            new_index[i] = kept
            kept += 1
    offset = kept
    bonds = tuple(Bond(new_index[b.a], new_index[b.b], b.order) for b in s.bonds
                  if keep[b.a] and keep[b.b])
    bonds += tuple(Bond(b.a + offset, b.b + offset, b.order) for b in fragment.bonds)
    bonds += (Bond(new_index[parent], offset, 1.0),)
    # The replaced hydrogen's entries go, and the fragment's atoms join the residue of the atom
    # they bond to; within the fragment each atom bonds to the attachment atom or an earlier one.
    annotations = s.annotations.removed([atom] if replacing else [], len(s.elements))
    partners: list[int | None] = [None] * len(fragment.elements)
    partners[0] = new_index[parent]
    for b in fragment.bonds:
        lo, hi = sorted((b.a, b.b))
        if partners[hi] is None:
            partners[hi] = offset + lo
    annotations = annotations.appended(fragment.elements, partners)
    return s.derive(
        elements=tuple(e for i, e in enumerate(s.elements) if keep[i]) + fragment.elements,
        coordinates=tuple(c for i, c in enumerate(s.coordinates) if keep[i]) + placed,
        bonds=bonds, annotations=annotations)
