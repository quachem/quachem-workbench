"""The equation of state of a crystal from the jobs of a set, one for each volume
(docs/superpowers/specs/2027-01-01-equation-of-state-design.md): the [equation_of_state] table of
a job file, its defaults, and the analysis of the energies. core/eos.py has the fit, and
core/periodic_sets.py checks that the jobs share their settings.

The job runner does not import this module, so a change here leaves the engine image valid."""

import csv
import io
import math
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from .crystal import LatticeParameters, PeriodicStructure, lattice_parameters_of
from .defaults import Default
from .elements import ATOMIC_NUMBER
from .eos import EV_PER_ANGSTROM3_TO_GPA, MIN_POINTS, EosFit, fit_birch_murnaghan
from .magnetism import moment_changes
from .periodic_result import PeriodicResult
from .setting import ResolvedSetting
from .units import HARTREE_TO_EV

_ACWF = ("Seven equally spaced volumes from 94% to 106%, as in Bosoni et al., Nat. Rev. Phys. "
         "2024, 6, 45")
EOS_DEFAULTS: dict[str, Default] = {
    "points": Default(7, _ACWF),
    "range_percent": Default(6.0, _ACWF),
}
ATOMS_HELD = "The crystal's symmetry holds every atom in place, so no atom needs to relax"
ATOMS_FREE = ("The crystal's symmetry leaves atoms free to move, so they relax at each volume in "
              "a fixed cell")
# A fit whose residual is a larger share of the spread of the energies gets a warning. A
# provisional workbench choice.
MAX_RESIDUAL_SHARE = 0.01
CURVE_POINTS = 61
SHAPE_NOTE = ("The cell was scaled evenly in every direction, so its shape is the starting "
              "crystal's at every volume. In a crystal that is not cubic the shape can change "
              "under pressure, which this equation of state leaves out.")
HARTREE_TO_MEV = HARTREE_TO_EV * 1000
_SYMPREC_ANGSTROM = 1e-3  # provisional, as in the editor (chem/crystal.py)


class EquationOfStateRequest(BaseModel):
    """The [equation_of_state] table of a job file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    points: int | None = Field(default=None, ge=MIN_POINTS, le=15)
    # The volumes run from this much below the crystal's own to this much above it.
    range_percent: float | None = Field(default=None, ge=1, le=15)
    # None: the atoms relax when the symmetry leaves them free.
    relax_atoms: bool | None = None


def eos_settings(request: EquationOfStateRequest, atoms_free: bool) -> dict[str, ResolvedSetting]:
    def setting(key: str) -> ResolvedSetting:
        value, default = getattr(request, key), EOS_DEFAULTS[key]
        if value is None:
            return ResolvedSetting(value=default.value, origin="default", source=default.source,
                                   provisional=default.provisional)
        return ResolvedSetting(value=value, origin="user", source="Set in the job input",
                               provisional=False)

    relax = (ResolvedSetting(value=atoms_free, origin="default", provisional=True,
                             source=ATOMS_FREE if atoms_free else ATOMS_HELD)
             if request.relax_atoms is None else
             ResolvedSetting(value=request.relax_atoms, origin="user", provisional=False,
                             source="Set in the job input"))
    return {"points": setting("points"), "range_percent": setting("range_percent"),
            "relax_atoms": relax}


def volume_fractions(points: int, range_percent: float) -> tuple[float, ...]:
    """Equally spaced volumes as fractions of the crystal's own, smallest first."""
    half = range_percent / 100
    return tuple(round(1 - half + 2 * half * i / (points - 1), 6) for i in range(points))


def percent_text(fraction: float) -> str:
    return f"{fraction * 100:.4g}%"


class EosPoint(BaseModel):
    """One finished volume."""

    model_config = ConfigDict(frozen=True)

    name: str
    volume_fraction: float = Field(description="The volume over the starting crystal's.")
    volume_angstrom3: float = Field(description="The volume of the cell.")
    energy_hartree: float = Field(description="The energy of the cell.")
    relative_mev_per_atom: float = Field(description=(
        "The energy above the fit's minimum, or above the lowest energy without a fit."))
    residual_mev_per_atom: float | None = Field(description=(
        "The energy less the fitted curve's; null without a fit."))


