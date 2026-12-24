"""1H and 13C chemical shifts from a result's shieldings, with the conversion that produced each
nucleus's shifts (docs/decisions.md, "NMR shifts, groups and conformers").

δ = σ(TMS) − σ against TMS optimised and computed at the same levels, or δ = (σ − b)/m from a
regression. Other nuclei show shieldings only. Equivalent atoms are averaged in their groups.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from .nmr import group_mean, shift_from_regression, shift_from_tms
from .nmr_level import NmrLevel, level_of_result, same_level
from .nmr_regressions import (
    PUBLISHED_REGRESSIONS_FILE,
    REGRESSIONS_FILE,
    published_regressions,
    regression_for,
)
from .result import Result

if TYPE_CHECKING:
    from ..chem.nmr_equivalence import EquivalenceGroup

SHIFT_NUCLEI = ("H", "C")
GAS_PHASE_NOTE = ("These are gas-phase shifts. Measured shifts depend on the solvent, which these "
                  "values do not include.")
POLICIES = ("auto", "tms", "regression")


class TmsConversion(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["tms"] = "tms"
    job_id: str
    result_id: str
    level: str
    sigma_h_ppm: float  # the mean over TMS's 12 hydrogens
    sigma_c_ppm: float  # the mean over TMS's 4 carbons


class RegressionConversion(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["regression", "published"]
    nucleus: Literal["H", "C"]
    slope: float
    intercept: float
    rmsd_ppm: float | None
    source: str
    citation: str | None = None
    provisional: bool = True
    # The workbench's own fit: its leave-one-out RMSD over the DELTA50 shifts it was fitted to,
    # and their number. None for a published regression.
    loo_rmsd_ppm: float | None = None
    n: int | None = None


Conversion = TmsConversion | RegressionConversion


class AtomShift(BaseModel):
    model_config = ConfigDict(frozen=True)

    atom: int
    element: str
    shielding_ppm: float
    shift_ppm: float | None
    group: str


class GroupShift(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    element: str
    atoms: tuple[int, ...]
    count: int
    shielding_ppm: float
    shift_ppm: float | None
    reason: str


class NmrShifts(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: str
    level: str
    phase: Literal["gas"] = "gas"
    conversions: dict[Literal["H", "C"], TmsConversion | RegressionConversion]
    atoms: tuple[AtomShift, ...]
    groups: tuple[GroupShift, ...]
    grouping_source: str
    rdkit_version: str
    warnings: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class NmrDisplay:
    """The conversions a job's NMR view uses, which the methods paragraph states."""

    conversions: Mapping[str, Conversion] | None = None


def tms_conversion(reference: Result, reference_job_id: str, level: NmrLevel) -> TmsConversion:
    """The mean 1H and 13C shieldings of a finished TMS reference at `level`."""
    if reference.nmr is None:
        raise ValueError("the TMS reference has no shieldings")
    if not same_level(level_of_result(reference), level):
        raise ValueError("the TMS reference was computed at another level")
    hs = [a.isotropic_ppm for a in reference.nmr.atoms if a.element == "H"]
    cs = [a.isotropic_ppm for a in reference.nmr.atoms if a.element == "C"]
    if len(hs) != 12 or len(cs) != 4:
        raise ValueError("the TMS reference does not hold 12 hydrogens and 4 carbons")
    return TmsConversion(job_id=reference_job_id, result_id=reference.result_id,
                         level=level.label(), sigma_h_ppm=sum(hs) / 12, sigma_c_ppm=sum(cs) / 4)


def _shift(sigma: float, element: str, conversions: Mapping[str, Conversion]) -> float | None:
    conv = conversions.get(element)
    if conv is None:
        return None
    if isinstance(conv, TmsConversion):
        return shift_from_tms(sigma, conv.sigma_h_ppm if element == "H" else conv.sigma_c_ppm)
    return shift_from_regression(sigma, conv.slope, conv.intercept)


