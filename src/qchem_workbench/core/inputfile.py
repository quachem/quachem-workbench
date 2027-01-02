import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal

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
from .elastic_sets import ElasticConstantsRequest
from .eos_sets import EquationOfStateRequest
from .errors import InputError
from .magnetism import MagnetismRequest
from .molecule import MAX_RECORD_ATOMS, Lattice, StructureRecord, record_problem
from .periodic import PeriodicRequest, PeriodicTask
from .prepare import MAX_STRUCTURE_BYTES, PrepareRequest
from .qmmm import QmmmRequest, QmmmSetup
from .qmmm_job import MAX_SYSTEM_BYTES, MAX_TOPOLOGY_BYTES
from .script import (
    INPUTS_MAX_BYTES,
    SCRIPT_MAX_BYTES,
    ScriptRequest,
    input_name_problem,
    script_name_problem,
)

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
    # A reaction set's member: its role and stoichiometric count (core/reaction_sets.py). Only a
    # reaction-set submission accepts them (refuse_roles).
    role: Literal["reactant", "product", "ts", "reactant-complex", "product-complex"] | None = None
    count: int = Field(default=1, ge=1, le=4)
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


class QmmmTable(QmmmRequest):
    """The [qmmm] table: the setup files (several make a job set), the ProteinSystem file they
    were made on, the Amber topology when the system uses one, and the QM/MM settings."""

    setup: str | list[str] = Field(min_length=1)
    system: str
    topology: str | None = None

    def setup_names(self) -> list[str]:
        return [self.setup] if isinstance(self.setup, str) else list(self.setup)


# A crystal file of 200 atoms is a few kB; this leaves room for symmetry tables and comments.
MAX_CRYSTAL_BYTES = 5 * 1024 * 1024


