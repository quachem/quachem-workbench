"""Edits that change atoms and bonds. Each returns a new structure whose parent is the one it
was given."""

import math

from .elements import COVALENT_RADIUS
from .errors import EditError
from .geometry import add, cross, neighbours, norm, perpendicular, rotate_about, scale, sub, unit
from .structure import Bond, Structure, Vec3

TETRAHEDRAL = math.radians(109.4712206)


def check_atom(s: Structure, atom: int) -> None:
    if not 0 <= atom < len(s.elements):
        raise EditError(f"there is no atom {atom + 1}")


def delete_atoms(s: Structure, atoms) -> Structure:
    if not atoms:
        raise EditError("the selection names no atoms")
    for atom in atoms:
        check_atom(s, atom)
    removed = set(atoms)
    new_index, kept = {}, 0
    for i in range(len(s.elements)):
        if i not in removed:
            new_index[i] = kept
            kept += 1
    return s.derive(
        elements=tuple(e for i, e in enumerate(s.elements) if i not in removed),
        coordinates=tuple(c for i, c in enumerate(s.coordinates) if i not in removed),
        bonds=tuple(Bond(new_index[b.a], new_index[b.b], b.order) for b in s.bonds
                    if b.a not in removed and b.b not in removed),
        annotations=s.annotations.removed(removed, len(s.elements)))


def set_element(s: Structure, atoms, element: str) -> Structure:
    if not atoms:
        raise EditError("the selection names no atoms")
    for atom in atoms:
        check_atom(s, atom)
    chosen = set(atoms)
    return s.derive(elements=tuple(element if i in chosen else e for i, e in enumerate(s.elements)))


def find_bond(s: Structure, a: int, b: int) -> Bond | None:
    lo, hi = sorted((a, b))
    return next((bond for bond in s.bonds if (bond.a, bond.b) == (lo, hi)), None)


def set_bond(s: Structure, a: int, b: int, order: float) -> Structure:
    """Adds the bond a-b with the given order, or changes the order of an existing bond."""
    check_atom(s, a)
    check_atom(s, b)
    if a == b:
        raise EditError(f"atom {a + 1} cannot bond to itself")
    existing = find_bond(s, a, b)
    return s.derive(bonds=tuple(x for x in s.bonds if x != existing) + (Bond(a, b, order),))


def remove_bond(s: Structure, a: int, b: int) -> Structure:
    check_atom(s, a)
    check_atom(s, b)
    bond = find_bond(s, a, b)
    if bond is None:
        raise EditError(f"atoms {a + 1} and {b + 1} are not bonded")
    return s.derive(bonds=tuple(x for x in s.bonds if x != bond))


def bonded_position(s: Structure, anchor: int, element: str) -> Vec3:
    """Where a new atom bonded to anchor goes (provisional; docs/decisions.md, "New atoms"): at
    the sum of the two covalent radii, pointing away from the anchor's other bonds. With one
    existing bond it makes a tetrahedral angle, in the plane that puts it trans to a second
    neighbour when there is one, so chains grow in a zigzag. The force-field clean-up refines
    the geometry afterwards."""
    check_atom(s, anchor)
    length = COVALENT_RADIUS.get(s.elements[anchor], 0.75) + COVALENT_RADIUS.get(element, 0.75)
    origin = s.coordinates[anchor]
    adjacent = neighbours(s)
    near = adjacent[anchor]
    if not near:
        direction: Vec3 = (1.0, 0.0, 0.0)
    elif len(near) == 1:
        to_neighbour = unit(sub(s.coordinates[near[0]], origin))
        further = [x for x in adjacent[near[0]] if x != anchor]
        axis = perpendicular(to_neighbour)
        if further:
            normal = cross(to_neighbour, sub(s.coordinates[further[0]], s.coordinates[near[0]]))
            if norm(normal) > 1e-9:
                axis = normal
        direction = rotate_about(to_neighbour, (0.0, 0.0, 0.0), axis, -TETRAHEDRAL)
    else:
        total: Vec3 = (0.0, 0.0, 0.0)
        for n in near:
            total = add(total, unit(sub(s.coordinates[n], origin)))
        direction = (scale(unit(total), -1) if norm(total) > 1e-6
                     else perpendicular(sub(s.coordinates[near[0]], origin)))
    return add(origin, scale(unit(direction), length))


def add_atom(s: Structure, element: str, position: Vec3, bond_to: tuple[int, float] | None = None
             ) -> Structure:
    """Adds an atom at a position, optionally bonded to an existing atom with an order."""
    index = len(s.elements)
    bonds = s.bonds
    if bond_to is not None:
        check_atom(s, bond_to[0])
        bonds = bonds + (Bond(bond_to[0], index, bond_to[1]),)
    return s.derive(elements=s.elements + (element,), coordinates=s.coordinates + (position,),
                    bonds=bonds)
