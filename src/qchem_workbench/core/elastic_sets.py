"""The elastic constants of a crystal from the jobs of a set, one for each strained cell
(docs/superpowers/specs/2027-01-01-elastic-constants-design.md): the [elastic_constants] table of
a job file, its defaults, and the analysis of the stresses. core/elastic.py has the symmetry, the
fit and the conventions for stress and strain, and core/periodic_sets.py checks that the jobs
share their settings.

The job runner does not import this module, so a change here leaves the engine image valid."""

import csv
import io
from collections.abc import Sequence
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .crystal import LatticeParameters, PeriodicStructure, lattice_parameters_of
from .defaults import PERIODIC_DEFAULTS, Default
from .elastic import (
    MIN_STRAINS,
    VOIGT_NAMES,
    ElasticFit,
    IndependentConstants,
    Symmetry,
    constants_at,
    crystal_system,
    eigenvalues,
    fit_constants,
    independent_constants,
    polycrystal_moduli,
    symmetry_of,
    to_voigt,
)
from .elements import ATOMIC_NUMBER
from .periodic_result import PeriodicResult, SpaceGroup
from .setting import ResolvedSetting

ELASTIC_DEFAULTS: dict[str, Default] = {
    "max_strain_percent": Default(1.0, (
        "Strains of -1%, -0.5%, 0.5% and 1%, four magnitudes between -1% and 1% as in de Jong et "
        "al., Sci. Data 2015, 2, 150009")),
    "force_threshold_ev_per_angstrom": Default(0.002, (
        "Below the default of a relaxation, because the force left on the atoms goes into the "
        "shear constants: at 0.023 eV/Å silicon's C44 could be 5.5 GPa too high, and at 0.002 "
        "eV/Å 0.5 GPa (docs/evidence/2027-01-01-elastic-force-threshold)")),
}
# The strains of each component, as fractions of the largest.
STEPS = (-1.0, -0.5, 0.5, 1.0)
# Provisional workbench choices, each for a warning. The residual of the fit as a share of the
# largest change of stress:
MAX_RESIDUAL_SHARE = 0.01
# and the difference between a constant from the smaller strains and from the larger ones, as a
# share of the constant and of the largest constant. Both must be passed, because the error of the
# plane-wave mesh makes a large share of a small constant.
MAX_SLOPE_DIFFERENCE = 0.05
MIN_SLOPE_DIFFERENCE = 0.01
# A starting crystal whose stress is above the threshold of a cell relaxation is not relaxed.
MAX_STARTING_STRESS_GPA: float = PERIODIC_DEFAULTS["stress_threshold_gpa"].value
AXES_NOTE = ("The constants are in the axes of the conventional cell: x along a, and z "
             "perpendicular to a and b.")
_SYMPREC_ANGSTROM = 1e-3  # provisional, as in the editor (chem/crystal.py)
Row = tuple[float, float, float]
Axes = tuple[Row, Row, Row]
Voigt = tuple[float, float, float, float, float, float]
Entry = Literal["independent", "dependent", "zero"]


class ElasticConstantsRequest(BaseModel):
    """The [elastic_constants] table of a job file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Each component is strained by this much and by half of it, in both directions.
    max_strain_percent: float | None = Field(default=None, ge=0.2, le=3)


def _default(key: str) -> ResolvedSetting:
    default = ELASTIC_DEFAULTS[key]
    return ResolvedSetting(value=default.value, origin="default", source=default.source,
                           provisional=default.provisional)


def elastic_settings(request: ElasticConstantsRequest) -> dict[str, ResolvedSetting]:
    value = request.max_strain_percent
    return {"max_strain_percent": _default("max_strain_percent") if value is None else (
        ResolvedSetting(value=value, origin="user", source="Set in the job input",
                        provisional=False))}


def elastic_force_threshold() -> ResolvedSetting:
    """The force threshold of every strained cell when the [periodic] table sets none."""
    return _default("force_threshold_ev_per_angstrom")


def strain_values(max_strain_percent: float) -> tuple[float, ...]:
    """The strains of each component as fractions, smallest first."""
    return tuple(round(max_strain_percent / 100 * step, 9) for step in STEPS)


def strain_text(component: int, strain: float) -> str:
    return f"{VOIGT_NAMES[component - 1]} strain {strain * 100:+.4g}%"


class ElasticSymmetry(BaseModel):
    """The symmetry of the starting crystal, kept with the job set so that the fit uses the axes
    the cells were strained in."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    space_group: SpaceGroup
    crystal_system: str
    conventional_cell: LatticeParameters
    axes: Axes = Field(description=(
        "The rotation from the crystal's own Cartesian axes to those of the conventional cell."))
    rotations: tuple[Axes, ...] = Field(min_length=1, description=(
        "The rotations of the point group in the axes of the conventional cell, each also "
        "standing for its product with the inversion."))

    def constants(self) -> IndependentConstants:
        return independent_constants(self.rotations)


