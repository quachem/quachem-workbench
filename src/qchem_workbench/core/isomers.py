"""The comparison of a job set's energies (spec section 2, job 2): which structure is lowest.

Energies are compared only when they are comparable: the same method and basis set, the same
formula, and for Gibbs energies and enthalpies the same temperature and pressure and a structure
that is a minimum. The interface, `qcw sets show` and the mock API (web/app/src/api/mock/
isomers.ts) print the same comparison; tests/fixtures/isomer-comparison.json holds the cases
both implementations must reproduce.

Chemistry choices, provisional until the chemist collaborator's review (docs/decisions.md, "Job-set
comparison (provisional)"):
- The rows are ranked by ΔG when every row with a result has one, and otherwise by ΔE.
- ΔE+ZPE and ΔH are given for minima with thermochemistry.
- Boltzmann populations come from ΔG at the temperature the engine computed G at,
  exp(-ΔG/RT) / Σ exp(-ΔG/RT), with R from CODATA 2018; they are given only when the group has
  two rows or more and every row has a ΔG, because a missing structure could hold most of the
  population.
- ΔG, ΔH and ΔE+ZPE are given for a subset of the compared rows only when the subset has two
  rows or more, because a value relative to itself alone says nothing.
"""

import math
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .molecule import hill_formula
from .units import HARTREE_TO_KJ_PER_MOL

# CODATA 2018, https://physics.nist.gov/cgi-bin/cuu/Value?r (exact since the 2019 SI).
GAS_CONSTANT_J_PER_MOL_K = 8.314462618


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
    # None when the job has no completed result yet.
    elements: list[str] | None
    energy_hartree: float | None
    gibbs_hartree: float | None = None
    zpe_hartree: float | None = None
    enthalpy_hartree: float | None = None
    conditions: Conditions | None = None
    is_minimum: bool | None = None
    # As the engine stores them: negative numbers, in cm-1.
    imaginary_frequencies_cm1: list[float] = Field(default_factory=list)


class IsomerRow(BaseModel):
    job_id: str
    name: str
    formula: str | None
    energy_hartree: float | None
    gibbs_hartree: float | None
    rank: int | None = Field(description="1 for the lowest structure in the group's ranking; "
                             "null for a row without the ranked energy.")
    delta_e_kj: float | None = Field(description="E relative to the lowest E, in kJ/mol.")
    delta_e_zpe_kj: float | None = Field(description=(
        "E + ZPE relative to the lowest, in kJ/mol, for minima with thermochemistry "
        "(provisional)."))
    delta_g_kj: float | None = Field(description="G relative to the lowest G, in kJ/mol.")
    delta_h_kj: float | None = Field(description=(
        "H relative to the lowest H, in kJ/mol, for minima with thermochemistry at the same "
        "conditions (provisional)."))
    population: float | None = Field(description=(
        "Boltzmann population (0..1) from ΔG at the Gibbs energies' temperature; null unless "
        "every row of the group has a ΔG (provisional)."))
    minimum_check: str
    note: str | None


class IsomerGroup(BaseModel):
    level: str = Field(description="method/basis of the group's jobs.")
    rows: list[IsomerRow]
    warnings: list[str]
    rank_by: Literal["dG", "dE"]
    conditions: Conditions | None = Field(description=(
        "The temperature and pressure of the Gibbs energies, when the group's are compared."))
    lowest: str | None = Field(description="The name of the lowest structure in the ranking.")
    sentence: str | None = Field(description="The ranking in one sentence, by rank_by.")
    sentence_e: str | None = Field(description="The ranking in one sentence, by E.")
    population_note: str | None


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


def _note(row: IsomerInput) -> str | None:
    if row.energy_hartree is None or row.elements is None:
        return "no result yet"
    if row.is_minimum is False:
        return "not a minimum, so no Gibbs energy"
    if row.is_minimum is None:
        return "no frequencies, so no Gibbs energy"
    if row.gibbs_hartree is None:
        return "no thermochemistry"
    return None


