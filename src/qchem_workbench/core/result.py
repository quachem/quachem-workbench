import functools
import json
import math
import os
import tempfile
import typing
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    computed_field,
    model_validator,
)

from .bundle import EngineEnvironment, EngineImage, check_runs_in
from .calculation import ResolvedSetting, Task
from .edit_history import EditHistory
from .methods import METHODS
from .molecule import Molecule
from .safe_files import read_result_file
from .stationary import StationaryPoint, classify_stationary_point

if TYPE_CHECKING:  # core/script_result.py imports this module
    from .script_result import ScriptResult

FailureReason = Literal[
    "scf_not_converged", "optimisation_not_converged", "gpu_out_of_memory",
    "device_unavailable", "gpu_unavailable", "engine_error", "engine_crashed",
    "engine_patch_record_invalid", "excited_states_not_converged", "ground_state_unstable",
    # A cluster's own environment lacks a package version the calculation needs
    # (core/engine_features.py).
    "engine_version_unsupported",
    # A QM/MM job whose setup its own checks refuse (core/qmmm.py, check_setup).
    "qmmm_setup_invalid",
    # A transition-state search that did not reach a saddle point (runner/ts.py), and a relaxed
    # scan none of whose points converged (runner/scan.py).
    "ts_search_not_converged", "scan_not_converged",
    # The coupled-perturbed equations of the NMR shielding calculation did not converge.
    "nmr_not_converged",
    # Periodic jobs (runner/periodic): a relaxation that ran out of steps, a cell without a band
    # gap that ran without smearing, a basis set too close to linear dependence in the cell, a
    # slab with a dipole across its vacuum, and a plane-wave mesh too large for the job's memory.
    "relaxation_not_converged", "looks_metallic", "linear_dependence", "slab_dipole",
    "not_enough_memory",
]


class GpuInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    compute_capability: str
    total_memory_bytes: int
    concurrent_managed_access: bool
    driver_version: int
    runtime_version: int


class GpuMemoryUse(BaseModel):
    """The job's share of its GPU's memory and how much of it CuPy's pool used
    (runner/gpu_memory.py; docs/decisions.md, "GPU memory per job")."""

    model_config = ConfigDict(frozen=True)

    card_bytes: int = Field(ge=0, description="The GPU's memory.")
    budget_bytes: int = Field(ge=0, description=(
        "The job's share of the GPU's memory, CuPy's pool and the memory outside it together."))
    pool_limit_bytes: int = Field(ge=0, description="The limit set on CuPy's memory pool.")
    source: Literal["target", "automatic"] = Field(description=(
        "Where the share comes from: the target's GPU memory setting, or the default."))
    jobs_per_gpu: int = Field(ge=1, description="The jobs the target lets share one GPU.")
    desktop: bool = Field(description=(
        "True when the default left room for a desktop on the same GPU (a local target)."))
    largest_pool_bytes: int = Field(ge=0, description=(
        "The largest size of CuPy's pool that the runner saw while the job ran."))


class EngineMemory(BaseModel):
    """The memory PySCF planned for (its max_memory) and the job's memory it was taken from
    (runner/memory.py; docs/decisions.md, "Job memory")."""

    model_config = ConfigDict(frozen=True)

    max_memory_mb: int = Field(ge=1, description="PySCF's max_memory, in MB.")
    limit_mb: int = Field(ge=0, description="The memory the job could use, in MB.")
    source: Literal["cgroup", "slurm", "system"] = Field(description=(
        "Where limit_mb comes from: the job's cgroup limit, the memory Slurm gave the job, or "
        "the memory the computer had available."))


class EnginePatch(BaseModel):
    """A patch that the engine image applied to one of its dependencies, as the image's record
    (/opt/qcw/engine-patches.json) states it."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="The patch's name, for example libxc-host-memory or "
                      "pyscf-krylov-per-rhs-lindep.")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$", description="SHA-256 of the patch file.")
    source_commit: str = Field(description="The commit of the project whose sources the patch "
                               "applies to: gpu4pyscf for libxc-host-memory, PySCF for "
                               "pyscf-krylov-per-rhs-lindep.")
    libxc_commit: str | None = Field(description="The Libxc commit whose sources the patch "
                                     "applies to, for a patch to Libxc; null for a patch to "
                                     "another dependency. The field is always present.")


class Failure(BaseModel):
    model_config = ConfigDict(frozen=True)

    reason: FailureReason
    message: str
    suggestions: tuple[str, ...] = ()
    last_energy_hartree: float | None = None


class ScfAttempt(BaseModel):
    """One start of the second-order solver (runner/scf_fallback.py, solve_from)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    start: Literal["fresh_guess", "unconverged_density"] = Field(description=(
        "Where the solver started: a new initial guess, or the density the first solver had "
        "reached."))
    converged: bool
    energy_hartree: float = Field(description="The solution's energy, or the last energy of a "
                                  "run that did not converge.")
    stable: bool | None = Field(description=(
        "Whether the solution is a minimum among restricted solutions. None: the run did not "
        "converge, or the check did not."))
    instabilities_followed: int = Field(ge=0, description=(
        "How many times the workbench followed an instability towards a lower solution."))


