"""The structure of a periodic job: a crystal, or a slab with vacuum along c
(docs/superpowers/specs/2026-12-08-periodic-dft-design.md, section 4.1).

The 3D editor and the job file both make a PeriodicStructure from the structure record
(core/molecule.py, StructureRecord with a lattice); the job checks it whatever produced it.
The cell arithmetic is core/cell.py's.
"""

import hashlib
import json
import math
from collections.abc import Sequence
from functools import reduce
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .cell import (
    as_matrix,
    cell_parameters,
    periodic_pairs,
    to_cartesian,
    to_fractional,
    wrap_fractional,
)
from .elements import ATOMIC_NUMBER
from .gth import supported_elements
from .molecule import (
    HASH_DECIMALS,
    Coordinate,
    Lattice,
    Periodic,
    StructureRecord,
    hill_formula,
    lattice_problem,
)
from .spacing import MIN_ATOM_DISTANCE_ANGSTROM

# Provisional: bounds the memory of a job on an 8 GB GPU until the benchmarks set it.
MAX_PERIODIC_ATOMS = 200
MIN_VACUUM_ANGSTROM = 10.0
MIN_VOLUME_PER_ATOM = 1.0  # Å³
# A slab's c vector is perpendicular to a and b within this many degrees.
PERPENDICULAR_TOLERANCE_DEGREES = 0.1
KMESH_CAP = 12
BULK: Periodic = (True, True, True)
SLAB: Periodic = (True, True, False)


