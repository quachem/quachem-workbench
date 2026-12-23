import copy
from enum import StrEnum
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from .basis import check_basis_name
from .defaults import DEFAULTS
from .errors import SettingError, UnknownMethodError
from .methods import BASIS_DISPLAY, METHODS, canonical_method_name
from .nmr_step import NmrRequest, resolve_nmr
from .setting import ResolvedSetting
from .uvvis import UvVisRequest, resolve_uv_vis

Device = Literal["auto", "cpu", "gpu"]
DEVICES: tuple[str, ...] = get_args(Device)


class Task(StrEnum):
    SINGLE_POINT = "single-point"
    OPT = "opt"
    FREQ = "freq"
    OPT_FREQ = "opt-freq"


class CalculationRequest(BaseModel):
    """What the researcher asked for. Unset fields are filled by resolve()."""

    model_config = ConfigDict(extra="forbid")

    task: Task
    method: str | None = Field(default=None, min_length=1)
    basis: str | None = Field(default=None, min_length=1)
    device: Device | None = None
    scf_conv_tol: float | None = Field(default=None, gt=0)
    scf_max_cycle: int | None = Field(default=None, ge=1)
    grid_level: int | None = Field(default=None, ge=0, le=9)
    opt_max_steps: int | None = Field(default=None, ge=1)
    temperature_k: float | None = Field(default=None, gt=0)
    pressure_pa: float | None = Field(default=None, gt=0)
    symmetry_tolerance_bohr: float | None = Field(default=None, gt=0)
    uv_vis: UvVisRequest | None = None
    nmr: NmrRequest | None = None


class ResolvedCalculation(BaseModel):
    """Every setting made explicit, with where its value came from."""

    model_config = ConfigDict(frozen=True)

    task: Task
    settings: dict[str, ResolvedSetting]
    uv_vis: dict[str, ResolvedSetting] | None = None
    nmr: dict[str, ResolvedSetting] | None = None

    def value(self, key: str) -> Any:
        return self.settings[key].value

    def provisional_defaults(self) -> list[str]:
        keys = [k for k, s in self.settings.items() if s.provisional and s.origin != "user"]
        keys += [f"uv_vis.{k}" for k, s in (self.uv_vis or {}).items()
                 if s.provisional and s.origin != "user"]
        keys += [f"nmr.{k}" for k, s in (self.nmr or {}).items()
                 if s.provisional and s.origin != "user"]
        return sorted(keys)


_USER = "Set in the job input"
_PLAIN_KEYS = ("device", "scf_conv_tol", "scf_max_cycle", "grid_level", "opt_max_steps",
               "temperature_k", "pressure_pa", "symmetry_tolerance_bohr")
_HESSIAN_TASKS = (Task.FREQ, Task.OPT_FREQ)


def resolve(request: CalculationRequest) -> ResolvedCalculation:
    settings: dict[str, ResolvedSetting] = {}

    def take(key: str, user_value: Any) -> None:
        if user_value is not None:
            settings[key] = ResolvedSetting(
                value=user_value, origin="user", source=_USER, provisional=False
            )
        else:
            d = DEFAULTS[key]
            settings[key] = ResolvedSetting(
                value=copy.deepcopy(d.value), origin="default", source=d.source,
                provisional=d.provisional,
            )

    requested = request.method
    name = canonical_method_name(requested) if requested is not None else None
    if requested is None:
        take("method", None)
        name = settings["method"].value
    elif name is None:
        raise UnknownMethodError(
            f"unknown method {requested!r}; available methods: {', '.join(sorted(METHODS))}"
        )
    else:
        take("method", name)
    spec = METHODS[name]

    if spec.basis_fixed:
        if request.basis is not None and request.basis.lower() not in (
            spec.default_basis, BASIS_DISPLAY[spec.default_basis].lower()
        ):
            raise SettingError(
                f"{spec.display} is defined with {BASIS_DISPLAY[spec.default_basis]}; "
                f"a calculation in {request.basis} would not be {spec.display}"
            )
        settings["basis"] = ResolvedSetting(
            value=spec.default_basis, origin="method", source=spec.source, provisional=False
        )
        settings["ecp"] = ResolvedSetting(
            value="method-defined", origin="method", source=spec.source, provisional=False
        )
    else:
        take("basis", request.basis.lower() if request.basis is not None else None)
        check_basis_name(settings["basis"].value)
        take("ecp", None)

    settings["density_fitting"] = ResolvedSetting(
        value=spec.density_fitting, origin="method", source=spec.density_fitting_source,
        provisional=spec.density_fitting_provisional,
    )
    for key in _PLAIN_KEYS:
        take(key, getattr(request, key))
    if (request.grid_level is None and request.task in _HESSIAN_TASKS
            and spec.hessian_grid_level is not None):
        settings["grid_level"] = ResolvedSetting(
            value=spec.hessian_grid_level, origin="method",
            source=spec.hessian_grid_level_source, provisional=True,
        )
    take("optimizer", None)
    take("opt_convergence", None)
    uv_vis = resolve_uv_vis(request.uv_vis, settings) if request.uv_vis is not None else None
    nmr = resolve_nmr(request.nmr, settings) if request.nmr is not None else None
    return ResolvedCalculation(task=request.task, settings=settings, uv_vis=uv_vis, nmr=nmr)