class ScfFallback(BaseModel):
    """The second-order (Newton) solver ran because the first solver (DIIS) did not converge
    (docs/decisions.md, "When the SCF does not converge")."""

    model_config = ConfigDict(frozen=True)

    first_solver_cycles: int = Field(ge=1, description=(
        "The cycles after which the first solver stopped without converging."))
    attempts: tuple[ScfAttempt, ...] = Field(min_length=1)
    unrestricted_stable: bool | None = Field(default=None, description=(
        "Whether the accepted solution stays stable when the two spins may differ. None: not "
        "checked, or the check did not finish."))

    @computed_field(description="The converged solutions that the workbench compared.")
    @property
    def solutions_compared(self) -> int:
        return sum(a.converged for a in self.attempts)


class Orbitals(BaseModel):
    model_config = ConfigDict(frozen=True)

    homo_hartree: float
    lumo_hartree: float | None


class ResidualGradient(BaseModel):
    """The nuclear gradient at the geometry of a frequency calculation, in hartree/bohr.

    The runner computes it from the converged SCF that the Hessian uses, so it is the gradient
    on the Hessian's potential-energy surface: the same method, basis, density fitting,
    dispersion and gCP terms, and integration grid. Harmonic frequencies are meaningful only
    at a stationary point of that surface.

    The RMS and maximum follow geomeTRIC's convergence test (geomeTRIC 1.1.1,
    geometric/optimize.py, OptObject.calcGradNorm): both are taken over the per-atom gradient
    norms, so they compare directly with the optimiser's convergence_grms and convergence_gmax,
    which the thresholds record.
    """

    model_config = ConfigDict(frozen=True)

    gradient_hartree_per_bohr: tuple[tuple[float, float, float], ...] = Field(min_length=1)
    rms_threshold_hartree_per_bohr: float = Field(gt=0)
    max_threshold_hartree_per_bohr: float = Field(gt=0)
    # The DFT integration grid level of the gradient and the Hessian; None for Hartree-Fock.
    grid_level: int | None

    def _atom_norms(self) -> list[float]:
        return [math.sqrt(x * x + y * y + z * z) for x, y, z in self.gradient_hartree_per_bohr]

    @computed_field
    @property
    def rms_hartree_per_bohr(self) -> float:
        norms = self._atom_norms()
        return math.sqrt(sum(n * n for n in norms) / len(norms))

    @computed_field
    @property
    def max_hartree_per_bohr(self) -> float:
        return max(self._atom_norms())

    @computed_field
    @property
    def is_stationary(self) -> bool:
        # geomeTRIC accepts a step when each value is strictly below its threshold.
        return (self.rms_hartree_per_bohr < self.rms_threshold_hartree_per_bohr
                and self.max_hartree_per_bohr < self.max_threshold_hartree_per_bohr)

    @computed_field
    @property
    def warning(self) -> str | None:
        if self.is_stationary:
            return None
        grid = (f" on integration grid level {self.grid_level}"
                if self.grid_level is not None else "")
        same = (f"the same method and grid level ({self.grid_level})"
                if self.grid_level is not None else "the same method")
        return (
            f"This structure is not at a stationary point for this method{grid}. The "
            f"residual gradient (RMS {self.rms_hartree_per_bohr:.2e}, maximum "
            f"{self.max_hartree_per_bohr:.2e} hartree/bohr) is above the optimiser's "
            f"convergence thresholds (RMS {self.rms_threshold_hartree_per_bohr:.2e}, maximum "
            f"{self.max_threshold_hartree_per_bohr:.2e} hartree/bohr), so the frequencies may be "
            "unreliable and the thermochemistry was not computed. Re-optimise the structure "
            f"with {same}, then repeat the frequency calculation."
        )


class Vibrations(BaseModel):
    """Harmonic frequencies in cm^-1; an imaginary frequency is stored as a negative number.

    A structure is a minimum only when it is a stationary point (``residual_gradient``) and
    has no imaginary frequency.
    """

    model_config = ConfigDict(frozen=True)

    frequencies_cm1: tuple[float, ...]
    ir_intensities_km_mol: tuple[float, ...]
    residual_gradient: ResidualGradient
    # Cartesian displacements of each mode, one row per atom, in the order of frequencies_cm1, as
    # PySCF 2.15.1 thermo.harmonic_analysis returns norm_mode: mass-weighted normal-mode vectors
    # divided by the square root of each atom's mass (docs/decisions.md, "Transition-state
    # engine routes"). None in results written before they were recorded.
    normal_modes: tuple[tuple[tuple[float, float, float], ...], ...] | None = None

    @model_validator(mode="after")
    def _lengths(self) -> "Vibrations":
        if len(self.frequencies_cm1) != len(self.ir_intensities_km_mol):
            raise ValueError(
                f"{len(self.frequencies_cm1)} frequencies but "
                f"{len(self.ir_intensities_km_mol)} intensities"
            )
        if self.normal_modes is not None:
            if len(self.normal_modes) != len(self.frequencies_cm1):
                raise ValueError(f"{len(self.normal_modes)} normal modes but "
                                 f"{len(self.frequencies_cm1)} frequencies")
            atoms = len(self.residual_gradient.gradient_hartree_per_bohr)
            if any(len(mode) != atoms for mode in self.normal_modes):
                raise ValueError("each normal mode needs one row per atom")
        return self

    @computed_field
    @property
    def imaginary_count(self) -> int:
        return sum(1 for f in self.frequencies_cm1 if f < 0)

    @computed_field
    @property
    def is_minimum(self) -> bool:
        return self.imaginary_count == 0 and self.residual_gradient.is_stationary

    @computed_field
    @property
    def stationary_point(self) -> StationaryPoint:
        """Minimum, first-order saddle, higher-order saddle, or not stationary (core/
        stationary.py). Only a first-order saddle is presented as a transition state."""
        return classify_stationary_point(self.frequencies_cm1,
                                         self.residual_gradient.is_stationary)