def _rows(matrix) -> Axes:
    return tuple(tuple(round(float(x), 12) + 0.0 for x in row) for row in matrix)


def elastic_symmetry(structure: PeriodicStructure) -> ElasticSymmetry:
    """Raises ValueError when spglib finds no symmetry."""
    found: Symmetry = symmetry_of(
        structure.lattice_vectors_angstrom, structure.fractional_coordinates(),
        [ATOMIC_NUMBER[e] for e in structure.elements], _SYMPREC_ANGSTROM)
    return ElasticSymmetry(
        space_group=SpaceGroup(symbol=found.symbol, number=found.number),
        crystal_system=crystal_system(found.number),
        conventional_cell=lattice_parameters_of(found.conventional_lattice),
        axes=_rows(found.axes), rotations=tuple(_rows(r) for r in found.rotations))


class ElasticPoint(BaseModel):
    """One finished strained cell."""

    model_config = ConfigDict(frozen=True)

    name: str
    component: int = Field(ge=1, le=6, description=(
        "The strained component in Voigt's order: xx, yy, zz, yz, xz, xy."))
    strain: float = Field(description=(
        "The strain tensor's component, so a shear of 0.01 has ε_yz = ε_zy = 0.01."))
    stress_gpa: Voigt = Field(description=(
        "The stress in the axes of the constants, in Voigt's order; positive when the cell wants "
        "to shrink."))
    residual_gpa: Voigt | None = Field(description=(
        "The stress less the fitted one; null without a fit."))


class ElasticConstant(BaseModel):
    """One independent constant."""

    model_config = ConfigDict(frozen=True)

    name: str
    value_gpa: float
    standard_error_gpa: float = Field(description="From the residuals of the fit.")
    smaller_strains_gpa: float | None = Field(description=(
        "The constant from the smaller strains alone; null when one of them is missing."))
    larger_strains_gpa: float | None = Field(description=(
        "The constant from the larger strains alone; null when one of them is missing."))


class PolycrystalModuli(BaseModel):
    """The averages for a polycrystal (Hill, Proc. Phys. Soc. A 1952, 65, 349)."""

    model_config = ConfigDict(frozen=True)

    bulk_voigt_gpa: float
    bulk_reuss_gpa: float
    bulk_hill_gpa: float
    shear_voigt_gpa: float
    shear_reuss_gpa: float
    shear_hill_gpa: float
    young_gpa: float = Field(description="Young's modulus from Hill's averages.")
    poisson: float = Field(description="Poisson's ratio from Hill's averages.")


class ElasticFitOut(BaseModel):
    """The fitted elastic constants."""

    model_config = ConfigDict(frozen=True)

    matrix_gpa: tuple[Voigt, ...] = Field(description="C_ij, six rows of six.")
    entries: tuple[tuple[Entry, ...], ...] = Field(description=(
        "What the symmetry makes of each entry of the matrix: a constant of its own, a value "
        "that follows from the others, or zero."))
    constants: tuple[ElasticConstant, ...]
    starting_stress_gpa: Voigt = Field(description="The fitted stress at zero strain.")
    rms_residual_gpa: float
    eigenvalues_gpa: Voigt
    stable: bool = Field(description=(
        "True when every eigenvalue is positive, the condition for mechanical stability."))
    moduli: PolycrystalModuli | None = Field(description="Null for a crystal that is not stable.")


class EosBulkModulus(BaseModel):
    """The bulk modulus of an equation of state of the same crystal with the same settings."""

    model_config = ConfigDict(frozen=True)

    set_id: str
    name: str
    b0_gpa: float


class ElasticConstants(BaseModel):
    """The stresses of a crystal's strained cells and, when they allow one, the fit."""

    model_config = ConfigDict(frozen=True)

    formula: str
    space_group: SpaceGroup
    crystal_system: str
    conventional_cell: LatticeParameters
    axes_note: str
    axes: Axes = Field(description=(
        "The rotation from the starting crystal's own Cartesian axes to those of the constants."))
    components: tuple[int, ...] = Field(description=(
        "The strained components in Voigt's order, counted from 1."))
    planned: int = Field(description="How many strained cells the set has.")
    points: tuple[ElasticPoint, ...]
    fit: ElasticFitOut | None
    warnings: tuple[str, ...] = ()
    equations_of_state: tuple[EosBulkModulus, ...] = Field(default=(), description=(
        "The project's equations of state of the same starting crystal with the same settings. "
        "They scale the cell evenly, so their bulk modulus compares with Voigt's average."))


def _entries(constants: IndependentConstants) -> tuple[tuple[Entry, ...], ...]:
    used = abs(constants.matrices).max(axis=0) > 0
    return tuple(tuple(
        "independent" if (min(i, j), max(i, j)) in constants.entries
        else "dependent" if used[i, j] else "zero" for j in range(6)) for i in range(6))


