"""The result of a protein preparation job (core/prepare.py)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from .bundle import EngineEnvironment, EngineImage, check_runs_in
from .prepare import RESTRAINT_KJ_PER_MOL_A2, WATER_LAYER_ANGSTROM, PrepareRequest
from .result import Failure


class PkaEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    chain: str
    residue_number: int
    residue: str
    pka: float | None
    state: str
    source: Literal["propka", "researcher"]


class ChainBreak(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    chain: str
    after_residue: int
    before_residue: int


class PreparationProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workbench_version: str
    engine_versions: dict[str, str]
    image: EngineImage | None = None
    environment: EngineEnvironment | None = None
    request: PrepareRequest
    structure_sha256: str
    water_layer_angstrom: float = WATER_LAYER_ANGSTROM
    restraint_kj_per_mol_a2: float = RESTRAINT_KJ_PER_MOL_A2
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime

    @model_validator(mode="after")
    def _runs_in(self) -> "PreparationProvenance":
        check_runs_in(self.image, self.environment)
        return self


class PreparationResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    kind: Literal["prepare-protein"] = "prepare-protein"
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    failure: Failure | None = None
    warnings: tuple[str, ...] = ()
    protonation: tuple[PkaEntry, ...] = ()
    chain_breaks: tuple[ChainBreak, ...] = ()
    removed_heterogens: tuple[str, ...] = ()
    atom_count: int | None = None
    water_count: int | None = None
    system_hash: str | None = None
    provenance: PreparationProvenance

    @model_validator(mode="after")
    def _consistent(self) -> "PreparationResult":
        if (self.status == "failed") != (self.failure is not None):
            raise ValueError("a failed result has a failure, and a completed one has none")
        return self