class Thermochemistry(BaseModel):
    """Rigid-rotor harmonic-oscillator thermochemistry at temperature_k and pressure_pa.

    The enthalpy and Gibbs energy are absolute totals that include the electronic energy E0
    (Result.energy_hartree); the zero-point energy is a correction on its own.
    """

    model_config = ConfigDict(frozen=True)

    temperature_k: float
    pressure_pa: float
    zpe_hartree: float = Field(description="Zero-point vibrational energy (a correction, "
                               "not including E0).")
    enthalpy_hartree: float = Field(description="Absolute enthalpy H = E0 + ZPE + thermal "
                                    "energy + RT, including the electronic energy E0.")
    gibbs_hartree: float = Field(description="Absolute Gibbs energy G = H - TS, including "
                                 "the electronic energy E0.")
    entropy_hartree_per_k: float
    point_group: str = Field(description="Point group used for the rotational entropy, found "
                             "within the resolved symmetry_tolerance_bohr setting (Schoenflies "
                             "symbol in PySCF's spelling, for example Td, C2v or Dooh).")
    symmetry_number: int = Field(ge=1, description="Rotational symmetry number of point_group "
                                 "that the rotational entropy uses.")
    excluded_imaginary_cm1: float | None = Field(default=None, description=(
        "The imaginary frequency (cm^-1, negative) left out of the vibrational terms at a "
        "first-order saddle point in a ts job; null otherwise."))


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    workbench_version: str
    engine_versions: dict[str, str]
    # The commit of each engine package installed from a repository, which its version does not
    # identify (core/engine_commits.py); "unknown" when none can be read. {}: the result predates
    # the record.
    engine_commits: dict[str, str] = Field(default_factory=dict)
    # Where the job ran: the engine image, or the host's own environment (runtime "cluster");
    # exactly one is set.
    image: EngineImage | None = None
    environment: EngineEnvironment | None = None
    # The engine image's variant (cpu, gpu, cpu-full or gpu-full), from its /opt/qcw/variant.
    # None: the image has no such file, because it predates the variants.
    engine_variant: str | None = None
    task: Task
    settings: dict[str, ResolvedSetting]
    device: Literal["cpu", "gpu"] | None  # None: the job was refused before any device ran it
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    # Why the runner chose the device of the ground-state calculation. None: the job was refused
    # before any device ran it, or the result predates the field.
    device_reason: str | None = None
    # Set when an auto job that its target gave a GPU ran the calculation or its UV-Vis step on
    # the CPU, with the reason (runner/device.py, cpu_fallback_warning). The result summary lists
    # it with the warnings, so a CPU fallback is never silent.
    device_warning: str | None = None
    # The resolved settings of the UV-Vis step, with their sources; None for a job without one.
    settings_uv_vis: dict[str, ResolvedSetting] | None = None
    # The resolved [calculation.ts] and [calculation.scan] settings; None for other jobs.
    settings_ts: dict[str, ResolvedSetting] | None = None
    settings_scan: dict[str, ResolvedSetting] | None = None
    # The resolved settings of the NMR step, with their sources; None for a job without one.
    settings_nmr: dict[str, ResolvedSetting] | None = None
    # The patches the engine image applied to its dependencies, from the image's record.
    # (): no record, either because the image applied none or because the result predates it.
    engine_patches: tuple[EnginePatch, ...] = ()
    # Element -> name of the effective core potential the engine assigned to it (for example
    # {"I": "def2-svp"}).
    # {}: no element needed one. None: no assignment was recorded, either because the result
    # predates ECP assignment or because the job failed or was refused before the molecule was
    # built; a failed result's failure says which.
    ecp: dict[str, str] | None = None
    # PySCF's max_memory and where it came from. None: the result predates it, or the runner
    # found no memory figure and left PySCF's own default.
    memory: EngineMemory | None = None
    # The job's share of the GPU's memory. None: no part of the job ran on the GPU, or the
    # result predates it.
    gpu_memory: GpuMemoryUse | None = None
    molecule_hash: str
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime
    # The molecule's history in the 3D editor (core/edit_history.py). The engine never writes it:
    # the service adds it from the job's record when it serves or exports the result, and the
    # result file stays as the engine wrote it. None when the molecule was not edited there.
    edit: EditHistory | None = None

    @model_validator(mode="after")
    def _runs_in(self) -> "Provenance":
        check_runs_in(self.image, self.environment)
        return self


