"""The result of a QM/MM job (QM/MM design, "Results").

A QmmmResult has kind "qmmm". It records the energy and its parts, the frontier orbitals of the
quantum region, the optimisation steps, the final coordinates of the movable atoms, the link
atoms, the boundary, the partition hash and the provenance: what a preset result records, plus
the force field and its files, the OpenMM version, where the system came from, its protonation
table, the boundary scheme and the movable atoms.
"""

import hashlib
import json
from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .bundle import EngineEnvironment, EngineImage, check_runs_in
from .molecule import HASH_DECIMALS
from .protein import ProteinSystem, Protonation, SystemOrigin
from .qmmm import BoundaryScheme, QmmmTask
from .result import EngineMemory, EnginePatch, Failure, GpuInfo, OptimisationStep, Orbitals
from .setting import ResolvedSetting

# The warning on every result from a system the workbench prepared, whose water and hydrogens
# were minimised and never equilibrated (QM/MM design, decision 6).
MINIMISED_STRUCTURE_WARNING = (
    "This system was prepared by energy minimisation without molecular dynamics, so its water "
    "and side chains are not equilibrated. Sun and Ryde (J. Chem. Theory Comput. 2025, 21, "
    "7711) found that QM/MM reaction and activation energies on minimised structures of a "
    "solvent-exposed active site differed by 24 and 33 kJ/mol between three runs of the same "
    "setup. Compare energies only between structures prepared the same way, and check them "
    "against more than one starting structure.")
SAMPLING_LABEL = "one structure each, no sampling of the environment"


def qmmm_warnings(system: ProteinSystem, metal_note: str | None,
                  open_shell_note: str | None = None) -> tuple[str, ...]:
    """The warnings every QM/MM result on this system carries: the metal note when the quantum
    region holds a metal, the high-spin transition-metal warning, and the minimised-structure
    warning when the workbench prepared the system (its origin names a preparation job)."""
    found = [n for n in (metal_note, open_shell_note) if n]
    if system.origin.preparation_job is not None:
        found.append(MINIMISED_STRUCTURE_WARNING)
    return tuple(found)


class QmmmEnergies(BaseModel):
    """E = E_QM(embedded) + E_MM, and the parts of E_MM, in hartree."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_hartree: float
    embedded_quantum_hartree: float = Field(description=(
        "The quantum region's energy in the field of the classical charges, with its link "
        "atoms and its own empirical dispersion."))
    classical_hartree: float = Field(description="E_MM, the force field's energy with the "
                                     "quantum region's own terms removed.")
    classical_environment_hartree: float
    quantum_classical_lj_hartree: float
    boundary_bonded_hartree: float
    dispersion_hartree: float | None = None

    @model_validator(mode="after")
    def _parts_add_up(self) -> "QmmmEnergies":
        parts = (self.classical_environment_hartree + self.quantum_classical_lj_hartree
                 + self.boundary_bonded_hartree)
        if abs(parts - self.classical_hartree) > 1e-8:
            raise ValueError("the classical parts do not add up to the classical energy")
        if abs(self.embedded_quantum_hartree + self.classical_hartree
               - self.total_hartree) > 1e-8:
            raise ValueError("the quantum and classical energies do not add up to the total")
        return self


class ForceFieldFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class QmmmProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workbench_version: str
    engine_versions: dict[str, str]
    image: EngineImage | None = None
    environment: EngineEnvironment | None = None
    engine_variant: str | None = None
    task: QmmmTask
    settings: dict[str, ResolvedSetting]
    settings_qmmm: dict[str, ResolvedSetting]
    device: Literal["cpu", "gpu"] | None
    gpu: GpuInfo | None = None
    gpu_mode: Literal["normal", "synchronous"] | None = None
    device_reason: str | None = None
    device_warning: str | None = None
    engine_patches: tuple[EnginePatch, ...] = ()
    memory: EngineMemory | None = None
    force_field: str
    force_field_files: tuple[ForceFieldFile, ...]
    openmm_version: str | None
    openmm_platform: str | None
    system_hash: str
    system_origin: SystemOrigin
    protonation: tuple[Protonation, ...] = ()
    boundary_scheme: BoundaryScheme
    boundary_bonds: tuple[tuple[int, int], ...]
    link_ratio: float
    quantum_atoms: tuple[int, ...]
    movable_atoms: tuple[int, ...]
    charge: int
    multiplicity: int
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime

    @model_validator(mode="after")
    def _runs_in(self) -> "QmmmProvenance":
        check_runs_in(self.image, self.environment)
        return self


class QmmmResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    kind: Literal["qmmm"] = "qmmm"
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    failure: Failure | None = None
    # The standing notes and warnings of this result, each in full: "Metals are unvalidated.
    # Please check your work." when the quantum region holds a metal, and the
    # minimised-structure warning for a system the workbench prepared.
    warnings: tuple[str, ...] = ()
    energies: QmmmEnergies | None = None
    orbitals: Orbitals | None = None
    scf_converged: bool | None = None
    optimisation_converged: bool | None = None
    optimisation_trajectory: tuple[OptimisationStep, ...] = ()
    # The movable atoms' coordinates at the end, in the order of provenance.movable_atoms.
    final_movable_coordinates_angstrom: tuple[tuple[float, float, float], ...] = ()
    link_atoms_angstrom: tuple[tuple[float, float, float], ...] = ()
    partition_hash: str
    provenance: QmmmProvenance

    @model_validator(mode="after")
    def _consistent(self) -> "QmmmResult":
        if (self.status == "failed") != (self.failure is not None):
            raise ValueError("a failed result has a failure, and a completed one has none")
        if self.status == "completed" and self.energies is None:
            raise ValueError("a completed QM/MM result has its energies")
        if self.final_movable_coordinates_angstrom and len(
                self.final_movable_coordinates_angstrom) != len(self.provenance.movable_atoms):
            raise ValueError("the final coordinates do not cover the movable atoms")
        return self


def final_system(system: ProteinSystem, result: "QmmmResult") -> ProteinSystem:
    """The system with the result's movable atoms at their final coordinates."""
    moved = dict(zip(result.provenance.movable_atoms, result.final_movable_coordinates_angstrom,
                     strict=True))
    atoms = tuple(a.model_copy(update={"xyz": moved[i]}) if i in moved else a
                  for i, a in enumerate(system.atoms))
    return system.model_copy(update={"atoms": atoms})


def partition_hash(system: ProteinSystem, quantum: Sequence[int], scheme: str,
                   movable: Sequence[int]) -> str:
    """SHA-256 of the partition: every atom with its residue and chain, the bonds, the ligands
    with their parameters, the force field, the quantum atoms, the boundary scheme, and the
    coordinates of the fixed atoms (rounded to 9 decimals). Two QM/MM energies are comparable
    only when their partition hashes are equal. The movable atoms' coordinates are not part of
    it, because an optimisation changes them."""
    moving = set(movable)
    data = system.model_dump(mode="json", include={"bonds", "ligands", "force_field"})
    data["atoms"] = [[a.element, a.name, a.residue, a.residue_number, a.insertion_code, a.chain]
                     for a in system.atoms]
    data["fixed"] = {str(i): [round(c, HASH_DECIMALS) + 0.0 for c in a.xyz]
                     for i, a in enumerate(system.atoms) if i not in moving}
    data["quantum"] = sorted(int(i) for i in quantum)
    data["scheme"] = scheme
    text = json.dumps(data, separators=(",", ":"), sort_keys=True)
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()
