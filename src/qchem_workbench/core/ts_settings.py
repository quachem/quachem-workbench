"""The [calculation.ts] and [calculation.scan] sub-tables of transition-state searches and
relaxed scans: their request models, defaults with sources, and resolvers.

Every default here is provisional until a chemist reviews it (docs/decisions.md,
"Transition-state searches"). Atom numbers are 1-based, as in the 3D editor and in geomeTRIC's
constraint files, and stored settings keep them 1-based.
"""

import copy
import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .defaults import Default
from .errors import SettingError
from .molecule import Molecule
from .setting import ResolvedSetting


class TsRequest(BaseModel):
    """What the researcher asked for in [calculation.ts]. Unset fields are filled by
    resolve_ts()."""

    model_config = ConfigDict(extra="forbid")

    irc: bool | None = None
    irc_max_steps: int | None = Field(default=None, ge=10, le=2000)
    hessian_restarts: int | None = Field(default=None, ge=0, le=3)
    guess: Literal["structure", "interpolate"] | None = None


class ScanCoordinateRequest(BaseModel):
    """One scanned coordinate: a distance in ångström, or an angle or dihedral in degrees,
    between 1-based atom numbers."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["distance", "angle", "dihedral"]
    atoms: tuple[int, ...]
    start: float
    stop: float
    points: int = Field(ge=2, le=51)


class ScanRequest(BaseModel):
    """What the researcher asked for in [calculation.scan]: one or two coordinates."""

    model_config = ConfigDict(extra="forbid")

    coordinates: list[ScanCoordinateRequest] = Field(min_length=1, max_length=2)


_GEOMETRIC = "geomeTRIC 1.1.1"
INTERPOLATION_REFUSAL = (
    "Interpolation between a reactant and a product is not available yet, because geomeTRIC "
    "1.1.1's nudged elastic band did not converge with PySCF's engine in the workbench's test "
    "(docs/evidence/2026-11-28-ts-probe). Build a guess in the 3D editor or from a relaxed scan "
    "instead.")
TS_DEFAULTS: dict[str, Default] = {
    "irc": Default(
        True, "Design 2026-11-28 section 4.4: confirming the connection is part of a correct result"
    ),
    "irc_max_steps": Default(
        300,
        "Workbench choice; the HCN to HNC IRC of the probe of "
        "2026-11-27 took 63 evaluations for both directions "
        "(docs/evidence/2026-11-27-spectroscopy-ts-probe)",
    ),
    "hessian_restarts": Default(
        0,
        "Workbench choice; the search tier measures how many failed searches one restart recovers",
    ),
}


def _fixed(value: Any, source: str) -> ResolvedSetting:
    return ResolvedSetting(value=value, origin="method", source=source, provisional=True)


TS_FIXED: dict[str, ResolvedSetting] = {
    "ts_optimizer": _fixed(
        f"{_GEOMETRIC}, transition=True (partitioned rational-function step after Bofill)",
        f"{_GEOMETRIC} geometric/step.py; design 2026-11-28 section 4.1",
    ),
    "ts_coordinate_system": _fixed(
        "tric", f"{_GEOMETRIC} default (Wang and Song, J. Chem. Phys. 2016, 144, 214108)"
    ),
    "ts_initial_hessian": _fixed(
        "analytic, at the guess", "PySCF 2.15.1 analytic Hessians; design section 4.4"
    ),
    "ts_hessian_update": _fixed(
        "MSP/Bofill", f"{_GEOMETRIC} default for transition=True (get_hessian_update_msp)"
    ),
    "ts_trust_radius_angstrom": _fixed(
        {"initial": 0.01, "maximum": 0.03}, f"{_GEOMETRIC} params.py defaults for transition=True"
    ),
    "imaginary_noise_threshold_cm1": _fixed(
        50.0, "Workbench choice; design 2026-11-28 section 4.3 and chemist question 9"
    ),
}

SCAN_FIXED: dict[str, ResolvedSetting] = {
    "scan_constraint": _fixed(
        "$set", f"{_GEOMETRIC} constraint files ($set holds a coordinate at each point's value)"
    ),
    "scan_start": _fixed(
        "previous point",
        "Workbench choice: each point starts from the optimised structure of the point before it",
    ),
    "scan_order": _fixed(
        "serpentine",
        "Workbench choice: a two-coordinate grid is visited so "
        "that each point starts from a neighbour",
    ),
}

MAX_SCAN_POINTS = 441
_ATOM_COUNT = {"distance": 2, "angle": 3, "dihedral": 4}
_COUNT_WORD = {2: "two", 3: "three", 4: "four"}
_ARTICLE = {"distance": "A distance", "angle": "An angle", "dihedral": "A dihedral"}
DISTANCE_RANGE_ANGSTROM = (0.3, 10.0)
ANGLE_RANGE_DEGREES = (1.0, 179.0)
_USER = "Set in the job input"


def resolve_ts(request: TsRequest | None) -> dict[str, ResolvedSetting]:
    request = request or TsRequest()
    if request.guess == "interpolate":
        raise SettingError(INTERPOLATION_REFUSAL)
    settings: dict[str, ResolvedSetting] = {}
    for key, default in TS_DEFAULTS.items():
        value = getattr(request, key)
        if value is not None:
            settings[key] = ResolvedSetting(
                value=value, origin="user", source=_USER, provisional=False
            )
        else:
            settings[key] = ResolvedSetting(
                value=copy.deepcopy(default.value),
                origin="default",
                source=default.source,
                provisional=default.provisional,
            )
    settings.update(TS_FIXED)
    return settings


def _check_coordinate(c: ScanCoordinateRequest) -> None:
    need = _ATOM_COUNT[c.kind]
    listed = ", ".join(str(a) for a in c.atoms)
    if len(c.atoms) != need or len(set(c.atoms)) != need:
        raise SettingError(
            f"{_ARTICLE[c.kind]} needs {_COUNT_WORD[need]} different atoms; this "
            f"one names {listed}."
        )
    if min(c.atoms) < 1:
        raise SettingError(f"Atom numbers start at 1; this {c.kind} names {listed}.")
    for value in (c.start, c.stop):
        if not math.isfinite(value):
            raise SettingError(f"The {c.kind} range must be finite numbers.")
    if c.kind == "distance":
        low, high = DISTANCE_RANGE_ANGSTROM
        if not (low <= c.start <= high and low <= c.stop <= high):
            raise SettingError(
                f"A distance scan runs between {low:g} and {high:g} Å; this one "
                f"runs from {c.start:g} to {c.stop:g} Å."
            )
    elif c.kind == "angle":
        low, high = ANGLE_RANGE_DEGREES
        if not (low <= c.start <= high and low <= c.stop <= high):
            raise SettingError(
                f"An angle scan runs between {low:g} and {high:g} degrees; this "
                f"one runs from {c.start:g} to {c.stop:g} degrees."
            )
    if c.start == c.stop:
        raise SettingError(
            f"The {c.kind} scan starts and stops at {c.start:g}; give two different values."
        )


def resolve_scan(request: ScanRequest) -> dict[str, ResolvedSetting]:
    total = 1
    for c in request.coordinates:
        _check_coordinate(c)
        total *= c.points
    if total > MAX_SCAN_POINTS:
        raise SettingError(
            f"This scan has {total} points; a scan can have at most "
            f"{MAX_SCAN_POINTS}. Use fewer points per coordinate."
        )
    coordinates = [c.model_dump(mode="json") for c in request.coordinates]
    settings = {
        "coordinates": ResolvedSetting(
            value=coordinates, origin="user", source=_USER, provisional=False
        )
    }
    settings.update(SCAN_FIXED)
    return settings


def check_scan_atoms(molecule: Molecule, scan: dict[str, ResolvedSetting]) -> None:
    """Refuse an atom number beyond the molecule."""
    n = len(molecule.elements)
    for c in scan["coordinates"].value:
        for atom in c["atoms"]:
            if atom > n:
                raise SettingError(
                    f"Atom {atom} is not in this molecule, which has {n} "
                    f"atom{'' if n == 1 else 's'}."
                )