class OptimisationStep(BaseModel):
    """One step of a geometry optimisation: PySCF's optimisation cycle, which counts each energy
    and gradient evaluation geomeTRIC asks for from 1 for the starting structure, with that
    structure's SCF energy and the largest and RMS per-atom gradient norms as geomeTRIC's
    convergence test takes them (geomeTRIC 1.1.1, geometric/optimize.py,
    OptObject.calcGradNorm). A step whose SCF did not converge is not listed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step: int = Field(ge=1)
    energy_hartree: float
    max_gradient_hartree_per_bohr: float
    rms_gradient_hartree_per_bohr: float


class OrbitalPair(BaseModel):
    """One occupied-to-virtual orbital pair of an excited state and its weight."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occupied: int = Field(description="0-based index of the occupied molecular orbital.")
    virtual: int = Field(description="0-based index of the virtual molecular orbital.")
    label: str = Field(description="For example “HOMO−1 → LUMO”.")
    weight: float = Field(ge=0, le=1.0000001)


class ExcitedState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    index: int = Field(ge=1, description="1-based, in order of energy within the step.")
    spin: Literal["singlet", "triplet"]
    energy_ev: float = Field(gt=0)
    energy_hartree: float = Field(gt=0)
    wavelength_nm: float = Field(gt=0)
    oscillator_strength: float = Field(ge=0, description="0 for a triplet.")
    transition_dipole_au: tuple[float, float, float]
    pairs: tuple[OrbitalPair, ...] = Field(description="Pairs of weight 0.1 or more, "
                                           "strongest first.")
    overlap_lambda: float | None = Field(default=None, ge=0, le=1)
    converged: bool
    symmetry: str | None = Field(
        default=None, description="The irreducible representation, for example \"B1u\", in "
        "the axis convention of Mulliken (J. Chem. Phys. 23, 1997 (1955)), which fixes the axes "
        "from the structure. Set only by a validation job "
        "(validation_symmetry in [calculation.uv_vis]); None otherwise and for a state whose "
        "orbitals have no single label.")


class Solvation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model: Literal["IEF-PCM"]
    solvent: str
    epsilon: float
    epsilon_optical: float
    equilibrium: Literal["non-equilibrium"]


class ExcitedStatesRetry(BaseModel):
    """One more run of a spin's excited states after a reported state did not converge
    (runner/excited.py; docs/decisions.md, "Retrying unconverged excited states")."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    spin: Literal["singlet", "triplet"]
    max_cycle: int = Field(ge=1, description="The Davidson iterations this run allowed.")
    states_computed: int = Field(ge=1, description="The roots this run computed.")
    unconverged_states: int = Field(ge=0, description=(
        "Reported states that still did not converge in this run."))
    converged: bool = Field(description="True when every reported state converged.")


class ExcitedStates(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    method: str = Field(description="A key of UV_VIS_METHODS.")
    basis: str
    approximation: Literal["tddft", "tda"]
    solvation: Solvation | None = Field(description="None: gas phase.")
    states: tuple[ExcitedState, ...]
    states_requested: int
    states_computed: int = Field(description="The requested number plus the extra states, "
                                 "per spin.")
    unconverged_extra_states: int = Field(description="Extra states that did not converge "
                                          "and were dropped.")
    ground_state_energy_hartree: float = Field(description="The step's own SCF energy, with "
                                               "PCM when solvated.")
    molecule_hash: str
    device: Literal["cpu", "gpu"]
    device_reason: str
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    # The extra runs after a reported state did not converge, in order; () when the first run
    # converged. Left out of result.json when empty, so such results keep their earlier form.
    retries: tuple[ExcitedStatesRetry, ...] = Field(default=(), exclude_if=lambda v: not v)
    solver_states: int | None = Field(
        default=None, ge=1, exclude_if=lambda v: v is None, description="The approximate states "
        "the solver followed in each iteration (core/uvvis.py, davidson_space_inc). Absent from "
        "results made before version 0.9.0, whose GPU solver followed only the states computed "
        "and could miss some.")


class TsSearch(BaseModel):
    """A transition-state search: what the analytic Hessian showed at the guess, and the steps
    geomeTRIC took (transition=True) to the saddle point."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    guess_molecule_hash: str
    guess_imaginary_count: int = Field(ge=0, description=(
        "Imaginary frequencies of the projected Hessian at the guess."))
    guess_lowest_frequencies_cm1: tuple[float, ...] = Field(description=(
        "The three lowest frequencies at the guess, imaginary ones negative."))
    converged: bool
    restarts: int = Field(ge=0, description="Searches restarted with a new analytic Hessian.")
    trajectory: tuple[OptimisationStep, ...]
    hessian_route: Literal["file", "pyscf"] = Field(description=(
        "file: the runner's analytic Hessian at the guess, passed to geomeTRIC as a file; "
        "pyscf: PySCF computed it for geomeTRIC."))
    guess_source: Literal["structure", "interpolation"] = "structure"