class SlabOrigin(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    miller: tuple[int, int, int]
    layers: int = Field(ge=1)
    vacuum_angstrom: float = Field(ge=0)


class StructureOrigin(BaseModel):
    """Where the structure came from. Informational; not part of the content hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_format: Literal["cif", "poscar", "extxyz", "built"]
    source_name: str | None = None
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    source_space_group: str | None = None
    supercell_matrix: tuple[tuple[int, int, int], ...] | None = None
    slab: SlabOrigin | None = None


class LatticeParameters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    a_angstrom: float
    b_angstrom: float
    c_angstrom: float
    alpha_degrees: float
    beta_degrees: float
    gamma_degrees: float
    volume_angstrom3: float


def lattice_parameters_of(lattice: Sequence[Sequence[float]]) -> LatticeParameters:
    p = cell_parameters(lattice)
    return LatticeParameters(a_angstrom=p.a, b_angstrom=p.b, c_angstrom=p.c,
                             alpha_degrees=p.alpha, beta_degrees=p.beta, gamma_degrees=p.gamma,
                             volume_angstrom3=p.volume)


def vacuum_gap(lattice: Sequence[Sequence[float]],
               coordinates: Sequence[Sequence[float]]) -> tuple[float, float]:
    """The largest empty stretch along c, in Å, and the fractional c coordinate where the slab
    starts just above it. The stretch may cross the cell's face, so a slab that straddles the
    face is measured whole."""
    z = np.sort(wrap_fractional(to_fractional(coordinates, lattice))[:, 2])
    gaps = np.append(z[1:], z[0] + 1.0) - z
    k = int(np.argmax(gaps))
    return (float(gaps[k]) * float(np.linalg.norm(as_matrix(lattice)[2])),
            float(z[(k + 1) % len(z)]))


def _angle(u: np.ndarray, v: np.ndarray) -> float:
    cos = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def periodic_problems(*, lattice: Sequence[Sequence[float]], periodic: Sequence[bool],
                      elements: Sequence[str], coordinates: Sequence[Sequence[float]],
                      charge: int = 0, multiplicity: int = 1,
                      fixed_atoms: Sequence[int] = ()) -> list[str]:
    """Every reason a periodic job refuses this structure, in plain words, or an empty list. A
    structure whose lattice or atom list cannot be read gives that reason alone, because the
    other checks need both."""
    if not elements:
        return ["a periodic structure needs at least one atom"]
    if len(elements) != len(coordinates):
        return [f"{len(elements)} elements but {len(coordinates)} coordinate rows"]
    if not all(math.isfinite(c) for row in coordinates for c in row):
        return ["coordinates must be finite numbers"]
    if problem := lattice_problem(lattice):
        return [problem]
    if len(elements) > MAX_PERIODIC_ATOMS:
        return [f"the cell holds {len(elements)} atoms; a periodic job takes at most "
                f"{MAX_PERIODIC_ATOMS}"]
    problems: list[str] = []
    m = as_matrix(lattice)
    volume = float(np.linalg.det(m))
    if volume < 0:
        problems.append("the lattice vectors are left-handed; swap two of them, with the "
                        "fractional coordinates of the atoms")
    known = True
    for symbol in dict.fromkeys(elements):
        if symbol not in ATOMIC_NUMBER:
            known = False
            problems.append(f"unknown element {symbol!r}")
        elif symbol not in supported_elements():
            problems.append(f"{symbol} has no GTH pseudopotential with a basis set in the "
                            "engine, so a periodic job cannot include it")
    if abs(volume) < MIN_VOLUME_PER_ATOM * len(elements):
        problems.append(f"the cell's volume is {abs(volume):.3g} Å³ for {len(elements)} atoms; "
                        f"it must be at least {MIN_VOLUME_PER_ATOM:g} Å³ per atom")
    pairs = periodic_pairs(coordinates, lattice, BULK, MIN_ATOM_DISTANCE_ANGSTROM)
    if pairs:
        i, j, distance, _ = pairs[0]
        where = (f"atom {i + 1} ({elements[i]}) and its own periodic image" if i == j else
                 f"atoms {i + 1} ({elements[i]}) and {j + 1} ({elements[j]})")
        problems.append(f"{where} are {distance:.3f} Å apart, closer than "
                        f"{MIN_ATOM_DISTANCE_ANGSTROM:g} Å, counting periodic images; an atom "
                        "on a cell face is listed once")
    if tuple(periodic) not in (BULK, SLAB):
        problems.append("a slab is periodic along a and b, so the vacuum direction must be c")
    elif tuple(periodic) == SLAB:
        tilt = max(abs(_angle(m[2], m[k]) - 90) for k in (0, 1))
        if tilt > PERPENDICULAR_TOLERANCE_DEGREES:
            problems.append("a slab's c vector must be perpendicular to a and b; it is "
                            f"{tilt:.2f}° off")
        gap, _ = vacuum_gap(lattice, coordinates)
        if gap < MIN_VACUUM_ANGSTROM - 1e-6:
            problems.append(f"the vacuum along c is {gap:.2f} Å; a slab needs at least "
                            f"{MIN_VACUUM_ANGSTROM:g} Å")
    if charge != 0:
        problems.append("a periodic job needs a neutral cell (charge 0)")
    if multiplicity != 1:
        problems.append("a periodic job needs a closed-shell cell (multiplicity 1)")
    elif known and charge == 0 and sum(ATOMIC_NUMBER[e] for e in elements) % 2:
        problems.append("the cell has an odd number of electrons, and a periodic job pairs "
                        "them all; a supercell with twice the atoms has an even number")
    outside = [i for i in fixed_atoms if not 0 <= i < len(elements)]
    if outside:
        problems.append(f"fixed_atoms names atom {outside[0]}, outside 0 to "
                        f"{len(elements) - 1}")
    if len(set(fixed_atoms)) != len(fixed_atoms):
        problems.append("fixed_atoms lists an atom more than once")
    return problems


class PeriodicStructure(BaseModel):
    """An immutable crystal or slab that a periodic job can compute."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    name: str | None = None
    # Three rows, a, b and c, in Cartesian ångström, right-handed.
    lattice_vectors_angstrom: Lattice
    # (true, true, true) for a crystal; (true, true, false) for a slab with vacuum along c.
    periodic: Periodic = BULK
    elements: tuple[str, ...]
    # Cartesian, in the lattice vectors' frame. Atoms may lie outside the cell.
    coordinates_angstrom: tuple[Coordinate, ...]
    charge: int = 0
    multiplicity: int = 1
    # 0-based atoms that stay where they are in a relaxation.
    fixed_atoms: tuple[int, ...] = ()
    origin: StructureOrigin | None = None
    parent_hash: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "PeriodicStructure":
        problems = periodic_problems(
            lattice=self.lattice_vectors_angstrom, periodic=self.periodic,
            elements=self.elements, coordinates=self.coordinates_angstrom, charge=self.charge,
            multiplicity=self.multiplicity, fixed_atoms=self.fixed_atoms)
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def content_hash(self) -> str:
        """SHA-256 of the key-sorted compact JSON of what decides the calculation: the lattice,
        the periodic directions, the elements, the coordinates (rounded to 9 decimals), the
        charge, the multiplicity and the fixed atoms."""
        def rows(values) -> list[list[float]]:
            return [[round(c, HASH_DECIMALS) + 0.0 for c in row] for row in values]

        payload = {"lattice": rows(self.lattice_vectors_angstrom),
                   "periodic": list(self.periodic), "elements": list(self.elements),
                   "coordinates": rows(self.coordinates_angstrom), "charge": self.charge,
                   "multiplicity": self.multiplicity, "fixed_atoms": sorted(self.fixed_atoms)}
        text = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        return "sha256:" + hashlib.sha256(text.encode()).hexdigest()

    @property
    def formula(self) -> str:
        """The formula of the whole cell, in Hill order."""
        return hill_formula(self.elements)

    @property
    def formula_units(self) -> int:
        """How many formula units the cell holds: the greatest common divisor of its atom
        counts, so 8 for the 24 atoms of a Si8O16 cell."""
        return reduce(math.gcd, (self.elements.count(e) for e in set(self.elements)))

    @property
    def reduced_formula(self) -> str:
        units = self.formula_units
        return hill_formula(e for e in dict.fromkeys(self.elements)
                            for _ in range(self.elements.count(e) // units))

    @property
    def is_slab(self) -> bool:
        return self.periodic == SLAB

    @property
    def volume_angstrom3(self) -> float:
        return self.lattice_parameters().volume_angstrom3

    def lattice_parameters(self) -> LatticeParameters:
        return lattice_parameters_of(self.lattice_vectors_angstrom)

    def fractional_coordinates(self) -> tuple[Coordinate, ...]:
        return _rows(to_fractional(self.coordinates_angstrom, self.lattice_vectors_angstrom))

    def wrapped(self) -> "PeriodicStructure":
        """The structure with every atom moved into the cell."""
        f = wrap_fractional(self.fractional_coordinates())
        return self.model_copy(update={"coordinates_angstrom": _rows(
            to_cartesian(f, self.lattice_vectors_angstrom))})

    def moved(self, coordinates, lattice=None) -> "PeriodicStructure":
        """The structure with new coordinates and, when given, a new lattice, checked again."""
        return type(self).model_validate({
            **self.model_dump(), "coordinates_angstrom": _rows(coordinates),
            "lattice_vectors_angstrom": (self.lattice_vectors_angstrom if lattice is None
                                         else _rows(lattice)),
            "parent_hash": self.content_hash})

    def to_record(self) -> StructureRecord:
        """The structure record the editor opens and the file writers read, with the fixed
        atoms as the group `fixed`."""
        return StructureRecord(
            name=self.name, elements=self.elements,
            coordinates_angstrom=self.coordinates_angstrom, charge=self.charge,
            multiplicity=self.multiplicity, parent_hash=self.parent_hash,
            groups={"fixed": self.fixed_atoms} if self.fixed_atoms else None,
            lattice=self.lattice_vectors_angstrom, pbc=self.periodic)

    @classmethod
    def from_record(cls, record: StructureRecord, *, name: str | None = None,
                    origin: StructureOrigin | None = None) -> "PeriodicStructure":
        """The periodic structure of a record with a lattice. Its group `fixed` becomes the
        fixed atoms."""
        if record.lattice is None:
            raise ValueError("a periodic job needs a structure with a lattice")
        fixed = record.annotations().group("fixed") or ()
        return cls(name=name or record.name, lattice_vectors_angstrom=record.lattice,
                   periodic=record.periodic, elements=record.elements,
                   coordinates_angstrom=record.coordinates_angstrom, charge=record.charge,
                   multiplicity=record.multiplicity, fixed_atoms=fixed, origin=origin,
                   parent_hash=record.parent_hash)


def _rows(values) -> tuple[Coordinate, ...]:
    return tuple(tuple(float(x) for x in row) for row in values)


def kmesh_for(structure: PeriodicStructure, density_angstrom: float,
              cap: int = KMESH_CAP) -> tuple[tuple[int, int, int], bool]:
    """The Γ-centred k-mesh of a density in Å: ceil(density / |a_i|) points along each periodic
    direction, at least 1 and at most `cap`, and 1 along a slab's vacuum. The flag says whether
    the cap lowered it."""
    p = structure.lattice_parameters()
    wanted = [max(1, math.ceil(density_angstrom / length - 1e-9)) if along else 1
              for length, along in zip((p.a_angstrom, p.b_angstrom, p.c_angstrom),
                                       structure.periodic, strict=True)]
    return tuple(min(n, cap) for n in wanted), any(n > cap for n in wanted)