def _voigt(values) -> Voigt:
    return tuple(float(x) for x in values)


def _fit_out(constants: IndependentConstants, fit: ElasticFit, smaller, larger) -> ElasticFitOut:
    roots = eigenvalues(fit.matrix)
    stable = bool(roots[0] > 0)
    moduli = None
    if stable:
        m = polycrystal_moduli(fit.matrix)
        moduli = PolycrystalModuli(
            bulk_voigt_gpa=m.bulk_voigt, bulk_reuss_gpa=m.bulk_reuss, bulk_hill_gpa=m.bulk_hill,
            shear_voigt_gpa=m.shear_voigt, shear_reuss_gpa=m.shear_reuss,
            shear_hill_gpa=m.shear_hill, young_gpa=m.young, poisson=m.poisson)
    return ElasticFitOut(
        matrix_gpa=tuple(_voigt(row) for row in fit.matrix), entries=_entries(constants),
        constants=tuple(ElasticConstant(
            name=name, value_gpa=float(fit.values[k]),
            standard_error_gpa=float(fit.standard_errors[k]),
            smaller_strains_gpa=None if smaller is None else float(smaller[k]),
            larger_strains_gpa=None if larger is None else float(larger[k]))
            for k, name in enumerate(constants.names)),
        starting_stress_gpa=_voigt(fit.starting_stress), rms_residual_gpa=fit.rms_residual,
        eigenvalues_gpa=_voigt(roots), stable=stable, moduli=moduli)


def _too_few(done, components: Sequence[int], planned: int) -> str | None:
    short = [c for c in components if sum(k == c for _, k, _, _ in done) < MIN_STRAINS]
    if not short:
        return None
    return (f"The fit needs at least {MIN_STRAINS} finished strains of each component, and "
            f"{' and '.join(VOIGT_NAMES[c - 1] for c in short)} "
            f"{'has' if len(short) == 1 else 'have'} fewer ({len(done)} of {planned} jobs "
            f"{'has' if len(done) == 1 else 'have'} a completed result).")


def _warnings(results: Sequence[PeriodicResult], fit: ElasticFitOut, change: float) -> list[str]:
    found = []
    if not fit.stable:
        found.append("The matrix has an eigenvalue that is not positive, so these constants "
                     "describe a crystal that is not mechanically stable. The averages for a "
                     "polycrystal are left out.")
    if fit.rms_residual_gpa > MAX_RESIDUAL_SHARE * change:
        found.append(f"The stresses do not follow the strains closely: the residual is "
                     f"{fit.rms_residual_gpa:.3g} GPa, more than {MAX_RESIDUAL_SHARE:.0%} of the "
                     f"largest change of stress, {change:.3g} GPa.")
    largest = max(abs(c.value_gpa) for c in fit.constants)
    apart = [c for c in fit.constants
             if c.smaller_strains_gpa is not None and c.larger_strains_gpa is not None
             and abs(c.smaller_strains_gpa - c.larger_strains_gpa) > max(
                 MAX_SLOPE_DIFFERENCE * abs(c.value_gpa), MIN_SLOPE_DIFFERENCE * largest)]
    if apart:
        found.append("The smaller and the larger strains give different constants: " + "; ".join(
            f"{c.name} {c.smaller_strains_gpa:.1f} and {c.larger_strains_gpa:.1f} GPa"
            for c in apart) + ". The stress may not be linear at these strains, or the atoms, the "
            "k-mesh or the plane-wave mesh may not be converged well enough.")
    if len({r.provenance.dropped_basis_functions for r in results}) > 1:
        found.append("The engine dropped different numbers of basis functions at different "
                     "strains, which can put a step in the stress.")
    if len({r.provenance.density_fitting for r in results}) > 1:
        found.append("The jobs used different density fitting at different strains, which can "
                     "put a small step in the stress.")
    return found


