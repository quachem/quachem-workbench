"""Tiers A1 and B on metals: the closed-shell metal-organic reactions of MOR41.

Tier B reports each method's deviations from the DLPNO-CCSD(T)/CBS reference energies, for all
reactions and, as the paper's Table S13 does, for those with a 3d metal and those with a 4d or 5d
metal. Tier A1 compares the workbench's reaction energies with the paper's published values for
the same functional, basis set and structures (data/mor41.toml).

The published tables print one decimal, so the A1 tolerance is the 0.10 kcal/mol of spec section 6
plus the 0.05 kcal/mol that rounding can add. A published column whose functional the
paper does not define fully is shown without a pass or fail.

A system without a usable energy blocks the reactions that use it, and its reason is an error in
the report. The job problems are those of the GMTKN55 tier (tier_gmtkn.run_systems).
"""

from collections.abc import Callable

from ..core.elements import ATOMIC_NUMBER
from ..core.molecule import Molecule
from ..core.units import KCAL_TO_KJ
from .gmtkn55 import Reaction, reaction_energy_kcal_per_mol
from .jobs import JobOutcome, JobSpec
from .large import ReferenceSet
from .mor41 import PUBLISHED_ROUNDING_KCAL, Mor41Table, PublishedColumn
from .profiles import MetalsPlan
from .stats import deviation_stats
from .tier_gmtkn import A1_REACTION_TOLERANCE_KCAL, run_systems

METALS_A1_TOLERANCE_KCAL = A1_REACTION_TOLERANCE_KCAL + PUBLISHED_ROUNDING_KCAL
TOLERANCE_SOURCE = ("the 0.10 kcal/mol of spec section 6, tier A1, plus 0.05 kcal/mol because the "
                    "published tables print one decimal; provisional until a chemist's review")
ALL, ROW_3D, ROW_4D_5D = "all", "3d", "4d and 5d"
GROUPS = (ALL, ROW_3D, ROW_4D_5D)
_3D = range(21, 31)  # Sc to Zn
_SLACK = 1e-9


def metal_row(reaction: Reaction, molecules: dict[str, Molecule]) -> str:
    """Whether the reaction has a 3d metal; each MOR41 reaction has metals of one row."""
    return ROW_3D if any(ATOMIC_NUMBER[e] in _3D for s in reaction.systems
                         for e in molecules[s].elements) else ROW_4D_5D


def _largest(reaction: Reaction, molecules: dict[str, Molecule]) -> int:
    return max(len(molecules[s].elements) for s in reaction.systems)


def _stats(rows: list[dict]) -> dict:
    """Deviation statistics of the computed rows by metal row; None where there is none."""
    by_group = {g: [r["deviation"] for r in rows
                    if "deviation" in r and g in (ALL, r["metal_row"])] for g in GROUPS}
    return {g: vars(deviation_stats(d)) if d else None for g, d in by_group.items()}


def _score_a1(rows: list[dict], column: PublishedColumn) -> dict:
    """Set each computed row's published value and difference, and return the A1 summary. Both
    MADs cover the same computed reactions and use the same references."""
    computed = [r for r in rows if "computed" in r]
    for row in computed:
        row["published"] = column.energies_kcal_per_mol[row["index"]]
        row["difference_from_published"] = row["computed"] - row["published"]
        if column.scored:
            row["within_a1_tolerance"] = (abs(row["difference_from_published"])
                                          <= METALS_A1_TOLERANCE_KCAL + _SLACK)
    n = len(computed)
    summary = {"table": column.table, "scored": column.scored, "reactions_compared": n,
               "published_mad": (sum(abs(r["published"] - r["reference"]) for r in computed) / n
                                 if n else None),
               "computed_mad": sum(abs(r["deviation"]) for r in computed) / n if n else None,
               "largest_difference": max((abs(r["difference_from_published"])
                                          for r in computed), default=None)}
    if column.scored:
        within = sum(r["within_a1_tolerance"] for r in computed)
        summary.update(reactions_within_tolerance=within,
                       passed=bool(rows) and within == len(rows))
    else:
        summary["why_not_scored"] = column.why_not_scored
    return summary


def run_plan(run: Callable[[JobSpec], JobOutcome], plan: MetalsPlan, data: ReferenceSet,
             table: Mor41Table) -> dict:
    column = None
    if plan.compare_published:
        column = table.published.get(plan.method)
        if column is None or column.basis != plan.basis:
            raise ValueError(f"MOR41 has no published values for {plan.method} in {plan.basis}")
    reactions = [r for r in data.reactions
                 if plan.max_atoms is None or _largest(r, data.molecules) <= plan.max_atoms]
    found = run_systems(run, "metals", data.name, plan.method, plan.basis, data.molecules,
                        {s for r in reactions for s in r.systems})
    rows = []
    for reaction in reactions:
        row = {"index": reaction.index, "systems": list(reaction.systems),
               "metal_row": metal_row(reaction, data.molecules),
               "atoms": _largest(reaction, data.molecules),
               "reference": reaction.reference_kcal_per_mol}
        blocked = [f"{s}: {found.problems[s]}" for s in reaction.systems if s in found.problems]
        if blocked:
            row["problem"] = "; ".join(blocked)
        else:
            row["computed"] = reaction_energy_kcal_per_mol(reaction, found.energies_hartree)
            row["deviation"] = row["computed"] - reaction.reference_kcal_per_mol
        rows.append(row)
    section = {"method": plan.method, "basis": plan.basis, "max_atoms": plan.max_atoms,
               "reactions_total": len(data.reactions), "reactions": rows,
               "failed_systems": [{"system": s, "failure": text}
                                  for s, text in found.problems.items()],
               "system_devices": found.devices, "b_stats": _stats(rows)}
    if column is not None:
        section["a1"] = _score_a1(rows, column)
    return section


