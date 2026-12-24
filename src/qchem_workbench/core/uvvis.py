"""The [calculation.uv_vis] step: its request model, defaults with sources, and resolver."""

import copy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .basis import check_basis_name
from .defaults import DEFAULTS, Default
from .errors import SettingError
from .methods import BASIS_DISPLAY, UV_VIS_METHODS, uv_vis_method_name
from .setting import ResolvedSetting
from .solvents import SOLVENT_SOURCE, find_solvent
from .spectrum import DEFAULT_FWHM_EV


class UvVisRequest(BaseModel):
    """What the researcher asked for in the UV-Vis step. Unset fields are filled by
    resolve_uv_vis()."""

    model_config = ConfigDict(extra="forbid")

    method: str | None = Field(default=None, min_length=1)
    basis: str | None = Field(default=None, min_length=1)
    approximation: Literal["tddft", "tda"] | None = None
    states: int | None = Field(default=None, ge=1, le=50)
    min_wavelength_nm: float | None = Field(default=None, gt=50, lt=2000)
    spin: Literal["singlet", "triplet", "both"] | None = None
    conv_tol: float | None = Field(default=None, gt=0)
    max_cycle: int | None = Field(default=None, ge=1)
    grid_level: int | None = Field(default=None, ge=0, le=9)
    solvent: str | None = Field(default=None, min_length=1)
    validation_symmetry: bool | None = Field(
        default=None, description="Validation key, used by the validation suite and not "
        "offered in the interface: true builds the step's molecule with point-group symmetry "
        "and labels each state with its irreducible representation. The excitation energies "
        "do not change. On the CPU, PySCF 2.15.1's full TDDFT solver can stop with an error "
        "when the molecule has symmetry: it does for tetrazine, with a broadcast mismatch in "
        "pyscf/tdscf/_lr_eig.py. A TDA job of tetrazine with this key runs on the CPU.")


VALIDATION_SYMMETRY_SOURCE = ("Validation key: the validation suite asks for state labels "
                              "(UV-Vis tier B)")

_TD = "PySCF 2.15.1 default"
UV_VIS_DEFAULTS: dict[str, Default] = {
    "method": Default("cam-b3lyp",
        "Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51; design 2026-11-28 section "
        "2.2"),
    "basis": Default("def2-tzvp",
        "Spec section 4 (the default basis of the higher-level methods); design section 2.2"),
    "approximation": Default("tddft",
        "Full linear response keeps the Thomas-Reiche-Kuhn sum rule in a complete basis "
        "(design section 2.3)"),
    "states": Default(10,
        "Design section 2.3: the visible and near-UV range of a medium-sized organic "
        "molecule"),
    "extra_states": Default(3,
        "Workbench choice: the probe of 2026-11-27 showed a Davidson solver missing a root "
        "when it asked only for the reported number (docs/evidence/"
        "2026-11-27-spectroscopy-ts-probe); design section 2.3"),
    "max_states": Default(50, "Workbench limit for min_wavelength_nm, design section 2.3"),
    "min_wavelength_nm": Default(None,
        "Design section 2.3: unset, so the state count decides", provisional=False),
    "spin": Default("singlet",
        "Spin-allowed absorption comes from singlet states (design section 2.3)"),
    "conv_tol": Default(1e-5,
        f"{_TD} (tdscf_rhf_TDA_conv_tol, pyscf/tdscf/rhf.py); the probe showed 1e-8 is often "
        "not reached"),
    "max_cycle": Default(100, f"{_TD} (tdscf_rhf_TDA_max_cycle, pyscf/tdscf/rhf.py)"),
    "grid_level": Default(3, f"{_TD} (dft.gen_grid.Grids.level)"),
    "solvent": Default(None,
        "Workbench choice: the gas phase unless the job names the solvent of the "
        "measurement, because the workbench cannot know it (this plan, 'Points this plan "
        "settles' 2)"),
    "solvent_model": Default("IEF-PCM",
        "Cancès, Mennucci and Tomasi, J. Chem. Phys. 1997, 107, 3032; workbench choice "
        "among the engines' PCM variants"),
    "solvation": Default("non-equilibrium",
        "Cossi and Barone, J. Chem. Phys. 2000, 112, 2427; the engines' default for TDDFT() "
        "and TDA() (PySCF 2.15.1 solvent/_attach_solvent.py; GPU4PySCF 1.9.2 "
        "solvent/tdscf/pcm.py)"),
    "pcm_radii": Default("modified Bondi × 1.2",
        "PySCF 2.15.1 and GPU4PySCF 1.9.2 PCM defaults (solvent/pcm.py: modified_Bondi, "
        "vdw_scale = 1.2)"),
    "pcm_lebedev_order": Default(29,
        "PySCF 2.15.1 and GPU4PySCF 1.9.2 PCM default (lebedev_order = 29)"),
    "pcm_discretisation": Default("SWIG",
        "Lange and Herbert, J. Chem. Phys. 2010, 133, 244111; the engines' default "
        "surface_discretization_method"),
}

_USER = "Set in the job input"
_GROUND_SCF = "the ground-state SCF settings of the same job"
_GAS = "gas phase: no solvent model"
_DF_SOURCE = "Workbench choice: exact Coulomb and exchange; provisional"
_PCM_KEYS = ("solvent_model", "solvation", "pcm_radii", "pcm_lebedev_order", "pcm_discretisation")


