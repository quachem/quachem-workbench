import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from .annotations import Annotations, Residue, groups_from
from .elements import ATOMIC_NUMBER, normalise_symbol

Coordinate = tuple[float, float, float]
Lattice = tuple[Coordinate, Coordinate, Coordinate]
Periodic = tuple[bool, bool, bool]
# The smallest cell volume, in Å³, that three lattice vectors must span.
MIN_CELL_VOLUME = 1e-6

# The most atoms a StructureRecord holds: the 3D editor's limit (editor/structure.py, MAX_ATOMS).
MAX_RECORD_ATOMS = 20_000
# How far from the origin a coordinate of a structure may be, in ångström, and the bond orders a
# bond may have (1.5 is aromatic): the 3D editor's rules (docs/decisions.md, "Editor limits"),
# which editor/structure.py takes from here.
MAX_COORDINATE_ANGSTROM = 1e6
BOND_ORDERS: tuple[float, ...] = (1.0, 1.5, 2.0, 3.0)


def v1_problems(elements: Sequence[str], coordinates: Sequence[Sequence[float]], charge: int,
                multiplicity: int) -> list[str]:
    """Every reason version 1 cannot compute this structure, in the order Molecule checks
    them, or an empty list. The 3D editor shows all of them; Molecule raises the first."""
    if not elements:
        return ["a molecule needs at least one atom"]
    if len(elements) != len(coordinates):
        return [f"{len(elements)} elements but {len(coordinates)} coordinate rows"]
    problems = []
    if not all(math.isfinite(c) for row in coordinates for c in row):
        problems.append("coordinates must be finite numbers")
    for symbol in dict.fromkeys(elements):
        if symbol not in ATOMIC_NUMBER:
            problems.append(f"unknown element {symbol!r}")
    if multiplicity != 1:
        problems.append("open-shell molecules (multiplicity other than 1) are outside version 1")
    if all(symbol in ATOMIC_NUMBER for symbol in elements):
        electrons = sum(ATOMIC_NUMBER[s] for s in elements) - charge
        if electrons % 2 != 0:
            problems.append(f"an odd number of electrons ({electrons}) cannot be closed-shell; "
                            "check the charge")
    return problems


# The decimals of the coordinates in a content hash. XYZ text written with this many decimals
# reads back to the same hash; text with more can round differently (10 decimals, then 9, differs
# from 9 at once in about 5% of coordinates).
HASH_DECIMALS = 9


def content_hash_of(elements: Sequence[str], coordinates: Iterable[Sequence[float]], charge: int,
                    multiplicity: int, *, lattice: Sequence[Sequence[float]] | None = None,
                    pbc: Sequence[bool] | None = None) -> str:
    """SHA-256 of the key-sorted compact JSON of the elements, the coordinates rounded to
    9 decimals, the charge and the multiplicity, and, for a structure with a lattice, the lattice
    vectors rounded the same way and the periodic directions (all three when pbc is None).
    Names, bonds, residues, groups and parents are not part of it, so a structure without a
    lattice keeps the hash it had before record version 2."""
    payload: dict = {
        "elements": list(elements),
        "coordinates": [[round(c, HASH_DECIMALS) + 0.0 for c in row] for row in coordinates],
        "charge": charge,
        "multiplicity": multiplicity,
    }
    if lattice is not None:
        payload["lattice"] = [[round(c, HASH_DECIMALS) + 0.0 for c in row] for row in lattice]
        payload["pbc"] = [bool(p) for p in (pbc if pbc is not None else (True, True, True))]
    text = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def parse_xyz(text: str) -> tuple[tuple[str, ...], tuple[Coordinate, ...]]:
    """The elements and coordinates of XYZ text, with or without the count and comment lines."""
    lines = [line.strip() for line in text.strip().splitlines()]
    expected: int | None = None
    if lines and lines[0].isdigit():
        expected = int(lines[0])
        lines = lines[2:]
    elements, coords = [], []
    for line in lines:
        if not line:
            continue
        parts = line.split()
        if len(parts) < 4:
            raise ValueError(f"XYZ line needs an element and three coordinates: {line!r}")
        elements.append(normalise_symbol(parts[0]))
        coords.append(tuple(float(v) for v in parts[1:4]))
    if expected is not None and expected != len(elements):
        raise ValueError(f"XYZ header says {expected} atoms but {len(elements)} were found")
    return tuple(elements), tuple(coords)


