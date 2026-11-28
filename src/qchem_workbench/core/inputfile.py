import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from .calculation import CalculationRequest
from .edit_history import (
    MAX_CHARGE,
    MAX_EDIT_LOG_CHARS,
    MAX_EDIT_START_CHARS,
    MIN_CHARGE,
    EditHistory,
)
from .errors import InputError
from .molecule import MAX_RECORD_ATOMS, StructureRecord, record_problem

# A starting structure as XYZ text.
_StartXyz = Annotated[str, Field(max_length=MAX_EDIT_START_CHARS)]
# edit_start is read as XYZ text when it is a string and as a record otherwise, so a record's
# errors are reported without the string branch's.
_EditStart = Annotated[
    Annotated[StructureRecord, Tag("record")] | Annotated[_StartXyz, Tag("xyz")],
    Discriminator(lambda value: "xyz" if isinstance(value, str) else "record")]
_EDIT_FIELDS = ("edit_log", "edit_start", "edit_start_charge", "edit_end_charge")


class MoleculeSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    xyz: str | None = None
    xyz_file: str | None = None
    smiles: str | None = None
    charge: int | None = None
    multiplicity: int | None = None
    # The structure's history in the 3D editor, when it was edited there (core/edit_history.py):
    # the command log, the structure the editor started from, and the charge at each end. The
    # four come together; the service checks the log's start and end against them and the
    # molecule. edit_start is a molecule record (a TOML table) with the bonds and their orders;
    # XYZ text, the form the interface wrote before the record, is still read.
    edit_log: str | None = Field(default=None, max_length=MAX_EDIT_LOG_CHARS)
    edit_start: _EditStart | None = None
    edit_start_charge: int | None = Field(default=None, ge=MIN_CHARGE, le=MAX_CHARGE)
    edit_end_charge: int | None = Field(default=None, ge=MIN_CHARGE, le=MAX_CHARGE)

    @field_validator("edit_start", mode="before")
    @classmethod
    def _start_atom_count(cls, value: Any) -> Any:
        """Refuse a starting record above the record's atom limit in words, before the
        record's own field limits answer it."""
        if isinstance(value, Mapping):
            for name in ("elements", "coordinates_angstrom"):
                rows = value.get(name)
                if isinstance(rows, list | tuple) and len(rows) > MAX_RECORD_ATOMS:
                    raise _start_error(f"{name} has {len(rows)} entries, and a starting "
                                       f"structure holds at most {MAX_RECORD_ATOMS} atoms")
        return value

    @field_validator("edit_start")
    @classmethod
    def _start_is_a_structure(cls, value: StructureRecord | str | None):
        """A starting record must be a structure the 3D editor can open again
        (molecule.record_problem), so qcw edit run start.json never meets a bad one later."""
        if isinstance(value, StructureRecord) and (problem := record_problem(value)):
            raise _start_error(problem)
        return value

    @model_validator(mode="after")
    def _one_source(self) -> "MoleculeSpec":
        given = [s for s in (self.xyz, self.xyz_file, self.smiles) if s is not None]
        if len(given) != 1:
            raise ValueError(
                f"molecule {self.name!r} needs exactly one of xyz, xyz_file or smiles"
            )
        edit = [getattr(self, name) is not None for name in _EDIT_FIELDS]
        if any(edit) and not all(edit):
            missing = ", ".join(n for n, given in zip(_EDIT_FIELDS, edit, strict=True)
                                if not given)
            raise ValueError(f"molecule {self.name!r} has part of an edit history from the 3D "
                             f"editor; add {missing}, or leave out every edit_ field")
        return self

    def edit_history(self) -> EditHistory | None:
        """The structure's history in the 3D editor, or None when it was not edited there."""
        if self.edit_log is None:
            return None
        record = self.edit_start if isinstance(self.edit_start, StructureRecord) else None
        xyz = self.edit_start if isinstance(self.edit_start, str) else None
        return EditHistory(log=self.edit_log, start=record, start_xyz=xyz,
                           start_charge=self.edit_start_charge or 0,
                           end_charge=self.edit_end_charge or 0)


def _start_error(problem: str) -> PydanticCustomError:
    return PydanticCustomError("edit_start", "the starting structure is not one the 3D editor "
                               "can open: {problem}", {"problem": problem})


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
