"""Tiers A1 and B on GMTKN55 isomer and conformer subsets.

Tier B reports each method's deviations from the GMTKN55 reference values. Tier A1 compares the
workbench's reaction energies with GMTKN55's published results for the same functional, basis
and geometry: 0.10 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the
published MAD (spec section 6, provisional until a pilot run and a chemist's review).

The conventions of tier A0 apply. A job that fails, ends without a result, or returns a result
whose SCF or optimisation did not converge makes its system a failed system, and every reaction
that uses it carries ``passed`` False and the reason. Tiers A1 and B compare energies, so a job
that ran on the CPU is not a failure; each system's device is recorded and each subset
summarises them. A subset that cannot be loaded (a parser error, a missing source) becomes a
failed subset row with the error text and does not stop the run. Comparisons are inclusive and
absolute (docs/decisions.md, "Tier A0 comparison rules").

A subset is incomplete when the profile runs only its first reactions ("sliced") or when a
system failed. ``b_stats``, ``pooled_b_stats`` and the MAD comparison cover only the computed
reactions; the MAD is compared against the published MAD only for a complete subset.
"""

import tarfile
from collections.abc import Callable
from dataclasses import dataclass

from ..core.molecule import Molecule
from .fetch import Fetcher
from .gmtkn55 import (
    PublishedResults,
    Reaction,
    parse_charges,
    parse_res,
    parse_results_page,
    reaction_energy_kcal_per_mol,
    read_systems,
)
from .jobs import JobOutcome, JobSpec, job_problems
from .profiles import GmtknPlan
from .sources import Source
from .stats import deviation_stats

A1_REACTION_TOLERANCE_KCAL = 0.10
A1_MAD_TOLERANCE_KCAL = 0.02
TOLERANCE_SOURCE = ("Spec section 6, tier A1 (provisional until a pilot run and a chemist's "
                    "review)")


@dataclass(frozen=True)
class SubsetData:
    name: str
    reactions: list[Reaction]
    molecules: dict[str, Molecule]
    published: dict[tuple[str, str], PublishedResults]  # (results page, column) -> results


def load_subset(fetcher: Fetcher, sources: dict[str, Source], name: str,
                published: set[tuple[str, str]]) -> SubsetData:
    archive = fetcher.file(sources[f"gmtkn55/{name}.tar"])
    with tarfile.open(archive) as tar:
        handle = tar.extractfile(f"{name}/.res")
        if handle is None:
            raise ValueError(f"{archive.name} has no {name}/.res")
        reactions = parse_res(handle.read().decode("utf-8"))
    charges = parse_charges(fetcher.file(
        sources[f"gmtkn55/CHARGE_MULTIPLICITY_{name}.txt"]).read_text(encoding="utf-8"))
    names = sorted({s for r in reactions for s in r.systems})
    molecules = read_systems(archive, name, charges, names)
    pages = {}
    for page, column in published:
        html = fetcher.file(sources[f"gmtkn55/results/{name}/{page}.html"]).read_text(
            encoding="utf-8")
        pages[(page, column)] = parse_results_page(html, column, reactions)
    return SubsetData(name, reactions, molecules, pages)




@dataclass(frozen=True)
class SubsetLoadFailure:
    name: str
    error: str


# A parser rejects a subset's files with ValueError, a missing source is a KeyError, and a
# damaged archive is a TarError.
_LOAD_ERRORS = (ValueError, KeyError, tarfile.TarError)


def load_subsets(fetcher: Fetcher, sources: dict[str, Source], names: tuple[str, ...] | list[str],
                 published: set[tuple[str, str]]) -> dict[str, SubsetData | SubsetLoadFailure]:
    """Load each subset; one whose files fail to parse becomes a SubsetLoadFailure."""
    loaded: dict[str, SubsetData | SubsetLoadFailure] = {}
    for name in names:
        try:
            loaded[name] = load_subset(fetcher, sources, name, published)
        except _LOAD_ERRORS as error:
            text = error.args[0] if isinstance(error, KeyError) and error.args else str(error)
            loaded[name] = SubsetLoadFailure(name, f"{type(error).__name__}: {text}")
    return loaded


def _stats_dict(deviations: list[float]) -> dict | None:
    return vars(deviation_stats(deviations)) if deviations else None


def _failed_subset(name: str, error: str, with_a1: bool) -> dict:
    entry = {"name": name, "load_error": error, "reactions": [], "failed_systems": [],
             "complete": False, "b_stats": None, "devices": {}, "system_devices": {}}
    if with_a1:
        entry["a1"] = {"passed": False, "note": f"The subset could not be loaded: {error}"}
    return entry


