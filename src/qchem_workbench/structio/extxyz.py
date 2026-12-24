"""Extended XYZ files: XYZ with a comment line of key=value pairs. The reader takes the lattice
from Lattice="ax ay az bx by bz cx cy cz" and the periodic directions from pbc="T T F", and
expects the default Properties=species:S:1:pos:R:3 (other columns after the position are
ignored). The writer writes the same keys."""

import re
import shlex

from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from ..editor.errors import FileError
from ..editor.structure import Structure
from .common import ReadResult, build

_PAIR = re.compile(r'(\w+)=("[^"]*"|\S+)')


def _comment_keys(comment: str) -> dict[str, str]:
    return {k.lower(): v.strip('"') for k, v in _PAIR.findall(comment)}


def read_extxyz(text: str, name: str | None = None) -> ReadResult:
    lines = text.splitlines()
    structures = []
    k = 0
    while k < len(lines):
        if not lines[k].strip():
            k += 1
            continue
        try:
            count = int(lines[k].split()[0])
        except (ValueError, IndexError):
            raise FileError(f"line {k + 1} must give the atom count") from None
        if k + 1 + count >= len(lines) + 1:
            raise FileError(f"the frame at line {k + 1} lists {count} atoms but the file ends")
        keys = _comment_keys(lines[k + 1] if k + 1 < len(lines) else "")
        properties = keys.get("properties", "species:S:1:pos:R:3").lower()
        if not properties.startswith("species:s:1:pos:r:3"):
            raise FileError("the editor reads extended XYZ whose columns start with the "
                            "species and the position (Properties=species:S:1:pos:R:3)")
        lattice = None
        if "lattice" in keys:
            try:
                v = [float(x) for x in keys["lattice"].split()]
            except ValueError:
                v = []
            if len(v) != 9:
                raise FileError('Lattice="..." needs nine numbers')
            lattice = (tuple(v[0:3]), tuple(v[3:6]), tuple(v[6:9]))
        pbc = None
        if lattice is not None:
            flags = shlex.split(keys.get("pbc", "T T T").replace(",", " "))
            if len(flags) != 3:
                raise FileError('pbc="..." needs three flags such as T T F')
            pbc = tuple(f.upper() in ("T", "TRUE", "1") for f in flags)
        elements, coordinates = [], []
        for n in range(count):
            parts = lines[k + 2 + n].split()
            symbol = normalise_symbol(parts[0])
            if symbol not in ATOMIC_NUMBER:
                raise FileError(f"{parts[0]} is not an element symbol")
            elements.append(symbol)
            try:
                coordinates.append(tuple(float(x) for x in parts[1:4]))
            except ValueError:
                raise FileError(f"atom {n + 1} needs three coordinates") from None
        structures.append(build(elements, coordinates, name=name, lattice=lattice, pbc=pbc))
        k += 2 + count
    if not structures:
        raise FileError("the file holds no structure")
    return ReadResult(structures)


def write_extxyz(s: Structure) -> str:
    keys = ['Properties=species:S:1:pos:R:3']
    if s.lattice is not None:
        keys.insert(0, 'Lattice="' + " ".join(f"{x:.16g}" for row in s.lattice for x in row)
                    + '"')
        keys.append('pbc="' + " ".join("T" if p else "F" for p in s.pbc) + '"')
    lines = [str(len(s.elements)), " ".join(keys)]
    for symbol, (x, y, z) in zip(s.elements, s.coordinates, strict=True):
        lines.append(f"{symbol} {x:.16g} {y:.16g} {z:.16g}")
    return "\n".join(lines) + "\n"