def format_xyz(name: str | None, elements: Sequence[str],
               coordinates: Sequence[Sequence[float]], *, decimals: int = 10) -> str:
    """XYZ text with `decimals` decimals. With HASH_DECIMALS the text read back gives the same
    content hash; the default of 10 stays, because the validation suite's saved results are keyed
    by job inputs written with it (validation/jobs.py, JobSpec.key)."""
    # The name shares the comment line, so line breaks in it become spaces.
    comment = (name or "").replace("\r", " ").replace("\n", " ")
    lines = [str(len(elements)), comment]
    for symbol, row in zip(elements, coordinates, strict=True):
        values = [f"{c:.{decimals}f}" for c in row]
        lines.append(" ".join([symbol, *values]))
    return "\n".join(lines) + "\n"


def hill_formula(elements: Iterable[str]) -> str:
    """The molecular formula of these atoms in Hill order (see Molecule.formula)."""
    counts: dict[str, int] = {}
    for symbol in elements:
        counts[symbol] = counts.get(symbol, 0) + 1
    if "C" in counts:
        order = ["C", *(["H"] if "H" in counts else []),
                 *sorted(e for e in counts if e not in ("C", "H"))]
    else:
        order = sorted(counts)
    return "".join(f"{e}{counts[e] if counts[e] > 1 else ''}" for e in order)


