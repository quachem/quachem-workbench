"""The comparison of a crystal's magnetic orders from the jobs of a set, one for each order
(docs/superpowers/specs/2027-01-01-magnetic-crystals-design.md). core/magnetism.py makes the
orders, and core/periodic_sets.py checks that the jobs share their settings.

The job runner does not import this module, so a change here leaves the engine image valid."""

import csv
import io
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from .magnetism import NO_MOMENT, order_of
from .periodic_result import PeriodicResult
from .units import HARTREE_TO_EV

HARTREE_TO_MEV = HARTREE_TO_EV * 1000
SCOPE_NOTE = ("The lowest energy is the lowest of these orders. An order outside the set, such as "
              "one that needs a larger cell, may be lower.")
MOMENTS_NOTE = ("An atom's moment is its Mulliken spin population, which depends on the basis "
                "set. Moments are in Bohr magnetons.")


class MagneticOrderRow(BaseModel):
    """One finished order."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="The job's name.")
    order: str = Field(description="The order the job started from.")
    ended_as: str = Field(description=(
        "The order of the final moments: the name of an order of the set, or the kind of order "
        "when they match none of them."))
    changed: bool = Field(description=(
        "True when the job ended in another order than it started from. Its energy then belongs "
        "to the order it ended in."))
    energy_hartree: float = Field(description="The energy of the cell.")
    relative_mev_per_formula_unit: float
    total_moment: float = Field(description="The moment of the cell.")
    starting_moments: tuple[float, ...]
    atom_moments: tuple[float, ...]


class MagneticOrders(BaseModel):
    """The energies of a crystal's magnetic orders, lowest first."""

    model_config = ConfigDict(frozen=True)

    formula: str
    formula_units: int
    elements: tuple[str, ...]
    planned: int = Field(description="How many orders the set has.")
    rows: tuple[MagneticOrderRow, ...]
    warnings: tuple[str, ...] = ()
    notes: tuple[str, ...]


def _signs(moments: Sequence[float], sites: Sequence[int]) -> tuple[int, ...]:
    """The direction of the moment on each site, 0 for none, with the first one up. Reversing
    every moment gives the same order."""
    signs = [0 if abs(moments[i]) < NO_MOMENT else 1 if moments[i] > 0 else -1 for i in sites]
    first = next((s for s in signs if s), 1)
    return tuple(s * first for s in signs)


def ended_as(order: str, moments: Sequence[float], orders: dict[str, Sequence[float]]) -> str:
    """The order of the final moments of a job that started from `order`. orders: the starting
    moments of every order of the set, by name. Only atoms with a starting moment in one of the
    orders count, because their neighbours always gain a small moment."""
    sites = [i for i in range(len(moments)) if any(abs(m[i]) >= NO_MOMENT
                                                   for m in orders.values())]
    final = _signs(moments, sites)
    for name in (order, *orders):
        if _signs(orders[name], sites) == final:
            return name
    return order_of([moments[i] for i in sites])


def magnetic_orders(done: Sequence[tuple[str, PeriodicResult]],
                    orders: dict[str, Sequence[float]]) -> MagneticOrders:
    """The table of finished orders that share their settings, given as (job name, result).
    orders: the starting moments of every order of the set, finished or not, by name."""
    structure = done[0][1].final_structure
    units = structure.formula_units
    lowest = min(r.energy_hartree for _, r in done)
    rows = []
    for name, result in done:
        found = result.magnetism
        ended = ended_as(found.order, found.atom_moments, orders)
        rows.append(MagneticOrderRow(
            name=name, order=found.order, ended_as=ended, changed=ended != found.order,
            energy_hartree=result.energy_hartree,
            relative_mev_per_formula_unit=(result.energy_hartree - lowest) * HARTREE_TO_MEV
            / units, total_moment=found.total_moment, starting_moments=found.starting_moments,
            atom_moments=found.atom_moments))
    rows.sort(key=lambda row: row.relative_mev_per_formula_unit)
    warnings = [f"The job that started as {row.order} ended as {row.ended_as}, so its energy is "
                f"not that of the {row.order} order." for row in rows if row.changed]
    if len({r.provenance.dropped_basis_functions for _, r in done}) > 1:
        warnings.append("The engine dropped different numbers of basis functions in different "
                        "orders, which can put a step between their energies.")
    notes = [SCOPE_NOTE, MOMENTS_NOTE]
    if done[0][1].magnetism.total_moment_rule == "fixed":
        notes.insert(0, "Without smearing each job kept the total moment it started with.")
    return MagneticOrders(formula=structure.reduced_formula, formula_units=units,
                          elements=structure.elements, planned=len(orders), rows=tuple(rows),
                          warnings=tuple(warnings), notes=tuple(notes))


def moments_text(elements: Sequence[str], moments: Sequence[float]) -> str:
    """The moments of the atoms that have one, such as "1 Ni +1.68, 2 Ni -1.68", or "none"."""
    found = [f"{i + 1} {e} {m:+.2f}" for i, (e, m) in enumerate(zip(elements, moments,
                                                                    strict=True))
             if abs(m) >= NO_MOMENT]
    return ", ".join(found) or "none"


def order_lines(found: MagneticOrders) -> list[str]:
    """The table as plain lines, for the command line and the files."""
    lines = [f"energy per formula unit of {found.formula}, relative to the lowest"]
    for row in found.rows:
        ended = f", ended as {row.ended_as}" if row.changed else ""
        lines.append(f"{row.order}{ended}: {row.relative_mev_per_formula_unit:.2f} meV, total "
                     f"moment {row.total_moment:.2f}; atom moments "
                     f"{moments_text(found.elements, row.atom_moments)}")
    return lines + list(found.notes)


def orders_csv(name: str, found: MagneticOrders, notes: Sequence[str]) -> str:
    """The notes and the warnings as comment lines, then one row per order."""
    out = io.StringIO()
    for line in (f"{name}: magnetic orders of {found.formula}", *notes, *found.notes,
                 *(f"warning: {w}" for w in found.warnings)):
        out.write("# " + line.replace("\n", " ") + "\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["job", "started_as", "ended_as", "energy_hartree",
                     "relative_mev_per_formula_unit", "total_moment",
                     *(f"moment_{i + 1}_{e}" for i, e in enumerate(found.elements))])
    for row in found.rows:
        writer.writerow([row.name, row.order, row.ended_as, f"{row.energy_hartree:.10f}",
                         f"{row.relative_mev_per_formula_unit:.6f}", f"{row.total_moment:.4f}",
                         *(f"{m:.4f}" for m in row.atom_moments)])
    return out.getvalue()
