"""The result of a script job: how the script ended, the values it reported through qcw_script,
the files it wrote in output/files and the provenance of the run.

A script result is a separate model from a preset calculation's Result, with kind "script" and
its own schema version. The workbench makes no claim about a script's method, phase or
convergence, so every place that shows, prints or exports a script result labels it with
TRUST_LABEL, and its energies never enter a set comparison, a minimum marking or a methods
sentence."""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .bundle import EngineEnvironment, EngineImage, check_runs_in
from .molecule import Molecule, v1_problems
from .periodic_result import PeriodicResult
from .prepare_result import PreparationResult
from .qmmm_result import QmmmResult
from .result import (
    EngineMemory,
    EnginePatch,
    GpuInfo,
    Result,
    ResultUnreadable,
    field_names,
    result_text,
    unreadable,
)
from .script import ScriptInput

TRUST_LABEL = "Computed by your script"

# The limits of a script's report (provisional, chosen to keep a result file small enough to
# read whole): labels of at most 120 characters and at most 100 structures.
LABEL_MAX_CHARS = 120
MAX_REPORTED_STRUCTURES = 100

ScriptFailureReason = Literal[
    "script_exited_with_error", "script_time_limit", "script_wrote_reserved_file",
    "script_not_started", "device_unavailable", "gpu_unavailable",
    "engine_patch_record_invalid",
]

# One part of a path inside output/files: no '/', backslash or control character. A path is
# its parts joined by '/', with no part that is empty, '.' or '..'.
_PART = re.compile(r"^[^/\\\x00-\x1f]+$")


class ScriptFailure(BaseModel):
    """Why a script job failed, with the script's exit code when it ran and the last lines of
    its log (at most 20, each cut to 300 characters by the runner)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: ScriptFailureReason
    message: str
    exit_code: int | None = None
    log_tail: tuple[str, ...] = Field(default=(), max_length=20)


class ReportedEnergy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1, max_length=LABEL_MAX_CHARS)
    energy_hartree: float
    method: str | None = Field(default=None, max_length=LABEL_MAX_CHARS)


class ReportedStructure(BaseModel):
    """A structure the script reported. The result keeps any structure, including one version 1
    cannot compute (for example one with a transition metal); molecule() says whether a preset
    job can start from it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1, max_length=LABEL_MAX_CHARS)
    elements: tuple[str, ...] = Field(min_length=1)
    coordinates_angstrom: tuple[tuple[float, float, float], ...] = Field(min_length=1)
    charge: int = 0
    multiplicity: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _one_row_per_atom(self) -> "ReportedStructure":
        if len(self.elements) != len(self.coordinates_angstrom):
            raise ValueError(f"{len(self.elements)} elements but "
                             f"{len(self.coordinates_angstrom)} coordinate rows")
        return self

    def molecule(self) -> Molecule:
        """The structure as a Molecule a preset job can start from; ValueError with every
        reason when version 1 cannot compute it."""
        problems = v1_problems(self.elements, self.coordinates_angstrom, self.charge,
                               self.multiplicity)
        if problems:
            raise ValueError(f"the structure {self.label!r} cannot start a calculation: "
                             + "; ".join(problems))
        return Molecule(name=self.label, elements=self.elements,
                        coordinates_angstrom=self.coordinates_angstrom, charge=self.charge,
                        multiplicity=self.multiplicity)


class ReportedValue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1, max_length=LABEL_MAX_CHARS)
    value: bool | int | float | str
    unit: str | None = Field(default=None, max_length=LABEL_MAX_CHARS)


