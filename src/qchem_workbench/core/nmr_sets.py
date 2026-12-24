"""Boltzmann averages of an NMR set's conformers and the ranking of its candidates against
measured shifts (docs/decisions.md, "NMR sets"; every rule provisional).

For each candidate, conformers without a completed result with shieldings are left out with
their reason; a conformer that optimised to the same structure as a lower one is a duplicate
and gets no weight; the rest are weighted by Gibbs energies when every one of them has
thermochemistry and is a minimum, and by electronic energies otherwise. The shieldings are
averaged atom by atom and then converted and grouped as for one job (core/nmr_shifts.py).
"""

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from .nmr import ComputedGroup, MeasuredShift, boltzmann_weights, match_shifts, weighted_mean
from .nmr_level import level_of_result, same_level
from .nmr_shifts import Conversion, NmrShifts, shifts_for
from .result import Result
from .units import HARTREE_TO_KJ_PER_MOL

if TYPE_CHECKING:
    from ..chem.nmr_equivalence import EquivalenceGroup
    from ..storage.records import NmrMember

RANKING_NOTE = ("The candidates are ranked by the mean absolute difference between their "
                "computed shifts and your measured shifts. A ranking suggests which candidate "
                "fits best; an assignment needs your own evidence. The DP4 method is not "
                "applied, because its error distributions were fitted at other levels of "
                "theory.")


class ConformerRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: str
    conformer: int
    state: str
    relative_energy_kj_mol: float | None
    weight: float | None
    duplicate_of: int | None
    is_minimum: bool | None
    excluded_reason: str | None


