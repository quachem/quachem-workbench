"""What a structure carries besides its atoms (structure record version 2): an atom name, a
residue and a B-factor for each atom, and named atom groups
(docs/superpowers/specs/2026-12-08-editors-for-rd-design.md, "The structure record, version 2").

None of these is part of the content hash. Annotations is immutable; every edit that removes,
adds or reorders atoms makes a new one through removed(), appended() or reordered(), so the
names, residues and groups stay aligned with the atoms.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Secondary = Literal["helix", "strand", "none"]
# A group's name: a letter, then up to 31 letters, digits or underscores.
GROUP_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}$")
MAX_GROUPS = 256
# The residue a new atom joins when it bonds to no atom of a residue: PDB's name for an unknown
# ligand.
UNKNOWN_RESIDUE = "UNL"


class Residue(BaseModel):
    """A residue as a PDB or mmCIF file names it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chain: str = Field(default="A", max_length=4)
    name: str = Field(min_length=1, max_length=8)
    number: int = Field(ge=-99_999, le=999_999)
    insertion: str = Field(default="", max_length=1)
    hetero: bool = False
    secondary: Secondary = "none"
    # The total formal charge of a residue that no template describes, such as a ligand added
    # from SMILES; None leaves the charge to the templates (core/protein.py).
    formal_charge: int | None = Field(default=None, ge=-20, le=20)

    def label(self) -> str:
        return f"{self.name} {self.chain}{self.number}{self.insertion}"