class Reported(BaseModel):
    """The energies, structures and values the script reported, in the order it reported
    them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    energies: tuple[ReportedEnergy, ...] = ()
    structures: tuple[ReportedStructure, ...] = Field(default=(),
                                                      max_length=MAX_REPORTED_STRUCTURES)
    values: tuple[ReportedValue, ...] = ()


class OutputFile(BaseModel):
    """A file the script wrote, by its path relative to output/files."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _relative_path(self) -> "OutputFile":
        parts = self.path.split("/")
        if self.path.startswith("/") or any(
                part in ("", ".", "..") or _PART.fullmatch(part) is None for part in parts):
            raise ValueError(f"the output file path {self.path!r} must be a relative path "
                             "inside output/files")
        return self


class ScriptProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    workbench_version: str
    engine_versions: dict[str, str]
    # Every installed Python distribution in the image, lower-case name -> version.
    python_packages: dict[str, str]
    python_version: str
    # Where the script ran: the engine image, or the host's own environment; exactly one is set.
    image: EngineImage | None = None
    environment: EngineEnvironment | None = None
    engine_patches: tuple[EnginePatch, ...] = ()
    device: Literal["cpu", "gpu"] | None  # None: the job was refused before any device ran it
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    memory: EngineMemory | None
    script: ScriptInput  # the script's name, size and SHA-256
    inputs: tuple[ScriptInput, ...] = ()
    molecule_hash: str | None  # None: the job had no molecule
    time_limit_minutes: int = Field(ge=1)
    # "none": the engine image ran the script with no network. "host": the script ran in the
    # host's own environment, where the workbench cannot cut it off from the network.
    network: Literal["none", "host"] = "none"
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime

    @model_validator(mode="after")
    def _runs_in(self) -> "ScriptProvenance":
        check_runs_in(self.image, self.environment)
        return self


class ScriptResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["script"] = "script"
    schema_version: Literal[1] = 1
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    exit_code: int | None  # None: the script did not start
    failure: ScriptFailure | None = None
    reported: Reported = Reported()
    files: tuple[OutputFile, ...] = ()
    # Reports the runner could not read, in plain language; a report never fails a job.
    warnings: tuple[str, ...] = ()
    provenance: ScriptProvenance

    @model_validator(mode="after")
    def _consistent(self) -> "ScriptResult":
        if self.status == "failed" and self.failure is None:
            raise ValueError("a failed script result needs its failure")
        if self.status == "completed" and self.failure is not None:
            raise ValueError("a completed script result cannot carry a failure")
        if self.status == "completed" and self.exit_code != 0:
            raise ValueError("a completed script result has exit code 0, got "
                             f"{self.exit_code}")
        paths = [f.path for f in self.files]
        if len(set(paths)) != len(paths):
            raise ValueError("an output file is listed twice")
        return self


AnyResult = Result | ScriptResult | QmmmResult | PreparationResult | PeriodicResult


def parse_job_result(text: str) -> AnyResult:
    """A job's result from its JSON text: a ScriptResult when its "kind" is "script", a
    QmmmResult when it is "qmmm", a PeriodicResult when it is "periodic", and a preset
    Result when it has no "kind". ResultUnreadable otherwise, with a message that never repeats
    the text (core/result.py, unreadable)."""
    known = (field_names(Result) | field_names(ScriptResult) | field_names(QmmmResult)
             | field_names(PreparationResult) | field_names(PeriodicResult))
    try:
        data = json.loads(text)
        if isinstance(data, dict) and "kind" in data:
            if data["kind"] == "qmmm":
                return QmmmResult.model_validate_json(text)
            if data["kind"] == "periodic":
                return PeriodicResult.model_validate_json(text)
            if data["kind"] == "prepare-protein":
                return PreparationResult.model_validate_json(text)
            if data["kind"] != "script":
                raise ResultUnreadable("the result's kind is not known")
            return ScriptResult.model_validate_json(text)
        return Result.model_validate_json(text)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise unreadable(exc, known) from None


def read_job_result(path: Path) -> AnyResult:
    """The result file of a job, of either kind (parse_job_result), read without following a
    link, never from a special file and under the size limit (core/safe_files.py)."""
    return parse_job_result(result_text(path))