class EosFitOut(BaseModel):
    """The fitted third-order Birch-Murnaghan equation of state."""

    model_config = ConfigDict(frozen=True)

    v0_angstrom3: float = Field(description="The equilibrium volume of the cell.")
    v0_per_atom_angstrom3: float
    e0_hartree: float = Field(description="The energy of the cell at V0.")
    b0_gpa: float = Field(description="The bulk modulus at V0.")
    b0_pressure_derivative: float = Field(description="B0', which has no unit.")
    rms_residual_mev_per_atom: float
    lattice: LatticeParameters = Field(description=(
        "The cell at V0, with the starting crystal's shape."))
    cubic_lattice_constant_angstrom: float | None = Field(description=(
        "The side of the conventional cubic cell at V0; null for a crystal that is not cubic."))
    curve: tuple[tuple[float, float], ...] = Field(description=(
        "The fitted curve as pairs of volume (Å³ per cell) and energy above the minimum (meV per "
        "atom), over the computed volumes."))


class EquationOfState(BaseModel):
    """The energies of a crystal at several volumes and, when they allow one, the fit."""

    model_config = ConfigDict(frozen=True)

    formula: str
    atoms: int
    planned: int = Field(description="How many volumes the set has.")
    points: tuple[EosPoint, ...]
    fit: EosFitOut | None
    warnings: tuple[str, ...] = ()
    shape_note: str | None = Field(default=None, description=(
        "What holding the shape of the cell means for a crystal that is not cubic; null for a "
        "cubic one."))


def birch_murnaghan_energy(fit: EosFit, volume_angstrom3: float) -> float:
    """The energy in hartree on the fitted curve."""
    b0 = fit.b0_gpa / EV_PER_ANGSTROM3_TO_GPA / HARTREE_TO_EV
    x = (fit.v0_angstrom3 / volume_angstrom3) ** (2 / 3)
    return fit.e0_hartree + 9 * fit.v0_angstrom3 * b0 / 16 * (
        (x - 1) ** 3 * fit.b1 + (x - 1) ** 2 * (6 - 4 * x))


def _cubic(result: PeriodicResult) -> bool:
    group = result.space_group_final or result.space_group_initial
    return group is not None and group.number >= 195


def _conventional_share(structure: PeriodicStructure) -> float | None:
    """The volume of the conventional cell over the structure's, from spglib."""
    import spglib
    import spglib.error

    # spglib's documented new behaviour, as the editor sets it: errors are raised.
    spglib.error.OLD_ERROR_HANDLING = False
    try:
        found = spglib.get_symmetry_dataset(
            (structure.lattice_vectors_angstrom, structure.fractional_coordinates(),
             [ATOMIC_NUMBER[e] for e in structure.elements]), symprec=_SYMPREC_ANGSTROM)
    except spglib.SpglibError:
        return None
    return lattice_parameters_of(found.std_lattice).volume_angstrom3 / structure.volume_angstrom3


def _fit_out(fit: EosFit, done, rms: float) -> EosFitOut:
    structure = done[0][2].final_structure
    atoms, volumes = len(structure.elements), [r.final_structure.volume_angstrom3
                                               for _, _, r in done]
    scale = (fit.v0_angstrom3 / structure.volume_angstrom3) ** (1 / 3)
    share = _conventional_share(structure) if _cubic(done[0][2]) else None
    low, high = min(volumes), max(volumes)
    curve = [low + (high - low) * i / (CURVE_POINTS - 1) for i in range(CURVE_POINTS)]
    return EosFitOut(
        v0_angstrom3=fit.v0_angstrom3, v0_per_atom_angstrom3=fit.v0_angstrom3 / atoms,
        e0_hartree=fit.e0_hartree, b0_gpa=fit.b0_gpa, b0_pressure_derivative=fit.b1,
        rms_residual_mev_per_atom=rms,
        lattice=lattice_parameters_of([[x * scale for x in row]
                                       for row in structure.lattice_vectors_angstrom]),
        cubic_lattice_constant_angstrom=(
            None if share is None else (fit.v0_angstrom3 * share) ** (1 / 3)),
        curve=tuple((v, (birch_murnaghan_energy(fit, v) - fit.e0_hartree) * HARTREE_TO_MEV / atoms)
                    for v in curve))


