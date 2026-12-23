"""A case: one calculation or one check of the crystal tiers, with everything that decides its
result."""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from ...core.crystal import PeriodicStructure
from ...core.periodic import PeriodicRequest, ResolvedPeriodic, resolve_periodic

RESULT_SCHEMA = "qcw.validation-crystal-case.v1"
Kind = Literal["energy", "gap", "relax", "derivatives", "differences", "direct"]


@dataclass(frozen=True)
class Case:
    """kind (what crystals/compute.py does):
      energy       the SCF energy with its dispersion term, and the gap on the mesh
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

    def resolved(self) -> ResolvedPeriodic:
        request = {"device": "cpu", **self.request}
        return resolve_periodic(PeriodicRequest(**request), self.structure)

    @property
    def key(self) -> str:
        """SHA-256 of what decides the case's numbers: a stored result of another key is stale."""
        settings = self.resolved()
        payload = {"kind": self.kind, "structure": self.structure.content_hash,
                   "task": settings.task, "bands": settings.bands,
                   "settings": {k: s.value for k, s in settings.settings.items()},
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
