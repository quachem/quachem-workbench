"""The editor's structure: an immutable molecule that may be in a state version 1 cannot
compute, such as an empty structure while drawing or an odd electron count halfway through an
edit. It shares core/molecule.py's element set, rules, messages and content hash, and
to_molecule() turns a finished structure into a Molecule for a calculation."""

import math
from dataclasses import dataclass, fields
from functools import cached_property

from ..core.elements import ATOMIC_NUMBER
from ..core.molecule import (
    BOND_ORDERS,
    HASH_DECIMALS,
    MAX_COORDINATE_ANGSTROM,
    MAX_RECORD_ATOMS,
    Molecule,
    StructureRecord,
    content_hash_of,
    format_xyz,
    v1_problems,
)
from .elements import COVALENT_RADIUS
from .errors import EditError

Vec3 = tuple[float, float, float]
# Limits (docs/decisions.md, "Editor limits"): a structure the editor opens or builds holds at
# most MAX_ATOMS atoms, and every coordinate stays between -MAX_COORDINATE_ANGSTROM and
# MAX_COORDINATE_ANGSTROM, so no edit can reach a non-finite number.
# The record format's limits (core/molecule.py), which a job's starting structure shares.
MAX_ATOMS = MAX_RECORD_ATOMS

# Bond perception (provisional; docs/decisions.md, "Bond perception"): a single bond joins two
# atoms farther apart than 0.4 Å and closer than the sum of their covalent radii plus 0.45 Å.
BOND_TOLERANCE_ANGSTROM = 0.45
MIN_BOND_ANGSTROM = 0.4


@dataclass(frozen=True)
class Bond:
    """A bond between atoms a < b, 0-based, with order 1, 1.5 (aromatic), 2 or 3."""

    a: int
    b: int
    order: float = 1.0


def check_atom_limit(count: int) -> None:
    if count > MAX_ATOMS:
        raise EditError(f"the editor holds at most {MAX_ATOMS} atoms, but this structure has "
                        f"{count}")


def check_coordinates(coordinates) -> None:
    for row in coordinates:
        for c in row:
            if not math.isfinite(c) or abs(c) > MAX_COORDINATE_ANGSTROM:
                raise EditError("every coordinate must be a finite number no larger than "
                                f"{MAX_COORDINATE_ANGSTROM:g} Å")


def _rows(coordinates) -> tuple[Vec3, ...]:
    """The coordinates as a tuple of (float, float, float) rows. A row that already has that
    form is kept, and so is the whole tuple when every row is, so an edit that moves a few atoms,
    or none, shares the rest with the structure it came from."""
    out, kept = [], True
    for row in coordinates:
        if not (type(row) is tuple and len(row) == 3 and type(row[0]) is float
                and type(row[1]) is float and type(row[2]) is float):
            x, y, z = row
            row, kept = (float(x), float(y), float(z)), False
        out.append(row)
    return coordinates if kept and type(coordinates) is tuple else tuple(out)


def _bonds(bonds, atom_count: int) -> tuple[Bond, ...]:
    """The bonds, checked and sorted by atoms. A bond that is already in canonical form is
    kept, and so is the whole tuple when every bond is and the order is already sorted."""
    out, kept = [], True
    for bond in bonds:
        a, b = sorted((bond.a, bond.b))
        if a < 0 or b >= atom_count:
            raise EditError(f"a bond names atom {b + 1}, but the structure has {atom_count} atoms")
        if a == b:
            raise EditError(f"atom {a + 1} cannot bond to itself")
        if float(bond.order) not in BOND_ORDERS:
            raise EditError(f"bond order {bond.order:g} is not one of 1, 1.5, 2, 3")
        if not (type(bond) is Bond and bond.a == a and type(bond.a) is int
                and type(bond.b) is int and type(bond.order) is float):
            bond, kept = Bond(a, b, float(bond.order)), False
        out.append(bond)
    ordered = all((x.a, x.b) < (y.a, y.b) for x, y in zip(out, out[1:], strict=False))
    if not ordered:
        out.sort(key=lambda x: (x.a, x.b))
        for first, second in zip(out, out[1:], strict=False):
            if (first.a, first.b) == (second.a, second.b):
                raise EditError(f"atoms {first.a + 1} and {first.b + 1} are bonded twice")
    return bonds if kept and ordered and type(bonds) is tuple else tuple(out)


