import tomllib
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .calculation import CalculationRequest
from .errors import InputError

# The most characters of a structure's edit log a job input may carry, as many as the interface
# accepts for a MOL block from the sketcher.
MAX_EDIT_LOG_CHARS = 1_000_000


class MoleculeSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    xyz: str | None = None
    xyz_file: str | None = None
    smiles: str | None = None
    charge: int | None = None
    multiplicity: int | None = None
    # The 3D editor's command log for this structure, when the structure was edited there (spec
    # section 4, "Command log"); the result's provenance keeps it.
    edit_log: str | None = Field(default=None, max_length=MAX_EDIT_LOG_CHARS)

    @model_validator(mode="after")
    def _one_source(self) -> "MoleculeSpec":
        given = [s for s in (self.xyz, self.xyz_file, self.smiles) if s is not None]
        if len(given) != 1:
            raise ValueError(
                f"molecule {self.name!r} needs exactly one of xyz, xyz_file or smiles"
            )
        return self


class JobInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation: CalculationRequest
    molecules: list[MoleculeSpec] = Field(min_length=1)
    # The folder XYZ files are read from; None when the input arrived as text, in which case
    # every XYZ file must be among `files` and nothing is read from disk.
    base_dir: Path | None
    source_path: Path
    files: dict[str, str] = Field(default_factory=dict)


def load_job_input(path: Path) -> JobInput:
    path = Path(path)
    if not path.is_file():
        raise InputError(f"{path}: input file not found")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{path}: the file is not valid UTF-8 text: {exc}") from exc
    except OSError as exc:
        raise InputError(f"{path}: cannot read the input file: {exc}") from exc
    return parse_job_input(text, path, base_dir=path.resolve().parent)


def parse_job_input(text: str, source: Path, *, base_dir: Path | None = None,
                    files: Mapping[str, str] | None = None) -> JobInput:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"{source} is not valid TOML: {exc}") from exc
    for key in data:
        if key not in ("calculation", "molecule"):
            raise InputError(
                f"{source} has an unknown section [{key}]; a job input has [calculation] and "
                "[[molecule]]"
            )
    if not data.get("molecule"):
        raise InputError(f"{source} needs at least one [[molecule]] entry")
    try:
        return JobInput(
            calculation=data.get("calculation", {}),
            molecules=data["molecule"],
            base_dir=base_dir,
            source_path=Path(source),
            files=dict(files or {}),
        )
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        raise InputError(f"{source}: {details}") from exc


def referenced_files(job: JobInput) -> list[str]:
    """The XYZ files the input names, in molecule order."""
    return [m.xyz_file for m in job.molecules if m.xyz_file is not None]