def resolve_uv_vis(
    request: UvVisRequest, ground: dict[str, ResolvedSetting]
) -> dict[str, ResolvedSetting]:
    settings: dict[str, ResolvedSetting] = {}

    def take(key: str, user_value: Any) -> None:
        if user_value is not None:
            settings[key] = ResolvedSetting(
                value=user_value, origin="user", source=_USER, provisional=False
            )
        else:
            d = UV_VIS_DEFAULTS[key]
            settings[key] = ResolvedSetting(
                value=copy.deepcopy(d.value), origin="default", source=d.source,
                provisional=d.provisional,
            )

    if request.method is None:
        take("method", None)
        method = UV_VIS_METHODS[settings["method"].value]
    else:
        name, note = uv_vis_method_name(request.method)
        method = UV_VIS_METHODS[name]
        take("method", name)
        if note is not None:
            settings["method_resolution"] = ResolvedSetting(
                value=note, origin="method", source="Design section 1.3", provisional=False
            )

    if method.basis_fixed:
        if request.basis is not None and request.basis.lower() not in (
            method.default_basis, BASIS_DISPLAY[method.default_basis].lower()
        ):
            raise SettingError(
                f"{method.display} is defined with {BASIS_DISPLAY[method.default_basis]}; "
                f"a calculation in {request.basis} would not be {method.display}"
            )
        settings["basis"] = ResolvedSetting(
            value=method.default_basis, origin="method", source=method.source, provisional=False
        )
        settings["ecp"] = ResolvedSetting(
            value="method-defined", origin="method", source=method.source, provisional=False
        )
    else:
        take("basis", request.basis.lower() if request.basis is not None else None)
        check_basis_name(settings["basis"].value)
        d = DEFAULTS["ecp"]
        settings["ecp"] = ResolvedSetting(
            value=d.value, origin="default", source=d.source, provisional=d.provisional
        )

    settings["density_fitting"] = ResolvedSetting(
        value=False, origin="method", source=_DF_SOURCE, provisional=True
    )
    for key in ("approximation", "states", "min_wavelength_nm", "spin", "conv_tol",
                "max_cycle", "grid_level"):
        take(key, getattr(request, key))
    take("extra_states", None)
    take("max_states", None)
    for key in ("scf_conv_tol", "scf_max_cycle"):
        settings[key] = ResolvedSetting(
            value=ground[key].value, origin="default", source=_GROUND_SCF,
            provisional=ground[key].provisional,
        )

    if request.solvent is None:
        take("solvent", None)
        for key in (*_PCM_KEYS, "epsilon", "epsilon_optical"):
            settings[key] = ResolvedSetting(
                value=None, origin="default", source=_GAS, provisional=False
            )
    else:
        solvent = find_solvent(request.solvent)
        take("solvent", solvent.name)
        for key in _PCM_KEYS:
            take(key, None)
        settings["epsilon"] = ResolvedSetting(
            value=solvent.epsilon, origin="method", source=SOLVENT_SOURCE, provisional=False
        )
        settings["epsilon_optical"] = ResolvedSetting(
            value=solvent.refractive_index ** 2, origin="method", source=SOLVENT_SOURCE,
            provisional=False,
        )
    # A setting of its own only when a validation job asks for labels, so the resolved settings
    # of every other job, and the defaults the interface shows, are unchanged.
    if request.validation_symmetry:
        settings["validation_symmetry"] = ResolvedSetting(
            value=True, origin="user", source=VALIDATION_SYMMETRY_SOURCE, provisional=False
        )
    return settings


_DISPLAY_SOURCE = ("Workbench display choice (docs/decisions.md, \"UV-Vis display defaults\"; "
                   "design section 2.5)")


def uv_vis_defaults() -> dict[str, Default]:
    """The step's defaults and the display defaults the job page and the exports start with:
    the broadening width (fwhm_ev) and the energy shift (shift_ev)."""
    return {**UV_VIS_DEFAULTS,
            "fwhm_ev": Default(DEFAULT_FWHM_EV, f"{_DISPLAY_SOURCE}: Gaussian broadening on the "
                               "energy axis"),
            "shift_ev": Default(0.0, f"{_DISPLAY_SOURCE}: no shift unless the researcher sets "
                                "one")}


# The fewest Ritz vectors the Davidson solve of a TD calculation follows and expands in each
# iteration: PySCF 2.15.1's MAX_SPACE_INC (pyscf/tdscf/_lr_eig.py), which the workbench applies
# on both engines (davidson_space_inc), and which a saved script applies too.
MIN_SPACE_INC = 20
SPACE_INC_FACTOR = 2


def davidson_space_inc(nstates: int) -> int:
    """The MAX_SPACE_INC the step gives the engine's Davidson solver for nstates roots: twice the
    roots, and at least MIN_SPACE_INC. Both engines' solvers follow max(nstates,
    min(MAX_SPACE_INC, half the vector length)) Ritz vectors (eigh and real_eig in
    pyscf/tdscf/_lr_eig.py and gpu4pyscf/tdscf/_lr_eig.py). GPU4PySCF 1.9.2 sets MAX_SPACE_INC
    to None (pyscf/gpu4pyscf pull request 704), so its solver followed only the requested roots,
    and a root whose Ritz value started above them was never expanded: benzene's bright E1u pair
    was missing from GPU spectra (docs/evidence/2026-12-09-uv-vis-davidson-space). Twice the
    roots is a workbench choice, provisional; at ten roots or fewer the value is PySCF's own."""
    return max(MIN_SPACE_INC, SPACE_INC_FACTOR * nstates)


# Provisional: when a reported state does not converge within the step's max_cycle Davidson
# iterations, the step runs that spin again with RETRY_CYCLE_FACTOR times as many iterations
# (300 for the default of 100), and if a state still does not converge, once more with
# RETRY_EXTRA_STATES more roots as well, because a root that will not settle is often close to
# one just above the computed window. Only the requested states are reported (docs/decisions.md,
# "Retrying unconverged excited states").
RETRY_CYCLE_FACTOR = 3
RETRY_EXTRA_STATES = 5
