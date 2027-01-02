from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.elastic_sets import ElasticSymmetry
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


ReactionRole = Literal["reactant", "product", "ts", "reactant-complex", "product-complex"]


class ReactionMember(BaseModel):
    """One job of a reaction set and its role in the reaction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: str
    role: ReactionRole
    count: int = Field(default=1, ge=1, le=4, description=(
        "Stoichiometric count, for example 2 for a dimerisation."))


class ReactionSetInfo(BaseModel):
    """The members of a reaction set (docs/decisions.md, "Reaction sets")."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    members: tuple[ReactionMember, ...] = Field(min_length=2)


class VolumeMember(BaseModel):
    """One job of an equation of state: the crystal at a fraction of its starting volume."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: str
    volume_fraction: float = Field(gt=0)


class EquationOfStateInfo(BaseModel):
    """The volumes of an equation of state and the settings of its [equation_of_state] table
    (docs/superpowers/specs/2027-01-01-equation-of-state-design.md)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    members: tuple[VolumeMember, ...] = Field(min_length=5)
    settings: dict[str, ResolvedSetting]


class StrainMember(BaseModel):
    """One job of a set of elastic constants: the crystal with one strain component, 1 to 6 in
    Voigt's order, set to a strain."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: str
    component: int = Field(ge=1, le=6)
    strain: float


class ElasticConstantsInfo(BaseModel):
    """The strained cells of a set of elastic constants, the starting crystal's symmetry and the
    settings of its [elastic_constants] table
    (docs/superpowers/specs/2027-01-01-elastic-constants-design.md)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    members: tuple[StrainMember, ...] = Field(min_length=1)
    symmetry: ElasticSymmetry
    settings: dict[str, ResolvedSetting]


class JobSetRecord(BaseModel):
    """sets/<set id>.json: a named group of jobs created by one submission, such as the isomers
    of job 2 or the molecules of a batch run. Its members never change. Version 2 adds the set's
    kind and the candidates and conformers of an NMR set, or the members of a reaction set
    with their roles; the reader accepts version 1. The volumes of an equation of state and
    the strains of elastic constants are left out of the record of any other set, so an earlier
    workbench still reads those. Each job of a set of magnetic orders holds its own order
    (core/magnetism.py, StartingMoments)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1, 2] = 2
    set_id: str
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime
    route: Route
    actor: str | None = None
    job_ids: tuple[str, ...] = Field(min_length=1)
    kind: Literal["plain", "nmr", "reaction", "equation-of-state",
                  "elastic-constants", "magnetic-orders"] = "plain"
    nmr: NmrSetInfo | None = None
    reaction: ReactionSetInfo | None = None
    equation_of_state: EquationOfStateInfo | None = Field(
        default=None, exclude_if=lambda v: v is None)
    elastic_constants: ElasticConstantsInfo | None = Field(
        default=None, exclude_if=lambda v: v is None)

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
        if (self.kind == "reaction") != (self.reaction is not None):
            raise ValueError("a reaction set needs its members and their roles, and only a "
                             "reaction set has them")
        if self.reaction is not None and sorted(
                m.job_id for m in self.reaction.members) != sorted(self.job_ids):
            raise ValueError("every job of a reaction set has a role")
        if (self.kind == "equation-of-state") != (self.equation_of_state is not None):
            raise ValueError("an equation of state needs its volumes, and only an equation of "
                             "state has them")
        if self.equation_of_state is not None and sorted(
                m.job_id for m in self.equation_of_state.members) != sorted(self.job_ids):
            raise ValueError("every job of an equation of state has a volume")
        if (self.kind == "elastic-constants") != (self.elastic_constants is not None):
            raise ValueError("a set of elastic constants needs its strains, and only such a set "
                             "has them")
        if self.elastic_constants is not None and sorted(
                m.job_id for m in self.elastic_constants.members) != sorted(self.job_ids):
            raise ValueError("every job of a set of elastic constants has a strain")
        return self


@dataclass(frozen=True)
class ProjectInfo:
    record: ProjectRecord
    path: Path
    available: bool  # False when the registered folder is missing, for example after a move
