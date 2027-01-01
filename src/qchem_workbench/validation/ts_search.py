"""The transition-state search tier: how often a search from an imperfect guess finds the saddle
point.

For each closed-shell transition-state structure of the GMTKN55 barrier subsets, a baseline
search starts from the published structure and follows the reaction path (IRC) to both ends. The
ends are compared with the subset's own reactant structures by bonding. Then one search starts
from each perturbation of the baseline's saddle point (data/ts_search.toml), and a search that
did not return to the baseline's saddle point runs once more with one Hessian restart.

The perturbed guesses come from the baseline's result, so a batch run needs three rounds of
``plan`` and ``run-jobs``: the baselines, the perturbed searches, and the restarts. The tier has
no pass or fail.
"""

import random
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..chem.compare import compare_end
from ..core.molecule import Molecule
from ..core.result import Result
from ..core.units import HARTREE_TO_KCAL_PER_MOL
from .gmtkn55 import Reaction
from .jobs import JobOutcome, JobSpec, job_problems
from .profiles import TsSearchPlan
from .tier_gmtkn import SubsetData, SubsetLoadFailure

TIER = "ts-search"
TS_SEARCH_FILE = Path(__file__).parent / "data" / "ts_search.toml"


@dataclass(frozen=True)
class Perturbation:
    name: str
    kind: str  # "noise" or "mode"
    rms_angstrom: float = 0.0
    seed: int = 0
    max_displacement_angstrom: float = 0.0
    sign: int = 1


@dataclass(frozen=True)
class SearchRules:
    perturbations: tuple[Perturbation, ...]
    same_saddle_kcal_mol: float
    same_imaginary_cm1: float


def load_rules(path: Path = TS_SEARCH_FILE) -> SearchRules:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return SearchRules(tuple(Perturbation(**p) for p in data["perturbation"]),
                       **data["success"])


def _moved(molecule: Molecule, displacements: list[list[float]]) -> Molecule:
    coordinates = tuple(tuple(x + d for x, d in zip(row, moved, strict=True))
                        for row, moved in zip(molecule.coordinates_angstrom, displacements,
                                              strict=True))
    return Molecule(name=molecule.name, elements=molecule.elements,
                    coordinates_angstrom=coordinates, charge=molecule.charge,
                    multiplicity=molecule.multiplicity)


def perturb_noise(molecule: Molecule, rms_angstrom: float, seed: int) -> Molecule:
    """Move every atom at random, without moving the centroid, by this root-mean-square
    displacement over the Cartesian components. The same seed gives the same structure."""
    numbers = random.Random(seed)
    d = [[numbers.gauss(0.0, 1.0) for _ in range(3)] for _ in molecule.elements]
    for axis in range(3):
        mean = sum(row[axis] for row in d) / len(d)
        for row in d:
            row[axis] -= mean
    rms = (sum(x * x for row in d for x in row) / (3 * len(d))) ** 0.5
    return _moved(molecule, [[x * rms_angstrom / rms for x in row] for row in d])


def perturb_mode(molecule: Molecule, mode, max_displacement_angstrom: float,
                 sign: int) -> Molecule:
    """Move the atoms along a normal mode, scaled so that the largest move is this far."""
    largest = max(sum(x * x for x in row) ** 0.5 for row in mode)
    scale = sign * max_displacement_angstrom / largest
    return _moved(molecule, [[x * scale for x in row] for row in mode])


def _perturbed(saddle: Result, p: Perturbation) -> Molecule:
    if p.kind == "noise":
        return perturb_noise(saddle.final_molecule, p.rms_angstrom, p.seed)
    frequencies = saddle.vibrations.frequencies_cm1
    lowest = frequencies.index(min(frequencies))
    return perturb_mode(saddle.final_molecule, saddle.vibrations.normal_modes[lowest],
                        p.max_displacement_angstrom, p.sign)


def transition_states(data: SubsetData, max_atoms: int) -> dict[str, list[Reaction]]:
    """Each transition-state system of the subset (the one product of a barrier's reaction) of
    at most ``max_atoms`` atoms, with the reactions it belongs to."""
    found: dict[str, list[Reaction]] = {}
    for reaction in data.reactions:
        products = [s for s, n in zip(reaction.systems, reaction.stoichiometry, strict=True)
                    if n > 0]
        if len(products) != 1:
            raise ValueError(f"{data.name} reaction {reaction.index} is not a barrier: it has "
                             f"{len(products)} products")
        if len(data.molecules[products[0]].elements) <= max_atoms:
            found.setdefault(products[0], []).append(reaction)
    return found


