"""The [periodic] table of a job file and its resolved settings
(docs/superpowers/specs/2026-12-08-periodic-dft-design.md, sections 4.2 and 5).

A periodic job computes one crystal or slab (core/crystal.py). The density-fitting scheme is not
a setting: each functional and device has one scheme that gives forces and stress there, and the
result records it (runner/periodic/scf.py).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .crystal import BULK, PeriodicStructure, kmesh_for
from .defaults import PERIODIC_DEFAULTS
from .errors import InputError
from .gth import BASIS_DISPLAY, basis_elements
from .magnetism import StartingMoments, check_moments, electrons_problem, valence_electrons
from .periodic_cost import (
    basis_functions,
    cutoff_source,
    default_cutoff,
    default_force_cutoff,
)
from .setting import ResolvedSetting

_USER = "Set in the job input"
# The evidence text of a method whose GPU-against-CPU engine test has not passed yet.
_NOT_COMPARED = ("its GPU-against-CPU engine test (tests/engine/test_engine_periodic_gpu.py) has "
                 "not passed yet")
_GPU_CASES = ("GPU-against-CPU engine tests of 2026-12-23 and 2026-12-24 "
              "(tests/engine/test_engine_periodic_gpu.py, docs/evidence/2026-12-23-periodic-gpu): ")
_GPU_PBE_D3 = _GPU_CASES + "silicon, aln, hbn, urea, bn-layer, aluminium, mgo, lif and zns"
_GPU_PBESOL_D3 = _GPU_CASES + "silicon-pbesol"
# simple-dftd3 adds D3(BJ) to a finished SCF on the CPU, so a case with it tests the functional.
_WITHOUT_D3 = ", which hold the same functional with D3(BJ) added after the SCF"
_GTH = ("Goedecker, Teter and Hutter, Phys. Rev. B 1996, 54, 1703; Hartwigsen, Goedecker and "
        "Hutter, Phys. Rev. B 1998, 58, 3641; Krack, Theor. Chem. Acc. 2005, 114, 145")


class PeriodicTask(StrEnum):
    SINGLE_POINT = "single-point"
    RELAX_ATOMS = "relax-atoms"
    RELAX_CELL = "relax-cell"


@dataclass(frozen=True)
class PeriodicMethod:
    name: str
    display: str
    xc: str  # PySCF's name of the functional, which is also simple-dftd3's
    dispersion: Literal["d3bj"] | None
    pseudopotential: str
    pseudopotential_source: str
    hybrid: bool
    source: str
    gpu_enabled: bool = False
    gpu_evidence: str = _NOT_COMPARED

    @property
    def geometry_allowed(self) -> bool:
        """Hybrids run only as the band-gap step: neither engine's hybrid stress is covered by
        a test, and the CPU engine has none."""
        return not self.hybrid


_PBE = "Perdew, Burke and Ernzerhof, Phys. Rev. Lett. 1996, 77, 3865"
_PBESOL = "Perdew et al., Phys. Rev. Lett. 2008, 100, 136406"
_D3 = ("D3(BJ): Grimme, Ehrlich and Goerigk, J. Comput. Chem. 2011, 32, 1456, with "
       "simple-dftd3's parameters")
_PSEUDO_PBE = f"The GTH pseudopotentials made for PBE: {_GTH}"
# PySCF's gth-pbesol file, like the CP2K library it comes from, holds boron alone.
_PSEUDO_PBESOL = ("The GTH pseudopotentials made for PBE, because PySCF 2.15.1 has a GTH-PBEsol "
                  f"pseudopotential for boron only: {_GTH}")
_PSEUDO_HYBRID = f"The GTH pseudopotentials made for PBE, as is usual for hybrids: {_GTH}"

PERIODIC_METHODS: dict[str, PeriodicMethod] = {m.name: m for m in (
    PeriodicMethod("pbe-d3bj", "PBE-D3(BJ)", "pbe", "d3bj", "gth-pbe", _PSEUDO_PBE, False,
                   f"{_PBE}; {_D3}",
                   gpu_enabled=True, gpu_evidence=_GPU_PBE_D3),
    PeriodicMethod("pbe", "PBE", "pbe", None, "gth-pbe", _PSEUDO_PBE, False, _PBE,
                   gpu_enabled=True,
                   gpu_evidence=_GPU_PBE_D3 + _WITHOUT_D3 + "; a cell relaxation with PBE"),
    PeriodicMethod("pbesol", "PBEsol", "pbesol", None, "gth-pbe", _PSEUDO_PBESOL, False,
                   _PBESOL,
                   gpu_enabled=True, gpu_evidence=_GPU_PBESOL_D3 + _WITHOUT_D3),
    PeriodicMethod("pbesol-d3bj", "PBEsol-D3(BJ)", "pbesol", "d3bj", "gth-pbe", _PSEUDO_PBESOL,
                   False, f"{_PBESOL}; {_D3}",
                   gpu_enabled=True, gpu_evidence=_GPU_PBESOL_D3),
    PeriodicMethod("hse06", "HSE06", "hse06", None, "gth-pbe", _PSEUDO_HYBRID, True,
                   "Heyd, Scuseria and Ernzerhof, J. Chem. Phys. 2003, 118, 8207, erratum 2006, "
                   "124, 219906; Krukau et al., J. Chem. Phys. 2006, 125, 224106",
                   gpu_enabled=True, gpu_evidence=_GPU_CASES + "silicon-hse06 and sic-hse06"),
    PeriodicMethod("pbe0", "PBE0", "pbe0", None, "gth-pbe", _PSEUDO_HYBRID, True,
                   "Adamo and Barone, J. Chem. Phys. 1999, 110, 6158",
                   gpu_enabled=True, gpu_evidence=_GPU_CASES + "silicon-pbe0 and sic-pbe0"),
)}

GeometryMethod = Literal["pbe-d3bj", "pbe", "pbesol", "pbesol-d3bj", "hse06", "pbe0"]
KMesh = tuple[int, int, int]


def _one_mesh(kmesh, density) -> None:
    if kmesh is not None and density is not None:
        raise ValueError("give kpoint_density or kmesh, and not both")
    if kmesh is not None and any(not 1 <= n <= 100 for n in kmesh):
        raise ValueError("each entry of kmesh is 1 to 100")


class BandGapRequest(BaseModel):
    """The [periodic.band_gap] table: a hybrid single point at the final structure."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    method: Literal["hse06", "pbe0"] | None = None
    kpoint_density: float | None = Field(default=None, gt=0, le=200)
    kmesh: KMesh | None = None

    @model_validator(mode="after")
    def _mesh(self) -> "BandGapRequest":
        _one_mesh(self.kmesh, self.kpoint_density)
        return self


