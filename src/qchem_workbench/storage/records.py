from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class JobSetRecord(BaseModel):
    """sets/<set id>.json: a named group of jobs created by one submission, such as the isomers
    of job 2 or the molecules of a batch run. Its members never change."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    set_id: str
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime
    route: Route
    actor: str | None = None
    job_ids: tuple[str, ...] = Field(min_length=1)


@dataclass(frozen=True)
class ProjectInfo:
    record: ProjectRecord
    path: Path
    available: bool  # False when the registered folder is missing, for example after a move