def shifts_for(result: Result, conversions: Mapping[str, Conversion],
               groups: Sequence["EquivalenceGroup"], *, job_id: str, rdkit_version: str = "",
               grouping_source: str = "", warnings: Sequence[str] = (),
               notes: Sequence[str] = ()) -> NmrShifts:
    """Shifts per atom and per group. Raises ValueError when a TMS conversion comes from another
    level than the result's."""
    if result.nmr is None:
        raise ValueError("the result has no NMR shieldings")
    level = level_of_result(result)
    for nucleus, conv in conversions.items():
        if nucleus not in SHIFT_NUCLEI:
            raise ValueError(f"the workbench gives shifts only for 1H and 13C, not {nucleus}")
        if isinstance(conv, TmsConversion) and conv.level != level.label():
            raise ValueError(f"the TMS reference for {nucleus} was computed at another level "
                             f"({conv.level}) than the result ({level.label()})")
        if isinstance(conv, RegressionConversion) and conv.nucleus != nucleus:
            raise ValueError(f"the regression for {conv.nucleus} cannot convert {nucleus}")
    sigma = {a.atom: a.isotropic_ppm for a in result.nmr.atoms}
    group_of = {a: g.key for g in groups for a in g.atoms}
    if sorted(group_of) != sorted(sigma):
        raise ValueError("the equivalence groups must hold every atom of the result once")
    atoms = tuple(AtomShift(atom=a.atom, element=a.element, shielding_ppm=a.isotropic_ppm,
                            shift_ppm=_shift(a.isotropic_ppm, a.element, conversions),
                            group=group_of[a.atom])
                  for a in result.nmr.atoms)
    out_groups = []
    for g in groups:
        mean = group_mean(sigma, g.atoms)
        out_groups.append(GroupShift(key=g.key, element=g.element, atoms=tuple(g.atoms),
                                     count=len(g.atoms), shielding_ppm=mean,
                                     shift_ppm=_shift(mean, g.element, conversions),
                                     reason=g.reason))
    return NmrShifts(job_id=job_id, level=level.label(),
                     conversions={k: v for k, v in conversions.items()},
                     atoms=atoms, groups=tuple(out_groups), grouping_source=grouping_source,
                     rdkit_version=rdkit_version, warnings=tuple(warnings),
                     notes=(*notes, GAS_PHASE_NOTE))


def _regression_conversion(reg, *, published: bool) -> RegressionConversion:
    if published:
        return RegressionConversion(kind="published", nucleus=reg.nucleus, slope=reg.slope,
                                    intercept=reg.intercept, rmsd_ppm=None,
                                    source=f"{reg.source} (computed with {reg.program})",
                                    citation=reg.citation)
    return RegressionConversion(kind="regression", nucleus=reg.nucleus, slope=reg.slope,
                                intercept=reg.intercept, rmsd_ppm=reg.rmsd_ppm,
                                source=reg.source, provisional=reg.provisional,
                                loo_rmsd_ppm=reg.loo_rmsd_ppm, n=reg.n)


# The workbench's comparison of shifts against TMS with DELTA50's measured shifts: the mean
# absolute 13C error of the four levels was 5.0 to 8.9 ppm (docs/evidence/2026-12-24-nmr-delta50).
TMS_13C_WARNING = ("In the workbench's comparison with the measured shifts of DELTA50, 13C shifts "
                   "taken directly against TMS were 5 to 9 ppm off on average, depending on the "
                   "method, so treat them as rough.")


def fitted_line_note(name: str, conv: RegressionConversion) -> str:
    """How a nucleus's shifts come from the workbench's fitted line, with its error."""
    error = (f", with a leave-one-out RMSD of {conv.loo_rmsd_ppm:.2f} ppm over its {conv.n} "
             "shifts" if conv.loo_rmsd_ppm is not None and conv.n else "")
    return (f"{name} shifts use the workbench's line fitted to the measured shifts of DELTA50 "
            f"(Cohen et al., Molecules 2023){error}. That error comes from the small molecules "
            "in CDCl3 the line was fitted to, so larger or flexible molecules may be further off.")


def choose_conversions(result: Result, *, policy: str, tms: TmsConversion | None,
                       regressions_path: Path = REGRESSIONS_FILE,
                       published_path: Path = PUBLISHED_REGRESSIONS_FILE,
                       ) -> tuple[dict[str, Conversion], list[str]]:
    """The conversion of each nucleus by the policy, and notes that say which and why. "auto"
    takes a fitted regression that applies and otherwise TMS; "tms" and "regression" take only
    that one; "published:<id>" takes that published regression for its nucleus and the automatic
    choice for the other. A nucleus without an available conversion gets none (no shifts).
    A regression applies across devices: tier A0 of the NMR validation and the GPU-against-CPU
    engine test bound the difference of a shielding between the GPU and the CPU at 1e-3 ppm for
    the methods enabled on the GPU (docs/evidence/2026-11-28-nmr-gpu-agreement), far below a
    regression's error. Methods not enabled on the GPU run on the CPU only."""
    level = level_of_result(result)
    published_id = policy.split(":", 1)[1] if policy.startswith("published:") else None
    if policy not in POLICIES and published_id is None:
        raise ValueError(f"unknown conversion {policy!r}; choose auto, tms, regression or "
                         "published:<id>")
    conversions: dict[str, Conversion] = {}
    notes: list[str] = []
    matched_published = False
    for nucleus in SHIFT_NUCLEI:
        name = "1H" if nucleus == "H" else "13C"
        if published_id is not None:
            found = [r for r in published_regressions(level, nucleus, published_path)
                     if r.id == published_id]
            if found:
                conversions[nucleus] = _regression_conversion(found[0], published=True)
                matched_published = True
                notes.append(f"{name} shifts use the published regression of {found[0].citation}.")
                continue
        reg, why = (regression_for(level, nucleus, regressions_path)
                    if policy in ("auto", "regression") or published_id else (None, None))
        if reg is not None:
            conversions[nucleus] = _regression_conversion(reg, published=False)
            notes.append(fitted_line_note(name, conversions[nucleus]))
            continue
        if policy == "regression":
            notes.append(f"{name}: {why}")
            continue
        if tms is not None:
            conversions[nucleus] = tms
            if why:
                notes.append(f"No fitted regression applies to this level for {name} yet, so "
                             "its shifts are taken against TMS computed at the same level.")
            else:
                notes.append(f"{name} shifts are taken against TMS computed at the same level.")
            if nucleus == "C":
                notes.append(TMS_13C_WARNING)
    if published_id is not None and not matched_published:
        raise ValueError(f"the published regression {published_id!r} was not fitted at this "
                         f"job's levels ({level.label()})")
    return conversions, notes