class CrystalSpec(BaseModel):
    """A [[crystal]] entry: a file, or a lattice (three vectors in Å) with its atoms, each as
    ["Si", x, y, z] in Å, or in fractions of the lattice vectors with fractional = true."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    file: str | None = None
    lattice: Lattice | None = None
    atoms: list[tuple[str, float, float, float]] | None = Field(
        default=None, min_length=1, max_length=MAX_RECORD_ATOMS)
    fractional: bool = False
    # True for a slab with its vacuum along c, which a CIF or POSCAR file cannot say.
    slab: bool | None = None
    # 0-based atoms that stay where they are in a relaxation.
    fixed_atoms: tuple[int, ...] | None = None
    # 0-based atoms of an adsorbate: the entry then gives an adsorption energy from three jobs.
    adsorbate_atoms: tuple[int, ...] | None = None

    @model_validator(mode="after")
    def _one_source(self) -> "CrystalSpec":
        inline = self.lattice is not None and self.atoms is not None
        if (self.file is not None) == inline or (
                self.file is not None and (self.lattice or self.atoms or self.fractional)):
            raise ValueError("a crystal needs either file, or lattice and atoms")
        return self


class JobInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A job input runs a preset calculation, the researcher's own script, or a QM/MM calculation.
    calculation: CalculationRequest | None = None
    script: ScriptRequest | None = None
    qmmm: QmmmTable | None = None
    prepare: PrepareRequest | None = None
    periodic: PeriodicRequest | None = None
    # With this table, the periodic job runs its one crystal at several volumes.
    equation_of_state: EquationOfStateRequest | None = None
    # With this table, the periodic job runs its one crystal in several strained cells.
    elastic_constants: ElasticConstantsRequest | None = None
    # The starting moments of the atoms, or the magnetic orders to compare.
    magnetism: MagnetismRequest | None = None
    # The crystals of a periodic job file; several make a job set.
    crystals: list[CrystalSpec] = Field(default_factory=list)
    # A calculation needs at least one molecule; a script may have none.
    molecules: list[MoleculeSpec] = Field(default_factory=list)
    # The folder XYZ files, the script and its inputs are read from; None when the input
    # arrived as text, in which case every file must be among `files` (XYZ) or `script_files`
    # (the script and its inputs) and nothing is read from disk.
    base_dir: Path | None
    source_path: Path
    files: dict[str, str] = Field(default_factory=dict)
    script_files: dict[str, bytes] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _calculation_or_script(self) -> "JobInput":
        if (self.periodic is None) != (not self.crystals):
            raise ValueError("a [periodic] table needs at least one [[crystal]] entry, and a "
                             "[[crystal]] entry needs a [periodic] table")
        if self.equation_of_state is not None:
            self._check_equation_of_state()
        if self.elastic_constants is not None:
            self._check_elastic_constants()
        if self.magnetism is not None:
            self._check_magnetism()
        if self.periodic is not None:
            if len(self.crystals) > 1 and any(c.adsorbate_atoms is not None
                                              for c in self.crystals):
                raise ValueError("a job file with adsorbate_atoms has one [[crystal]] entry")
            return self
        if self.qmmm is not None or self.prepare is not None:
            if self.molecules:
                raise ValueError("a [qmmm] or [prepare] job takes its structure from its own "
                                 "file, so it takes no [[molecule]] table")
            return self
        if (self.calculation is None) == (self.script is None):
            raise ValueError("a job input has either [calculation] or [script]")
        if self.calculation is not None and not self.molecules:
            raise ValueError("a calculation needs at least one [[molecule]] entry")
        return self

    def _check_equation_of_state(self) -> None:
        if self.periodic is None:
            raise ValueError("an [equation_of_state] table needs a [periodic] table")
        if len(self.crystals) != 1:
            raise ValueError("an equation of state starts from one [[crystal]] entry")
        if self.crystals[0].adsorbate_atoms is not None:
            raise ValueError("an equation of state takes no adsorbate_atoms")
        if "task" in self.periodic.model_fields_set:
            raise ValueError("leave task out of [periodic] for an equation of state; relax_atoms "
                             "in [equation_of_state] says whether the atoms relax at each volume")
        if self.periodic.bands or self.periodic.band_gap is not None:
            raise ValueError("leave out bands and [periodic.band_gap] for an equation of state, "
                             "which uses only the energies; run them on the crystal by itself")

    def _check_magnetism(self) -> None:
        if self.periodic is None:
            raise ValueError("a [magnetism] table needs a [periodic] table")
        if self.elastic_constants is not None:
            raise ValueError("elastic constants take no [magnetism] table yet, because a strained "
                             "cell can change the moments and no test covers that")
        if any(c.adsorbate_atoms is not None for c in self.crystals):
            raise ValueError("an adsorption energy takes no [magnetism] table yet, because its "
                             "three cells would each need their own starting moments")
        if self.magnetism.atom_moments is not None and len(self.crystals) > 1:
            raise ValueError("atom_moments gives one value for each atom of one [[crystal]] entry; "
                             "give moments by element for several crystals")
        if not self.magnetism.compare_orders:
            return
        if len(self.crystals) != 1:
            raise ValueError("compare_orders takes one [[crystal]] entry")
        if self.equation_of_state is not None:
            raise ValueError("compare_orders and an [equation_of_state] table make two kinds of "
                             "job set; compare the orders first, then give the chosen order's "
                             "moments to the equation of state")
        if self.periodic.task is PeriodicTask.RELAX_CELL:
            raise ValueError("compare_orders computes every order in the same cell, so the task is "
                             "single-point or relax-atoms; relax the cell of one order first")

    def _check_elastic_constants(self) -> None:
        if self.periodic is None:
            raise ValueError("an [elastic_constants] table needs a [periodic] table")
        if self.equation_of_state is not None:
            raise ValueError("a job input has [equation_of_state] or [elastic_constants], and "
                             "not both; submit them as two job sets")
        if len(self.crystals) != 1:
            raise ValueError("elastic constants start from one [[crystal]] entry")
        if self.crystals[0].adsorbate_atoms is not None:
            raise ValueError("elastic constants take no adsorbate_atoms")
        if "task" in self.periodic.model_fields_set:
            raise ValueError("leave task out of [periodic] for elastic constants; the atoms "
                             "relax in each strained cell")
        if self.periodic.bands or self.periodic.band_gap is not None:
            raise ValueError("leave out bands and [periodic.band_gap] for elastic constants, "
                             "which use only the stress; run them on the crystal by itself")


ROLE_REFUSAL = ("A molecule with a role belongs to a reaction set. Submit this file with qcw "
                "sets reaction-submit, or remove the role.")


def refuse_roles(job: JobInput) -> None:
    """Refuse a job input whose molecules carry reaction-set roles, outside a reaction set."""
    if any(m.role is not None or m.count != 1 for m in job.molecules):
        raise InputError(ROLE_REFUSAL)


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
                    files: Mapping[str, str] | None = None,
                    script_files: Mapping[str, bytes] | None = None) -> JobInput:
    """Read a job input. With `base_dir`, the files it names are read from that folder; without
    it, XYZ files come from `files` and the script and its inputs from `script_files`."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"{source} is not valid TOML: {exc}") from exc
    for key in data:
        if key not in ("calculation", "script", "molecule", "qmmm", "prepare", "periodic",
                       "equation_of_state", "elastic_constants", "magnetism", "crystal"):
            raise InputError(
                f"{source} has an unknown section [{key}]; a job input has [calculation], "
                "[script], [qmmm], [prepare] or [periodic], and [[molecule]] or [[crystal]]"
            )
    if sum(k in data for k in ("calculation", "script", "qmmm", "prepare", "periodic")) > 1:
        raise InputError(f"{source} has more than one of [calculation], [script], [qmmm], "
                         "[prepare] and [periodic]; a job input has one of them")
    is_periodic = "periodic" in data
    for key in ("equation_of_state", "elastic_constants", "magnetism"):
        if key in data and not is_periodic:
            article = "a" if key == "magnetism" else "an"
            raise InputError(f"{source}: {article} [{key}] table needs a [periodic] table")
    if "crystal" in data and not is_periodic:
        raise InputError(f"{source}: a [[crystal]] entry needs a [periodic] table")
    if is_periodic and data.get("molecule"):
        raise InputError(f"{source}: a [periodic] job takes [[crystal]] entries and no "
                         "[[molecule]] table")
    is_script, is_prepare = "script" in data, "prepare" in data
    is_qmmm = "qmmm" in data or is_prepare
    if is_qmmm and data.get("molecule"):
        raise InputError(f"{source}: a [qmmm] or [prepare] job takes its structure from its "
                         "own file, so it takes no [[molecule]] table")
    if not (is_script or is_qmmm or is_periodic) and not data.get("molecule"):
        raise InputError(f"{source} needs at least one [[molecule]] entry")
    try:
        return JobInput(
            calculation=(None if is_script or is_qmmm or is_periodic
                         else data.get("calculation", {})),
            script=data["script"] if is_script else None,
            qmmm=data.get("qmmm"),
            prepare=data.get("prepare"),
            periodic=data.get("periodic"),
            equation_of_state=data.get("equation_of_state"),
            elastic_constants=data.get("elastic_constants"),
            magnetism=data.get("magnetism"),
            crystals=data.get("crystal", []),
            molecules=data.get("molecule", []),
            base_dir=base_dir,
            source_path=Path(source),
            files=dict(files or {}),
            script_files=dict(script_files or {}),
        )
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        raise InputError(f"{source}: {details}") from exc


