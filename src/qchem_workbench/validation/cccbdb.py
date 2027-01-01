"""Experimental geometries, dipole moments, entropies and IR intensities from NIST CCCBDB.

Source: NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference
Database 101 (https://cccbdb.nist.gov/, DOI 10.18434/T47C7Z). The suite reads one molecule's
experimental-geometry page and experimental-properties page at run time and keeps the pages in
its local cache; it never redistributes them.

Every parser takes a ``source`` name, which its error messages put before the table row so that
a bad row can be found in the page it came from.
"""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

from ..core.elements import ELEMENTS, normalise_symbol
from .htmltables import read_tables

GEOMETRY_URL = "https://cccbdb.nist.gov/expgeom2x.asp?casno={casno}&charge=0"
PROPERTIES_URL = "https://cccbdb.nist.gov/exp2x.asp?casno={casno}&charge=0"
_RELEASE = re.compile(r"Release\s+(\d+)\s*\(([^)]*)\)")
_KINDS = {"r": ("distance", 2), "a": ("angle", 3), "d": ("dihedral", 4)}


@dataclass(frozen=True)
class InternalCoordinate:
    label: str  # CCCBDB's description, for example "rOH" or "aHOH"
    kind: Literal["distance", "angle", "dihedral"]
    value: float  # angstrom for a distance, degrees for an angle or dihedral
    atoms: tuple[int, ...]  # 1-based indices into the page's Cartesian coordinates
    reference: str
    comment: str


@dataclass(frozen=True)
class ExperimentalGeometry:
    release: str
    elements: tuple[str, ...]  # empty when the page gives no Cartesian coordinates
    coordinates_angstrom: tuple[tuple[float, float, float], ...]
    internal_coordinates: tuple[InternalCoordinate, ...]


@dataclass(frozen=True)
class ExperimentalDipole:
    release: str
    total_debye: float
    reference: str
    comment: str


@dataclass(frozen=True)
class ExperimentalEntropy:
    """The ideal-gas standard entropy at 298.15 K and 1 bar."""

    release: str
    joule_per_mol_kelvin: float
    reference: str


@dataclass(frozen=True)
class ExperimentalBand:
    """A fundamental of the page's vibration table, with its IR intensity when it has one."""

    symmetry: str
    cm1: float
    intensity_km_per_mol: float | None
    reference: str

    @property
    def degeneracy(self) -> int:
        """2 for E, Π and Δ species, 3 for T and F species, otherwise 1."""
        return {"E": 2, "Π": 2, "Δ": 2, "T": 3, "F": 3}.get(self.symmetry[:1], 1)

    @property
    def ir_forbidden(self) -> bool:
        """Whether the label alone says the band has no IR intensity: a g species of a molecule
        with an inversion centre, or Au of D2h (ethylene, the only such molecule here)."""
        return self.symmetry.endswith("g") or self.symmetry == "Au"


def _release(html: str, source: str) -> str:
    match = _RELEASE.search(html)
    if match is None:
        raise ValueError(f"{source}: the page names no CCCBDB release")
    return f"Release {match.group(1)} ({match.group(2)})"


def _number[N: (int, float)](text: str, convert: Callable[[str], N], source: str,
                            table_row: int, column: str) -> N:
    try:
        return convert(text)
    except ValueError:
        raise ValueError(f"{source}, table row {table_row}: {column} {text!r} is not a number"
                         ) from None