def _relative(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    low = min(values.values())
    return {k: (v - low) * HARTREE_TO_KJ_PER_MOL for k, v in values.items()}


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


def _sentence(rows: list[tuple[str, float]], symbol: str) -> str | None:
    """"Acetaldehyde is lowest in G; vinyl alcohol is 42.0 kJ/mol higher and oxirane is 112.9
    kJ/mol higher." rows are (name, relative energy in kJ/mol), lowest first."""
    if not rows:
        return None
    (first, _), rest = rows[0], rows[1:]
    head = f"{first[:1].upper()}{first[1:]} is lowest in {symbol}"
    if not rest:
        return head + "."
    gaps = [f"{name} is {value:.1f} kJ/mol higher" for name, value in rest]
    return f"{head}; {_join(gaps)}."


def _group(level: str, members: list[IsomerInput], several_levels: bool) -> IsomerGroup:
    warnings: list[str] = []
    if several_levels:
        warnings.append("These jobs used different methods or basis sets, so energies are "
                        "compared only within each level of theory.")
    done = [m for m in members if m.energy_hartree is not None and m.elements is not None]
    formulas = list(dict.fromkeys(hill_formula(m.elements or []) for m in done))
    same_formula = len(formulas) <= 1
    if not same_formula:
        warnings.append(f"The structures have different formulas ({', '.join(formulas)}), so "
                        "they are not isomers and their energies are not compared.")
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
    def relative(values: dict[str, float]) -> dict[str, float]:
        # A value relative to itself alone says nothing beside rows ranked another way, so a
        # subset of the compared rows needs at least two members.
        return _relative(values) if len(values) >= 2 or len(values) == len(compared) else {}

    d_e = _relative({m.job_id: m.energy_hartree for m in compared if m.energy_hartree is not None})
    d_g = relative({m.job_id: m.gibbs_hartree for m in with_thermo
                    if m.gibbs_hartree is not None})
    d_h = relative({m.job_id: m.enthalpy_hartree for m in with_thermo
                    if m.enthalpy_hartree is not None})
    d_ezpe = relative({m.job_id: m.energy_hartree + m.zpe_hartree for m in compared
                       if m.is_minimum is True and m.zpe_hartree is not None
                       and m.energy_hartree is not None})
    rank_by: Literal["dG", "dE"] = (
        "dG" if compared and all(m.job_id in d_g for m in compared) else "dE")
    ranked = d_g if rank_by == "dG" else d_e
    conditions = seen[0] if with_thermo and rank_by == "dG" else None
    populations: dict[str, float] = {}
    if conditions is not None and len(members) >= 2 and all(m.job_id in d_g for m in members):
        rt = GAS_CONSTANT_J_PER_MOL_K * conditions.temperature_k / 1000  # kJ/mol
        weights = {k: math.exp(-v / rt) for k, v in d_g.items()}
        total = sum(weights.values())
        populations = {k: w / total for k, w in weights.items()}
    order = sorted(range(len(members)),
                   key=lambda i: (members[i].job_id not in ranked,
                                  ranked.get(members[i].job_id, 0.0), i))
    rows: list[IsomerRow] = []
    rank = 0
    for i in order:
        m = members[i]
        if m.job_id in ranked:
            rank += 1
        rows.append(IsomerRow(
            job_id=m.job_id, name=m.name,
            formula=hill_formula(m.elements) if m.elements is not None else None,
            energy_hartree=m.energy_hartree, gibbs_hartree=m.gibbs_hartree,
            rank=rank if m.job_id in ranked else None,
            delta_e_kj=d_e.get(m.job_id), delta_e_zpe_kj=d_ezpe.get(m.job_id),
            delta_g_kj=d_g.get(m.job_id), delta_h_kj=d_h.get(m.job_id),
            population=populations.get(m.job_id),
            minimum_check=minimum_check(m) if m.job_id in {d.job_id for d in done}
            else "not checked (no result yet)",
            note=_note(m)))
    by_name = {m.job_id: m.name for m in members}
    in_order = [(by_name[r.job_id], ranked[r.job_id]) for r in rows if r.job_id in ranked]
    e_order = sorted(((by_name[k], v) for k, v in d_e.items()), key=lambda p: p[1])
    lowest = in_order[0][0] if in_order else None
    if lowest is not None:
        first = next(m for m in members if m.job_id == rows[0].job_id)
        if first.is_minimum is False:
            warnings.append(f"The lowest structure, {lowest}, is not a minimum, so this ranking "
                            "may be wrong; re-optimise it before you rely on the order.")
    return IsomerGroup(
        level=level, rows=rows, warnings=warnings, rank_by=rank_by, conditions=conditions,
        lowest=lowest, sentence=_sentence(in_order, "G" if rank_by == "dG" else "E"),
        sentence_e=_sentence(e_order, "E"),
        population_note=(f"Boltzmann populations at {_number(conditions.temperature_k)} K from "
                         "ΔG; they assume the isomers interconvert and reach equilibrium."
                         if populations and conditions is not None else None))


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