@dataclass(frozen=True)
class Structure:
    elements: tuple[str, ...] = ()
    coordinates: tuple[Vec3, ...] = ()
    bonds: tuple[Bond, ...] = ()
    name: str | None = None
    charge: int = 0
    multiplicity: int = 1
    parent_hash: str | None = None
    # True when the researcher chose the name, with scene name or by typing it before opening the
    # structure. A chosen name is kept when an edit changes the formula; any other name is then
    # replaced by the new formula. Not part of the content hash.
    name_chosen: bool = False

    def __post_init__(self) -> None:
        self._check(coordinates=True, bonds=True)

    def _check(self, *, coordinates: bool, bonds: bool) -> None:
        """Checks the fields and puts them in canonical form. derive() skips the coordinates and
        the bonds when they are the parent's own, already checked."""
        check_atom_limit(len(self.elements))
        if len(self.elements) != len(self.coordinates):
            raise EditError(f"{len(self.elements)} elements but {len(self.coordinates)} "
                            "coordinate rows")
        object.__setattr__(self, "elements", tuple(self.elements))
        if coordinates:
            rows = _rows(self.coordinates)
            check_coordinates(rows)
            object.__setattr__(self, "coordinates", rows)
        if bonds:
            object.__setattr__(self, "bonds", _bonds(self.bonds, len(self.elements)))

    @cached_property
    def content_hash(self) -> str:
        return content_hash_of(self.elements, self.coordinates, self.charge, self.multiplicity)

    @cached_property
    def adjacency(self) -> tuple[tuple[int, ...], ...]:
        """The bonded neighbours of each atom, built once for this immutable structure and
        shared by fragments, sides, selections and atom placement."""
        out: list[list[int]] = [[] for _ in self.elements]
        for bond in self.bonds:
            out[bond.a].append(bond.b)
            out[bond.b].append(bond.a)
        return tuple(tuple(n) for n in out)

    @property
    def electrons(self) -> int:
        return sum(ATOMIC_NUMBER.get(s, 0) for s in self.elements) - self.charge

    def v1_issues(self) -> list[str]:
        """Why core/molecule.py would refuse this structure, in its own words; empty when a
        calculation can use it."""
        return v1_problems(self.elements, self.coordinates, self.charge, self.multiplicity)

    def derive(self, **changes) -> "Structure":
        """A new structure with some fields replaced, recording this one as its parent. The
        fields that do not change are shared with this structure, not copied, and so are the
        bonded neighbours when the atoms and bonds stay the same, so an undo step costs memory
        in proportion to what the edit changed (docs/decisions.md, "Editor limits")."""
        unknown = set(changes) - {f.name for f in fields(Structure)}
        if unknown:
            raise TypeError(f"Structure has no field {sorted(unknown)[0]!r}")
        values = {f.name: getattr(self, f.name) for f in fields(Structure)}
        values.update(changes, parent_hash=self.content_hash)
        new = object.__new__(Structure)
        for name, value in values.items():
            object.__setattr__(new, name, value)
        same_atoms = len(new.elements) == len(self.elements)
        same_bonds = new.bonds is self.bonds and same_atoms
        new._check(coordinates=new.coordinates is not self.coordinates, bonds=not same_bonds)
        if same_bonds and "adjacency" in self.__dict__:
            new.__dict__["adjacency"] = self.__dict__["adjacency"]
        return new

    def renamed(self, name: str | None, *, chosen: bool | None = None) -> "Structure":
        """The same structure under another name. The name is not part of the content hash, so
        the structure keeps its parent and its cached values. `chosen` records whether the
        researcher chose the name; None keeps what the structure had."""
        new = object.__new__(Structure)
        new.__dict__.update(self.__dict__)
        object.__setattr__(new, "name", name)
        if chosen is not None:
            object.__setattr__(new, "name_chosen", chosen)
        return new

    def to_molecule(self) -> Molecule:
        """The structure as a core Molecule; raises ValueError with the first v1 issue."""
        return Molecule(name=self.name, elements=self.elements,
                        coordinates_angstrom=self.coordinates, charge=self.charge,
                        multiplicity=self.multiplicity,
                        bonds=tuple((b.a, b.b, b.order) for b in self.bonds),
                        parent_hash=self.parent_hash)

    def to_record(self) -> StructureRecord:
        """The structure as a molecule record that keeps its bonds and bond orders and its exact
        coordinates, which the editor opens again as the same structure (editor/files.py)."""
        return StructureRecord(name=self.name, elements=self.elements,
                               coordinates_angstrom=self.coordinates, charge=self.charge,
                               multiplicity=self.multiplicity,
                               bonds=tuple((b.a, b.b, b.order) for b in self.bonds),
                               parent_hash=self.parent_hash)

    def to_xyz(self) -> str:
        """The structure as XYZ text with 9 decimals, the precision of the content hash, so the
        text read back gives this structure's content hash (and a job's molecule_hash equals the
        hash its editor log ends on). XYZ text keeps neither the bonds nor the exact floats; the
        molecule record (to_record) keeps both."""
        return format_xyz(self.name, self.elements, self.coordinates, decimals=HASH_DECIMALS)


