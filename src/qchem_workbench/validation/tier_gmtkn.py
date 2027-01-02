"""Tiers A1 and B on GMTKN55 isomer and conformer subsets.

Tier B reports each method's deviations from the GMTKN55 reference values. Tier A1 compares the
workbench's reaction energies with GMTKN55's published results for the same functional, basis
and geometry: 0.10 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the
published MAD (spec section 6, provisional until a chemist's review).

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

The published value of a reaction is the subset's .res reference plus the results page's
deviation, and the computed MAD is taken against the .res reference values, because the pages
measure their deviations from the .res values (docs/decisions.md, "Validation reference
data"). The workbench computes closed-shell molecules only, so a reaction with an open-shell
system is left out of both tiers and counted in ``reactions_open_shell``; the published MAD of
such a subset covers reactions the workbench does not compute, so it is not compared. A
reaction that a recorded page erratum (data/gmtkn55_page_errata.toml) names is left
out of the per-reaction comparison with its reason, and stays in tier B and in the MAD.
"""

import copy
import tarfile
from collections.abc import Callable
from dataclasses import dataclass

from ..core.molecule import Molecule
from .fetch import Fetcher, sha256_of
from .gmtkn55 import (
    PageErratum,
    PublishedResults,
    Reaction,
    apply_errata,
    load_page_errata,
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
TOLERANCE_SOURCE = ("Spec section 6, tier A1 (provisional until a chemist's "
                    "review)")
# The rule tier A1 is scored by, recorded in the results. Rule 1 (until 2026-11-28) took the
# published value and the MAD baseline from the page's "Ref." column; rule 2 takes them from the
# .res reference values and applies the recorded page errata.
A1_SCORING = 2
# Results pages whose column heading names another functional. The PX13 r2SCAN-3c page is headed
# "APFD", and its values differ from those of the APFD page (docs/decisions.md, "Validation
# reference data").
PAGE_COLUMN_LABELS = {("PX13", "r2SCAN-3c"): "APFD"}
OPEN_SHELL_MAD_NOTE = ("The published MAD covers open-shell reactions that the workbench does "
                       "not compute, so it is not compared.")


@dataclass(frozen=True)
class SubsetData:
    name: str
    reactions: list[Reaction]  # the closed-shell reactions, with their .res indices
    molecules: dict[str, Molecule]
    published: dict[tuple[str, str], PublishedResults]  # (results page, column) -> results
    open_shell_reactions: int = 0  # the reactions left out


def closed_shell_reactions(reactions: list[Reaction], charges: dict[str, tuple[int, int]]
                           ) -> list[Reaction]:
    """The reactions whose every system has multiplicity 1, in order with their indices. A
    system the charge file lacks stays, and read_systems names it."""
    return [r for r in reactions
            if all(charges.get(s, (0, 1))[1] == 1 for s in r.systems)]


def load_subset(fetcher: Fetcher, sources: dict[str, Source], name: str,
                published: set[tuple[str, str]],
                errata: list[PageErratum] | None = None) -> SubsetData:
    """Read a subset's reactions, geometries and results pages. ``errata`` defaults to the
    recorded page errata (data/gmtkn55_page_errata.toml)."""
    errata = load_page_errata() if errata is None else errata
    archive = fetcher.file(sources[f"gmtkn55/{name}.tar"])
    with tarfile.open(archive) as tar:
        handle = tar.extractfile(f"{name}/.res")
        if handle is None:
            raise ValueError(f"{archive.name} has no {name}/.res")
        reactions = parse_res(handle.read().decode("utf-8"))
    charges = parse_charges(fetcher.file(
        sources[f"gmtkn55/CHARGE_MULTIPLICITY_{name}.txt"]).read_text(encoding="utf-8"))
    closed = closed_shell_reactions(reactions, charges)
    if not closed:
        raise ValueError(f"every reaction of {name} has an open-shell system")
    names = sorted({s for r in closed for s in r.systems})
    molecules = read_systems(archive, name, charges, names)
    pages = {}
    for page, column in sorted(published):
        key = f"gmtkn55/results/{name}/{page}.html"
        data = fetcher.file(sources[key]).read_bytes()
        label = PAGE_COLUMN_LABELS.get((name, page), column)
        results = parse_results_page(data.decode("utf-8"), label, reactions, source=key,
                                     only={r.index for r in closed})
        pages[(page, column)] = apply_errata(results, errata, name, page, sha256_of(data),
                                             source=key)
    return SubsetData(name, closed, molecules, pages, len(reactions) - len(closed))


@dataclass(frozen=True)
class SubsetLoadFailure:
    name: str
    error: str


# A parser rejects a subset's files with ValueError, a missing source is a KeyError, and a
# damaged archive is a TarError.
_LOAD_ERRORS = (ValueError, KeyError, tarfile.TarError)


def load_subsets(fetcher: Fetcher, sources: dict[str, Source], names: tuple[str, ...] | list[str],
                 published: set[tuple[str, str]], errata: list[PageErratum] | None = None
                 ) -> dict[str, SubsetData | SubsetLoadFailure]:
    """Load each subset; one whose files fail to parse becomes a SubsetLoadFailure."""
    errata = load_page_errata() if errata is None else errata
    loaded: dict[str, SubsetData | SubsetLoadFailure] = {}
    for name in names:
        try:
            loaded[name] = load_subset(fetcher, sources, name, published, errata)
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


@dataclass(frozen=True)
class SystemEnergies:
    """The single-point energies of a set's systems, with each system's device, and the reason
    for each system that has no usable energy."""

    energies_hartree: dict[str, float]
    devices: dict[str, str]
    problems: dict[str, str]


def run_systems(run: Callable[[JobSpec], JobOutcome], tier: str, set_name: str, method: str,
                basis: str | None, molecules: dict[str, Molecule], systems: set[str]
                ) -> SystemEnergies:
    """Run one single point per system, in name order."""
    calculation = {"task": "single-point", "method": method, "device": "auto"}
    if basis is not None:
        calculation["basis"] = basis
    found = SystemEnergies({}, {}, {})
    for system in sorted(systems):
        outcome = run(JobSpec.make(tier, f"{set_name}/{system} {method} {basis or 'own basis'}",
                                   molecules[system], **calculation))
        if outcome.result is not None:
            found.devices[system] = outcome.result.provenance.device
        reasons = job_problems({system: outcome}, check_device=False)
        if reasons:
            found.problems[system] = "; ".join(reasons)
        else:
            found.energies_hartree[system] = outcome.result.energy_hartree
    return found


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
        computed_systems = run_systems(run, "gmtkn", name, plan.method, plan.basis, data.molecules,
                                       {s for r in reactions for s in r.systems})
        energies, devices = computed_systems.energies_hartree, computed_systems.devices
        problems = computed_systems.problems
        failed = [{"system": s, "failure": text} for s, text in problems.items()]
        published = (data.published[(plan.published_page, plan.published_column)]
                     if plan.published_page else None)
        rows, deviations = [], []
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
            rows.append(row)
        pooled += deviations
        total = len(data.reactions)
        causes = (["sliced"] if sliced else []) + (["failed systems"] if failed else [])
        entry = {"name": name, "reactions": rows, "failed_systems": failed,
                 "complete": len(deviations) == total, "sliced": sliced,
                 "incomplete_because": causes, "reactions_total": total,
                 "reactions_open_shell": data.open_shell_reactions,
                 "reactions_computed": len(deviations), "b_stats": _stats_dict(deviations),
                 "devices": {d: list(devices.values()).count(d)
                             for d in sorted(set(devices.values()))},
                 "system_devices": devices}
        if causes:
            entry["note"] = (f"Incomplete ({' and '.join(causes)}): the deviation statistics "
                             f"cover only the {len(deviations)} computed reactions of {total}.")
        if published is not None:
            entry["a1"] = score_a1(rows, reactions, published, entry["complete"], total,
                                   data.open_shell_reactions)
        section["subsets"].append(entry)
    section["pooled_b_stats"] = _stats_dict(pooled)
    section["pooled_note"] = ("The pooled statistics cover only the computed reactions of the "
                              "subsets that loaded.")
    return section


# The fields score_a1 writes into a computed reaction row. It removes them first, so that a row
# scored by an earlier rule keeps none of that rule's values.
_A1_ROW_FIELDS = ("published", "page_reference", "published_reference",
                  "difference_from_published", "within_a1_tolerance", "passed", "a1_excluded")


def score_a1(rows: list[dict], reactions: list[Reaction], published: PublishedResults,
             complete: bool, total: int, open_shell: int = 0) -> dict:
    """Score tier A1 for one subset: set each computed row's A1 fields and return the summary.

    ``rows`` are the subset's reaction rows; a row without ``computed`` (its system failed) is
    left as it is. ``reactions`` are the computed reactions from the .res file, and
    ``open_shell`` counts the reactions the subset leaves out, in which case the MAD is given
    and not compared.
    """
    by_index = {r.index: r for r in reactions}
    compared: list[dict] = []
    excluded: list[dict] = []
    mad_terms: list[float] = []
    for row in rows:
        if "computed" not in row:
            continue
        reaction = by_index[row["index"]]
        if list(row["systems"]) != list(reaction.systems):
            raise ValueError(f"reaction {reaction.index}: the results list {row['systems']}, "
                             f"but the .res file has {list(reaction.systems)}")
        for key in _A1_ROW_FIELDS:
            row.pop(key, None)
        if reaction.index not in published.deviations_kcal_per_mol:  # an unfilled page cell
            row["a1_excluded"] = published.excluded[reaction.index]
            excluded.append({"index": reaction.index, "page_deviation": None,
                             "reason": published.excluded[reaction.index]})
            continue
        value = published.reaction_energy_kcal_per_mol(reaction)
        row.update(published=value,
                   page_reference=published.page_references_kcal_per_mol[reaction.index])
        mad_terms.append(abs(row["computed"] - reaction.reference_kcal_per_mol))
        if reaction.index in published.excluded:
            row["a1_excluded"] = published.excluded[reaction.index]
            excluded.append({"index": reaction.index,
                             "page_deviation": published.deviations_kcal_per_mol[
                                 reaction.index],
                             "reason": published.excluded[reaction.index]})
            continue
        within = abs(row["computed"] - value) <= A1_REACTION_TOLERANCE_KCAL
        row.update(difference_from_published=row["computed"] - value,
                   within_a1_tolerance=within, passed=within)
        compared.append(row)
    within = sum(1 for r in compared if r["within_a1_tolerance"])
    page_ref_gap = max(abs(published.page_references_kcal_per_mol[r.index]
                           - r.reference_kcal_per_mol) for r in reactions)
    summary = {"reactions_compared": len(compared), "reactions_total": total,
               "reactions_within_tolerance": within, "reactions_excluded": excluded,
               "published_mad": published.mad,
               "largest_page_reference_difference": page_ref_gap,
               "page_reference_column": published.reference_column}
    if complete and open_shell:
        summary.update(computed_mad=sum(mad_terms) / len(mad_terms),
                       mad_note=OPEN_SHELL_MAD_NOTE, passed=within == len(compared))
    elif complete:
        # The page's deviations, and so its MAD, are measured from the .res reference values.
        mad = sum(mad_terms) / len(mad_terms)
        summary.update(computed_mad=mad, mad_difference=mad - published.mad,
                       mad_within_tolerance=abs(mad - published.mad) <= A1_MAD_TOLERANCE_KCAL)
        summary["passed"] = within == len(compared) and summary["mad_within_tolerance"]
    else:
        summary["passed"] = False
        summary["note"] = "The subset is incomplete, so its MAD is not compared."
    return summary


def rescore_a1(section: dict, subsets: dict[str, SubsetData | SubsetLoadFailure]) -> dict:
    """Score tier A1 of a results document's GMTKN55 section again with the current rule.

    The reaction energies stay those of the results; the published values, page checks and
    errata come from ``subsets``. A subset that now fails to load keeps its tier B rows and gets
    the load error, so the report lists it. Returns a new section with ``a1_scoring`` set to
    the current rule and ``a1_rescored`` True.
    """
    section = copy.deepcopy(section)
    for plan in section.get("plans", []):
        if plan.get("run_failed") or not plan.get("published_page"):
            continue
        key = (plan["published_page"], plan["published_column"])
        for subset in plan["subsets"]:
            if subset.get("load_error"):
                continue
            data = subsets[subset["name"]]
            if isinstance(data, SubsetLoadFailure):
                subset["load_error"] = data.error
                subset["a1"] = {"passed": False,
                                "note": f"The subset could not be loaded: {data.error}"}
                continue
            computed = data.reactions[:len(subset["reactions"])]
            try:
                subset["a1"] = score_a1(subset["reactions"], computed, data.published[key],
                                        subset["complete"], subset["reactions_total"],
                                        data.open_shell_reactions)
            except ValueError as error:
                subset["load_error"] = f"ValueError: {error}"
                subset["a1"] = {"passed": False,
                                "note": f"The results do not match the .res file: {error}"}
    section["a1_scoring"] = A1_SCORING
    section["a1_rescored"] = True
    return section
