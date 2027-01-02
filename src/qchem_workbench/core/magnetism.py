"""The starting moments of a magnetic crystal: the [magnetism] table of a job file, the checks of
its moments against the electrons of the cell, the magnetic orders of a comparison, and the
comparison of a finished SCF with the pattern it started from
(docs/superpowers/specs/2027-01-01-magnetic-crystals-design.md).

Every moment is in Bohr magnetons, collinear, and positive for spin up.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .elements import normalise_symbol
from .errors import InputError
from .gth import valence_charges

NON_MAGNETIC = "non-magnetic"
FERROMAGNETIC = "ferromagnetic"
MAX_PATTERNS = 20
# Provisional: an atom whose moment is smaller than this has none.
NO_MOMENT = 0.1
_SAME = 1e-6

Order = Literal["non-magnetic", "ferromagnetic", "antiferromagnetic", "ferrimagnetic"]


class MagneticPattern(BaseModel):
    """A [[magnetism.pattern]] table: one order of a comparison."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    atom_moments: tuple[float, ...] = Field(min_length=1)


class MagnetismRequest(BaseModel):
    """The [magnetism] table of a job file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # The starting moment of every atom of an element, or one value for each atom.
    moments: dict[str, float] | None = None
    atom_moments: tuple[float, ...] | None = None
    # One job for the non-magnetic order, one for the ferromagnetic order and one per pattern.
    compare_orders: bool = False
    pattern: tuple[MagneticPattern, ...] = Field(default=(), max_length=MAX_PATTERNS)

    @model_validator(mode="after")
    def _consistent(self) -> "MagnetismRequest":
        if (self.moments is None) == (self.atom_moments is None):
            raise ValueError("give the starting moments as moments (by element) or as "
                             "atom_moments (one value for each atom), and not both")
        if self.pattern and not self.compare_orders:
            raise ValueError("a [[magnetism.pattern]] is one order of a comparison, so it needs "
                             "compare_orders = true")
        names = [p.name.strip().lower() for p in self.pattern]
        for name in (NON_MAGNETIC, FERROMAGNETIC):
            if name in names:
                raise ValueError(f"the comparison makes the {name} order itself; give the "
                                 "pattern another name")
        if len(set(names)) != len(names):
            raise ValueError("two patterns have the same name")
        return self


class StartingMoments(BaseModel):
    """The moment that each atom of a job starts with."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    atom_moments: tuple[float, ...] = Field(min_length=1, description=(
        "The starting moment of each atom in Bohr magnetons, positive for spin up."))
    order: str | None = Field(default=None, description=(
        "The job's order in a comparison of magnetic orders; null outside one."))

    @property
    def total(self) -> float:
        return sum(self.atom_moments) + 0.0

    @property
    def magnetic(self) -> bool:
        return any(self.atom_moments)


def given_moments(request: MagnetismRequest, elements: Sequence[str]) -> tuple[float, ...]:
    """The starting moment of each atom. Raises InputError for moments that do not fit the
    atoms."""
    if request.atom_moments is not None:
        moments = request.atom_moments
    else:
        by_element = {normalise_symbol(e): m for e, m in request.moments.items()}
        absent = sorted(set(by_element) - set(elements))
        if absent:
            raise InputError(f"moments names {', '.join(absent)}, which the crystal does not "
                             "hold")
        moments = tuple(by_element.get(e, 0.0) for e in elements)
    check_moments(moments, elements)
    if not any(moments):
        raise InputError("every starting moment is zero; leave out the [magnetism] table for a "
                         "calculation without magnetism")
    return tuple(float(m) for m in moments)


def check_moments(moments: Sequence[float], elements: Sequence[str]) -> None:
    """Raises InputError unless every atom has one moment that its electrons can have."""
    if len(moments) != len(elements):
        raise InputError(f"atom_moments has {len(moments)} values, and the cell has "
                         f"{len(elements)} atoms; give one value for each atom")
    charges = valence_charges()
    for i, (element, moment) in enumerate(zip(elements, moments, strict=True)):
        # The comparison is false for a value that is not a number.
        if not abs(moment) <= charges[element]:
            raise InputError(f"atom {i + 1} ({element}) cannot start with a moment of "
                             f"{moment:g} Bohr magnetons, because it has {charges[element]} "
                             "electrons in the pseudopotential")


def valence_electrons(elements: Sequence[str]) -> int:
    """The electrons of a neutral cell outside the pseudopotentials."""
    charges = valence_charges()
    return sum(charges[e] * n for e, n in Counter(elements).items())


def electrons_problem(electrons: int, magnetism: StartingMoments | None, smeared: bool,
                      functions: int) -> str | None:
    """Why the cell cannot hold its electrons with these starting moments, or None. functions:
    the basis functions of the cell, the most electrons one spin can have at a k-point."""
    odd = electrons % 2 == 1
    if magnetism is None:
        return ("the cell has an odd number of electrons, and a job without magnetism pairs them "
                "all; a supercell with twice the atoms has an even number, and a [magnetism] table "
                "lets one electron stay unpaired") if odd else None
    total = magnetism.total
    if not smeared:
        if not magnetism.magnetic and odd:
            return ("the non-magnetic order pairs all electrons, and the cell has an odd number; "
                    "set smearing = true in the [periodic] table")
        whole = round(total)
        if abs(total - whole) > _SAME or (electrons + whole) % 2:
            return (f"the starting moments add up to {total:g} Bohr magnetons, and without "
                    "smearing the total moment keeps that value, so it must be "
                    f"{'an odd' if odd else 'an even'} whole number in this cell of {electrons} "
                    "electrons. Change the moments, or set smearing = true in the [periodic] "
                    "table to leave the total free")
    if electrons + total < 1:
        # The engines' occupations need an electron of spin up (get_occ in pyscf/pbc/scf/kuhf.py).
        return ("the starting moments point every electron down; give them the opposite sign, "
                "which is the same crystal with the same energy")
    if (electrons + abs(total)) / 2 > functions:
        return (f"the starting moments put {(electrons + abs(total)) / 2:g} electrons in one "
                f"spin, and the basis set has {functions} functions in this cell")
    return None