@dataclass(frozen=True)
class Annotations:
    """Per-atom names, residues and B-factors, each None when the structure has none, and the
    named groups as (name, sorted 0-based atoms) pairs in name order."""

    atom_names: tuple[str, ...] | None = None
    residue_index: tuple[int, ...] | None = None
    residues: tuple[Residue, ...] | None = None
    b_factors: tuple[float, ...] | None = None
    groups: tuple[tuple[str, tuple[int, ...]], ...] = field(default=())

    @property
    def empty(self) -> bool:
        return (self.atom_names is None and self.residues is None and self.b_factors is None
                and not self.groups)

    @property
    def has_residues(self) -> bool:
        return self.residues is not None and self.residue_index is not None

    def group(self, name: str) -> tuple[int, ...] | None:
        lowered = name.lower()
        return next((atoms for n, atoms in self.groups if n.lower() == lowered), None)

    def group_map(self) -> dict[str, tuple[int, ...]]:
        return dict(self.groups)

    def with_group(self, name: str, atoms: Iterable[int] | None) -> "Annotations":
        """The annotations with a group set to these atoms, or removed when atoms is None."""
        kept = [(n, a) for n, a in self.groups if n.lower() != name.lower()]
        if atoms is not None:
            kept.append((name, tuple(sorted(set(atoms)))))
        return Annotations(self.atom_names, self.residue_index, self.residues, self.b_factors,
                           tuple(sorted(kept, key=lambda g: g[0].lower())))

    def removed(self, indices: Iterable[int], count: int) -> "Annotations":
        """The annotations after removing these atoms from a structure of `count` atoms: their
        names, residue entries and B-factors are dropped, groups lose them and renumber the
        rest, and residues left without atoms are dropped."""
        gone = set(indices)
        new_index: dict[int, int] = {}
        for i in range(count):
            if i not in gone:
                new_index[i] = len(new_index)
        keep = [i for i in range(count) if i not in gone]
        names = None if self.atom_names is None else tuple(self.atom_names[i] for i in keep)
        b = None if self.b_factors is None else tuple(self.b_factors[i] for i in keep)
        residues, residue_index = self.residues, self.residue_index
        if residues is not None and residue_index is not None:
            used = sorted({residue_index[i] for i in keep})
            renumber = {old: new for new, old in enumerate(used)}
            residues = tuple(residues[old] for old in used)
            residue_index = tuple(renumber[residue_index[i]] for i in keep)
        groups = tuple((n, tuple(new_index[i] for i in atoms if i in new_index))
                       for n, atoms in self.groups)
        return Annotations(names, residue_index, residues, b, groups)

    def reordered(self, order: Sequence[int]) -> "Annotations":
        """The annotations for atoms rearranged so new atom k is old atom order[k]; every old
        atom appears once."""
        position = {old: new for new, old in enumerate(order)}
        names = None if self.atom_names is None else tuple(self.atom_names[i] for i in order)
        b = None if self.b_factors is None else tuple(self.b_factors[i] for i in order)
        residue_index = (None if self.residue_index is None
                         else tuple(self.residue_index[i] for i in order))
        groups = tuple((n, tuple(sorted(position[i] for i in atoms))) for n, atoms in self.groups)
        return Annotations(names, residue_index, self.residues, b, groups)

    def appended(self, elements: Sequence[str], bonded_to: Sequence[int | None]) -> "Annotations":
        """The annotations after appending atoms of these elements, each bonded to an existing
        atom or to an earlier new atom (an index in the grown structure), or to none. A new atom
        joins the residue of the atom it bonds to, or a new residue UNL when it bonds to none,
        and takes a name of its element and the first number free in that residue. Its B-factor
        is 0. Groups do not change."""
        start = self._count()
        if start is None:
            return self
        names = list(self.atom_names) if self.atom_names is not None else None
        b = list(self.b_factors) if self.b_factors is not None else None
        residues = list(self.residues) if self.residues is not None else None
        index = list(self.residue_index) if self.residue_index is not None else None
        taken: dict[int, set[str]] = {}
        if names is not None and index is not None:
            for i, r in enumerate(index):
                taken.setdefault(r, set()).add(names[i])
        new_residue: int | None = None
        for k, (element, partner) in enumerate(zip(elements, bonded_to, strict=True)):
            i = start + k
            residue = None
            if index is not None and residues is not None:
                if partner is not None and 0 <= partner < i:
                    residue = index[partner]
                else:
                    if new_residue is None:
                        last = residues[-1] if residues else None
                        number = max((r.number for r in residues), default=0) + 1
                        residues.append(Residue(chain=last.chain if last else "A",
                                                name=UNKNOWN_RESIDUE, number=number,
                                                hetero=True))
                        new_residue = len(residues) - 1
                    residue = new_residue
                index.append(residue)
            if names is not None:
                used = taken.setdefault(residue if residue is not None else -1, set())
                n = 1
                while f"{element}{n}" in used:
                    n += 1
                names.append(f"{element}{n}")
                used.add(f"{element}{n}")
            if b is not None:
                b.append(0.0)
        return Annotations(None if names is None else tuple(names),
                           None if index is None else tuple(index),
                           None if residues is None else tuple(residues),
                           None if b is None else tuple(b), self.groups)

    def _count(self) -> int | None:
        for values in (self.atom_names, self.residue_index, self.b_factors):
            if values is not None:
                return len(values)
        return None

    def problem(self, count: int) -> str | None:
        """The first reason these annotations do not fit a structure of `count` atoms, or None."""
        for label, values in (("atom_names", self.atom_names),
                              ("residue_index", self.residue_index),
                              ("b_factors", self.b_factors)):
            if values is not None and len(values) != count:
                return f"{label} has {len(values)} entries for {count} atoms"
        if (self.residues is None) != (self.residue_index is None):
            return "residues and residue_index come together"
        if self.residues is not None and self.residue_index is not None:
            for i, r in enumerate(self.residue_index):
                if not 0 <= r < len(self.residues):
                    return (f"residue_index[{i}] is {r}, outside 0 to "
                            f"{len(self.residues) - 1}")
        if len(self.groups) > MAX_GROUPS:
            return f"a structure has at most {MAX_GROUPS} groups"
        seen: set[str] = set()
        for name, atoms in self.groups:
            if not GROUP_NAME.match(name):
                return (f'"{name}" is not a group name: start with a letter, then use up to 31 '
                        "letters, digits or underscores")
            if name.lower() in seen:
                return f"the group {name} is named twice"
            seen.add(name.lower())
            for a in atoms:
                if not 0 <= a < count:
                    return f"group {name} names atom {a}, outside 0 to {count - 1}"
        return None


def groups_from(mapping: Mapping[str, Iterable[int]] | None) -> tuple[tuple[str, tuple[int, ...]],
                                                                       ...]:
    if not mapping:
        return ()
    return tuple(sorted(((n, tuple(sorted(set(a)))) for n, a in mapping.items()),
                        key=lambda g: g[0].lower()))
