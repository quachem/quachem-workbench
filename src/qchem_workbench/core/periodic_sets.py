"""Comparing the energies of a periodic job set: polymorphs of one compound per formula unit, an
adsorption energy from a slab with its adsorbate, the slab alone and the adsorbate alone
(docs/superpowers/specs/2026-12-08-periodic-dft-design.md, section 6.3), the equation of state of
one crystal (core/eos_sets.py), its elastic constants (core/elastic_sets.py), or the energies of
its magnetic orders (core/magnetic_sets.py).

Two periodic energies are compared only when they come from the same method, basis set,
pseudopotential, k-point density, plane-wave cutoff and smearing. A gas-phase molecular result never
enters: its basis set and its core electrons are different."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .elastic_sets import ElasticConstants, ElasticSymmetry, elastic_constants
from .eos_sets import EquationOfState, equation_of_state
from .magnetic_sets import MagneticOrders, magnetic_orders
from .periodic_result import PeriodicResult
from .units import HARTREE_TO_EV, HARTREE_TO_KJ_PER_MOL

Role = Literal["combined", "slab", "adsorbate"]
# The settings two energies must share, with their names in the reason.
SHARED = (("method", "method"), ("basis", "basis set"), ("pseudopotential", "pseudopotential"),
          ("pw_cutoff_hartree", "plane-wave cutoff"), ("smearing", "smearing"),
          ("smearing_width_ev", "smearing width"))
NOT_PERIODIC = ("Only periodic results enter this comparison. A gas-phase result has another "
                "basis set and other core electrons.")


class PolymorphRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    space_group: str | None
    formula_units: int
    volume_per_formula_unit_angstrom3: float
    energy_hartree: float
    relative_kj_per_mol: float


class PolymorphTable(BaseModel):
    model_config = ConfigDict(frozen=True)

    formula: str
    rows: tuple[PolymorphRow, ...]


class AdsorptionEnergy(BaseModel):
    model_config = ConfigDict(frozen=True)

    combined_hartree: float
    slab_hartree: float
    adsorbate_hartree: float
    kj_per_mol: float
    ev: float


class PeriodicComparison(BaseModel):
    """The comparison of a periodic set: one of polymorphs, adsorption, equation_of_state,
    elastic_constants and magnetic_orders, or the reason there is none yet. An equation of state
    or a set of elastic constants without a fit has both."""

    model_config = ConfigDict(frozen=True)

    polymorphs: PolymorphTable | None = None
    adsorption: AdsorptionEnergy | None = None
    equation_of_state: EquationOfState | None = None
    elastic_constants: ElasticConstants | None = None
    magnetic_orders: MagneticOrders | None = None
    reason: str | None = None
    # The jobs without a completed periodic result.
    left_out: tuple[str, ...] = ()


def _value(result: PeriodicResult, key: str):
    setting = result.provenance.settings.get(key)
    return None if setting is None else setting.value


def _differ(label: str, outcome: str = "energies are not compared") -> str:
    return f"These jobs differ in their {label}, so their {outcome}."


def _not_shared(results: Sequence[object],
                outcome: str = "energies are not compared") -> str | None:
    if any(not isinstance(r, PeriodicResult) for r in results):
        return NOT_PERIODIC
    for key, label in SHARED:
        if len({_value(r, key) for r in results}) > 1:
            return _differ(label, outcome)
    if len({r.magnetism is None for r in results}) > 1:
        return ("Some of these jobs have starting moments and others have none, so their "
                f"{outcome}.")
    return None


def not_one_series(results: Sequence[object],
                   outcome: str = "energies are not compared") -> str | None:
    """Why the results of one crystal at several volumes or strains are not fitted together, or
    None. They must share their settings, their k-mesh and their device: a job on the GPU can use
    a denser plane-wave mesh (runner/periodic/scf.py)."""
    if (reason := _not_shared(results, outcome)) is not None:
        return reason
    for label, values in (("k-mesh", {r.provenance.kmesh for r in results}),
                          ("device", {r.provenance.device for r in results})):
        if len(values) > 1:
            return _differ(label, outcome)
    return None


def same_settings(a: PeriodicResult, b: PeriodicResult) -> bool:
    """Whether two results share the settings of a comparison and their k-point density."""
    return _not_shared((a, b)) is None and _value(a, "kpoint_density_angstrom") == _value(
        b, "kpoint_density_angstrom")


def comparable(results: Sequence[object]) -> str | None:
    """Why these results are not compared, or None."""
    if (reason := _not_shared(results)) is not None:
        return reason
    densities = {_value(r, "kpoint_density_angstrom") for r in results}
    if len(densities) > 1:
        return _differ("k-point density")
    if densities == {None}:
        # Meshes from the job input: the same mesh means the same density only in equal cells.
        cells = {tuple(round(c, 6) for row in r.final_structure.lattice_vectors_angstrom
                       for c in row) for r in results}
        if len(cells) > 1 or len({r.provenance.kmesh for r in results}) > 1:
            return ("These jobs name their own k-meshes, which are not the same density in "
                    "different cells. Give kpoint_density in place of kmesh to compare them.")
    return None


def polymorph_table(results: Sequence[tuple[str, PeriodicResult]]) -> PolymorphTable:
    """The energies per formula unit relative to the lowest, in kJ/mol, lowest first. The
    results must be comparable() and of one compound."""
    lowest = min(r.energy_hartree / r.final_structure.formula_units for _, r in results)
    rows = []
    for name, r in results:
        s = r.final_structure
        each = r.energy_hartree / s.formula_units
        rows.append(PolymorphRow(
            name=name, space_group=r.space_group_final.symbol if r.space_group_final else None,
            formula_units=s.formula_units,
            volume_per_formula_unit_angstrom3=s.volume_angstrom3 / s.formula_units,
            energy_hartree=r.energy_hartree,
            relative_kj_per_mol=(each - lowest) * HARTREE_TO_KJ_PER_MOL))
    return PolymorphTable(formula=results[0][1].final_structure.reduced_formula,
                          rows=tuple(sorted(rows, key=lambda row: row.relative_kj_per_mol)))


def adsorption_energy(combined: PeriodicResult, slab: PeriodicResult,
                      adsorbate: PeriodicResult) -> AdsorptionEnergy:
    """E(slab with adsorbate) - E(slab) - E(adsorbate): negative when the adsorbate binds."""
    value = combined.energy_hartree - slab.energy_hartree - adsorbate.energy_hartree
    return AdsorptionEnergy(
        combined_hartree=combined.energy_hartree, slab_hartree=slab.energy_hartree,
        adsorbate_hartree=adsorbate.energy_hartree, kj_per_mol=value * HARTREE_TO_KJ_PER_MOL,
        ev=value * HARTREE_TO_EV)


def compare_periodic(jobs: Sequence[tuple[str, Role | None, object]]) -> PeriodicComparison:
    """The comparison of (job name, role, result) triples; a result is None before the job has
    one. Jobs with roles give an adsorption energy, and the others a polymorph table."""
    done = [(name, role, r) for name, role, r in jobs if r is not None
            and getattr(r, "status", None) == "completed"]
    left_out = tuple(name for name, _, r in jobs if r is None
                     or getattr(r, "status", None) != "completed")

    def none(reason: str) -> PeriodicComparison:
        return PeriodicComparison(reason=reason, left_out=left_out)

    adsorption = any(role is not None for _, role, _ in jobs)
    if adsorption and len(done) < 3:
        return none("The adsorption energy needs the results of all three jobs.")
    if len(done) < 2:
        return none("The comparison needs at least two completed results.")
    # Before the settings, because crystals of different elements have different cutoffs too.
    if not adsorption and all(isinstance(r, PeriodicResult) for _, _, r in done) and len(
            {r.final_structure.reduced_formula for _, _, r in done}) > 1:
        return none("These crystals have different formulas, so their energies are not compared.")
    if (reason := comparable([r for _, _, r in done])) is not None:
        return none(reason)
    if adsorption:
        by_role = {role: r for _, role, r in done}
        if set(by_role) != {"combined", "slab", "adsorbate"}:
            return none("The adsorption energy needs the slab with its adsorbate, the slab "
                        "alone and the adsorbate alone.")
        return PeriodicComparison(adsorption=adsorption_energy(
            by_role["combined"], by_role["slab"], by_role["adsorbate"]))
    return PeriodicComparison(polymorphs=polymorph_table([(n, r) for n, _, r in done]),
                              left_out=left_out)


def compare_equation_of_state(
        jobs: Sequence[tuple[str, float, object]]) -> PeriodicComparison:
    """The equation of state of (job name, volume fraction, result) triples; a result is None
    before the job has one. The volumes must form one series (not_one_series)."""
    done = [job for job in jobs if getattr(job[2], "status", None) == "completed"]
    left_out = tuple(name for name, _, r in jobs if getattr(r, "status", None) != "completed")
    if not done:
        return PeriodicComparison(reason="No volume has a completed result yet.",
                                  left_out=left_out)
    if (reason := not_one_series([r for _, _, r in done])) is not None:
        return PeriodicComparison(reason=reason, left_out=left_out)
    found, reason = equation_of_state(done, len(jobs))
    return PeriodicComparison(equation_of_state=found, reason=reason, left_out=left_out)


def compare_elastic_constants(jobs: Sequence[tuple[str, int, float, object]],
                              symmetry: ElasticSymmetry) -> PeriodicComparison:
    """The elastic constants of (job name, strained component, strain, result) rows; a result is
    None before the job has one. The strained cells must form one series (not_one_series)."""
    done = [job for job in jobs if getattr(job[3], "status", None) == "completed"]
    left_out = tuple(name for name, _, _, r in jobs if getattr(r, "status", None) != "completed")
    if not done:
        return PeriodicComparison(reason="No strained cell has a completed result yet.",
                                  left_out=left_out)
    results = [r for _, _, _, r in done]
    reason = not_one_series(results, "stresses are not fitted together")
    if reason is None and any(r.stress_gpa is None for r in results):
        reason = "A finished job has no stress, so there are no elastic constants."
    if reason is not None:
        return PeriodicComparison(reason=reason, left_out=left_out)
    components = sorted({c for _, c, _, _ in jobs})
    found, reason = elastic_constants(done, len(jobs), components, symmetry)
    return PeriodicComparison(elastic_constants=found, reason=reason, left_out=left_out)


def compare_magnetic_orders(jobs: Sequence[tuple[str, str, Sequence[float], object]],
                            ) -> PeriodicComparison:
    """The energies of (job name, order, starting moments, result) rows; a result is None before
    the job has one. The orders must form one series (not_one_series) on one plane-wave mesh."""
    done = [job for job in jobs if getattr(job[3], "status", None) == "completed"]
    left_out = tuple(name for name, _, _, r in jobs if getattr(r, "status", None) != "completed")
    if len(done) < 2:
        return PeriodicComparison(reason="The comparison needs at least two finished orders.",
                                  left_out=left_out)
    results = [r for _, _, _, r in done]
    reason = not_one_series(results)
    if reason is None and len({r.provenance.pw_mesh for r in results}) > 1:
        reason = _differ("plane-wave mesh")
    if reason is not None:
        return PeriodicComparison(reason=reason, left_out=left_out)
    return PeriodicComparison(
        magnetic_orders=magnetic_orders([(name, r) for name, _, _, r in done],
                                        {order: start for _, order, start, _ in jobs}),
        left_out=left_out)