def same_order(a: Sequence[float], b: Sequence[float]) -> bool:
    """True when two patterns are the same or one is the other with every moment reversed, which
    has the same energy."""
    return any(all(abs(x - sign * y) <= _SAME for x, y in zip(a, b, strict=True))
               for sign in (1, -1))


def orders_to_compare(request: MagnetismRequest,
                      elements: Sequence[str]) -> tuple[StartingMoments, ...]:
    """The orders of a comparison: non-magnetic, ferromagnetic with the sizes of the starting
    moments, and each pattern. Raises InputError when a pattern does not fit the atoms or repeats
    another order."""
    given = given_moments(request, elements)
    found = [StartingMoments(atom_moments=(0.0,) * len(given), order=NON_MAGNETIC),
             StartingMoments(atom_moments=tuple(abs(m) for m in given), order=FERROMAGNETIC)]
    for pattern in request.pattern:
        try:
            check_moments(pattern.atom_moments, elements)
        except InputError as exc:
            raise InputError(f"the pattern {pattern.name}: {exc}") from exc
        twin = next((o.order for o in found
                     if same_order(o.atom_moments, pattern.atom_moments)), None)
        if twin is not None:
            raise InputError(f"the pattern {pattern.name} is the same order as {twin}")
        found.append(StartingMoments(
            atom_moments=tuple(float(m) for m in pattern.atom_moments), order=pattern.name))
    if not any(same_order(o.atom_moments, given) for o in found):
        raise InputError("the starting moments have both signs, and the comparison would compute "
                         "only their sizes, as the ferromagnetic order; add them as a "
                         "[[magnetism.pattern]] too")
    return tuple(found)


def symmetry_labels(numbers: Sequence[int],
                    *moments: Sequence[float] | None) -> list[int]:
    """A whole number for each atom that is equal for atoms of one element with the same moments,
    which spglib and ASE take in place of atomic numbers. Without moments they are the atomic
    numbers."""
    given = [m for m in moments if m is not None]
    if not given:
        return list(numbers)
    kinds: dict[tuple, int] = {}
    return [kinds.setdefault((int(z), *(round(float(x), 6) + 0.0 for x in own)), len(kinds) + 1)
            for z, *own in zip(numbers, *given, strict=True)]


@dataclass(frozen=True)
class MomentChanges:
    """The atoms (counted from 0) whose final moment does not follow their starting one."""

    lost: tuple[int, ...] = ()
    reversed: tuple[int, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.lost or self.reversed)


def moment_changes(start: Sequence[float], final: Sequence[float]) -> MomentChanges:
    """The atoms that started with a moment and lost it, or that now point the other way. A
    crystal whose moments all reversed together has kept its order."""
    sign = 1 if sum(a * b for a, b in zip(start, final, strict=True)) >= 0 else -1
    lost, turned = [], []
    for i, (a, b) in enumerate(zip(start, final, strict=True)):
        if abs(a) < NO_MOMENT:
            continue
        if abs(b) < NO_MOMENT:
            lost.append(i)
        elif a * b * sign < 0:
            turned.append(i)
    return MomentChanges(tuple(lost), tuple(turned))


def _atoms(indices: Sequence[int], elements: Sequence[str]) -> str:
    names = [f"{i + 1} ({elements[i]})" for i in indices]
    shown = ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
    return f"atom{'' if len(names) == 1 else 's'} {shown}"


def moment_warning(start: Sequence[float], final: Sequence[float],
                   elements: Sequence[str]) -> str | None:
    """The warning for a calculation that ended in another pattern than it started from."""
    changes = moment_changes(start, final)
    if not changes:
        return None
    parts = []
    if changes.lost:
        parts.append(f"{_atoms(changes.lost, elements)} lost "
                     f"{'its moment' if len(changes.lost) == 1 else 'their moments'}")
    if changes.reversed:
        parts.append(f"{_atoms(changes.reversed, elements)} reversed "
                     f"{'its moment' if len(changes.reversed) == 1 else 'their moments'}")
    return ("The calculation ended in another magnetic pattern than it started from: "
            + ", and ".join(parts) + ". The energy belongs to the pattern it ended in.")


def order_of(moments: Sequence[float]) -> Order:
    """What kind of order these moments have. Moments smaller than NO_MOMENT count as zero, and
    moments of both signs are antiferromagnetic when they add up to less than that per atom with
    a moment."""
    present = [m for m in moments if abs(m) >= NO_MOMENT]
    if not present:
        return "non-magnetic"
    if all(m > 0 for m in present) or all(m < 0 for m in present):
        return "ferromagnetic"
    return ("antiferromagnetic" if abs(sum(present)) < NO_MOMENT * len(present)
            else "ferrimagnetic")