class PeriodicRequest(BaseModel):
    """The [periodic] table of a job file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: PeriodicTask = PeriodicTask.SINGLE_POINT
    method: GeometryMethod | None = None
    basis: str | None = None
    # The k-point density in Å (n_i = ceil(density / |a_i|)), or the mesh itself.
    kpoint_density: float | None = Field(default=None, gt=0, le=200)
    kmesh: KMesh | None = None
    bands: bool = False
    band_gap: BandGapRequest | None = None
    device: Literal["auto", "cpu", "gpu"] | None = None
    # The kinetic-energy cutoff of the plane-wave mesh of the density, in hartree.
    pw_cutoff_hartree: float | None = Field(default=None, ge=20, le=10000)
    scf_conv_tol: float | None = Field(default=None, gt=0, le=1e-4)
    scf_max_cycle: int | None = Field(default=None, ge=1, le=1000)
    smearing: bool | None = None
    smearing_width_ev: float | None = Field(default=None, gt=0, le=2)
    relax_max_steps: int | None = Field(default=None, ge=1, le=2000)
    force_threshold_ev_per_angstrom: float | None = Field(default=None, gt=0, le=1)
    stress_threshold_gpa: float | None = Field(default=None, gt=0, le=10)
    keep_symmetry: bool | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "PeriodicRequest":
        _one_mesh(self.kmesh, self.kpoint_density)
        if self.method is not None and not PERIODIC_METHODS[self.method].geometry_allowed:
            display = PERIODIC_METHODS[self.method].display
            raise ValueError(f"{display} is offered for the band-gap step only; choose pbe-d3bj "
                             "for the structure and set the method in [periodic.band_gap]")
        if self.basis is not None and self.basis not in BASIS_DISPLAY:
            raise ValueError(f"{self.basis!r} is not a basis set for periodic jobs; choose one "
                             f"of {', '.join(BASIS_DISPLAY)}")
        if self.smearing_width_ev is not None and not self.smearing:
            raise ValueError("smearing_width_ev needs smearing = true")
        return self


class ResolvedPeriodic(BaseModel):
    """Every setting of a periodic job made explicit, each with where its value came from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: PeriodicTask
    settings: dict[str, ResolvedSetting]
    # The band-gap step's method, pseudopotential and k-mesh, or None without the step. Its
    # basis set, SCF settings and device request are the job's.
    band_gap: dict[str, ResolvedSetting] | None = None
    bands: bool = False
    # True when the default mesh was lowered to 12 points along a direction.
    kmesh_capped: bool = False
    # The starting moments of a magnetic crystal; left out of a job without them.
    magnetism: StartingMoments | None = Field(default=None, exclude_if=lambda v: v is None)

    def value(self, key: str) -> Any:
        return self.settings[key].value

    @property
    def method(self) -> PeriodicMethod:
        return PERIODIC_METHODS[self.value("method")]

    @property
    def band_gap_method(self) -> PeriodicMethod | None:
        return None if self.band_gap is None else PERIODIC_METHODS[self.band_gap["method"].value]

    def provisional_defaults(self) -> list[str]:
        found = [f"periodic.{k}" for k, s in self.settings.items()
                 if s.provisional and s.origin != "user"]
        found += [f"periodic.band_gap.{k}" for k, s in (self.band_gap or {}).items()
                  if s.provisional and s.origin != "user"]
        return sorted(found)