class IrcPoint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    direction: Literal["forward", "backward"]
    path_bohr_amu: float = Field(ge=0, description=(
        "Mass-weighted distance from the saddle point along this direction, in bohr amu^1/2."))
    energy_hartree: float
    coordinates_angstrom: tuple[tuple[float, float, float], ...]


class IrcEnd(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    direction: Literal["forward", "backward"]
    last_energy_hartree: float
    optimised: Molecule | None
    optimised_energy_hartree: float | None
    optimisation_converged: bool | None
    fragments: tuple[str, ...] = Field(description=(
        "Formulas of the fragments of the optimised end, or of the last IRC point."))
    bonds: tuple[tuple[int, int], ...] = Field(description="0-based bonds of the same structure.")
    problem: str | None = None


class Irc(BaseModel):
    """The intrinsic reaction coordinate from the saddle point in both directions (geomeTRIC
    irc=True), and the optimised structure at each end."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    points: tuple[IrcPoint, ...]
    ends: tuple[IrcEnd, IrcEnd] = Field(description="The forward end, then the backward end.")
    evaluations: int = Field(ge=0)
    topology_step: bool = Field(description=(
        "True when the runner built the molecule's topology before the IRC, which geomeTRIC "
        "1.1.1 needs with a custom engine."))
    problem: str | None = None

    @model_validator(mode="after")
    def _ends(self) -> "Irc":
        if (self.ends[0].direction, self.ends[1].direction) != ("forward", "backward"):
            raise ValueError("an IRC lists its forward end, then its backward end")
        return self


class ScanCoordinate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["distance", "angle", "dihedral"]
    atoms: tuple[int, ...] = Field(description="1-based atom numbers.")
    values: tuple[float, ...]
    unit: Literal["angstrom", "degree"]


class ScanPoint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    grid_index: tuple[int, ...]
    targets: tuple[float, ...]
    achieved: tuple[float, ...] | None
    energy_hartree: float | None
    converged: bool
    steps: int = Field(ge=0)
    coordinates_angstrom: tuple[tuple[float, float, float], ...] | None


class Scan(BaseModel):
    """A relaxed scan: one constrained optimisation per grid point, in visiting order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    coordinates: tuple[ScanCoordinate, ...] = Field(min_length=1, max_length=2)
    points: tuple[ScanPoint, ...] = Field(description="In visiting (serpentine) order.")
    guess_point: int | None = Field(description="Index into points of the guess.")
    guess_warning: str | None
    saddle_points: tuple[int, ...] = Field(default=(), description=(
        "Two-coordinate scans: indices into points of the discrete saddle points, lowest "
        "first."))
_Tensor = tuple[tuple[float, float, float], tuple[float, float, float],
                tuple[float, float, float]]


class AtomShielding(BaseModel):
    """The GIAO shielding of one atom, in ppm (core/nmr.py states the conventions)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    atom: int = Field(ge=0, description="0-based index in final_molecule.")
    element: str
    isotropic_ppm: float
    tensor_ppm: _Tensor
    anisotropy_ppm: float
    span_ppm: float


class NmrShieldings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    method: str = Field(description="A key of NMR_METHODS.")
    basis: str
    gauge: Literal["giao"]
    atoms: tuple[AtomShielding, ...] = Field(description="Every atom, in order.")
    ground_state_energy_hartree: float = Field(description="The step's own SCF energy.")
    cphf_converged: bool | None = Field(description="None: the engine does not report the "
                                        "convergence of its coupled-perturbed equations.")
    cphf_settings: dict[str, float | int | bool] = Field(description="The coupled-perturbed "
                                                         "settings as the engine object held "
                                                         "them.")
    molecule_hash: str
    device: Literal["cpu", "gpu"]
    device_reason: str
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None


UV_VIS_FAILED_LINE = ("The UV-Vis step of this job failed; the ground-state results are complete "
                      "and are included.")

# The display name of each property step, as failure lines name it.
STEP_NAMES = {"uv_vis": "UV-Vis", "nmr": "NMR"}


def step_failed_line(result: "Result") -> str:
    """The line that says which property step of a job failed after its ground-state task."""
    return (f"The {result.failed_step_name} step of this job failed; the ground-state results "
            "are complete and are included.")


class Result(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # 2 marks a result that 0.1.0 and 0.2.x readers refuse, because the model forbids unknown
    # fields and excited_states is new; 3 adds the NMR block (nmr) and the transition-state, IRC
    # and scan blocks. The reader accepts every version.
    schema_version: Literal[1, 2, 3] = 3
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    phase: Literal["gas"] = "gas"
    energy_hartree: float | None = None
    # The nuclear-repulsion energy of the structure energy_hartree belongs to, as the engine's
    # Hamiltonian defines it: with effective core potentials (the vDZP basis of ωB97X-3c), it
    # uses the core-reduced charges.
    nuclear_repulsion_hartree: float | None = None
    # The empirical dispersion energy included in energy_hartree, as PySCF and GPU4PySCF record
    # it in scf_summary["dispersion"]; None for a method without one (Hartree-Fock, ωB97X-V).
    dispersion_hartree: float | None = None
    final_molecule: Molecule | None = None
    dipole_debye: tuple[float, float, float] | None = None
    # The point the dipole is taken about; the dipole of an ion depends on it.
    dipole_origin: Literal["centre_of_mass"] | None = None
    orbitals: Orbitals | None = None
    vibrations: Vibrations | None = None
    thermochemistry: Thermochemistry | None = None
    # Why a minimum has no thermochemistry, in plain language: its rotational symmetry number
    # could not be determined (runner/frequencies.py, symmetry_warning).
    thermochemistry_warning: str | None = None
    scf_converged: bool | None = None
    # Left out of result.json when the first solver converged, so such results keep their form.
    scf_fallback: ScfFallback | None = Field(default=None, exclude_if=lambda v: v is None)
    optimisation_converged: bool | None = None
    # The optimisation's steps in order, recorded by the runner whether or not the optimisation
    # converged; None for a task without an optimisation and for a result written before steps
    # were recorded. optimisation_steps is their number.
    optimisation_steps: int | None = Field(default=None, ge=0)
    optimisation_trajectory: tuple[OptimisationStep, ...] | None = None
    excited_states: ExcitedStates | None = None
    # The transition-state search and the IRC of a ts job, and the relaxed scan of a scan job.
    ts_search: TsSearch | None = None
    irc: Irc | None = None
    scan: Scan | None = None
    nmr: NmrShieldings | None = None
    failure: Failure | None = None
    # True when the ground-state task finished: always for a completed result, and for a failed
    # one whose only failure is the UV-Vis step after it (runner/run.py). A failed result may
    # carry a dipole, orbitals, vibrations or thermochemistry only when it is true. A result
    # written before the field existed reads as false, unless it completed.
    ground_state_complete: bool = False
    # The property step that failed after the ground-state task finished: "uv_vis" or "nmr".
    # None for a result without such a failure, and for a result written before the NMR step,
    # whose only property step was the UV-Vis step.
    failed_step: Literal["uv_vis", "nmr"] | None = None
    provenance: Provenance

    @model_validator(mode="before")
    @classmethod
    def _completed_means_ground_state_complete(cls, data):
        if (isinstance(data, dict) and data.get("status") == "completed"
                and "ground_state_complete" not in data):
            return {**data, "ground_state_complete": True}
        return data

    def _check_excited_states(self) -> None:
        block = self.excited_states
        if block is None:
            return
        if (self.final_molecule is None
                or block.molecule_hash != self.final_molecule.content_hash):
            raise ValueError("an excited-states block records the structure it was computed "
                             "at, and that structure must be the result's final structure")
        resolved = self.provenance.settings_uv_vis
        if resolved is None:
            raise ValueError("excited_states needs provenance.settings_uv_vis")
        for key in ("method", "basis", "approximation"):
            setting = resolved.get(key)
            if setting is None or setting.value != getattr(block, key):
                raise ValueError(
                    f"excited_states.{key} ({getattr(block, key)!r}) must equal the resolved "
                    f"setting ({setting.value if setting is not None else None!r})")
        if any(not st.converged for st in block.states):
            raise ValueError("a result carries only converged excited states")
        if any(st.spin == "triplet" and st.oscillator_strength != 0 for st in block.states):
            raise ValueError("every triplet state has an oscillator strength of 0")
        for spin in ("singlet", "triplet"):
            energies = [st.energy_ev for st in block.states if st.spin == spin]
            if energies != sorted(energies):
                raise ValueError(f"the {spin} states must be in order of energy")

    def _check_nmr(self) -> None:
        block = self.nmr
        if block is None:
            return
        if (self.final_molecule is None
                or block.molecule_hash != self.final_molecule.content_hash):
            raise ValueError("an NMR block records the structure it was computed at, and that "
                             "structure must be the result's final structure")
        resolved = self.provenance.settings_nmr
        if resolved is None:
            raise ValueError("nmr needs provenance.settings_nmr")
        for key in ("method", "basis"):
            setting = resolved.get(key)
            if setting is None or setting.value != getattr(block, key):
                raise ValueError(
                    f"nmr.{key} ({getattr(block, key)!r}) must equal the resolved setting "
                    f"({setting.value if setting is not None else None!r})")
        elements = self.final_molecule.elements
        if (len(block.atoms) != len(elements)
                or any(a.atom != i or a.element != elements[i]
                       for i, a in enumerate(block.atoms))):
            raise ValueError("an NMR block lists every atom of the final structure once, in "
                             "order, with its element")
        for a in block.atoms:
            trace = sum(a.tensor_ppm[i][i] for i in range(3)) / 3
            if abs(trace - a.isotropic_ppm) > 1e-6:
                raise ValueError(f"atom {a.atom + 1}'s isotropic shielding must equal a third "
                                 "of its tensor's trace")
        if self.status == "completed" and block.cphf_converged is False:
            raise ValueError("a completed result carries only converged shieldings")

    @property
    def keeps_ground_state(self) -> bool:
        """True for a failed result whose ground-state task finished and whose UV-Vis step then
        failed (runner/run.py sets ground_state_complete and keeps its dipole, orbitals,
        frequencies and thermochemistry; a failure inside the ground-state task keeps none of
        them). Such a result shows those
        fields and its failure, takes part in a job set's spectrum match and goes into exports,
        and its energy is never ranked."""
        return self.status == "failed" and self.ground_state_complete

    @property
    def failed_step_name(self) -> str:
        """The display name of the property step that failed after the ground-state task."""
        return STEP_NAMES[self.failed_step or "uv_vis"]

    @property
    def uv_vis_finished(self) -> bool:
        """True when the UV-Vis step, if the job has one, finished: the job completed, or only
        its NMR step failed after it."""
        return self.status == "completed" or self.failed_step == "nmr"

    @model_validator(mode="after")
    def _consistent(self) -> "Result":
        self._check_excited_states()
        self._check_nmr()
        if self.status == "failed" and self.failure is None:
            raise ValueError("a failed result needs a failure")
        if self.status == "completed" and self.failure is not None:
            raise ValueError("a completed result cannot carry a failure")
        if self.status == "completed" and self.scf_fallback is not None and not any(
                a.stable for a in self.scf_fallback.attempts):
            raise ValueError("a completed result of the second-order solver needs a stable "
                             "solution")
        if self.failed_step is not None and not self.keeps_ground_state:
            raise ValueError("failed_step names a property step that failed after the "
                             "ground-state task finished")
        if self.status == "completed" and not self.ground_state_complete:
            raise ValueError("a completed result has a finished ground-state task")
        if self.status == "failed" and not self.ground_state_complete and any(
                value is not None for value in (self.dipole_debye, self.orbitals,
                                                self.vibrations, self.thermochemistry)):
            raise ValueError("a failed result carries a dipole, orbitals, frequencies or "
                             "thermochemistry only when its ground-state task finished")
        if (self.optimisation_steps != (None if self.optimisation_trajectory is None
                                        else len(self.optimisation_trajectory))):
            raise ValueError("optimisation_steps must count the steps of optimisation_trajectory")
        if (self.dipole_debye is None) != (self.dipole_origin is None):
            raise ValueError("a dipole moment needs its origin, and an origin needs a dipole")
        # RRHO thermochemistry assumes a stationary minimum, or a first-order saddle in a ts
        # job with the imaginary mode left out (provisional; docs/decisions.md).
        self._check_thermochemistry()
        self._check_ts_blocks()
        if self.vibrations is not None:
            # The gradient must come from the grid the job resolved; Hartree-Fock has none.
            settings = self.provenance.settings
            # A ValueError here becomes a ValidationError for the reader of the result.
            method = settings.get("method")
            if method is None or method.value not in METHODS:
                raise ValueError(
                    f"the provenance names no known method "
                    f"({method.value if method is not None else 'none'!r}), so the residual "
                    "gradient's grid level cannot be checked"
                )
            if METHODS[method.value].kind == "hf":
                grid = None
            elif "grid_level" in settings:
                grid = settings["grid_level"].value
            else:
                raise ValueError("the result does not record which integration grid the DFT "
                                 "calculation used")
            if self.vibrations.residual_gradient.grid_level != grid:
                raise ValueError(
                    f"the residual gradient is on grid level "
                    f"{self.vibrations.residual_gradient.grid_level} but the job resolved "
                    f"grid level {grid}"
                )
        if (self.vibrations is not None and self.final_molecule is not None
                and len(self.vibrations.residual_gradient.gradient_hartree_per_bohr)
                != len(self.final_molecule.elements)):
            raise ValueError("the residual gradient needs one row per atom of final_molecule")
        return self

    def _thermo_allowed(self) -> bool:
        """True when the structure may have thermochemistry: a minimum, or a first-order saddle
        in a ts job."""
        v = self.vibrations
        if v is None:
            return False
        return v.is_minimum or (self.provenance.task is Task.TS
                                and v.stationary_point == "first-order saddle")

    def _check_thermochemistry(self) -> None:
        thermo, v = self.thermochemistry, self.vibrations
        if thermo is not None:
            if not self._thermo_allowed():
                if self.provenance.task is Task.TS:
                    raise ValueError("thermochemistry in a ts job is reported only for a minimum "
                                     "or a first-order saddle")
                raise ValueError(
                    "thermochemistry is reported only for a structure that is a minimum")
            saddle = not v.is_minimum
            expected = min(v.frequencies_cm1) if saddle else None
            if thermo.excluded_imaginary_cm1 != expected:
                raise ValueError("excluded_imaginary_cm1 records the imaginary frequency of a "
                                 "first-order saddle and is null at a minimum")
        if self.thermochemistry_warning is not None and (
                thermo is not None or not self._thermo_allowed()):
            raise ValueError("a thermochemistry warning explains missing thermochemistry, so "
                             "it needs a minimum without thermochemistry")

    def _check_ts_blocks(self) -> None:
        task = self.provenance.task
        if (self.ts_search is not None or self.irc is not None) and task is not Task.TS:
            raise ValueError("ts_search and irc belong to a ts job")
        if self.scan is not None and task is not Task.SCAN:
            raise ValueError("scan belongs to a scan job")
        if task in (Task.TS, Task.SCAN) and self.optimisation_trajectory is not None:
            raise ValueError("a ts or scan job keeps its steps in ts_search or scan, not in "
                             "optimisation_trajectory")
        if task is Task.TS and self.status == "completed":
            if self.ts_search is None or not self.ts_search.converged:
                raise ValueError("a completed ts job has a converged ts_search")
            if self.vibrations is None:
                raise ValueError("a completed ts job has vibrations at its saddle point")
        if self.irc is not None and (self.vibrations is None
                                     or self.vibrations.stationary_point != "first-order saddle"):
            raise ValueError("an IRC starts only at a first-order saddle point")
        atoms = len(self.final_molecule.elements) if self.final_molecule is not None else None
        if self.irc is not None and atoms is not None and any(
                len(p.coordinates_angstrom) != atoms for p in self.irc.points):
            raise ValueError("each IRC point needs one row per atom of final_molecule")
        if self.scan is not None:
            self._check_scan(atoms)

    def _check_scan(self, atoms: int | None) -> None:
        scan = self.scan
        expected = math.prod(len(c.values) for c in scan.coordinates)
        if len(scan.points) != expected:
            raise ValueError(f"this scan's grid has {expected} points, and the result lists "
                             f"{len(scan.points)}")
        for point in scan.points:
            if (atoms is not None and point.coordinates_angstrom is not None
                    and len(point.coordinates_angstrom) != atoms):
                raise ValueError("each scan point needs one row per atom of final_molecule")
        for index in (() if scan.guess_point is None else (scan.guess_point,)) + scan.saddle_points:
            if not (0 <= index < len(scan.points)) or not scan.points[index].converged:
                raise ValueError("a scan's guess and saddle points must be converged points")


# The stub engine (executors/stub.py) records this key in Provenance.engine_versions, so every
# reader can tell a stand-in result from a real calculation.
STUB_ENGINE_KEY = "stub-engine"
STUB_NOTICE = "stand-in values; no calculation was run"


def is_stub(result: "Result | ScriptResult") -> bool:
    """True when a result of either kind, a calculation's Result or a ScriptResult, came from
    the stub engine and holds stand-in values."""
    return STUB_ENGINE_KEY in result.provenance.engine_versions


def write_result(path: Path, result: BaseModel) -> None:
    """Create the result file (a Result or a ScriptResult) atomically; an existing file is never
    overwritten."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, suffix=".tmp", mode="w", encoding="utf-8"
    ) as fh:
        tmp = Path(fh.name)
        try:
            fh.write(result.model_dump_json(indent=2))
            fh.flush()
            os.fsync(fh.fileno())
            # NamedTemporaryFile creates the file as 0600. The engine container runs as a
            # different UID from the host user on Docker Desktop, so the result needs the group
            # and other read bits for the host user to open it.
            os.chmod(tmp, 0o644)
        except BaseException:
            fh.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise
        except OSError:
            # Some filesystems (for example some Docker Desktop bind mounts) lack hard links.
            # A job has exactly one writer, so the check-then-replace window is acceptable.
            if path.exists():
                raise FileExistsError(path) from None
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class ResultUnreadable(ValueError):
    """A result file that is not a valid result. The message says where the problem is and
    never repeats the file's content, because a script job could have put any file there."""