def cell_volume(lattice: Sequence[Sequence[float]]) -> float:
    """The volume in Å³ that three lattice vectors span (the absolute triple product)."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = lattice
    return abs(ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx))


def lattice_problem(lattice: Sequence[Sequence[float]]) -> str | None:
    """Why three vectors are not a lattice, or None."""
    if len(lattice) != 3 or any(len(row) != 3 for row in lattice):
        return "the lattice needs three vectors of three numbers"
    if not all(math.isfinite(c) and abs(c) <= MAX_COORDINATE_ANGSTROM for row in lattice
               for c in row):
        return "every lattice vector component must be a finite number"
    if cell_volume(lattice) < MIN_CELL_VOLUME:
        return "the lattice vectors span no volume"
    return None


# The fields record version 2 adds; a record without any of them is written as version 1.
V2_FIELDS = ("atom_names", "residue_index", "residues", "b_factors", "groups", "lattice", "pbc",
             "bond_images")


class StructureRecord(BaseModel):
    """A structure in the molecule record format (the fields of Molecule) without Molecule's
    version 1 checks, so it may also hold a structure version 1 cannot compute, such as an empty
    one or one with an odd electron count. It keeps the bonds with their orders, and JSON writes
    and reads its coordinates back as the same floats. A job keeps the structure the 3D editor
    started from in this form (core/edit_history.py), and the editor opens a .json file that
    holds one (editor/files.py).

    Version 2 adds optional atom names, residues, B-factors, named groups and a lattice with its
    periodic directions. A record without them is version 1 and is written exactly as before;
    the version follows from the fields, whatever schema_version the input gave."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1, 2] = 1
    name: str | None = None
    elements: tuple[str, ...] = Field(max_length=MAX_RECORD_ATOMS)
    coordinates_angstrom: tuple[Coordinate, ...] = Field(max_length=MAX_RECORD_ATOMS)
    charge: int = Field(default=0, ge=-1000, le=1000)
    multiplicity: int = Field(default=1, ge=1, le=1000)
    # (atom index, atom index, bond order) with 0-based atoms; None leaves the bonds to the
    # reader's perception from the distances.
    bonds: tuple[tuple[int, int, float], ...] | None = Field(default=None,
                                                               max_length=4 * MAX_RECORD_ATOMS)
    parent_hash: str | None = None
    atom_names: tuple[str, ...] | None = Field(default=None, max_length=MAX_RECORD_ATOMS)
    residue_index: tuple[int, ...] | None = Field(default=None, max_length=MAX_RECORD_ATOMS)
    residues: tuple[Residue, ...] | None = Field(default=None, max_length=MAX_RECORD_ATOMS)
    b_factors: tuple[float, ...] | None = Field(default=None, max_length=MAX_RECORD_ATOMS)
    # Named atom sets with 0-based atoms, such as qm, fixed or ligand.
    groups: dict[str, tuple[int, ...]] | None = None
    # The lattice vectors a, b and c in Å, as rows, and which of them are periodic.
    lattice: Lattice | None = None
    pbc: Periodic | None = None
    # For a structure with a lattice, the cell of each bond's second atom, in whole lattice
    # vectors, one entry per bond; None when every bond joins atoms of the same cell.
    bond_images: tuple[tuple[int, int, int], ...] | None = Field(default=None,
                                                                   max_length=4 * MAX_RECORD_ATOMS)

    @model_validator(mode="before")
    @classmethod
    def _version(cls, data):
        if isinstance(data, dict):
            v2 = any(data.get(name) is not None for name in V2_FIELDS)
            data = {**data, "schema_version": 2 if v2 else 1}
        return data

    @model_validator(mode="after")
    def _aligned(self) -> "StructureRecord":
        problem = self.annotations().problem(len(self.elements))
        if problem is not None:
            raise ValueError(problem)
        if self.pbc is not None and self.lattice is None:
            raise ValueError("pbc needs a lattice")
        if self.lattice is not None:
            problem = lattice_problem(self.lattice)
            if problem is not None:
                raise ValueError(problem)
        if self.bond_images is not None:
            if self.lattice is None:
                raise ValueError("bond_images needs a lattice")
            if len(self.bond_images) != len(self.bonds or ()):
                raise ValueError(f"bond_images has {len(self.bond_images)} entries for "
                                 f"{len(self.bonds or ())} bonds")
        return self

    @model_serializer(mode="wrap")
    def _write(self, handler: SerializerFunctionWrapHandler):
        data = handler(self)
        if isinstance(data, dict):
            for name in V2_FIELDS:
                if data.get(name) is None:
                    data.pop(name, None)
        return data

    def annotations(self) -> Annotations:
        return Annotations(self.atom_names, self.residue_index, self.residues, self.b_factors,
                           groups_from(self.groups))

    @property
    def periodic(self) -> Periodic | None:
        """The periodic directions of a structure with a lattice (all three when pbc is not
        given), or None without a lattice."""
        if self.lattice is None:
            return None
        return self.pbc if self.pbc is not None else (True, True, True)

    @property
    def content_hash(self) -> str:
        return content_hash_of(self.elements, self.coordinates_angstrom, self.charge,
                               self.multiplicity, lattice=self.lattice, pbc=self.periodic)