def _default(key: str, value: Any = None) -> ResolvedSetting:
    d = PERIODIC_DEFAULTS[key]
    return ResolvedSetting(value=d.value if value is None else value, origin="default",
                           source=d.source, provisional=d.provisional)


def _user(value: Any) -> ResolvedSetting:
    return ResolvedSetting(value=value, origin="user", source=_USER, provisional=False)


def _setting(key: str, value: Any) -> ResolvedSetting:
    return _default(key) if value is None else _user(value)


def _kmesh(structure: PeriodicStructure, kmesh: KMesh | None, density: float | None,
           default_key: str) -> tuple[dict[str, ResolvedSetting], bool]:
    """The k-mesh setting, the density it came from (None for a mesh the job input gives, which
    is never capped) and whether the cap lowered it. The mesh is a list, as a setting read back
    from JSON holds it."""
    if kmesh is not None:
        if structure.periodic != BULK and kmesh[2] != 1:
            raise InputError("a slab has one k-point along its vacuum direction, so the third "
                             "entry of kmesh must be 1")
        return {"kmesh": _user(list(kmesh))}, False
    chosen = _setting(default_key, density)
    mesh, capped = kmesh_for(structure, chosen.value)
    return {"kpoint_density_angstrom": chosen, "kmesh": ResolvedSetting(
        value=list(mesh), origin=chosen.origin, provisional=chosen.provisional,
        source=f"{chosen.value:g} Å divided by each cell length, rounded up"
               + (", at most 12" if capped else ""))}, capped


def _pseudopotential(method: PeriodicMethod) -> ResolvedSetting:
    return ResolvedSetting(value=method.pseudopotential, origin="method",
                           source=method.pseudopotential_source, provisional=True)


