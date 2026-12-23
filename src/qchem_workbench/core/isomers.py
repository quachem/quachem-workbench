"""The comparison of a job set's energies (spec section 2, job 2): which structure is lowest.

Energies are compared only when they are comparable: the same method and basis set, the same
formula and charge, and for Gibbs energies and enthalpies the same temperature and pressure and
a structure that is a minimum. The interface, `qcw sets show` and the mock API (web/app/src/api/
mock/isomers.ts) print the same comparison; tests/fixtures/isomer-comparison.json holds the
cases both implementations must reproduce.

Chemistry choices, provisional until the chemist collaborator's review (docs/decisions.md, "Job-set
comparison (provisional)"):
- The rows are ranked by ΔG when every row with a result has one, and otherwise by ΔE.
- ΔE+ZPE and ΔH are given for minima with thermochemistry.
- Boltzmann populations come from ΔG at the temperature the engine computed G at,
  exp(-ΔG/RT) / Σ exp(-ΔG/RT), with R from CODATA 2022. Jobs that ended without a result
  (failed or cancelled) are left out and named; an unfinished job holds them back until it
  finishes, because it could hold most of the population.
- ΔG, ΔH and ΔE+ZPE are given for a subset of the compared rows only when the subset has two
  rows or more, because a value relative to itself alone says nothing.
- Structures of different multiplicity are compared, with each row's spin state named and a
  warning; structures of different charge are not.
"""

import json
import math
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .methods import method_display
from .molecule import hill_formula
from .result import Result, is_stub
from .units import HARTREE_TO_EV, HARTREE_TO_KCAL_PER_MOL, HARTREE_TO_KJ_PER_MOL

# CODATA 2022, the edition units.py uses (https://physics.nist.gov/cgi-bin/cuu/Value?r): R =
# N_A k, exact since the 2019 SI, so 8.314462618 J/(mol K) to the digits given.
GAS_CONSTANT_J_PER_MOL_K = 8.314462618

EnergyUnit = Literal["kJ/mol", "kcal/mol", "eV"]
UNITS: tuple[EnergyUnit, ...] = ("kJ/mol", "kcal/mol", "eV")
SPIN_STATES = {1: "singlet", 2: "doublet", 3: "triplet", 4: "quartet", 5: "quintet", 6: "sextet"}
UNCHECKED_CAUTION = ("These structures were not checked with a frequency calculation, so the "
                     "workbench cannot tell whether each is a minimum; the ranking assumes they "
                     "are.")


class Conditions(BaseModel):
    model_config = ConfigDict(frozen=True)

    temperature_k: float
    pressure_pa: float