def _saddle_problem(outcome: JobOutcome) -> str | None:
    """Why a search did not end at a first-order saddle point, or None when it did."""
    found = job_problems({outcome.spec.label: outcome}, check_device=False)
    if found:
        return "; ".join(found)
    vibrations = outcome.result.vibrations
    if vibrations is None or vibrations.stationary_point != "first-order saddle":
        kind = "no frequencies" if vibrations is None else vibrations.stationary_point
        return f"the search ended at: {kind}"
    return None


def _not_run(outcome: JobOutcome) -> bool:
    """Whether a planning pass (batch.py, parallel.py) answered for a job still to run."""
    return (outcome.result is None
            and (outcome.failure or {}).get("reason") in ("not_run", "pending"))


def _steps(outcome: JobOutcome) -> int | None:
    search = None if outcome.result is None else outcome.result.ts_search
    return None if search is None else len(search.trajectory)


def _ends(result: Result, data: SubsetData, reactions: list[Reaction]) -> dict:
    """Whether the IRC's ends have the bonding of the subset's reactants, for each reaction."""
    irc = result.irc
    if irc is None or irc.problem is not None:
        return {"irc_problem": "no IRC" if irc is None else irc.problem}
    ends = [e.optimised for e in irc.ends]
    matches = {}
    for reaction in reactions:
        reactants = [(s, data.molecules[s], -n)
                     for s, n in zip(reaction.systems, reaction.stoichiometry, strict=True)
                     if n < 0]
        matches[str(reaction.index)] = any(
            end is not None and compare_end(end, reactants, "reactant").same_bonding
            for end in ends)
    return {"ends_match_reactants": matches,
            "ends": [list(e.fragments) for e in irc.ends]}


def _compared(outcome: JobOutcome, baseline: Result, rules: SearchRules) -> dict:
    """How a perturbed search ended, beside the baseline's saddle point."""
    row: dict = {"status": outcome.status, "steps": _steps(outcome), "success": False}
    problem = _saddle_problem(outcome)
    if problem:
        row["problem"] = problem
        return row
    result = outcome.result
    energy = (result.energy_hartree - baseline.energy_hartree) * HARTREE_TO_KCAL_PER_MOL
    frequency = (min(result.vibrations.frequencies_cm1)
                 - min(baseline.vibrations.frequencies_cm1))
    row.update(energy_difference_kcal_mol=energy, imaginary_difference_cm1=frequency,
               success=(abs(energy) <= rules.same_saddle_kcal_mol
                        and abs(frequency) <= rules.same_imaginary_cm1))
    if not row["success"]:
        row["problem"] = "the search ended at another saddle point"
    return row


def run_plan(run: Callable[[JobSpec], JobOutcome], plan: TsSearchPlan,
             subsets: dict[str, SubsetData | SubsetLoadFailure], rules: SearchRules) -> dict:
    section: dict = {"method": plan.method, "max_atoms": plan.max_atoms, "systems": [],
                     "load_errors": {}}

    def search(label: str, molecule: Molecule, **ts) -> JobOutcome:
        return run(JobSpec.make(TIER, f"{label} {plan.method}", molecule, ts=ts, task="ts",
                                method=plan.method, device="auto"))

    for name in plan.subsets:
        data = subsets[name]
        if isinstance(data, SubsetLoadFailure):
            section["load_errors"][name] = data.error
            continue
        for system, reactions in transition_states(data, plan.max_atoms).items():
            guess = data.molecules[system]
            record: dict = {"subset": name, "system": system, "atoms": len(guess.elements),
                            "reactions": [r.index for r in reactions], "searches": []}
            section["systems"].append(record)
            outcome = search(f"{name}/{system} baseline", guess, irc=True)
            record["baseline_steps"] = _steps(outcome)
            problem = _saddle_problem(outcome)
            if problem:
                record["baseline_problem"] = problem
                continue
            saddle = outcome.result
            record["energy_hartree"] = saddle.energy_hartree
            record["imaginary_cm1"] = min(saddle.vibrations.frequencies_cm1)
            record.update(_ends(saddle, data, reactions))
            for p in rules.perturbations:
                start = _perturbed(saddle, p)
                label = f"{name}/{system} {p.name}"
                first = search(label, start, irc=False)
                row = {"perturbation": p.name, **_compared(first, saddle, rules)}
                if not row["success"] and not _not_run(first):
                    again = search(f"{label} restart", start, irc=False, hessian_restarts=1)
                    row["restart"] = _compared(again, saddle, rules)
                record["searches"].append(row)
    section["rates"] = rates(section["systems"], rules)
    return section