def elastic_constants(done: Sequence[tuple[str, int, float, PeriodicResult]], planned: int,
                      components: Sequence[int], symmetry: ElasticSymmetry,
                      ) -> tuple[ElasticConstants, str | None]:
    """The stresses and the fit of finished strained cells that share their settings, given as
    (job name, component, strain, result), and the reason when there is no fit."""
    done = sorted(done, key=lambda job: (job[1], job[2]))
    axes = np.array(symmetry.axes)
    strains = [(c, e) for _, c, e, _ in done]
    stresses = np.array([to_voigt(axes @ np.array(r.stress_gpa) @ axes.T)
                         for _, _, _, r in done])
    fitted, residuals, warnings = None, None, []
    reason = _too_few(done, components, planned)
    if reason is None:
        constants = symmetry.constants()
        fit = fit_constants(constants, strains, stresses)
        start = float(abs(fit.starting_stress).max())
        if start > MAX_STARTING_STRESS_GPA:
            reason = (f"The starting crystal has a stress of {start:.2f} GPa, above the "
                      f"{MAX_STARTING_STRESS_GPA:g} GPa of a relaxed cell, so no constants are "
                      "given. Relax the cell with the same settings (relax-cell) and start again "
                      "from the relaxed crystal.")
        else:
            sizes = sorted({round(abs(e), 9) for _, e in strains})
            fitted = _fit_out(constants, fit, *(
                constants_at(constants, strains, stresses, size)
                for size in (sizes[0], sizes[-1])))
            residuals = fit.residuals
            warnings = _warnings([r for _, _, _, r in done], fitted,
                                 float(abs(stresses - fit.starting_stress).max()))
    points = tuple(ElasticPoint(
        name=name, component=c, strain=e, stress_gpa=_voigt(stresses[k]),
        residual_gpa=None if residuals is None else _voigt(residuals[k]))
        for k, (name, c, e, _) in enumerate(done))
    return ElasticConstants(
        formula=done[0][3].final_structure.reduced_formula, space_group=symmetry.space_group,
        crystal_system=symmetry.crystal_system, conventional_cell=symmetry.conventional_cell,
        axes_note=AXES_NOTE, axes=symmetry.axes, components=tuple(components), planned=planned,
        points=points, fit=fitted, warnings=tuple(warnings)), reason


def elastic_lines(found: ElasticConstants) -> list[str]:
    """The crystal and the fit as plain lines, for the command line and the files."""
    c = found.conventional_cell
    lines = [f"space group: {found.space_group.symbol} ({found.space_group.number}), "
             f"{found.crystal_system}", found.axes_note,
             f"conventional cell: a = {c.a_angstrom:.4f}, b = {c.b_angstrom:.4f}, c = "
             f"{c.c_angstrom:.4f} Å; α = {c.alpha_degrees:.2f}, β = {c.beta_degrees:.2f}, γ = "
             f"{c.gamma_degrees:.2f}°"]
    fit = found.fit
    if fit is None:
        return lines
    lines += [f"{k.name} = {k.value_gpa:.2f} GPa (standard error {k.standard_error_gpa:.2g})"
              for k in fit.constants]
    lines.append("C_ij in GPa, rows and columns in the order xx, yy, zz, yz, xz, xy:")
    lines += ["  " + " ".join(f"{x + 0.0:9.2f}" for x in row) for row in fit.matrix_gpa]
    if (m := fit.moduli) is not None:
        lines += [f"bulk modulus: Voigt {m.bulk_voigt_gpa:.2f}, Reuss {m.bulk_reuss_gpa:.2f}, "
                  f"Hill {m.bulk_hill_gpa:.2f} GPa",
                  f"shear modulus: Voigt {m.shear_voigt_gpa:.2f}, Reuss {m.shear_reuss_gpa:.2f}, "
                  f"Hill {m.shear_hill_gpa:.2f} GPa",
                  f"Young's modulus = {m.young_gpa:.2f} GPa, Poisson's ratio = {m.poisson:.3f} "
                  "(from Hill's averages)"]
    lines += [f"mechanically stable: {'yes' if fit.stable else 'no'} (smallest eigenvalue "
              f"{fit.eigenvalues_gpa[0]:.2f} GPa)",
              f"residual (root mean square) = {fit.rms_residual_gpa:.3g} GPa"]
    lines += [f"bulk modulus from {e.name}: {e.b0_gpa:.2f} GPa, which compares with Voigt's "
              "average" for e in found.equations_of_state]
    return lines


def elastic_csv(name: str, found: ElasticConstants, notes: Sequence[str]) -> str:
    """The notes, the fit and the warnings as comment lines, then one row per strained cell."""
    out = io.StringIO()
    about = [f"{name}: elastic constants of {found.formula}", *notes, *elastic_lines(found),
             *(f"warning: {w}" for w in found.warnings),
             "Stresses are positive when the cell wants to shrink. strain_percent is the strain "
             "tensor's component, so the Voigt strain of a shear is twice as large."]
    for line in about:
        out.write("# " + line.replace("\n", " ") + "\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["job", "component", "strain_percent",
                     *(f"stress_{n}_gpa" for n in VOIGT_NAMES),
                     *(f"residual_{n}_gpa" for n in VOIGT_NAMES)])
    for p in found.points:
        writer.writerow([p.name, VOIGT_NAMES[p.component - 1], f"{p.strain * 100:.4g}",
                         *(f"{x:.6f}" for x in p.stress_gpa),
                         *([""] * 6 if p.residual_gpa is None
                           else (f"{x:.6f}" for x in p.residual_gpa))])
    return out.getvalue()