def script_payload(job: JobInput) -> tuple[str, dict[str, bytes]]:
    """The script's text and the bytes of each input file the [script] table names. They are
    read from the job file's folder, or taken from the files sent with the input when it
    arrived as text; a name is checked before any file is opened."""
    script, source = job.script, job.source_path
    if script is None:
        raise InputError(f"{source} has no [script] table")
    if problem := script_name_problem(script.file):
        raise InputError(f"{source}: {problem}")
    for name in script.inputs:
        if problem := input_name_problem(name):
            raise InputError(f"{source}: {problem}")
    if job.base_dir is None:
        named = {script.file, *script.inputs}
        for name in sorted(job.script_files):
            if name not in named:
                raise InputError(f"{source}: the file {name} was sent, but the [script] table "
                                 "does not name it as the script or an input")
        if script.file not in job.script_files:
            raise InputError(f"{source}: the script {script.file} was not sent with the job "
                             "input")
        raw = job.script_files[script.file]
        inputs = {}
        for name in script.inputs:
            if name not in job.script_files:
                raise InputError(f"{source}: the input file {name} was not sent with the job "
                                 "input")
            inputs[name] = job.script_files[name]
    else:
        raw = _read_beside(job.base_dir / script.file, "the script", SCRIPT_MAX_BYTES, source)
        inputs = {name: _read_beside(job.base_dir / name, "the input file", INPUTS_MAX_BYTES,
                                     source) for name in script.inputs}
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{source}: the script {script.file} is not UTF-8 text: {exc}") from exc
    return text, inputs