@functools.cache
def field_names(model: type[BaseModel]) -> frozenset[str]:
    """Every field name of `model` and of the models its fields hold, at any depth."""
    names: set[str] = set()

    def walk(annotation) -> None:
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            names.update(field_names(annotation))
            return
        for argument in typing.get_args(annotation):
            walk(argument)

    for name, field in model.model_fields.items():
        names.add(name)
        walk(field.annotation)
    return frozenset(names)


def unreadable(exc: Exception, known: frozenset[str]) -> ResultUnreadable:
    """A ResultUnreadable that describes `exc` by its position or schema location alone. A part
    of the location that is not a field name of the result (a key the file made up) is shown
    as <key>."""
    if isinstance(exc, UnicodeDecodeError):
        return ResultUnreadable(f"the result file is not UTF-8 text (byte {exc.start})")
    if isinstance(exc, json.JSONDecodeError):
        return ResultUnreadable(f"the result file is not valid JSON (line {exc.lineno}, "
                                f"column {exc.colno})")
    if isinstance(exc, ValidationError):
        first = exc.errors(include_input=False, include_url=False)[0]
        where = ".".join(str(part) if isinstance(part, int) or part in known else "<key>"
                         for part in first["loc"]) or "the top level"
        count = exc.error_count()
        return ResultUnreadable(
            f"the result file does not match the result schema: {count} "
            f"{'problem' if count == 1 else 'problems'}, the first at {where} "
            f"({first['type']})")
    return ResultUnreadable(f"the result file cannot be read ({type(exc).__name__})")


def result_text(path: Path) -> str:
    """A result file's text, read without following a link and under the size limit
    (core/safe_files.py); ResultUnreadable when it is not UTF-8."""
    data = read_result_file(path)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise unreadable(exc, frozenset()) from None


def read_result(path: Path) -> Result:
    """A preset job's result file. OSError (core/safe_files.FileRefused among them) when it is
    missing, a link, a special file or too large; ResultUnreadable when it is not a result."""
    text = result_text(path)
    try:
        return Result.model_validate_json(text)
    except ValidationError as exc:
        raise unreadable(exc, field_names(Result)) from None