def record_problem(record: StructureRecord) -> str | None:
    """The first reason this record is not a structure the 3D editor can open, or None: an
    element symbol that names no element, a coordinate that is not finite or lies outside
    -MAX_COORDINATE_ANGSTROM to MAX_COORDINATE_ANGSTROM, or a bond whose atom index is out of
    range, that joins an atom to itself, whose order is not in BOND_ORDERS, or that joins two
    atoms an earlier bond already joins (in either direction). The atom count is bounded by
    the record's own fields (MAX_RECORD_ATOMS). Messages name the field and its 0-based index,
    as the record writes them."""
    n, rows = len(record.elements), len(record.coordinates_angstrom)
    if n != rows:
        return (f"it has {n} element{'' if n == 1 else 's'} and {rows} coordinate "
                f"row{'' if rows == 1 else 's'}")
    for i, symbol in enumerate(record.elements):
        if symbol not in ATOMIC_NUMBER:
            return f"elements[{i}] is {symbol!r}, which is not an element symbol"
    for i, row in enumerate(record.coordinates_angstrom):
        for c in row:
            if not math.isfinite(c):
                return f"coordinates_angstrom[{i}] holds {c}, which is not a finite number"
            if abs(c) > MAX_COORDINATE_ANGSTROM:
                return (f"coordinates_angstrom[{i}] holds {c:g} Å; every coordinate must be "
                        f"between -{MAX_COORDINATE_ANGSTROM:.0f} and "
                        f"{MAX_COORDINATE_ANGSTROM:.0f} Å")
    orders = ", ".join(f"{o:g}" for o in BOND_ORDERS)
    seen: dict[tuple, int] = {}
    images = record.bond_images or ((0, 0, 0),) * len(record.bonds or ())
    for i, ((a, b, order), image) in enumerate(zip(record.bonds or (), images, strict=True)):
        bond = f"bonds[{i}] is [{a}, {b}, {order:g}]"
        for atom in (a, b):
            if not 0 <= atom < n:
                return (f"{bond}, and atom index {atom} is outside 0 to {n - 1} for a structure "
                        f"of {n} atoms")
        if a == b and tuple(image) == (0, 0, 0):
            return f"{bond}, which bonds atom {a} to itself"
        if order not in BOND_ORDERS:
            return f"{bond}, and {order:g} is not a bond order the record allows ({orders})"
        image = tuple(image) if a <= b else tuple(-x for x in image)
        pair = (min(a, b), max(a, b), image)
        if pair in seen:
            # The editor's wording (editor/structure.py, _bonds), with the record's 0-based
            # atom indices.
            return (f"{bond}, and atoms {pair[0]} and {pair[1]} are bonded twice: "
                    f"bonds[{seen[pair]}] joins them too")
        seen[pair] = i
    return None


class Molecule(BaseModel):
    """An immutable molecular structure. Editing produces a new Molecule with parent_hash set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    name: str | None = None
    elements: tuple[str, ...]
    coordinates_angstrom: tuple[Coordinate, ...]
    charge: int = 0
    multiplicity: int = 1
    # (atom index, atom index, bond order); informational only, excluded from the content hash.
    bonds: tuple[tuple[int, int, float], ...] | None = None
    parent_hash: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "Molecule":
        problems = v1_problems(self.elements, self.coordinates_angstrom, self.charge,
                               self.multiplicity)
        if problems:
            raise ValueError(problems[0])
        return self

    @property
    def n_electrons(self) -> int:
        return sum(ATOMIC_NUMBER[s] for s in self.elements) - self.charge

    @property
    def formula(self) -> str:
        """The molecular formula in Hill order: C, then H, then the other elements
        alphabetically; without carbon, every element alphabetically. Counts of 1 are left
        out, as in CH4O or H2O."""
        return hill_formula(self.elements)

    @property
    def content_hash(self) -> str:
        return content_hash_of(self.elements, self.coordinates_angstrom, self.charge,
                               self.multiplicity)

    def with_coordinates(self, coordinates: Iterable[Sequence[float]]) -> "Molecule":
        rows = tuple(tuple(float(c) for c in row) for row in coordinates)
        return type(self).model_validate(
            {**self.model_dump(), "coordinates_angstrom": rows, "parent_hash": self.content_hash}
        )

    def to_xyz(self) -> str:
        return format_xyz(self.name, self.elements, self.coordinates_angstrom)

    @classmethod
    def from_xyz(
        cls, text: str, *, charge: int = 0, multiplicity: int = 1, name: str | None = None
    ) -> "Molecule":
        elements, coords = parse_xyz(text)
        return cls(
            name=name,
            elements=elements,
            coordinates_angstrom=coords,
            charge=charge,
            multiplicity=multiplicity,
        )