def qmmm_payload(job: JobInput) -> tuple[list[tuple[str, QmmmSetup]], bytes, bytes | None]:
    """The setups the [qmmm] table names (each with its file name), the system file's bytes and
    the topology's, read from the job file's folder or taken from the files sent with the input
    when it arrived as text."""
    table, source = job.qmmm, job.source_path
    if table is None:
        raise InputError(f"{source} has no [qmmm] table")
    names = [*table.setup_names(), table.system] + ([table.topology] if table.topology else [])
    for name in names:
        if problem := input_name_problem(name):
            raise InputError(f"{source}: {problem}")
    limits = {table.system: MAX_SYSTEM_BYTES}
    if table.topology:
        limits[table.topology] = MAX_TOPOLOGY_BYTES

    def read(name: str) -> bytes:
        limit = limits.get(name, MAX_SYSTEM_BYTES)
        if job.base_dir is None:
            if name not in job.script_files:
                raise InputError(f"{source}: the file {name} was not sent with the job input")
            data = job.script_files[name]
            if len(data) > limit:
                raise InputError(f"{source}: the file {name} is {len(data)} bytes, and a QM/MM "
                                 f"job takes at most {limit} bytes")
            return data
        return _read_beside(job.base_dir / name, f"the file {name}", limit, source,
                            "a QM/MM job")

    if job.base_dir is None:
        for name in sorted(job.script_files):
            if name not in names:
                raise InputError(f"{source}: the file {name} was sent, but the [qmmm] table "
                                 "does not name it")
    setups = []
    for name in table.setup_names():
        try:
            setups.append((name, QmmmSetup.model_validate_json(read(name))))
        except ValidationError as exc:
            raise InputError(f"{source}: the setup file {name} is not a QmmmSetup record: "
                             f"{exc.errors()[0]['msg']}") from exc
    return setups, read(table.system), read(table.topology) if table.topology else None


def prepare_payload(job: JobInput) -> bytes:
    """The structure file a [prepare] table names, read from the job file's folder or taken
    from the files sent with the input."""
    table, source = job.prepare, job.source_path
    if problem := input_name_problem(table.structure):
        raise InputError(f"{source}: {problem}")
    if job.base_dir is not None:
        return _read_beside(job.base_dir / table.structure, f"the structure {table.structure}",
                            MAX_STRUCTURE_BYTES, source, "a preparation job")
    extra = sorted(set(job.script_files) - {table.structure})
    if extra:
        raise InputError(f"{source}: the file {extra[0]} was sent, but the [prepare] table does "
                         "not name it")
    if table.structure not in job.script_files:
        raise InputError(f"{source}: the structure {table.structure} was not sent with the job "
                         "input")
    data = job.script_files[table.structure]
    if len(data) > MAX_STRUCTURE_BYTES:
        raise InputError(f"{source}: the structure {table.structure} is {len(data)} bytes, and "
                         f"a preparation job takes at most {MAX_STRUCTURE_BYTES} bytes")
    return data


def crystal_file(job: JobInput, spec: CrystalSpec) -> bytes:
    """The file a [[crystal]] entry names, read from the job file's folder or taken from the
    files sent with the input."""
    source = job.source_path
    if problem := input_name_problem(spec.file):
        raise InputError(f"{source}: {problem}")
    if job.base_dir is not None:
        return _read_beside(job.base_dir / spec.file, f"the crystal {spec.file}",
                            MAX_CRYSTAL_BYTES, source, "a periodic job")
    named = {c.file for c in job.crystals}
    for name in sorted(job.script_files):
        if name not in named:
            raise InputError(f"{source}: the file {name} was sent, but no [[crystal]] entry "
                             "names it")
    if spec.file not in job.script_files:
        raise InputError(f"{source}: the crystal {spec.file} was not sent with the job input")
    data = job.script_files[spec.file]
    if len(data) > MAX_CRYSTAL_BYTES:
        raise InputError(f"{source}: the crystal {spec.file} is {len(data)} bytes, and a "
                         f"periodic job takes at most {MAX_CRYSTAL_BYTES} bytes")
    return data


def _read_beside(path: Path, what: str, limit: int, source: Path,
                 job: str = "a script job") -> bytes:
    """A file in the job file's folder, refused before it is read when it is larger than a
    script job allows (core/script.py), so a mistaken path to a large file is never loaded."""
    try:
        size = path.stat().st_size
        if size > limit:
            raise InputError(f"{source}: {what} {path} is {size} bytes, and {job} takes "
                             f"at most {limit} bytes")
        return path.read_bytes()
    except OSError as exc:
        raise InputError(f"{source}: cannot read {what} {path}: {exc}") from exc


def referenced_files(job: JobInput) -> list[str]:
    """The XYZ files the input names, in molecule order."""
    return [m.xyz_file for m in job.molecules if m.xyz_file is not None]