class CandidateAverage(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    conformers: tuple[ConformerRow, ...]
    weights_from: Literal["gibbs", "electronic"] | None
    temperature_k: float | None
    shifts: NmrShifts | None
    warnings: tuple[str, ...]


class CandidateScore(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    nucleus: Literal["H", "C"]
    mae_ppm: float | None
    max_abs_ppm: float | None
    paired: int


class NmrSetAverage(BaseModel):
    model_config = ConfigDict(frozen=True)

    set_id: str
    candidates: tuple[CandidateAverage, ...]
    ranking: tuple[CandidateScore, ...]
    ranked_by: Literal["C", "H"] | None
    notes: tuple[str, ...]
    methods_sentences: str


def _excluded(member: "NmrMember", state: str, reason: str) -> ConformerRow:
    return ConformerRow(job_id=member.job_id, conformer=member.conformer, state=state,
                        relative_energy_kj_mol=None, weight=None, duplicate_of=None,
                        is_minimum=None, excluded_reason=reason)


def average_candidate(name: str, members: Sequence[tuple["NmrMember", Result | None, str]],
                      conversions: Mapping[str, Conversion],
                      groups: Sequence["EquivalenceGroup"] | None = None, *,
                      job_id: str = "") -> CandidateAverage:
    """The Boltzmann-averaged shifts of one candidate from its conformers: (member, result or
    None, job state) in conformer order. groups: the equivalence groups of the lowest
    conformer's structure; None computes them with RDKit."""
    from ..chem.conformers import same_conformer

    rows: dict[int, ConformerRow] = {}
    warnings: list[str] = []
    usable: list[tuple[NmrMember, Result]] = []
    for member, result, state in members:
        if result is None or result.status != "completed" or result.nmr is None:
            reason = ("the job failed" if state in ("failed", "cancelled") or (
                result is not None and result.status != "completed")
                      else "the job has not finished")
            if result is not None and result.status == "completed" and result.nmr is None:
                reason = "the result has no NMR shieldings"
            rows[member.conformer] = _excluded(member, state, reason)
        else:
            usable.append((member, result))
    unfinished = sum(1 for r in rows.values() if r.excluded_reason == "the job has not finished")
    usable.sort(key=lambda mr: mr[1].energy_hartree)
    if usable:
        reference_level = level_of_result(usable[0][1])
        same = []
        for member, result in usable:
            if same_level(level_of_result(result), reference_level):
                same.append((member, result))
            else:
                rows[member.conformer] = _excluded(member, "finished", "another level")
                warnings.append(f"Conformer {member.conformer} ran at another level, so it is "
                                "left out.")
        usable = same
    kept: list[tuple[NmrMember, Result]] = []
    duplicates: dict[int, int] = {}
    for member, result in usable:
        twin = next((m for m, r in kept if same_conformer(
            r.final_molecule, result.final_molecule,
            (result.energy_hartree - r.energy_hartree) * HARTREE_TO_KJ_PER_MOL)), None)
        if twin is not None:
            duplicates[member.conformer] = twin.conformer
        else:
            kept.append((member, result))
    shifts = None
    weights_from = temperature = None
    weights: dict[int, float] = {}
    energies_rel: dict[int, float] = {}
    if kept:
        minima = [r.vibrations is not None and r.vibrations.is_minimum for _, r in kept]
        gibbs = all(r.thermochemistry is not None for _, r in kept) and all(minima)
        if not gibbs:
            for (member, result), is_min in zip(kept, minima, strict=True):
                if result.vibrations is not None and not is_min:
                    warnings.append(f"Conformer {member.conformer} is not a minimum, so the "
                                    "weights use electronic energies.")
                    break
            else:
                if len(kept) > 1:
                    warnings.append("Not every conformer has frequencies, so the weights use "
                                    "electronic energies.")
        weights_from = "gibbs" if gibbs else "electronic"
        energy = [(r.thermochemistry.gibbs_hartree if gibbs else r.energy_hartree)
                  for _, r in kept]
        low = min(energy)
        rel = [(e - low) * HARTREE_TO_KJ_PER_MOL for e in energy]
        first = kept[0][1]
        temperature = (first.thermochemistry.temperature_k if gibbs
                       else first.provenance.settings["temperature_k"].value)
        w = boltzmann_weights(rel, temperature)
        for (member, _), wi, ri in zip(kept, w, rel, strict=True):
            weights[member.conformer] = wi
            energies_rel[member.conformer] = ri
        shifts = _averaged_shifts(kept, w, conversions, groups, job_id=job_id)
        if unfinished:
            total = len(members)
            warnings.append(f"{total - unfinished} of {total} conformers have finished; the "
                            "average will change.")
    for member, result in usable:
        is_min = result.vibrations.is_minimum if result.vibrations is not None else None
        rows[member.conformer] = ConformerRow(
            job_id=member.job_id, conformer=member.conformer, state="finished",
            relative_energy_kj_mol=energies_rel.get(member.conformer),
            weight=weights.get(member.conformer),
            duplicate_of=duplicates.get(member.conformer), is_minimum=is_min,
            excluded_reason=None)
    ordered = tuple(rows[m.conformer] for m, _, _ in members)
    return CandidateAverage(name=name, conformers=ordered, weights_from=weights_from,
                            temperature_k=temperature, shifts=shifts, warnings=tuple(warnings))


def _averaged_shifts(kept: Sequence[tuple["NmrMember", Result]], weights: Sequence[float],
                     conversions: Mapping[str, Conversion],
                     groups: Sequence["EquivalenceGroup"] | None, *, job_id: str) -> NmrShifts:
    """The weighted mean of every atom's tensor over the kept conformers, converted and grouped
    at the lowest conformer's structure."""
    lowest = kept[0][1]
    atoms = []
    for i, atom in enumerate(lowest.nmr.atoms):
        tensors = [r.nmr.atoms[i].tensor_ppm for _, r in kept]
        mean = tuple(tuple(weighted_mean([t[a][b] for t in tensors], weights) for b in range(3))
                     for a in range(3))
        atoms.append(atom.model_copy(update={
            "tensor_ppm": mean,
            "isotropic_ppm": weighted_mean([r.nmr.atoms[i].isotropic_ppm for _, r in kept],
                                           weights)}))
    averaged = lowest.model_copy(update={"nmr": lowest.nmr.model_copy(
        update={"atoms": tuple(atoms)})})
    rdkit_version, source, grouping_warnings = "", "", ()
    if groups is None:
        from ..chem.nmr_equivalence import GROUPING_SOURCE, equivalence_groups

        grouping = equivalence_groups(lowest.final_molecule)
        groups, rdkit_version = grouping.groups, grouping.rdkit_version
        source, grouping_warnings = GROUPING_SOURCE, grouping.warnings
    return shifts_for(averaged, conversions, groups, job_id=job_id, rdkit_version=rdkit_version,
                      grouping_source=source, warnings=grouping_warnings)


def rank_candidates(averages: Sequence[CandidateAverage],
                    measured: Mapping[str, Sequence[MeasuredShift]]
                    ) -> tuple[tuple[CandidateScore, ...], str | None]:
    """Each candidate's group shifts paired with the measured shifts of each nucleus
    (core/nmr.py, match_shifts), ranked by the 13C mean absolute difference when 13C shifts
    were measured and by the 1H one otherwise, lowest first."""
    scores: list[CandidateScore] = []
    for nucleus in ("C", "H"):
        values = list(measured.get(nucleus, ()))
        if not values:
            continue
        for avg in averages:
            groups = [] if avg.shifts is None else [
                ComputedGroup(g.key, g.atoms, g.shift_ppm) for g in avg.shifts.groups
                if g.element == nucleus and g.shift_ppm is not None]
            if not groups:
                scores.append(CandidateScore(name=avg.name, nucleus=nucleus, mae_ppm=None,
                                             max_abs_ppm=None, paired=0))
                continue
            m = match_shifts(values, groups)
            scores.append(CandidateScore(name=avg.name, nucleus=nucleus, mae_ppm=m.mae_ppm,
                                         max_abs_ppm=m.max_abs_ppm,
                                         paired=sum(p.group_key is not None for p in m.pairs)))
    ranked_by = "C" if measured.get("C") else ("H" if measured.get("H") else None)
    scores.sort(key=lambda s: (s.nucleus != ranked_by, s.nucleus,
                               s.mae_ppm if s.mae_ppm is not None else float("inf")))
    return tuple(scores), ranked_by
