"""A case: one calculation or one check of the crystal tiers, with everything that decides its
result."""

import hashlib
import json
import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from ...core.crystal import PeriodicStructure
from ...core.periodic import PeriodicRequest, ResolvedPeriodic, resolve_periodic
from ...core.periodic_cost import (
    BASE_MEMORY_GB,
    ESTIMATE_THREADS,
    MEMORY_MARGIN,
    PeriodicSize,
    memory_gb,
    periodic_size,
    plane_wave_mesh,
    scf_seconds,
    single_point_seconds,
)

RESULT_SCHEMA = "qcw.validation-crystal-case.v1"
Kind = Literal["energy", "gap", "relax", "derivatives", "differences", "direct"]
# Provisional: the steps of a relaxation in an estimate. Nobody has counted them yet.
RELAX_STEPS = 8


@dataclass(frozen=True)
class Case:
    """kind (what crystals/compute.py does):
      energy       the SCF energy with and without its dispersion term, and the gap on the mesh
      gap          the band edges of the job's functional along the band path, or with
                   [periodic.band_gap] those of the hybrid step on its mesh
      relax        a relaxation of the atoms and the cell
      derivatives  the energy, forces, stress and band energies at three k-points
      differences  forces and stress against central differences of the energy
      direct       the runner's SCF energy against a direct PySCF call
    """

    id: str  # "<tier>/<system>/...": the path of the case, unique in the suite
    kind: Kind
    structure: PeriodicStructure
    request: dict[str, Any]  # the [periodic] table
    # Volume ratio of the cell whose plane-wave mesh the case uses, so that every point of an
    # equation of state has the same mesh; None for the cell's own mesh.
    mesh_volume_ratio: float | None = None
    # What the report needs to place the case (a volume ratio, for example).
    tags: dict[str, Any] = field(default_factory=dict)

    @property
    def tier(self) -> str:
        return self.id.split("/")[0]

    @property
    def device(self) -> str:
        return self.request.get("device", "cpu")

    def on(self, device: str) -> "Case":
        """The case on another device. A derivatives case keeps its own, which its id names."""
        if self.kind == "derivatives":
            return self
        return replace(self, request={**self.request, "device": device})

    def resolved(self) -> ResolvedPeriodic:
        request = {"device": "cpu", **self.request}
        return resolve_periodic(PeriodicRequest(**request), self.structure)

    @property
    def key(self) -> str:
        """SHA-256 of what decides the case's numbers: a stored result of another key is stale.
        The device counts only where the case compares devices."""
        settings = self.resolved()
        payload = {"kind": self.kind, "structure": self.structure.content_hash,
                   "task": settings.task, "bands": settings.bands,
                   "settings": {k: s.value for k, s in settings.settings.items()
                                if k != "device" or self.kind == "derivatives"},
                   "band_gap": {k: s.value for k, s in (settings.band_gap or {}).items()},
                   "mesh_volume_ratio": self.mesh_volume_ratio}
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return "sha256:" + hashlib.sha256(text.encode()).hexdigest()

    def result_path(self, folder: Path) -> Path:
        return Path(folder) / (self.id.replace("/", "__") + ".json")


def read_case_result(case: Case, folder: Path) -> dict | None:
    """The case's result file, or None when it has not run. A file that is not this case's result
    counts as a failure with its reason."""
    path = case.result_path(folder)
    if not path.is_file():
        return None
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"status": "failed", "problem": f"{path.name} cannot be read: {exc}"}
    if not isinstance(found, dict) or found.get("schema") != RESULT_SCHEMA:
        return {"status": "failed", "problem": f"{path.name} is not a crystal case result"}
    if found.get("key") != case.key:
        return {"status": "failed", "problem": f"{path.name} was computed with other settings or "
                                               "another structure; run the case again"}
    return found


def _force_points(case: Case, settings: ResolvedPeriodic) -> int:
    return math.prod(plane_wave_mesh(case.structure.lattice_vectors_angstrom,
                                     settings.value("force_cutoff_hartree")))


def _seconds(case: Case, settings: ResolvedPeriodic, size: PeriodicSize, kmesh) -> float:
    """What the case computes, from the workbench's times for an SCF, the forces and the stress."""
    volume, points = case.structure.volume_angstrom3, _force_points(case, settings)
    scf = scf_seconds(size, volume, kmesh)
    whole = single_point_seconds(size, volume, kmesh, points)
    if case.kind in ("energy", "gap"):
        return scf
    if case.kind == "direct":  # the second SCF is PySCF's own, without the multigrid
        return scf + scf_seconds(size, volume, kmesh, "FFTDF")
    if case.kind == "differences":  # four displaced or strained structures
        return whole + 4 * scf
    if case.kind == "relax":
        if settings.task == "relax-atoms":  # no stress: a mesh of no points leaves the forces
            whole = scf + single_point_seconds(replace(size, pw_mesh=(0, 0, 0)), volume, kmesh,
                                               points) - scf_seconds(
                                                   replace(size, pw_mesh=(0, 0, 0)), volume, kmesh)
        return RELAX_STEPS * whole
    return whole


def _memory(case: Case, settings: ResolvedPeriodic, size: PeriodicSize, kmesh) -> float:
    atoms, points = len(case.structure.elements), _force_points(case, settings)
    if case.kind == "relax" and settings.task == "relax-atoms":
        # memory_gb counts the stress, which this case does not compute. These are its arrays
        # for the forces.
        return MEMORY_MARGIN * (BASE_MEMORY_GB + points * (300 + 24 * atoms) / 1e9)
    return memory_gb(size, atoms, kmesh, points)


def estimate(case: Case) -> dict:
    """The size of a case, and its rough memory and time on the CPU (core/periodic_cost.py). It
    needs no engine. A hybrid step has no estimated time, and the time of a PBE gap leaves out
    its band path."""
    resolved = case.resolved()
    size = periodic_size(case.structure, resolved.value("basis"),
                         resolved.value("pw_cutoff_hartree"))
    hybrid = resolved.band_gap is not None
    kmesh = (resolved.band_gap if hybrid else resolved.settings)["kmesh"].value
    hours = None if hybrid else _seconds(case, resolved, size, kmesh) / 3600
    return {"case": case.id, "kind": case.kind, "atoms": len(case.structure.elements),
            "kpoints": math.prod(kmesh), "basis_functions": size.basis_functions,
            "mesh_set_by": size.hardest_element, "cutoff_hartree": round(size.cutoff_hartree),
            "pw_mesh": list(size.pw_mesh),
            "memory_gb": round(_memory(case, resolved, size, kmesh), 1),
            "scf_minutes_on_8_threads": (
                None if hybrid else round(
                    scf_seconds(size, case.structure.volume_angstrom3, kmesh) / 60, 1)),
            "hours_on_8_threads": None if hours is None else round(hours, 2),
            "core_hours": None if hours is None else round(hours * ESTIMATE_THREADS, 1)}