def _no_minimum(volumes: Sequence[float], energies: Sequence[float]) -> str:
    lowest = volumes[energies.index(min(energies))]
    if lowest == min(volumes):
        return (f"The energy is still falling at the smallest volume ({lowest:.2f} Å³), so the "
                "equilibrium volume is below the computed range. Relax the cell first "
                "(relax-cell) and start again from the relaxed crystal.")
    if lowest == max(volumes):
        return (f"The energy is still falling at the largest volume ({lowest:.2f} Å³), so the "
                "equilibrium volume is above the computed range. Relax the cell first "
                "(relax-cell) and start again from the relaxed crystal.")
    return ("The fitted curve has no single minimum between the smallest and the largest volume. "
            "Check the energies for a volume that does not follow the others.")


def _moments_warning(results: Sequence[PeriodicResult]) -> str | None:
    """The warning for a magnetic crystal whose pattern is not the same at every volume."""
    moments = [r.magnetism.atom_moments for r in results if r.magnetism is not None]
    if not any(moment_changes(a, b) or moment_changes(b, a)
               for a, b in zip(moments, moments[1:], strict=False)):
        return None
    return ("The atoms' moments follow another pattern at some volumes, so the points do not "
            "belong to one magnetic order. Each job's page has its moments.")


def _warnings(done, fit: EosFit, rms: float, spread: float) -> list[str]:
    results = [r for _, _, r in done]
    found = []
    volumes = [r.final_structure.volume_angstrom3 for r in results]
    if min(sum(v < fit.v0_angstrom3 for v in volumes),
           sum(v > fit.v0_angstrom3 for v in volumes)) < 2:
        found.append("The equilibrium volume is close to the edge of the computed volumes, so the "
                     "bulk modulus is less certain. Relax the cell and start again from the "
                     "relaxed crystal.")
    if rms > MAX_RESIDUAL_SHARE * spread:
        found.append(f"The fitted curve does not follow the points closely: the residual is "
                     f"{rms:.3g} meV per atom, more than {MAX_RESIDUAL_SHARE:.0%} of the "
                     f"{spread:.3g} meV per atom that the energies span.")
    groups = list(dict.fromkeys(r.space_group_final.symbol for r in results
                                if r.space_group_final is not None))
    if len(groups) > 1:
        found.append(f"The space group differs between volumes ({' and '.join(groups)}), so the "
                     "crystal may have changed its structure along the curve.")
    if (moments := _moments_warning(results)) is not None:
        found.append(moments)
    if len({r.provenance.dropped_basis_functions for r in results}) > 1:
        found.append("The engine dropped different numbers of basis functions at different "
                     "volumes, which can put a step in the energies.")
    if len({r.provenance.density_fitting for r in results}) > 1:
        found.append("The jobs used different density fitting at different volumes, which can "
                     "put a small step in the energies.")
    return found