GAS_PHASE_EXPORT_LINE = "Gas-phase values; measured shifts depend on the solvent."


def conversion_sentence(shifts: NmrShifts, nucleus: str) -> str:
    """How the nucleus's shifts were obtained, in one sentence, for exports."""
    name = "1H" if nucleus == "H" else "13C"
    conv = shifts.conversions.get(nucleus)
    if conv is None:
        return (f"No {name} shifts: no TMS reference or regression at {shifts.level} is "
                "available yet, so only shieldings are given.")
    if isinstance(conv, TmsConversion):
        sigma = conv.sigma_h_ppm if nucleus == "H" else conv.sigma_c_ppm
        text = (f"{name} shifts relative to tetramethylsilane optimised and computed at "
                f"{shifts.level} (sigma = {sigma:.4f} ppm, job {conv.job_id}).")
        return text + (f" {TMS_13C_WARNING}" if nucleus == "C" else "")
    if conv.kind == "published":
        whose = f"published by {conv.citation}"
    else:
        whose = "fitted by the workbench to the measured shifts of DELTA50"
        if conv.loo_rmsd_ppm is not None and conv.n:
            whose += (f" (leave-one-out RMSD {conv.loo_rmsd_ppm:.2f} ppm over the {conv.n} "
                      "shifts it was fitted to)")
    return (f"{name} shifts from the linear regression delta = (sigma - {conv.intercept:.4f}) / "
            f"({conv.slope:.6f}) {whose}, at {shifts.level}.")


def _rows(shifts: NmrShifts, nucleus: str) -> list[GroupShift]:
    rows = [g for g in shifts.groups if g.element == nucleus]
    return sorted(rows, key=lambda g: (g.shift_ppm is None,
                                       -(g.shift_ppm if g.shift_ppm is not None
                                         else -g.shielding_ppm)))


def nmr_csv(shifts: NmrShifts, nucleus: str, *, header: Sequence[str] = ()) -> str:
    """The groups of one nucleus as CSV, highest shift first, with comment lines that state the
    source, the conversion and the gas phase."""
    lines = [f"# {h}" for h in header]
    lines += [f"# {conversion_sentence(shifts, nucleus)}", f"# {GAS_PHASE_EXPORT_LINE}",
              "group,atoms,element,count,shielding_ppm,shift_ppm"]
    for g in _rows(shifts, nucleus):
        shift = "" if g.shift_ppm is None else f"{g.shift_ppm:.4f}"
        lines.append(f"{g.key},{' '.join(str(a + 1) for a in g.atoms)},{g.element},{g.count},"
                     f"{g.shielding_ppm:.4f},{shift}")
    return "\n".join(lines) + "\n"


def nmr_jcamp(shifts: NmrShifts, nucleus: str, *, title: str) -> str:
    """The shifts of one nucleus as a JCAMP-DX 5.01 peak table: shift and number of atoms."""
    observe = "^1H" if nucleus == "H" else "^13C"
    lines = [f"##TITLE={title}", "##JCAMP-DX=5.01", "##DATA TYPE=NMR PEAK TABLE",
             f"##.OBSERVE NUCLEUS={observe}", "##XUNITS=PPM", "##YUNITS=ATOMS",
             f"##$QCW CONVERSION={conversion_sentence(shifts, nucleus)}", "##$QCW PHASE=gas",
             "##PEAK TABLE=(XY..XY)"]
    lines += [f"{g.shift_ppm:.4f},{g.count}" for g in _rows(shifts, nucleus)
              if g.shift_ppm is not None]
    lines.append("##END=")
    return "\n".join(lines) + "\n"
