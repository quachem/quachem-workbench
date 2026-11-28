import math
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from .bundle import EngineImage
from .calculation import ResolvedSetting, Task
from .edit_history import EditHistory
from .methods import METHODS
from .molecule import Molecule

FailureReason = Literal[
    "scf_not_converged", "optimisation_not_converged", "gpu_out_of_memory",
    "device_unavailable", "gpu_unavailable", "engine_error", "engine_crashed",
    "engine_patch_record_invalid",
]


class GpuInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    compute_capability: str
    total_memory_bytes: int
    concurrent_managed_access: bool
    driver_version: int
    runtime_version: int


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

    @model_validator(mode="after")
    def _lengths(self) -> "Vibrations":
        if len(self.frequencies_cm1) != len(self.ir_intensities_km_mol):
            raise ValueError(
                f"{len(self.frequencies_cm1)} frequencies but "
                f"{len(self.ir_intensities_km_mol)} intensities"
            )
        return self

    @computed_field
    @property
    def imaginary_count(self) -> int:
        return sum(1 for f in self.frequencies_cm1 if f < 0)

    @computed_field
    @property
    def is_minimum(self) -> bool:
        return self.imaginary_count == 0 and self.residual_gradient.is_stationary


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


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    workbench_version: str
    engine_versions: dict[str, str]
    image: EngineImage
    task: Task
    settings: dict[str, ResolvedSetting]
    device: Literal["cpu", "gpu"] | None  # None: the job was refused before any device ran it
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    # The patches the engine image applied to its dependencies, from the image's record.
    # (): no record, either because the image applied none or because the result predates it.
    engine_patches: tuple[EnginePatch, ...] = ()
    # Element -> name of the effective core potential the engine assigned to it (for example
    # {"I": "def2-svp"}).
    # {}: no element needed one. None: no assignment was recorded, either because the result
    # predates ECP assignment or because the job failed or was refused before the molecule was
    # built; a failed result's failure says which.
    ecp: dict[str, str] | None = None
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


class Result(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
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
    optimisation_converged: bool | None = None
    # The optimisation's steps in order, recorded by the runner whether or not the optimisation
    # converged; None for a task without an optimisation and for a result written before steps
    # were recorded. optimisation_steps is their number.
    optimisation_steps: int | None = Field(default=None, ge=0)
    optimisation_trajectory: tuple[OptimisationStep, ...] | None = None
    failure: Failure | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def _consistent(self) -> "Result":
        if self.status == "failed" and self.failure is None:
            raise ValueError("a failed result needs a failure")
        if self.status == "completed" and self.failure is not None:
            raise ValueError("a completed result cannot carry a failure")
        if (self.optimisation_steps != (None if self.optimisation_trajectory is None
                                        else len(self.optimisation_trajectory))):
            raise ValueError("optimisation_steps must count the steps of optimisation_trajectory")
        if (self.dipole_debye is None) != (self.dipole_origin is None):
            raise ValueError("a dipole moment needs its origin, and an origin needs a dipole")
        # RRHO thermochemistry assumes a stationary minimum (project lead, 2026-11-23,
        # provisional; docs/decisions.md).
        if self.thermochemistry is not None and not (
                self.vibrations is not None and self.vibrations.is_minimum):
            raise ValueError(
                "thermochemistry is reported only for a structure that is a minimum"
            )
        if self.thermochemistry_warning is not None and (
                self.thermochemistry is not None or self.vibrations is None
                or not self.vibrations.is_minimum):
            raise ValueError("a thermochemistry warning explains missing thermochemistry, so "
                             "it needs a minimum without thermochemistry")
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


# The stub engine (executors/stub.py) records this key in Provenance.engine_versions, so every
# reader can tell a stand-in result from a real calculation.
STUB_ENGINE_KEY = "stub-engine"
STUB_NOTICE = "stand-in values; no calculation was run"


def is_stub(result: Result) -> bool:
    """True when a result came from the stub engine and holds stand-in values."""
    return STUB_ENGINE_KEY in result.provenance.engine_versions


def write_result(path: Path, result: Result) -> None:
    """Create the result file atomically; an existing file is never overwritten."""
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


def read_result(path: Path) -> Result:
    return Result.model_validate_json(Path(path).read_text(encoding="utf-8"))
