"""VASP POSCAR and CONTCAR files, with the workbench's own reader and writer.

The reader takes VASP 5 files, whose sixth line names the species; a VASP 4 file without that
line is refused, because its elements are given only in a separate POTCAR. It reads the scale
factor (a negative one is the cell volume), direct or Cartesian coordinates, and selective
dynamics, whose atoms with every flag F become the `fixed` group. Velocities and predictor
lines after the coordinates are ignored.

The writer writes VASP 5 with the species in order of first appearance, the atoms sorted by
species as VASP requires, Cartesian coordinates turned into direct ones, and selective dynamics
when the structure has a `fixed` group.
"""


import numpy as np

from ..core.cell import as_matrix, to_cartesian, to_fractional
from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from ..editor.errors import FileError
from ..editor.structure import Structure
from .common import ReadResult, build


def _floats(line: str, count: int, what: str) -> list[float]:
    parts = line.split()
    try:
        values = [float(x) for x in parts[:count]]
    except ValueError:
        values = []
    if len(values) != count:
        raise FileError(f"{what} needs {count} numbers: {line.strip()!r}")
    return values


def read_poscar(text: str, name: str | None = None) -> ReadResult:
    lines = text.splitlines()
    if len(lines) < 8:
        raise FileError("a POSCAR file needs at least eight lines")
    comment = lines[0].strip()
    scale = _floats(lines[1], 1, "the scale factor line")[0]
    lattice = np.array([_floats(lines[k], 3, f"lattice vector {k - 1}") for k in (2, 3, 4)])
    species = lines[5].split()
    if not species or not all(s.isalpha() for s in species):
        raise FileError("line 6 must name the species (VASP 5); a VASP 4 file gives its elements "
                        "only in the POTCAR, so add the species line first")
    try:
        counts = [int(x) for x in lines[6].split()]
    except ValueError:
        raise FileError(f"line 7 must give the atom count of each species: "
                        f"{lines[6].strip()!r}") from None
    if len(counts) != len(species):
        raise FileError(f"line 6 names {len(species)} species but line 7 gives "
                        f"{len(counts)} counts")
    symbols = [normalise_symbol(s.split("_")[0].split("/")[0]) for s in species]
    for s in symbols:
        if s not in ATOMIC_NUMBER:
            raise FileError(f"{s} is not an element symbol")
    k = 7
    selective = lines[k].strip()[:1].lower() == "s"
    if selective:
        k += 1
    mode = lines[k].strip()[:1].lower()
    if mode not in ("d", "c", "k"):
        raise FileError(f"line {k + 1} must say Direct or Cartesian: {lines[k].strip()!r}")
    k += 1
    total = sum(counts)
    if len(lines) < k + total:
        raise FileError(f"the file lists {total} atoms but has {len(lines) - k} coordinate lines")
    if scale == 0:
        raise FileError("the scale factor must not be 0")
    factor = (abs(scale) / abs(np.linalg.det(lattice))) ** (1 / 3) if scale < 0 else scale
    lattice = lattice * factor
    rows, fixed = [], []
    for n in range(total):
        line = lines[k + n]
        rows.append(_floats(line, 3, f"atom {n + 1}"))
        if selective:
            flags = line.split()[3:6]
            if len(flags) != 3 or any(f.upper() not in ("T", "F") for f in flags):
                raise FileError(f"atom {n + 1} needs three T or F flags for selective dynamics")
            if all(f.upper() == "F" for f in flags):
                fixed.append(n)
    if mode == "d":
        coordinates = to_cartesian(rows, lattice)
    else:
        coordinates = np.array(rows) * factor
    elements = [s for s, c in zip(symbols, counts, strict=True) for _ in range(c)]
    cell = tuple(tuple(float(x) for x in row) for row in lattice)
    structure = build(elements, [tuple(float(x) for x in r) for r in coordinates],
                      name=name or comment or None, lattice=cell, pbc=(True, True, True),
                      groups={"fixed": fixed} if fixed else None)
    return ReadResult([structure])


def write_poscar(s: Structure) -> str:
    if s.lattice is None:
        raise FileError("a POSCAR file needs a lattice; set one with cell first")
    if not s.elements:
        raise FileError("the structure has no atoms")
    species = list(dict.fromkeys(s.elements))
    order = [i for sp in species for i in range(len(s.elements)) if s.elements[i] == sp]
    fractional = to_fractional(s.coordinates, s.lattice)
    fixed = set(s.groups.get("fixed", ()))
    lines = [(s.name or "structure").replace("\n", " "), "1.0"]
    for row in as_matrix(s.lattice):
        lines.append(" ".join(f"{x:22.16f}" for x in row))
    lines.append(" ".join(species))
    lines.append(" ".join(str(s.elements.count(sp)) for sp in species))
    if fixed:
        lines.append("Selective dynamics")
    lines.append("Direct")
    for i in order:
        text = " ".join(f"{x:22.16f}" for x in fractional[i])
        if fixed:
            text += " F F F" if i in fixed else " T T T"
        lines.append(text)
    return "\n".join(lines) + "\n"


def written_order(s: Structure) -> list[int]:
    """The atom order write_poscar uses: by species in order of first appearance."""
    species = list(dict.fromkeys(s.elements))
    return [i for sp in species for i in range(len(s.elements)) if s.elements[i] == sp]
