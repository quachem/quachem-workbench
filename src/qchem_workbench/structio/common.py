"""What every reader returns, and the structure builder they share."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from ..core.annotations import Annotations, Residue
from ..core.protein import template_formal_charge
from ..editor.errors import FileError
from ..editor.structure import Bond, Structure, Vec3, check_atom_limit, perceive_bonds
from .templates import double_bonds


@dataclass
class ReadResult:
    """The structures of a file, and notes on what the reader left out or changed, such as
    alternate locations or later models."""

    structures: list[Structure]
    notes: list[str] = field(default_factory=list)
    # For each structure, the QM/MM protein system it was read from (core/protein.py), if any.
    systems: list = field(default_factory=list)


def plural(n: int, word: str, words: str | None = None) -> str:
    return f"{n} {word if n == 1 else (words or word + 's')}"


def template_bonds(bonds: Sequence[Bond], atom_names: Sequence[str],
                   residue_index: Sequence[int], residues: Sequence[Residue]) -> tuple[Bond, ...]:
    """The bonds with the double bonds of standard residues set from their templates
    (structio/templates.py). Bonds between residues stay single."""
    doubles: set[tuple[int, int]] = set()
    by_residue: dict[int, dict[str, int]] = {}
    for i, r in enumerate(residue_index):
        by_residue.setdefault(r, {}).setdefault(atom_names[i], i)
    for r, names in by_residue.items():
        for x, y in double_bonds(residues[r].name):
            if x in names and y in names:
                a, b = sorted((names[x], names[y]))
                doubles.add((a, b))
    return tuple(Bond(b.a, b.b, 2.0) if (b.a, b.b) in doubles else b for b in bonds)


def residue_charge(atom_names: Sequence[str], residue_index: Sequence[int],
                   residues: Sequence[Residue]) -> int:
    """The total of the template formal charges (core/protein.py, template_formal_charge), as a
    QM/MM system counts them, with each residue that carries its own formal charge counted by
    it."""
    members: dict[int, list[int]] = {}
    for i, r in enumerate(residue_index):
        members.setdefault(r, []).append(i)
    total = 0
    for r, atoms in members.items():
        if residues[r].formal_charge is not None:
            # A residue that carries its own charge, such as a ligand added from SMILES.
            total += residues[r].formal_charge
            continue
        names = frozenset(atom_names[i] for i in atoms)
        total += sum(template_formal_charge(residues[r].name, atom_names[i], names)
                     for i in atoms)
    return total


def build(elements: Sequence[str], coordinates: Sequence[Vec3], *, name: str | None,
          atom_names: Sequence[str] | None = None, residue_index: Sequence[int] | None = None,
          residues: Sequence[Residue] | None = None, b_factors: Sequence[float] | None = None,
          groups: dict[str, Sequence[int]] | None = None, lattice=None, pbc=None,
          charge: int | None = None) -> Structure:
    """A structure with bonds perceived from the distances (across cell faces when there is a
    lattice) and, for residues, double bonds from the standard templates and the charge from
    the template formal charges."""
    check_atom_limit(len(elements))
    if not elements:
        raise FileError("the file holds no atoms")
    bonds = perceive_bonds(elements, coordinates, lattice=lattice, pbc=pbc)
    if residues is not None and residue_index is not None and atom_names is not None:
        bonds = template_bonds(bonds, atom_names, residue_index, residues)
        if charge is None:
            charge = residue_charge(atom_names, residue_index, residues)
    annotations = Annotations(
        atom_names=None if atom_names is None else tuple(atom_names),
        residue_index=None if residue_index is None else tuple(residue_index),
        residues=None if residues is None else tuple(residues),
        b_factors=None if b_factors is None else tuple(float(b) for b in b_factors),
        groups=tuple(sorted(((g, tuple(sorted(set(a)))) for g, a in (groups or {}).items()),
                            key=lambda g: g[0].lower())))
    return Structure(elements=tuple(elements), coordinates=tuple(coordinates), bonds=bonds,
                     name=name, charge=charge or 0, annotations=annotations, lattice=lattice,
                     pbc=pbc)