def _recovered(search: dict) -> bool:
    return search.get("restart", {}).get("success", False)


def rates(systems: list[dict], rules: SearchRules) -> list[dict]:
    """For each perturbation: the searches, the successes, and the failures that one Hessian
    restart recovered."""
    rows = []
    for p in rules.perturbations:
        found = [s for r in systems for s in r["searches"] if s["perturbation"] == p.name]
        failed = [s for s in found if not s["success"]]
        rows.append({"perturbation": p.name, "searches": len(found),
                     "successes": len(found) - len(failed),
                     "recovered_by_restart": sum(_recovered(s) for s in failed)})
    return rows


def run_ts_search(run: Callable[[JobSpec], JobOutcome], plans: tuple[TsSearchPlan, ...],
                  subsets: dict[str, SubsetData | SubsetLoadFailure]) -> dict:
    rules = load_rules()
    return {"rules": {"same_saddle_kcal_mol": rules.same_saddle_kcal_mol,
                      "same_imaginary_cm1": rules.same_imaginary_cm1,
                      "perturbations": [vars(p) for p in rules.perturbations]},
            "plans": [run_plan(run, plan, subsets, rules) for plan in plans]}


def problems(section: dict) -> tuple[list[str], list[str]]:
    """(errors, findings) for the report. A failed search is a result of this tier, so only a
    subset that did not load and a job that has not run are errors."""
    errors, findings = [], []
    for plan in section["plans"]:
        errors += [f"Search tier {plan['method']}, {name}: could not be loaded: {error}"
                   for name, error in plan["load_errors"].items()]
        for r in plan["systems"]:
            where = f"Search tier {plan['method']}, {r['subset']}/{r['system']}"
            texts = [r.get("baseline_problem", "")]
            for s in r["searches"]:
                texts += [s.get("problem", ""), s.get("restart", {}).get("problem", "")]
            errors += [f"{where}: {t}" for t in texts if "has not run yet" in t]
            if "baseline_problem" in r and "has not run yet" not in r["baseline_problem"]:
                findings.append(f"{where}: {r['baseline_problem']}")
    return errors, findings


def render(section: dict) -> list[str]:
    rules = section["rules"]
    lines = ["## Transition-state searches", "",
             "A baseline search starts from each published GMTKN55 transition-state structure "
             "and follows the reaction path to both ends. Each perturbed search starts from a "
             "displaced copy of the baseline's saddle point, and it succeeds when it ends at a "
             "first-order saddle point within "
             f"{rules['same_saddle_kcal_mol']:g} kcal/mol and "
             f"{rules['same_imaginary_cm1']:g} cm-1 (imaginary frequency) of the baseline. "
             "These limits are provisional. This tier has no pass or fail.", ""]
    for plan in section["plans"]:
        systems = plan["systems"]
        good = [r for r in systems if "baseline_problem" not in r]
        checked = [ok for r in good for ok in r.get("ends_match_reactants", {}).values()]
        lines += [f"### {plan['method']}, structures of up to {plan['max_atoms']} atoms", "",
                  f"- {len(good)} of {len(systems)} baseline searches ended at a first-order "
                  "saddle point.",
                  f"- The path led to the bonding of the published reactants in {sum(checked)} "
                  f"of {len(checked)} reactions.", ""]
        rows = [[r["perturbation"], str(r["searches"]), str(r["successes"]),
                 f"{100 * r['successes'] / r['searches']:.0f}%" if r["searches"] else "n/a",
                 str(r["recovered_by_restart"])] for r in plan["rates"]]
        lines += _table(["Perturbation", "Searches", "Found the saddle point", "Rate",
                         "More found with one Hessian restart"], rows)
        rows = []
        for r in systems:
            ends = r.get("ends_match_reactants", {})
            shown = r.get("baseline_problem") or r.get("irc_problem") or (
                "; ".join(f"reaction {i}: {'yes' if ok else 'no'}" for i, ok in ends.items()))
            by_name = {s["perturbation"]: s for s in r["searches"]}
            cells = [("yes" if s["success"] else "with a restart" if _recovered(s)
                      else "no") if (s := by_name.get(p["perturbation"])) else ""
                     for p in plan["rates"]]
            rows.append([f"{r['subset']}/{r['system']}", str(r["atoms"]),
                         f"{r['imaginary_cm1']:.0f}" if "imaginary_cm1" in r else "", shown,
                         *cells])
        lines += _table(["Transition state", "Atoms", "Imaginary frequency (cm-1)",
                         "Path reaches the reactants",
                         *(r["perturbation"] for r in plan["rates"])], rows)
    return lines


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    from .report import _table as table

    return table(header, rows)