def run_plan(run: Callable[[JobSpec], JobOutcome], plan: GmtknPlan,
             subsets: dict[str, SubsetData | SubsetLoadFailure]) -> dict:
    section = {"method": plan.method, "basis": plan.basis, "subsets": [],
               "published_page": plan.published_page,
               "published_column": plan.published_column}
    pooled: list[float] = []
    for name in plan.subsets:
        data = subsets[name]
        if isinstance(data, SubsetLoadFailure):
            section["subsets"].append(_failed_subset(name, data.error,
                                                     plan.published_page is not None))
            continue
        sliced = bool(plan.first_reactions) and plan.first_reactions < len(data.reactions)
        reactions = data.reactions[:plan.first_reactions] if plan.first_reactions else \
            data.reactions
        calculation = {"task": "single-point", "method": plan.method, "device": "auto"}
        if plan.basis is not None:
            calculation["basis"] = plan.basis
        energies: dict[str, float] = {}
        devices: dict[str, str] = {}
        problems: dict[str, str] = {}
        failed: list[dict] = []
        for system in sorted({s for r in reactions for s in r.systems}):
            outcome = run(JobSpec.make(
                "gmtkn", f"{name}/{system} {plan.method} {plan.basis or 'own basis'}",
                data.molecules[system], **calculation))
            found = job_problems({system: outcome}, check_device=False)
            if outcome.result is not None:
                devices[system] = outcome.result.provenance.device
            if found:
                problems[system] = "; ".join(found)
                failed.append({"system": system, "failure": problems[system]})
            else:
                energies[system] = outcome.result.energy_hartree
        published = (data.published[(plan.published_page, plan.published_column)]
                     if plan.published_page else None)
        rows, deviations, a1_rows = [], [], []
        for reaction in reactions:
            row = {"index": reaction.index, "systems": list(reaction.systems),
                   "reference": reaction.reference_kcal_per_mol}
            blocked = [f"{s}: {problems[s]}" for s in reaction.systems if s in problems]
            if blocked:
                row.update(passed=False, problem="; ".join(blocked))
            else:
                computed = reaction_energy_kcal_per_mol(reaction, energies)
                row.update(computed=computed,
                           deviation=computed - reaction.reference_kcal_per_mol)
                deviations.append(row["deviation"])
                if published is not None:
                    value = published.reaction_energy_kcal_per_mol(reaction.index)
                    within = abs(computed - value) <= A1_REACTION_TOLERANCE_KCAL
                    row.update(published=value,
                               published_reference=published.references_kcal_per_mol[
                                   reaction.index],
                               difference_from_published=computed - value,
                               within_a1_tolerance=within, passed=within)
                    a1_rows.append(row)
            rows.append(row)
        pooled += deviations
        total = len(data.reactions)
        causes = (["sliced"] if sliced else []) + (["failed systems"] if failed else [])
        entry = {"name": name, "reactions": rows, "failed_systems": failed,
                 "complete": len(deviations) == total, "sliced": sliced,
                 "incomplete_because": causes, "reactions_total": total,
                 "reactions_computed": len(deviations), "b_stats": _stats_dict(deviations),
                 "devices": {d: list(devices.values()).count(d)
                             for d in sorted(set(devices.values()))},
                 "system_devices": devices}
        if causes:
            entry["note"] = (f"Incomplete ({' and '.join(causes)}): the deviation statistics "
                             f"cover only the {len(deviations)} computed reactions of {total}.")
        if published is not None:
            entry["a1"] = _a1_summary(a1_rows, published, entry["complete"], reactions, total)
        section["subsets"].append(entry)
    section["pooled_b_stats"] = _stats_dict(pooled)
    section["pooled_note"] = ("The pooled statistics cover only the computed reactions of the "
                              "subsets that loaded.")
    return section


def _a1_summary(rows: list[dict], published: PublishedResults, complete: bool,
                reactions: list[Reaction], total: int) -> dict:
    within = sum(1 for r in rows if r["within_a1_tolerance"])
    page_ref_gap = max(abs(published.references_kcal_per_mol[r.index]
                           - r.reference_kcal_per_mol) for r in reactions)
    summary = {"reactions_compared": len(rows), "reactions_total": total,
               "reactions_within_tolerance": within, "published_mad": published.mad,
               "largest_page_reference_difference": page_ref_gap}
    if complete:
        # The published MAD is taken against the page's own reference values.
        mad = sum(abs(r["computed"] - r["published_reference"]) for r in rows) / len(rows)
        summary.update(computed_mad=mad, mad_difference=mad - published.mad,
                       mad_within_tolerance=abs(mad - published.mad) <= A1_MAD_TOLERANCE_KCAL)
        summary["passed"] = within == len(rows) and summary["mad_within_tolerance"]
    else:
        summary["passed"] = False
        summary["note"] = "The subset is incomplete, so its MAD is not compared."
    return summary
