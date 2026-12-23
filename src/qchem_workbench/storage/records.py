from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.setting import ResolvedSetting
from ..jobs.model import Route


class ProjectRecord(BaseModel):
    """project.json: written once when the project is created."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime
    route: Route
    actor: str | None = None


class NmrMember(BaseModel):
    """One job of an NMR set: a conformer of a candidate structure."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: str
    candidate: str = Field(min_length=1, max_length=200)
    conformer: int = Field(ge=1)
    force_field_energy_kj_mol: float | None = None
    source: Literal["conformer-search", "researcher"]


class NmrSetInfo(BaseModel):
    """The candidates of an NMR set and their conformers (docs/decisions.md, "NMR sets")."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidates: tuple[str, ...] = Field(min_length=1)
    members: tuple[NmrMember, ...] = Field(min_length=1)
    conformer_settings: dict[str, ResolvedSetting] | None = None  # None when no search ran
    rdkit_version: str | None = None


class JobSetRecord(BaseModel):
    """sets/<set id>.json: a named group of jobs created by one submission, such as the isomers
    of job 2 or the molecules of a batch run. Its members never change. Version 2 adds the set's
    kind and the candidates and conformers of an NMR set; the reader accepts version 1."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1, 2] = 2
    set_id: str
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime
    route: Route
    actor: str | None = None
    job_ids: tuple[str, ...] = Field(min_length=1)
    kind: Literal["plain", "nmr"] = "plain"
    nmr: NmrSetInfo | None = None

    @model_validator(mode="after")
    def _nmr_members(self) -> "JobSetRecord":
        if (self.kind == "nmr") != (self.nmr is not None):
            raise ValueError("an NMR set needs its candidates and conformers, and only an NMR "
                             "set has them")
        if self.nmr is not None:
            if sorted(m.job_id for m in self.nmr.members) != sorted(self.job_ids):
                raise ValueError("every job of an NMR set is one conformer of a candidate")
            if {m.candidate for m in self.nmr.members} != set(self.nmr.candidates):
                raise ValueError("every candidate of an NMR set has a conformer")
        return self


@dataclass(frozen=True)
class ProjectInfo:
    record: ProjectRecord
    path: Path
    available: bool  # False when the registered folder is missing, for example after a move
