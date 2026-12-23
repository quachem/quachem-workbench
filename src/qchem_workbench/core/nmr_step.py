"""The [calculation.nmr] step: its request model, defaults with sources, and resolver.

The step computes GIAO shielding tensors at the job's final structure with its own SCF in the
gas phase (docs/decisions.md, "NMR shifts, groups and conformers").
"""

import copy
from collections.abc import Iterable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .basis import basis_elements, check_basis_covers, check_basis_name, display_name
from .defaults import DEFAULTS, Default
from .errors import SettingError
from .methods import NMR_METHODS, nmr_method_name
from .setting import ResolvedSetting


class NmrRequest(BaseModel):
    """What the researcher asked for in the NMR step. Unset fields are filled by
    resolve_nmr()."""

    model_config = ConfigDict(extra="forbid")

    method: str | None = Field(default=None, min_length=1)
    basis: str | None = Field(default=None, min_length=1)
    grid_level: int | None = Field(default=None, ge=0, le=9)
    scf_conv_tol: float | None = Field(default=None, gt=0)
    scf_conv_tol_grad: float | None = Field(default=None, gt=0)


_SCF_SOURCE = (
    "Workbench choice: acetone's B3LYP/pcSseg-1 shieldings differed by up to 1.2e-2 ppm between "
    "the CPU and the GPU with PySCF's default SCF tolerances for the job (energy 1e-9 hartree, "
    "orbital gradient its square root), and by 7.6e-5 ppm with an energy tolerance of 1e-10 "
    "hartree and an orbital-gradient tolerance of 1e-6; the GPU does not reach 1e-12 hartree "
    "(docs/evidence/2026-11-28-nmr-probe, scf-tolerance.txt)")

NMR_DEFAULTS: dict[str, Default] = {
    "method": Default(
        "b3lyp",
        "Lodewyk, Siebert and Tantillo, Chem. Rev. 2012, 112, 1839; design 2026-11-28 section 3.2",
    ),
    "basis": Default(
        "pcsseg-2", "Jensen, J. Chem. Theory Comput. 2015, 11, 132; design section 3.2"
    ),
    "grid_level": Default(3, "PySCF 2.15.1 default (dft.gen_grid.Grids.level)"),
    "scf_conv_tol": Default(1e-10, _SCF_SOURCE),
    "scf_conv_tol_grad": Default(1e-6, _SCF_SOURCE),
    "gauge": Default(
        "giao",
        "Ditchfield, Mol. Phys. 1974, 27, 789; Wolinski, Hinton and Pulay, J. Am. Chem. Soc. "
        "1990, 112, 8251; the default of both engines",
    ),
    "shift_nuclei": Default(
        ("H", "C"),
        "Design section 3.3: 1H and 13C first; other nuclei show shieldings until a reference "
        "compound and a validation set exist for each",
    ),
}

# The plain name of each setting of the step, as the interface and the command line print it.
NMR_SETTING_LABELS = {
    "method": "NMR method", "basis": "NMR basis set", "grid_level": "NMR integration grid",
    "gauge": "gauge origin", "shift_nuclei": "nuclei with shifts",
    "scf_conv_tol": "NMR SCF energy convergence",
    "scf_conv_tol_grad": "NMR SCF gradient convergence",
}

_USER = "Set in the job input"
_GROUND_SCF = "the ground-state SCF settings of the same job"
_DF_SOURCE = "Workbench choice: exact Coulomb and exchange; provisional"


def resolve_nmr(
    request: NmrRequest, ground: dict[str, ResolvedSetting]
) -> dict[str, ResolvedSetting]:
    settings: dict[str, ResolvedSetting] = {}

    def take(key: str, user_value: Any) -> None:
        if user_value is not None:
            settings[key] = ResolvedSetting(
                value=user_value, origin="user", source=_USER, provisional=False
            )
        else:
            d = NMR_DEFAULTS[key]
            settings[key] = ResolvedSetting(
                value=copy.deepcopy(d.value),
                origin="default",
                source=d.source,
                provisional=d.provisional,
            )

    if request.method is None:
        take("method", None)
    else:
        name, note = nmr_method_name(request.method)
        take("method", name)
        if note is not None:
            settings["method_resolution"] = ResolvedSetting(
                value=note, origin="method", source="Design section 1.3", provisional=False
            )
    take("basis", request.basis.lower() if request.basis is not None else None)
    check_basis_name(settings["basis"].value)
    d = DEFAULTS["ecp"]
    settings["ecp"] = ResolvedSetting(
        value=d.value, origin="default", source=d.source, provisional=d.provisional
    )
    settings["density_fitting"] = ResolvedSetting(
        value=False, origin="method", source=_DF_SOURCE, provisional=True
    )
    d = NMR_DEFAULTS["gauge"]
    settings["gauge"] = ResolvedSetting(
        value=d.value, origin="method", source=d.source, provisional=True
    )
    take("shift_nuclei", None)
    take("grid_level", request.grid_level)
    take("scf_conv_tol", request.scf_conv_tol)
    take("scf_conv_tol_grad", request.scf_conv_tol_grad)
    for key in ("scf_max_cycle",):
        settings[key] = ResolvedSetting(
            value=ground[key].value,
            origin="default",
            source=_GROUND_SCF,
            provisional=ground[key].provisional,
        )
    return settings


def check_nmr_basis_covers(step: dict[str, ResolvedSetting], elements: Iterable[str]) -> None:
    """Refuse a molecule with an element the step's basis set does not define, and suggest
    def2-TZVP, which defines every element up to radon."""
    basis = step["basis"].value
    elements = list(elements)
    covered = basis_elements(basis)
    if covered is not None:
        missing = sorted(set(elements) - covered)
        if missing:
            raise SettingError(
                f"{display_name(basis)} does not cover {', '.join(missing)}; the shieldings "
                "need a basis set that defines every element. def2-TZVP covers them (with "
                "effective core potentials beyond krypton)."
            )
    check_basis_covers(basis, elements)


def nmr_method_display(step: dict[str, ResolvedSetting]) -> str:
    return NMR_METHODS[step["method"].value].display
