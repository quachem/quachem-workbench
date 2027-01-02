"""The result of a periodic job (docs/superpowers/specs/2026-12-08-periodic-dft-design.md,
section 6).

A PeriodicResult has kind "periodic". Its phase is a solid or a slab, never a gas-phase value,
and core/periodic_labels.py gives the sentences the interface, the command line and the exports
show with it. Energies are per cell. With smearing, energy_hartree is the free energy E - TS,
which the forces and the stress belong to.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .bundle import EngineEnvironment, EngineImage, check_runs_in
from .crystal import LatticeParameters, PeriodicStructure
from .periodic import PeriodicTask
from .result import EngineMemory, EnginePatch, Failure, GpuInfo, GpuMemoryUse
from .setting import ResolvedSetting

Phase = Literal["periodic-solid", "periodic-slab"]
PHASE_LABEL: dict[str, str] = {"periodic-solid": "Periodic solid",
                               "periodic-slab": "Periodic slab"}
KPoint = tuple[float, float, float]
Tensor = tuple[tuple[float, float, float], tuple[float, float, float],
               tuple[float, float, float]]


class SpaceGroup(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    number: int = Field(ge=1, le=230)


class BandEdges(BaseModel):
    """The band edges on the SCF's k-mesh, with their k-points in fractional coordinates of the
    reciprocal lattice."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    vbm_ev: float
    vbm_kpoint: KPoint
    cbm_ev: float
    cbm_kpoint: KPoint
    gap_ev: float
    direct: bool


class SpinDos(BaseModel):
    """One spin's part of a density of states, on the energies of the whole."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: tuple[float, ...]
    per_element: dict[str, tuple[float, ...]]


class Dos(BaseModel):
    """The density of states in states per eV and cell, both spins, on the same energy scale as
    the band edges. A magnetic crystal has the part of each spin too, and the two add up to the
    whole."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    energies_ev: tuple[float, ...]
    total: tuple[float, ...]
    per_element: dict[str, tuple[float, ...]]
    broadening_ev: float
    spin_up: SpinDos | None = Field(default=None, exclude_if=lambda v: v is None)
    spin_down: SpinDos | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def _aligned(self) -> "Dos":
        n = len(self.energies_ev)
        parts = [p for p in (self, self.spin_up, self.spin_down) if p is not None]
        if any(len(v) != n for p in parts for v in (p.total, *p.per_element.values())):
            raise ValueError("every density of states curve has one value per energy")
        return self


class BandPath(BaseModel):
    """Band energies along the standard path of the lattice. energies_ev has one row per
    k-point, for a magnetic crystal the spin-up bands; label_positions are distances along the
    path."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    labels: tuple[str, ...]
    label_positions: tuple[float, ...]
    distances: tuple[float, ...]
    energies_ev: tuple[tuple[float, ...], ...]
    energies_down_ev: tuple[tuple[float, ...], ...] | None = Field(
        default=None, exclude_if=lambda v: v is None, description=(
            "The spin-down bands of a magnetic crystal; left out of other results."))

    @model_validator(mode="after")
    def _aligned(self) -> "BandPath":
        if len(self.labels) != len(self.label_positions):
            raise ValueError("every label of a band path has a position")
        if any(len(self.distances) != len(rows)
               for rows in (self.energies_ev, self.energies_down_ev) if rows is not None):
            raise ValueError("a band path has one row of energies per k-point")
        return self


class Magnetism(BaseModel):
    """What a spin-polarised SCF gives. Moments are in Bohr magnetons. An atom's moment is its
    Mulliken spin population, which depends on the basis set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    starting_moments: tuple[float, ...]
    order: str | None = Field(default=None, description=(
        "The order the job started from in a comparison of magnetic orders; null outside one."))
    total_moment_rule: Literal["fixed", "free"] = Field(description=(
        "fixed: without smearing the cell keeps the sum of its starting moments. free: with "
        "smearing both spins share one Fermi level, and the total follows from it."))
    total_moment: float = Field(description="The moment of the cell.")
    atom_moments: tuple[float, ...]
    spin_up_edges: BandEdges | None = Field(description=(
        "The band edges of the spin-up bands alone; null when they are all filled or all empty."))
    spin_down_edges: BandEdges | None = Field(description=(
        "The band edges of the spin-down bands alone; null when they are all filled or all "
        "empty."))

    @model_validator(mode="after")
    def _one_moment_each(self) -> "Magnetism":
        if len(self.starting_moments) != len(self.atom_moments):
            raise ValueError("every atom has a starting and a final moment")
        return self