def resolve_periodic(request: PeriodicRequest, structure: PeriodicStructure,
                     magnetism: StartingMoments | None = None) -> ResolvedPeriodic:
    """Every setting of a periodic job on this structure, with its starting moments when it has
    any. Raises InputError when the basis set does not cover an element, the settings do not fit
    the task, or the electrons do not fit the moments."""
    settings: dict[str, ResolvedSetting] = {
        key: _setting(key, getattr(request, key)) for key in (
            "method", "basis", "device", "scf_conv_tol", "scf_max_cycle")}
    basis = settings["basis"].value
    missing = sorted(set(structure.elements) - basis_elements(basis))
    if missing:
        raise InputError(f"the basis set {BASIS_DISPLAY[basis]} does not cover "
                         f"{', '.join(missing)}; gth-dzvp-molopt-sr covers the most elements")
    if magnetism is not None:
        check_moments(magnetism.atom_moments, structure.elements)
    if (problem := electrons_problem(
            valence_electrons(structure.elements), magnetism, bool(request.smearing),
            basis_functions(basis, structure.elements))) is not None:
        raise InputError(problem)
    if structure.is_slab and request.task is PeriodicTask.RELAX_CELL:
        raise InputError("relax-cell would shrink a slab's vacuum; choose relax-atoms for a slab")
    if structure.fixed_atoms and request.task is PeriodicTask.RELAX_CELL:
        raise InputError("relax-cell moves every atom with the cell, so it takes no fixed atoms; "
                         "choose relax-atoms to keep some in place")
    if structure.fixed_atoms and request.keep_symmetry:
        raise InputError("keep_symmetry moves atoms onto their symmetric sites, so it cannot be "
                         "combined with fixed atoms")
    settings["pseudopotential"] = _pseudopotential(PERIODIC_METHODS[settings["method"].value])
    settings["pw_cutoff_hartree"] = (
        _user(request.pw_cutoff_hartree) if request.pw_cutoff_hartree is not None
        else ResolvedSetting(value=default_cutoff(basis, structure.elements), origin="default",
                             source=cutoff_source(basis, structure.elements), provisional=True))
    settings["force_cutoff_hartree"] = ResolvedSetting(
        value=max(default_force_cutoff(basis, structure.elements),
                  settings["pw_cutoff_hartree"].value),
        origin="default", provisional=True,
        source=("The cutoff of the mesh for the forces: the job's own, or a higher one for an "
                "element whose forces need it (docs/evidence/2026-12-23-periodic-meshes). A job on "
                "the GPU uses it for everything"))
    mesh, capped = _kmesh(structure, request.kmesh, request.kpoint_density,
                          "kpoint_density_angstrom")
    settings.update(mesh)
    settings["smearing"] = (_default("smearing") if request.smearing is None
                            else _user("fermi-dirac" if request.smearing else None))
    if request.smearing:
        settings["smearing_width_ev"] = _setting("smearing_width_ev", request.smearing_width_ev)
    if request.task is not PeriodicTask.SINGLE_POINT:
        keys = ["relax_max_steps", "force_threshold_ev_per_angstrom"]
        if request.task is PeriodicTask.RELAX_CELL:
            keys.append("stress_threshold_gpa")
        settings.update({key: _setting(key, getattr(request, key)) for key in keys})
        settings["keep_symmetry"] = (
            _user(request.keep_symmetry) if request.keep_symmetry is not None
            else _default("keep_symmetry", request.task is PeriodicTask.RELAX_CELL))
    for key in ("overlap_threshold", "dos_broadening_ev"):
        settings[key] = _default(key)
    if request.bands:
        settings["band_points_per_inverse_angstrom"] = _default(
            "band_points_per_inverse_angstrom")
    step = None
    if request.band_gap is not None:
        gap = request.band_gap
        step = {"method": _setting("band_gap_method", gap.method)}
        step["pseudopotential"] = _pseudopotential(PERIODIC_METHODS[step["method"].value])
        step.update(_kmesh(structure, gap.kmesh, gap.kpoint_density,
                           "band_gap_kpoint_density_angstrom")[0])
    return ResolvedPeriodic(task=request.task, settings=settings, band_gap=step,
                            bands=request.bands, kmesh_capped=capped, magnetism=magnetism)


class PeriodicJob(BaseModel):
    """The periodic part of a job record and bundle: the structure and every setting. A
    structure holds at most 200 atoms, so it is kept in the record itself."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    structure: PeriodicStructure
    resolved: ResolvedPeriodic
    # The job's part in an adsorption energy (core/periodic_sets.py); left out when None.
    role: Literal["combined", "slab", "adsorbate"] | None = Field(
        default=None, exclude_if=lambda v: v is None)


def prepare_periodic_job(structure: PeriodicStructure, request: PeriodicRequest,
                         magnetism: StartingMoments | None = None) -> PeriodicJob:
    return PeriodicJob(structure=structure,
                       resolved=resolve_periodic(request, structure, magnetism))