def parse_geometry_page(html: str,
                        source: str = "the CCCBDB geometry page") -> ExperimentalGeometry:
    elements: list[str] = []
    coordinates: list[tuple[float, float, float]] = []
    internal: list[InternalCoordinate] = []
    for table in read_tables(html):
        if not table.rows:
            continue
        head = table.rows[0]
        if head[:4] == ["Atom", "x (Å)", "y (Å)", "z (Å)"]:
            for number, row in enumerate(table.rows[1:], start=2):
                if len(row) < 4:
                    raise ValueError(f"{source}, table row {number}: expected an atom and three "
                                     f"coordinates but found {len(row)} cells")
                symbol = re.sub(r"\d+$", "", row[0]).strip()
                if not symbol.isalpha():
                    raise ValueError(f"{source}, table row {number}: {row[0]!r} is not an atom "
                                     "label")
                element = normalise_symbol(symbol)
                if element not in ELEMENTS:
                    raise ValueError(f"{source}, table row {number}: element {element!r} is not "
                                     "known")
                elements.append(element)
                x, y, z = (_number(v, float, source, number, "coordinate") for v in row[1:4])
                coordinates.append((x, y, z))
        elif "Description" in head and "Connectivity" in head:
            for number, row in enumerate(table.rows[2:], start=3):
                label = row[0] if row else ""
                if not label or label[0].lower() not in _KINDS:
                    raise ValueError(f"{source}, table row {number}: label {label!r} does not "
                                     "start with r, a or d")
                kind, count = _KINDS[label[0].lower()]
                if len(row) < 8:
                    raise ValueError(f"{source}, table row {number}: expected 8 cells for "
                                     f"{label!r} but found {len(row)}")
                value = _number(row[1], float, source, number, "value")
                atoms = tuple(_number(a, int, source, number, "atom index")
                              for a in row[2:2 + count])
                internal.append(InternalCoordinate(label, kind, value, atoms, row[6], row[7]))
    return ExperimentalGeometry(_release(html, source), tuple(elements), tuple(coordinates),
                                tuple(internal))


def parse_properties_page(html: str,
                          source: str = "the CCCBDB properties page") -> ExperimentalDipole | None:
    """The dipole of the ground state's first configuration, or None when the page has none."""
    for table in read_tables(html):
        if not any("Dipole (Debye)" in cell for row in table.rows for cell in row):
            continue
        for number, row in enumerate(table.rows, start=1):
            if len(row) >= 11 and row[0] == "1" and row[1] == "1" and row[8]:
                total = _number(row[8], float, source, number, "total dipole")
                return ExperimentalDipole(_release(html, source), total, row[9], row[10])
    return None


def parse_entropy(html: str, source: str = "the CCCBDB properties page"
                  ) -> ExperimentalEntropy | None:
    """The entropy at 298.15 K, or None when the page has none."""
    for table in read_tables(html):
        for number, row in enumerate(table.rows, start=1):
            if row and row[0] == "Entropy (298.15K)" and len(row) >= 5 and row[1]:
                if row[3] != "J K-1 mol-1":
                    raise ValueError(f"{source}, table row {number}: the entropy's unit is "
                                     f"{row[3]!r}")
                value = _number(row[1], float, source, number, "entropy")
                return ExperimentalEntropy(_release(html, source), value, row[4])
    return None


def parse_bands(html: str, source: str = "the CCCBDB properties page"
                ) -> tuple[ExperimentalBand, ...]:
    """Every fundamental of the vibration table, with the IR intensities it lists."""
    for table in read_tables(html):
        if not (table.title or "").startswith("Vibrational symmetries"):
            continue
        return tuple(ExperimentalBand(
            row[1], _number(row[2], float, source, number, "fundamental"),
            _number(row[5], float, source, number, "intensity") if row[5] else None, row[7])
            for number, row in enumerate(table.rows[2:], start=3) if len(row) >= 8 and row[2])
    return ()


def record_checksum(record: ExperimentalGeometry | ExperimentalDipole | ExperimentalEntropy
                    | tuple[ExperimentalBand, ...] | None) -> str:
    """The SHA-256 of a parsed record. CCCBDB pages carry per-request scripts, so the suite
    checksums what it reads from a page and not the page's bytes."""
    plain = ([asdict(r) for r in record] if isinstance(record, tuple)
             else None if record is None else asdict(record))
    payload = json.dumps(plain, sort_keys=True,
                         ensure_ascii=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode()).hexdigest()


def structure_type(comment: str) -> str:
    """Classify a CCCBDB geometry comment as the kind of structure the value belongs to.

    Parentheses and underscores are dropped first, so ``r(e)``, ``r_e`` and ``re`` all read as
    ``re``."""
    words = set(re.findall(r"[a-z0-9]+", re.sub(r"[()_]", "", comment.lower())))
    if words & {"re", "equilibrium"}:
        return "equilibrium"
    if words & {"r0", "rz", "rg", "ra", "ralpha"}:
        return "vibrationally averaged"
    if "rs" in words:
        return "substitution"
    if "rm" in words:
        return "mass-dependent"
    return "not stated"
