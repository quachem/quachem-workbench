import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from .calculation import ResolvedCalculation
from .molecule import Molecule

BUNDLE_FILE = "bundle.json"
OUTPUT_DIR = "output"
RESULT_FILE = "result.json"
LOG_FILE = "engine.log"
# A Docker image ID or registry digest: the algorithm and 64 lower-case hexadecimal digits.
DIGEST_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


class EngineImage(BaseModel):
    model_config = ConfigDict(frozen=True)

    reference: str
    digest: str

    @field_validator("digest")
    @classmethod
    def _sha256(cls, value: str) -> str:
        if not DIGEST_PATTERN.fullmatch(value):
            raise ValueError("the engine image digest must have the form sha256:<64 lower-case "
                             f"hexadecimal digits>, got {value!r}")
        return value


class JobBundle(BaseModel):
    """Everything the runner needs for one job: one calculation on one molecule."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    job_id: str
    created_at: datetime
    molecule: Molecule
    calculation: ResolvedCalculation
    image: EngineImage
    target: str = "local"
    route: Literal["cli", "interface"] = "cli"
    actor: str | None = None

    def write(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=False)
        path = directory / BUNDLE_FILE
        with open(path, "x", encoding="utf-8") as fh:
            fh.write(self.model_dump_json(indent=2))
        return path

    @classmethod
    def read(cls, directory: Path) -> "JobBundle":
        return cls.model_validate_json((directory / BUNDLE_FILE).read_text(encoding="utf-8"))