class BandGapStep(BaseModel):
    """The hybrid single point at the final structure."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    method: str
    settings: dict[str, ResolvedSetting]
    energy_hartree: float
    band_edges: BandEdges
    dos: Dos | None = None
    density_fitting: str
    device: Literal["cpu", "gpu"]
    device_reason: str
    magnetism: Magnetism | None = Field(default=None, exclude_if=lambda v: v is None)


class RelaxationStep(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    step: int = Field(ge=1)
    energy_hartree: float
    max_force_ev_per_angstrom: float
    max_stress_gpa: float | None
    lattice: LatticeParameters


class PeriodicProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workbench_version: str
    engine_versions: dict[str, str]
    image: EngineImage | None = None
    environment: EngineEnvironment | None = None
    engine_variant: str | None = None
    task: PeriodicTask
    settings: dict[str, ResolvedSetting]
    settings_band_gap: dict[str, ResolvedSetting] | None = None
    device: Literal["cpu", "gpu"] | None
    gpu: GpuInfo | None = None
    gpu_mode: Literal["normal", "synchronous"] | None = None
    device_reason: str | None = None
    device_warning: str | None = None
    engine_patches: tuple[EnginePatch, ...] = ()
    memory: EngineMemory | None = None
    gpu_memory: GpuMemoryUse | None = None
    pseudopotential: str
    basis: str
    kmesh: tuple[int, int, int]
    # The plane-wave mesh of the density fitting; None when the job failed before the cell was
    # built.
    pw_mesh: tuple[int, int, int] | None = None
    density_fitting: str | None = Field(default=None, description=(
        "The density fitting of the SCF: FFTDF, multigrid or GDF. On the CPU the forces and the "
        "stress use FFTDF after a multigrid SCF."))
    density_fitting_correction: str | None = Field(default=None, description=(
        "What the workbench changed in the engine's density fitting, and why; null for "
        "nothing."))
    auxiliary_basis: str | None = None
    smearing: str | None = None
    # The most overlap eigenvectors dropped at any k-point.
    dropped_basis_functions: int | None = Field(default=None, ge=0)
    ase_version: str | None = None
    spglib_version: str | None = None
    structure_hash: str
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime

    @model_validator(mode="after")
    def _runs_in(self) -> "PeriodicProvenance":
        check_runs_in(self.image, self.environment)
        return self


class PeriodicResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    kind: Literal["periodic"] = "periodic"
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    failure: Failure | None = None
    warnings: tuple[str, ...] = ()
    phase: Phase
    energy_hartree: float | None = Field(default=None, description=(
        "The energy per cell with its dispersion term; with smearing, the free energy E - TS."))
    energy_per_atom_ev: float | None = None
    energy_per_formula_unit_kj_mol: float | None = None
    # With smearing, the energy extrapolated to zero width, (E + F) / 2.
    energy_zero_width_hartree: float | None = None
    dispersion_hartree: float | None = None
    final_structure: PeriodicStructure | None = None
    lattice: LatticeParameters | None = None
    density_g_per_cm3: float | None = None
    space_group_initial: SpaceGroup | None = None
    space_group_final: SpaceGroup | None = None
    forces_ev_per_angstrom: tuple[tuple[float, float, float], ...] | None = None
    stress_gpa: Tensor | None = None
    kpoints: tuple[KPoint, ...] = ()
    kpoint_weights: tuple[float, ...] = ()
    band_edges: BandEdges | None = None
    fermi_level_ev: float | None = None
    dos: Dos | None = None
    bands: BandPath | None = None
    band_gap_step: BandGapStep | None = None
    mulliken_charges: tuple[float, ...] | None = None
    magnetism: Magnetism | None = Field(
        default=None, exclude_if=lambda v: v is None, description=(
            "The moments of a job with starting moments; left out of other results."))
    relaxation_trajectory: tuple[RelaxationStep, ...] = ()
    scf_converged: bool | None = None
    relaxation_converged: bool | None = None
    provenance: PeriodicProvenance

    @model_validator(mode="after")
    def _consistent(self) -> "PeriodicResult":
        if (self.status == "failed") != (self.failure is not None):
            raise ValueError("a failed result has a failure, and a completed one has none")
        if self.status == "completed":
            missing = [n for n in ("energy_hartree", "final_structure", "band_edges")
                       if getattr(self, n) is None]
            if missing:
                raise ValueError(f"a completed periodic result has its {', '.join(missing)}")
        s = self.final_structure
        if s is not None:
            if (self.phase == "periodic-slab") != s.is_slab:
                raise ValueError("the phase does not match the structure's periodic directions")
            for name in ("forces_ev_per_angstrom", "mulliken_charges"):
                values = getattr(self, name)
                if values is not None and len(values) != len(s.elements):
                    raise ValueError(f"{name} has one entry per atom")
            if self.magnetism is not None and len(self.magnetism.atom_moments) != len(s.elements):
                raise ValueError("every atom has a moment")
        if len(self.kpoints) != len(self.kpoint_weights):
            raise ValueError("every k-point has a weight")
        return self


def phase_of(structure: PeriodicStructure) -> Phase:
    return "periodic-slab" if structure.is_slab else "periodic-solid"