def perceive_bonds(elements, coordinates) -> tuple[Bond, ...]:
    """Bonds by distance (provisional; see BOND_TOLERANCE_ANGSTROM). Atoms are sorted into a grid
    of cells as wide as the longest possible cutoff, so each atom is compared only with the atoms
    in its own and the neighbouring cells and the cost grows about linearly with the atom count.
    Open Babel's valence-pruning step is not included."""
    check_atom_limit(len(elements))
    check_coordinates(coordinates)
    radii = [COVALENT_RADIUS.get(e, 0.0) for e in elements]
    if not radii:
        return ()
    cell = 2 * max(radii) + BOND_TOLERANCE_ANGSTROM
    grid: dict[tuple[int, int, int], list[int]] = {}
    keys = []
    for i, (x, y, z) in enumerate(coordinates):
        key = (math.floor(x / cell), math.floor(y / cell), math.floor(z / cell))
        keys.append(key)
        grid.setdefault(key, []).append(i)
    bonds = []
    for i, (kx, ky, kz) in enumerate(keys):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((kx + dx, ky + dy, kz + dz), ()):
                        if j <= i:
                            continue
                        limit = radii[i] + radii[j] + BOND_TOLERANCE_ANGSTROM
                        d = math.dist(coordinates[i], coordinates[j])
                        if MIN_BOND_ANGSTROM < d < limit:
                            bonds.append(Bond(i, j, 1.0))
    return tuple(sorted(bonds, key=lambda b: (b.a, b.b)))


def from_molecule(molecule: Molecule) -> Structure:
    """A Molecule as a structure; a molecule without bonds gets bonds perceived from distances."""
    if molecule.bonds is None:
        bonds = perceive_bonds(molecule.elements, molecule.coordinates_angstrom)
    else:
        bonds = tuple(Bond(int(a), int(b), float(order)) for a, b, order in molecule.bonds)
    return Structure(elements=molecule.elements, coordinates=molecule.coordinates_angstrom,
                     bonds=bonds, name=molecule.name, charge=molecule.charge,
                     multiplicity=molecule.multiplicity, parent_hash=molecule.parent_hash)