class IsomerInput(BaseModel):
    """One job of a set as the comparison reads it. Energies are in hartree; gibbs_hartree and
    enthalpy_hartree are absolute totals that include E, and zpe_hartree is a correction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: str
    name: str
    method: str
    basis: str
    # None when the job has no completed result.
    elements: list[str] | None
    energy_hartree: float | None
    charge: int = 0
    multiplicity: int = 1
    # True while the job has not ended, so a result may still come; False for a job that
    # finished, failed or was cancelled.
    pending: bool = False
    # True for a job whose ground-state task finished and whose UV-Vis step failed: its energy
    # is not compared, and the row says why.
    step_failed: bool = False
    # The display name of that step ("UV-Vis" or "NMR").
    failed_step_name: str = "UV-Vis"
    gibbs_hartree: float | None = None
    zpe_hartree: float | None = None
    enthalpy_hartree: float | None = None
    conditions: Conditions | None = None
    is_minimum: bool | None = None
    # As the engine stores them: negative numbers, in cm-1.
    imaginary_frequencies_cm1: list[float] = Field(default_factory=list)
    # The integration grid level and the effective core potentials the engine used.
    grid_level: int | None = None
    ecp: dict[str, str] | None = None
    stand_in: bool = False


class IsomerRow(BaseModel):
    job_id: str
    name: str
    formula: str | None = Field(description="Hill formula with the charge, such as C2H4O+.")
    spin_state: str | None = Field(description="singlet, doublet, triplet, ...")
    energy_hartree: float | None
    gibbs_hartree: float | None
    rank: int | None = Field(description="1 for the lowest structure in the group's ranking; "
                             "null for a row without the ranked energy, or a group with one row.")
    delta_e_kj: float | None = Field(description="E relative to the lowest E, in kJ/mol.")
    delta_e_zpe_kj: float | None = Field(description=(
        "E + ZPE relative to the lowest, in kJ/mol, for minima with thermochemistry "
        "(provisional)."))
    delta_g_kj: float | None = Field(description="G relative to the lowest G, in kJ/mol.")
    delta_h_kj: float | None = Field(description=(
        "H relative to the lowest H, in kJ/mol, for minima with thermochemistry at the same "
        "conditions (provisional)."))
    population: float | None = Field(description=(
        "Boltzmann population (0..1) from ΔG at the Gibbs energies' temperature (provisional)."))
    minimum_check: str
    note: str | None
    stand_in: bool = Field(description="The stub engine wrote this row's result.")


class IsomerGroup(BaseModel):
    level: str = Field(description=(
        "method/basis of the group's jobs as the input spells them, such as "
        "r2scan-3c/def2-mtzvpp; the comparison's key."))
    level_display: str = Field(description=(
        "The level of theory as researchers write it, such as r2SCAN-3c or "
        "B3LYP-D3(BJ)/def2-TZVP, for headings and labels."))
    rows: list[IsomerRow]
    warnings: list[str]
    rank_by: Literal["dG", "dE"]
    rank_by_reason: str | None = Field(description="Why the group is ranked by E, when it is.")
    conditions: Conditions | None = Field(description=(
        "The temperature and pressure of the Gibbs energies, when the group's are compared."))
    lowest: str | None = Field(description=(
        "The name of the lowest structure in the ranking; null when there is nothing to rank."))
    sentences: dict[EnergyUnit, str] | None = Field(description=(
        "The ranking in one sentence, by rank_by, in each unit."))
    sentences_e: dict[EnergyUnit, str] | None = Field(description=(
        "The ranking in one sentence, by E, in each unit."))
    summary_note: str | None = Field(description="Why a group has no ranking, when it has none.")
    population_note: str | None = Field(description=(
        "What the populations assume, or why there are none."))


def result_isomer_input(job_id: str, name: str, method: str, basis: str,
                        result: Result | None, *, pending: bool = False) -> IsomerInput:
    """One job as the comparison reads it, from its result; a job without a completed result
    has no energies, and `pending` says whether one may still come."""
    if result is None or result.status != "completed":
        return IsomerInput(job_id=job_id, name=name, method=method, basis=basis,
                           elements=None, energy_hartree=None, pending=pending,
                           step_failed=result is not None and result.keeps_ground_state,
                           failed_step_name=(result.failed_step_name if result is not None
                                             else "UV-Vis"))
    vib, thermo, molecule = result.vibrations, result.thermochemistry, result.final_molecule
    grid = result.provenance.settings.get("grid_level")
    return IsomerInput(
        job_id=job_id, name=name, method=method, basis=basis,
        elements=list(molecule.elements) if molecule else None,
        energy_hartree=result.energy_hartree,
        charge=molecule.charge if molecule else 0,
        multiplicity=molecule.multiplicity if molecule else 1,
        pending=False,
        gibbs_hartree=thermo.gibbs_hartree if thermo else None,
        zpe_hartree=thermo.zpe_hartree if thermo else None,
        enthalpy_hartree=thermo.enthalpy_hartree if thermo else None,
        conditions=(Conditions(temperature_k=thermo.temperature_k, pressure_pa=thermo.pressure_pa)
                    if thermo else None),
        is_minimum=vib.is_minimum if vib else None,
        imaginary_frequencies_cm1=[f for f in vib.frequencies_cm1 if f < 0] if vib else [],
        grid_level=grid.value if grid is not None and isinstance(grid.value, int) else None,
        ecp=dict(result.provenance.ecp) if result.provenance.ecp is not None else None,
        stand_in=is_stub(result))


def minimum_check(row: IsomerInput) -> str:
    if row.is_minimum is True:
        return "minimum"
    if row.is_minimum is None:
        return "not checked (no frequencies)"
    count = len(row.imaginary_frequencies_cm1)
    if count == 0:
        return "not a minimum (not at a stationary point)"
    values = ", ".join(f"{abs(f):.0f}i cm⁻¹" for f in row.imaginary_frequencies_cm1)
    return f"not a minimum ({count} imaginary frequenc{'y' if count == 1 else 'ies'}, {values})"


def _has_result(row: IsomerInput) -> bool:
    return row.energy_hartree is not None and row.elements is not None


def _note(row: IsomerInput) -> str | None:
    if not _has_result(row):
        if row.step_failed:
            return f"its energy is not compared because the {row.failed_step_name} step failed"
        return "no result yet" if row.pending else "no result: the job ended without one"
    if row.is_minimum is False:
        return "not a minimum, so no Gibbs energy"
    if row.is_minimum is None:
        return "no frequencies, so no Gibbs energy"
    if row.gibbs_hartree is None:
        return "no thermochemistry"
    return None


def charged_formula(elements: Sequence[str], charge: int) -> str:
    """The Hill formula with the charge: C2H4O, C2H4O+, C2H4O2-."""
    if charge == 0:
        return hill_formula(elements)
    size = "" if abs(charge) == 1 else str(abs(charge))
    return f"{hill_formula(elements)}{size}{'+' if charge > 0 else '-'}"


def spin_state(multiplicity: int) -> str:
    return SPIN_STATES.get(multiplicity, f"multiplicity {multiplicity}")


def _relative(values: dict[str, float]) -> dict[str, float]:
    if len(values) < 2:
        return {}
    low = min(values.values())
    return {k: (v - low) * HARTREE_TO_KJ_PER_MOL for k, v in values.items()}


def convert(kj: float, unit: EnergyUnit) -> float:
    if unit == "kJ/mol":
        return kj
    if unit == "kcal/mol":
        return kj / HARTREE_TO_KJ_PER_MOL * HARTREE_TO_KCAL_PER_MOL
    return kj / HARTREE_TO_KJ_PER_MOL * HARTREE_TO_EV


def _number(value: float) -> str:
    return f"{value:g}"


def _pressure(pa: float) -> str:
    if pa == 101325:
        return "1 atm"
    if pa == 100000:
        return "1 bar"
    return f"{_number(pa)} Pa"


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _names(names: list[str], one: str, many: str) -> str:
    return f"{_join(names)} {one if len(names) == 1 else many}"


def _sentences(rows: list[tuple[str, float]], symbol: str) -> dict[EnergyUnit, str] | None:
    """"Acetaldehyde is lowest in G; vinyl alcohol is 42.01 kJ/mol higher and oxirane is 112.90
    kJ/mol higher." in each unit, with two decimals as the interface's tables show them. rows
    are (name, relative energy in kJ/mol), lowest first."""
    if len(rows) < 2:
        return None
    (first, _), rest = rows[0], rows[1:]
    head = f"{first[:1].upper()}{first[1:]} is lowest in {symbol}"
    return {unit: f"{head}; " + _join([f"{name} is {convert(value, unit):.2f} {unit} higher"
                                        for name, value in rest]) + "."
            for unit in UNITS}


def _assignment(ecp: dict[str, str]) -> str:
    return ", ".join(f"{e}: {n}" for e, n in sorted(ecp.items())) or "none"


def _group(level: str, members: list[IsomerInput], several_levels: bool) -> IsomerGroup:
    shown = method_display(members[0].method, members[0].basis)
    warnings: list[str] = []
    if several_levels:
        warnings.append("These jobs used different methods or basis sets, so energies are "
                        "compared only within each level of theory.")
    done = [m for m in members if _has_result(m)]
    formula = {m.job_id: charged_formula(m.elements or [], m.charge) for m in done}
    formulas = list(dict.fromkeys(formula.values()))
    same_formula = len(formulas) <= 1
    if not same_formula:
        warnings.append(f"The structures have different formulas or charges ("
                        f"{', '.join(formulas)}), so they are not isomers and their energies "
                        "are not compared.")
    spins = list(dict.fromkeys(spin_state(m.multiplicity) for m in done))
    if same_formula and len(spins) > 1:
        warnings.append(f"These structures have different spin states ({', '.join(spins)}), "
                        "so the ranking compares spin states as well as structures; check that "
                        "the method describes each spin state reliably.")
    grids = sorted({m.grid_level for m in done if m.grid_level is not None})
    if same_formula and len(grids) > 1:
        warnings.append(f"These jobs used different integration grids (levels "
                        f"{_join([str(g) for g in grids])}), so part of each energy difference "
                        "may come from the grids rather than the structures.")
    ecps = list(dict.fromkeys(json.dumps(m.ecp, sort_keys=True) for m in done
                              if m.ecp is not None))
    if same_formula and len(ecps) > 1:
        text = "; ".join(_assignment(json.loads(e)) for e in ecps)
        warnings.append(f"These jobs assigned effective core potentials differently ({text}), "
                        "so their energies may not be comparable.")
    thermo = [m for m in done if m.gibbs_hartree is not None and m.is_minimum is True
              and m.conditions is not None]
    seen = list(dict.fromkeys(m.conditions for m in thermo))
    same_conditions = len(seen) <= 1
    if not same_conditions:
        text = "; ".join(f"{_number(c.temperature_k)} K and {_number(c.pressure_pa)} Pa"
                         for c in seen if c is not None)
        warnings.append(f"The Gibbs energies were computed at different conditions ({text}), "
                        "so they are not compared.")
    compared = done if same_formula else []
    with_thermo = thermo if same_formula and same_conditions else []
    d_e = _relative({m.job_id: m.energy_hartree for m in compared
                     if m.energy_hartree is not None})
    d_g = _relative({m.job_id: m.gibbs_hartree for m in with_thermo
                     if m.gibbs_hartree is not None})
    d_h = _relative({m.job_id: m.enthalpy_hartree for m in with_thermo
                     if m.enthalpy_hartree is not None})
    d_ezpe = _relative({m.job_id: m.energy_hartree + m.zpe_hartree for m in compared
                        if m.is_minimum is True and m.zpe_hartree is not None
                        and m.energy_hartree is not None})
    comparable = len(d_e) >= 2
    rank_by: Literal["dG", "dE"] = (
        "dG" if comparable and all(m.job_id in d_g for m in compared) else "dE")
    ranked = d_g if rank_by == "dG" else d_e
    conditions = seen[0] if rank_by == "dG" else None
    has_g = {m.job_id for m in with_thermo}
    rank_by_reason = None
    if comparable and rank_by == "dE":
        lacking = [m for m in compared if m.job_id not in has_g]
        kinds = [([m.name for m in lacking if m.is_minimum is False], "is not a minimum",
                  "are not minima"),
                 ([m.name for m in lacking if m.is_minimum is None],
                  "had no frequency calculation", "had no frequency calculation"),
                 ([m.name for m in lacking if m.is_minimum is True and m.gibbs_hartree is None],
                  "has no thermochemistry", "have no thermochemistry")]
        parts = [_names(names, one, many) for names, one, many in kinds if names]
        reason = ("a Gibbs energy needs a frequency calculation at a minimum, and "
                  f"{_join(parts)}") if parts else ""
        if not same_conditions:
            reason = _join([p for p in (reason, "the Gibbs energies were computed at different "
                                        "conditions") if p])
        rank_by_reason = f"This group is ranked by E because {reason}."
    # Populations: jobs that ended without a result are left out; unfinished jobs hold them back.
    ended = [m for m in members if not _has_result(m) and not m.pending]
    eligible = [m for m in members if m not in ended]
    populations: dict[str, float] = {}
    population_note = None
    if conditions is not None and len(eligible) >= 2 and all(m.job_id in d_g for m in eligible):
        rt = GAS_CONSTANT_J_PER_MOL_K * conditions.temperature_k / 1000  # kJ/mol
        weights = {k: math.exp(-v / rt) for k, v in d_g.items()}
        total = sum(weights.values())
        populations = {k: w / total for k, w in weights.items()}
        population_note = (f"Boltzmann populations at {_number(conditions.temperature_k)} K "
                           "from ΔG; they assume the isomers interconvert and reach "
                           "equilibrium.")
        if ended:
            population_note += (f" They leave out {_join([m.name for m in ended])}, which "
                                "ended without a result.")
    elif comparable:
        if not same_conditions:
            population_note = ("Populations appear when every structure has a Gibbs energy at "
                               "the same temperature and pressure.")
        else:
            waiting = [m.name for m in eligible if m.job_id not in has_g and m.pending]
            without = [m.name for m in eligible if m.job_id not in has_g and not m.pending]
            parts = ([_names(waiting, "has none yet", "have none yet")] if waiting else []) + (
                [_names(without, "has none", "have none")] if without else [])
            population_note = ("Populations appear when every structure has a Gibbs energy; "
                               f"{_join(parts)}.")
    order = sorted(range(len(members)),
                   key=lambda i: (members[i].job_id not in ranked,
                                  ranked.get(members[i].job_id, 0.0), i))
    rows: list[IsomerRow] = []
    rank = 0
    for i in order:
        m = members[i]
        if m.job_id in ranked:
            rank += 1
        has = _has_result(m)
        rows.append(IsomerRow(
            job_id=m.job_id, name=m.name, formula=formula.get(m.job_id),
            spin_state=spin_state(m.multiplicity) if has else None,
            energy_hartree=m.energy_hartree, gibbs_hartree=m.gibbs_hartree,
            rank=rank if m.job_id in ranked else None,
            delta_e_kj=d_e.get(m.job_id), delta_e_zpe_kj=d_ezpe.get(m.job_id),
            delta_g_kj=d_g.get(m.job_id), delta_h_kj=d_h.get(m.job_id),
            population=populations.get(m.job_id),
            minimum_check=minimum_check(m) if has else (
                "not checked (no result yet)" if m.pending else "not checked (no result)"),
            note=_note(m), stand_in=m.stand_in))
    by_id = {m.job_id: m for m in members}
    in_order = [(by_id[r.job_id].name, ranked[r.job_id]) for r in rows if r.job_id in ranked]
    e_order = sorted(((by_id[k].name, v) for k, v in d_e.items()), key=lambda p: p[1])
    lowest = in_order[0][0] if comparable else None
    if comparable:
        first = by_id[rows[0].job_id]
        if first.is_minimum is False:
            warnings.append(f"The lowest structure, {lowest}, is not a minimum, so this ranking "
                            "may be wrong; re-optimise it before you rely on the order.")
        elif first.is_minimum is None:
            warnings.append(UNCHECKED_CAUTION)
    summary_note = None
    if same_formula and not comparable:
        if not done:
            summary_note = f"No job at {shown} has a result yet."
        else:
            more = " yet" if any(m.pending for m in members) else ""
            summary_note = (f"Only {done[0].name} has a result at {shown}, so there is nothing "
                            f"to compare at this level{more}.")
    return IsomerGroup(
        level=level, level_display=shown, rows=rows, warnings=warnings, rank_by=rank_by,
        rank_by_reason=rank_by_reason, conditions=conditions, lowest=lowest,
        sentences=_sentences(in_order, "G" if rank_by == "dG" else "E"),
        sentences_e=_sentences(e_order, "E"), summary_note=summary_note,
        population_note=population_note)


def compare(inputs: Sequence[IsomerInput]) -> list[IsomerGroup]:
    """The set's comparison, one group per method and basis set, in the order the jobs first
    use each level."""
    levels: dict[str, list[IsomerInput]] = {}
    for row in inputs:
        levels.setdefault(f"{row.method}/{row.basis}", []).append(row)
    return [_group(level, members, len(levels) > 1) for level, members in levels.items()]


def conditions_text(conditions: Conditions) -> str:
    """"298.15 K and 1 atm", for the explanation of G."""
    return f"{_number(conditions.temperature_k)} K and {_pressure(conditions.pressure_pa)}"
