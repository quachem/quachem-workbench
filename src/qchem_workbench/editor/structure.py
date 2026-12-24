"""The editor's structure: an immutable molecule that may be in a state version 1 cannot
compute, such as an empty structure while drawing or an odd electron count halfway through an
edit. It shares core/molecule.py's element set, rules, messages and content hash, and
to_molecule() turns a finished structure into a Molecule for a calculation."""

import math
from dataclasses import dataclass, fields
from functools import cached_property

from ..core.annotations import Annotations
from ..core.elements import ATOMIC_NUMBER
from ..core.molecule import (
    BOND_ORDERS,
    HASH_DECIMALS,
    MAX_COORDINATE_ANGSTROM,
    MAX_RECORD_ATOMS,
    Lattice,
    Molecule,
    Periodic,
    StructureRecord,
    content_hash_of,
    format_xyz,
    lattice_problem,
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


NO_IMAGE = (0, 0, 0)


@dataclass(frozen=True)
class Bond:
    """A bond between atoms a < b, 0-based, with order 1, 1.5 (aromatic), 2 or 3. In a
    structure with a lattice, `image` is the cell, in whole lattice vectors, of the atom b that
    a bonds to, so a bond across a cell face joins a to an image of b; two atoms may then be
    bonded through several images. It is (0, 0, 0) in a molecule."""

    a: int
    b: int
    order: float = 1.0
    image: tuple[int, int, int] = NO_IMAGE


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
        image = bond.image
        if a < 0 or b >= atom_count:
            raise EditError(f"a bond names atom {b + 1}, but the structure has {atom_count} atoms")
        if a == b and image == NO_IMAGE:
            raise EditError(f"atom {a + 1} cannot bond to itself")
        if float(bond.order) not in BOND_ORDERS:
            raise EditError(f"bond order {bond.order:g} is not one of 1, 1.5, 2, 3")
        if bond.a > bond.b and image != NO_IMAGE:
            image = (-image[0], -image[1], -image[2])
        if not (type(bond) is Bond and bond.a == a and type(bond.a) is int
                and type(bond.b) is int and type(bond.order) is float and image == bond.image):
            bond, kept = Bond(a, b, float(bond.order), tuple(int(x) for x in image)), False
        out.append(bond)
    ordered = all((x.a, x.b, x.image) < (y.a, y.b, y.image)
                  for x, y in zip(out, out[1:], strict=False))
    if not ordered:
        out.sort(key=lambda x: (x.a, x.b, x.image))
        for first, second in zip(out, out[1:], strict=False):
            if (first.a, first.b, first.image) == (second.a, second.b, second.image):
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
    # Atom names, residues, B-factors and named groups (record version 2), kept aligned with the
    # atoms by every edit. Not part of the content hash.
    annotations: Annotations = Annotations()
    # The lattice vectors a, b and c in Å, as rows, and which directions are periodic; both None
    # for a molecule. Part of the content hash when present.
    lattice: Lattice | None = None
    pbc: Periodic | None = None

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
        problem = self.annotations.problem(len(self.elements))
        if problem is not None:
            raise EditError(problem)
        if self.lattice is None:
            if self.pbc is not None:
                raise EditError("periodic directions need a lattice")
        else:
            lattice = tuple(tuple(float(c) for c in row) for row in self.lattice)
            problem = lattice_problem(lattice)
            if problem is not None:
                raise EditError(problem)
            object.__setattr__(self, "lattice", lattice)
            object.__setattr__(self, "pbc", tuple(bool(p) for p in (self.pbc or (True,) * 3)))
        if coordinates:
            rows = _rows(self.coordinates)
            check_coordinates(rows)
            object.__setattr__(self, "coordinates", rows)
        if bonds:
            object.__setattr__(self, "bonds", _bonds(self.bonds, len(self.elements)))

    @cached_property
    def content_hash(self) -> str:
        return content_hash_of(self.elements, self.coordinates, self.charge, self.multiplicity,
                               lattice=self.lattice, pbc=self.pbc)

    @property
    def groups(self) -> dict[str, tuple[int, ...]]:
        return self.annotations.group_map()

    @cached_property
    def adjacency(self) -> tuple[tuple[int, ...], ...]:
        """The bonded neighbours of each atom, built once for this immutable structure and
        shared by fragments, sides, selections and atom placement."""
        out: list[list[int]] = [[] for _ in self.elements]
        for bond in self.bonds:
            if bond.a == bond.b:
                continue
            out[bond.a].append(bond.b)
            out[bond.b].append(bond.a)
        if self.lattice is not None:
            # Two atoms bonded through several images are each other's neighbour once.
            return tuple(tuple(dict.fromkeys(n)) for n in out)
        return tuple(tuple(n) for n in out)

    @property
    def electrons(self) -> int:
        return sum(ATOMIC_NUMBER.get(s, 0) for s in self.elements) - self.charge

    def v1_issues(self) -> list[str]:
        """Why core/molecule.py would refuse this structure, in its own words; empty when a
        calculation can use it."""
        problems = v1_problems(self.elements, self.coordinates, self.charge, self.multiplicity)
        if self.lattice is not None:
            problems.append("the structure has a lattice, and a molecular calculation would "
                            "leave out its periodic images; type cell none to compute it as a "
                            "molecule")
        return problems

    def derive(self, **changes) -> "Structure":
        """A new structure with some fields replaced, recording this one as its parent. The
        fields that do not change are shared with this structure, not copied, and so are the
        bonded neighbours when the atoms and bonds stay the same, so an undo step costs memory
        in proportion to what the edit changed (docs/decisions.md, "Editor limits")."""
        unknown = set(changes) - {f.name for f in fields(Structure)}
        if unknown:
            raise TypeError(f"Structure has no field {sorted(unknown)[0]!r}")
        if "elements" in changes and "annotations" not in changes:
            changes["annotations"] = self._grown_annotations(changes)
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

    def _grown_annotations(self, changes) -> Annotations:
        """The annotations for an edit that changes the elements without saying how the atoms
        moved. The same count keeps them; atoms appended at the end join the residue of the
        atom they bond to (core/annotations.py, Annotations.appended). An edit that removes or
        reorders atoms passes its own annotations (core/annotations.py, removed, reordered)."""
        old, new = len(self.elements), len(changes["elements"])
        if new == old or self.annotations.empty:
            return self.annotations
        if new < old:
            raise TypeError("an edit that removes atoms must pass the annotations it keeps")
        partner: dict[int, int] = {}
        for bond in changes.get("bonds", self.bonds):
            a, b = sorted((bond.a, bond.b))
            if b >= old and b not in partner:
                partner[b] = a
        added = changes["elements"][old:]
        return self.annotations.appended(added, [partner.get(old + k) for k in range(len(added))])

    def with_annotations(self, annotations: Annotations) -> "Structure":
        """The same atoms with other annotations, recording this structure as the parent as
        every edit does. Annotations are not part of the content hash, so the cached values are
        shared."""
        problem = annotations.problem(len(self.elements))
        if problem is not None:
            raise EditError(problem)
        new = object.__new__(Structure)
        new.__dict__.update(self.__dict__)
        object.__setattr__(new, "annotations", annotations)
        object.__setattr__(new, "parent_hash", self.content_hash)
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
        if self.lattice is not None:
            raise ValueError(self.v1_issues()[-1])
        return Molecule(name=self.name, elements=self.elements,
                        coordinates_angstrom=self.coordinates, charge=self.charge,
                        multiplicity=self.multiplicity,
                        bonds=tuple((b.a, b.b, b.order) for b in self.bonds),
                        parent_hash=self.parent_hash)

    def to_record(self) -> StructureRecord:
        """The structure as a molecule record that keeps its bonds and bond orders and its exact
        coordinates, which the editor opens again as the same structure (editor/files.py)."""
        a = self.annotations
        return StructureRecord(name=self.name, elements=self.elements,
                               coordinates_angstrom=self.coordinates, charge=self.charge,
                               multiplicity=self.multiplicity,
                               bonds=tuple((b.a, b.b, b.order) for b in self.bonds),
                               bond_images=(tuple(b.image for b in self.bonds)
                                            if any(b.image != NO_IMAGE for b in self.bonds)
                                            else None),
                               parent_hash=self.parent_hash, atom_names=a.atom_names,
                               residue_index=a.residue_index, residues=a.residues,
                               b_factors=a.b_factors, groups=a.group_map() or None,
                               lattice=self.lattice, pbc=self.pbc)

    def to_xyz(self) -> str:
        """The structure as XYZ text with 9 decimals, the precision of the content hash, so the
        text read back gives this structure's content hash (and a job's molecule_hash equals the
        hash its editor log ends on). XYZ text keeps neither the bonds nor the exact floats; the
        molecule record (to_record) keeps both."""
        return format_xyz(self.name, self.elements, self.coordinates, decimals=HASH_DECIMALS)


def perceive_bonds(elements, coordinates, *, lattice=None, pbc=None) -> tuple[Bond, ...]:
    """Bonds by distance (provisional; see BOND_TOLERANCE_ANGSTROM). Atoms are sorted into a grid
    of cells as wide as the longest possible cutoff, so each atom is compared only with the atoms
    in its own and the neighbouring cells and the cost grows about linearly with the atom count.
    Open Babel's valence-pruning step is not included."""
    check_atom_limit(len(elements))
    check_coordinates(coordinates)
    radii = [COVALENT_RADIUS.get(e, 0.0) for e in elements]
    if not radii:
        return ()
    if lattice is not None:
        return _perceive_periodic(elements, coordinates, radii, lattice, pbc or (True,) * 3)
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


def _perceive_periodic(elements, coordinates, radii, lattice, pbc) -> tuple[Bond, ...]:
    """Bonds by the same distance rule between each atom and every image of every atom, so a
    bond across a cell face is found. Each bond records the image of its second atom."""
    from ..core.cell import periodic_pairs

    cutoff = 2 * max(radii) + BOND_TOLERANCE_ANGSTROM
    bonds = [Bond(i, j, 1.0, image)
             for i, j, d, image in periodic_pairs(coordinates, lattice, pbc, cutoff)
             if MIN_BOND_ANGSTROM < d < radii[i] + radii[j] + BOND_TOLERANCE_ANGSTROM]
    return tuple(sorted(bonds, key=lambda b: (b.a, b.b, b.image)))


def from_molecule(molecule: Molecule) -> Structure:
    """A Molecule as a structure; a molecule without bonds gets bonds perceived from distances."""
    if molecule.bonds is None:
        bonds = perceive_bonds(molecule.elements, molecule.coordinates_angstrom)
    else:
        bonds = tuple(Bond(int(a), int(b), float(order)) for a, b, order in molecule.bonds)
    return Structure(elements=molecule.elements, coordinates=molecule.coordinates_angstrom,
                     bonds=bonds, name=molecule.name, charge=molecule.charge,
                     multiplicity=molecule.multiplicity, parent_hash=molecule.parent_hash)


def from_record(record: StructureRecord, name: str | None = None) -> Structure:
    """A molecule record as a structure, with its residues, groups and lattice. Its bonds keep
    their orders; a record without bonds gets them from the distances. Its name, or else
    `name`, names the structure."""
    check_atom_limit(len(record.elements))
    images = record.bond_images or [NO_IMAGE] * len(record.bonds or ())
    bonds = (perceive_bonds(record.elements, record.coordinates_angstrom, lattice=record.lattice,
                            pbc=record.periodic)
             if record.bonds is None else tuple(Bond(a, b, order, tuple(image))
                                                for (a, b, order), image
                                                in zip(record.bonds, images, strict=True)))
    return Structure(elements=record.elements, coordinates=record.coordinates_angstrom,
                     bonds=bonds, name=record.name or name, charge=record.charge,
                     multiplicity=record.multiplicity, parent_hash=record.parent_hash,
                     annotations=record.annotations(), lattice=record.lattice,
                     pbc=record.periodic)