def equation_of_state(done: Sequence[tuple[str, float, PeriodicResult]],
                      planned: int) -> tuple[EquationOfState, str | None]:
    """The points and the fit of finished volumes that share their settings, given as (job name,
    volume fraction, result), and the reason when there is no fit."""
    done = sorted(done, key=lambda job: job[1])
    structure = done[0][2].final_structure
    atoms = len(structure.elements)
    volumes = [r.final_structure.volume_angstrom3 for _, _, r in done]
    energies = [r.energy_hartree for _, _, r in done]
    per_atom = HARTREE_TO_MEV / atoms
    fit, reason = None, None
    if len(done) < MIN_POINTS:
        reason = (f"The fit needs at least {MIN_POINTS} finished volumes, and {len(done)} of "
                  f"{planned} {'has' if len(done) == 1 else 'have'} a completed result.")
    else:
        try:
            fit = fit_birch_murnaghan(volumes, energies)
        except ValueError:
            reason = _no_minimum(volumes, energies)
    zero = min(energies) if fit is None else fit.e0_hartree
    residuals = [None if fit is None else (e - birch_murnaghan_energy(fit, v)) * per_atom
                 for v, e in zip(volumes, energies, strict=True)]
    fitted, warnings = None, []
    if fit is not None:
        rms = math.sqrt(sum(x * x for x in residuals) / len(residuals))
        fitted = _fit_out(fit, done, rms)
        warnings = _warnings(done, fit, rms, (max(energies) - min(energies)) * per_atom)
    points = tuple(EosPoint(name=name, volume_fraction=fraction, volume_angstrom3=v,
                            energy_hartree=e, relative_mev_per_atom=(e - zero) * per_atom,
                            residual_mev_per_atom=residual)
                   for (name, fraction, _), v, e, residual in zip(done, volumes, energies,
                                                                  residuals, strict=True))
    return EquationOfState(
        formula=structure.reduced_formula, atoms=atoms, planned=planned, points=points,
        fit=fitted, warnings=tuple(warnings),
        shape_note=None if _cubic(done[0][2]) else SHAPE_NOTE), reason


def fit_lines(eos: EquationOfState) -> list[str]:
    """The fit as plain lines, for the command line and the files."""
    fit = eos.fit
    if fit is None:
        return []
    c = fit.lattice
    lines = [f"V0 = {fit.v0_angstrom3:.4f} Å³ per cell ({fit.v0_per_atom_angstrom3:.4f} Å³ per "
             "atom)"]
    if fit.cubic_lattice_constant_angstrom is not None:
        lines.append(f"cubic lattice constant at V0 = {fit.cubic_lattice_constant_angstrom:.4f} Å")
    return [*lines,
            f"cell at V0: a = {c.a_angstrom:.4f}, b = {c.b_angstrom:.4f}, c = "
            f"{c.c_angstrom:.4f} Å; α = {c.alpha_degrees:.2f}, β = {c.beta_degrees:.2f}, γ = "
            f"{c.gamma_degrees:.2f}°",
            f"B0 = {fit.b0_gpa:.2f} GPa", f"B0' = {fit.b0_pressure_derivative:.2f}",
            f"E0 = {fit.e0_hartree:.8f} hartree per cell",
            f"residual (root mean square) = {fit.rms_residual_mev_per_atom:.3g} meV per atom"]


def eos_csv(name: str, eos: EquationOfState, notes: Sequence[str]) -> str:
    """The notes, the fit and the warnings as comment lines, then one row per volume."""
    out = io.StringIO()
    about = [f"{name}: equation of state of {eos.formula}, third-order Birch-Murnaghan", *notes,
             *fit_lines(eos), *(f"warning: {w}" for w in eos.warnings),
             *([eos.shape_note] if eos.shape_note else []),
             "Volumes and energies are per cell. energy_mev_per_atom is relative to "
             + ("E0" if eos.fit else "the lowest energy")]
    for line in about:
        out.write("# " + line.replace("\n", " ") + "\n")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["job", "volume_percent", "volume_angstrom3", "energy_hartree",
                     "energy_mev_per_atom", "residual_mev_per_atom"])
    for p in eos.points:
        writer.writerow([p.name, f"{p.volume_fraction * 100:.4g}", f"{p.volume_angstrom3:.6f}",
                         f"{p.energy_hartree:.10f}", f"{p.relative_mev_per_atom:.6f}",
                         "" if p.residual_mev_per_atom is None
                         else f"{p.residual_mev_per_atom:.6f}"])
    return out.getvalue()