def run_metals(run: Callable[[JobSpec], JobOutcome], plans: tuple[MetalsPlan, ...],
               data: ReferenceSet, table: Mor41Table) -> dict:
    return {"a1_tolerance_kcal": METALS_A1_TOLERANCE_KCAL, "tolerance_source": TOLERANCE_SOURCE,
            "reference_differs": {str(k): v for k, v in table.reference_differs.items()},
            "plans": [run_plan(run, plan, data, table) for plan in plans]}


def _label(plan: dict) -> str:
    from .report import _label as label

    return label(plan)


def problems(section: dict) -> tuple[list[str], list[str]]:
    """(errors, findings) for the report."""
    errors, findings = [], []
    for plan in section["plans"]:
        where = f"Metals {_label(plan)}"
        errors += [f"{where}, MOR41/{f['system']}: {f['failure']}"
                   for f in plan["failed_systems"]]
        outside = [str(r["index"]) for r in plan["reactions"]
                   if r.get("within_a1_tolerance") is False]
        if outside:
            findings.append(f"{where}: outside the A1 tolerance for reactions "
                            f"{', '.join(outside)}")
    return errors, findings


def render(section: dict) -> list[str]:
    from .report import _f, _stats_row, _table, _verdict

    lines = ["## Metals: the MOR41 reactions", "",
             "MOR41 holds 41 reactions of closed-shell transition-metal complexes, with "
             "DLPNO-CCSD(T)/CBS reference energies. The paper estimates the uncertainty of the "
             "references at 2 kcal/mol. Deviations are the workbench's reaction energy minus the "
             "reference, in kcal/mol. Tier B has no pass or fail threshold.", ""]
    lines += [f"- Reaction {index}: {why}" for index, why in section["reference_differs"].items()]
    lines += [""]
    compared = [p for p in section["plans"] if "a1" in p]
    if compared:
        rows = []
        for plan in compared:
            a1 = plan["a1"]
            within = (f"{a1['reactions_within_tolerance']} of {len(plan['reactions'])}"
                      if a1["scored"] else "not scored")
            rows.append([_label(plan), within, _f(a1["published_mad"], ".2f"),
                         _f(a1["computed_mad"], ".2f"), _f(a1["largest_difference"], ".2f"),
                         _verdict(a1["passed"]) if a1["scored"] else "not scored"])
        lines += ["### Tier A1: reproduction of the published values", "",
                  f"The tolerance is {section['a1_tolerance_kcal']:.2f} kcal/mol per reaction: "
                  f"{section['tolerance_source']}. Both mean absolute deviations cover the "
                  "computed reactions.", ""]
        lines += _table(["Method/basis", "Reactions within tolerance",
                         "Published MAD (kcal/mol)", "Workbench MAD (kcal/mol)",
                         "Largest difference (kcal/mol)", "Result"], rows)
        notes = [f"- {_label(p)}: {p['a1']['why_not_scored']}" for p in compared
                 if not p["a1"]["scored"]]
        lines += notes + [""] if notes else []
    lines += ["### Tier B: method error against the reference energies", ""]
    rows = []
    for plan in section["plans"]:
        for group in GROUPS:
            rows.append(_stats_row([_label(plan), group], plan["b_stats"][group], ".2f"))
    lines += _table(["Method/basis", "Metals", "n", "MD", "MAD", "RMSD", "Max"], rows)
    lines += [f"1 kcal/mol = {KCAL_TO_KJ} kJ/mol.", ""]
    for plan in section["plans"]:
        left_out = plan["reactions_total"] - len(plan["reactions"])
        if left_out:
            lines += [f"{_label(plan)} covers the {len(plan['reactions'])} reactions whose "
                      f"systems have at most {plan['max_atoms']} atoms, and leaves out "
                      f"{left_out}.", ""]
        if plan["failed_systems"]:
            lines += [f"{_label(plan)}, systems without a result: "
                      + ", ".join(f["system"] for f in plan["failed_systems"]) + ".", ""]
    return lines


def render_appendix(section: dict) -> list[str]:
    from .report import _f, _table

    lines = []
    for plan in section["plans"]:
        rows = [[str(r["index"]), " ".join(r["systems"]), r["metal_row"],
                 f"{r['reference']:.2f}", _f(r.get("computed"), ".2f"),
                 _f(r.get("deviation"), ".2f"), _f(r.get("published"), ".1f")]
                for r in plan["reactions"]]
        lines += [f"### MOR41, {_label(plan)}", ""]
        lines += _table(["#", "Systems", "Metals", "Reference", "Workbench", "Deviation",
                         "Published"], rows)
    return lines
