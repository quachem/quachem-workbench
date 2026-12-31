"""Request and response models of the 3D editor's routes (api/editor.py). The browser editor's
TypeScript types are generated from the OpenAPI document built from these.

The field limits repeat the editor's own (editor/parsing.py and editor/structure.py), so the
contract states them and a request beyond them is refused with 422 before it reaches a session.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.annotations import Residue
from ..core.molecule import Molecule, StructureRecord
from ..editor.commands import CommandKind
from ..editor.files import WRITE_FORMATS
from ..editor.parsing import MAX_LINE_LENGTH
from ..editor.session import Source
from ..editor.structure import MAX_ATOMS
from .models import MAX_INPUT_CHARS, MAX_NAME_CHARS, Id

MAX_STRUCTURES = 1_000
HASH_PATTERN = r"^sha256:[0-9a-f]{64}$"
ELEMENT_PATTERN = r"^[A-Z][a-z]{0,2}$"

Vector = tuple[float, float, float]
Image = tuple[int, int, int]
# The longest structure file the editor opens: a 20,000-atom mmCIF file with hydrogens is about
# 3 MB, and the service refuses a body above 16 MiB (api/models.py, MAX_BODY_BYTES).
MAX_EDITOR_FILE_CHARS = 12_000_000
WriteFormat = Literal["xyz", "json", "sdf", "pdb", "mmcif", "cif", "poscar", "extxyz",
                      "qmmm"]
assert set(WriteFormat.__args__) == set(WRITE_FORMATS)


class Annotated2(BaseModel):
    """The optional fields of structure record version 2 (core/molecule.py, StructureRecord):
    atom names, residues, B-factors and named groups, which are not part of the content hash,
    and a lattice with its periodic directions, which is. bond_images gives, for a structure with
    a lattice, the cell of each bond's second atom in whole lattice vectors."""

    atom_names: list[Annotated[str, Field(max_length=8)]] | None = Field(default=None,
                                                                         max_length=MAX_ATOMS)
    residue_index: list[int] | None = Field(default=None, max_length=MAX_ATOMS)
    residues: list[Residue] | None = Field(default=None, max_length=MAX_ATOMS)
    b_factors: list[float] | None = Field(default=None, max_length=MAX_ATOMS)
    groups: dict[str, list[int]] | None = None
    lattice: tuple[Vector, Vector, Vector] | None = None
    pbc: tuple[bool, bool, bool] | None = None
    bond_images: list[Image] | None = Field(default=None, max_length=4 * MAX_ATOMS)


class StructureIn(Annotated2):
    """A structure as core/molecule.py records it (schema_version 1 or 2), which may also be in a
    state version 1 cannot compute, such as an empty structure or an odd electron count. A
    molecule record from a result is a valid StructureIn. Bonds are (atom, atom, order) with
    0-based atoms and an order of 1, 1.5, 2 or 3; without bonds the service perceives them from
    the distances. Every coordinate must be finite and between -1,000,000 and 1,000,000 Å."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1, 2] = 1
    name: str | None = Field(default=None, max_length=MAX_NAME_CHARS)
    # Each an element symbol: a capital letter and up to two lower-case letters. A symbol of
    # that form that names no element is reported in v1_issues.
    elements: list[Annotated[str, Field(pattern=ELEMENT_PATTERN, max_length=3)]] = Field(
        default_factory=list, max_length=MAX_ATOMS)
    coordinates_angstrom: list[Vector] = Field(default_factory=list, max_length=MAX_ATOMS)
    charge: int = Field(default=0, ge=-1000, le=1000)
    multiplicity: int = Field(default=1, ge=1, le=1000)
    bonds: list[tuple[int, int, float]] | None = Field(default=None, max_length=4 * MAX_ATOMS)
    parent_hash: str | None = Field(default=None, pattern=HASH_PATTERN)
    # True when the researcher chose the name (typed it), so an edit that changes the formula
    # keeps it; otherwise such an edit names the structure by its new formula.
    name_chosen: bool = False


class ProblemOut(BaseModel):
    """What RDKit finds wrong with a structure (chem/editing.py); it never stops an edit."""

    atoms: list[int]  # 0-based
    message: str
    # The editor command that fixes the problem, when one does (addh for missing bonds).
    fix: str | None = None


class StructureOut(Annotated2):
    schema_version: Literal[1, 2] = 1
    name: str | None
    elements: list[str]
    coordinates_angstrom: list[Vector]
    charge: int
    multiplicity: int
    bonds: list[tuple[int, int, float]]
    parent_hash: str | None
    # True when the researcher chose the name (StructureIn.name_chosen, or scene name).
    name_chosen: bool
    content_hash: str
    electrons: int
    # Why a calculation cannot use the structure yet, in core/molecule.py's words.
    v1_issues: list[str]
    # What RDKit's valence and charge checks find (spec section 4: RDKit checks each edit).
    chemistry_problems: list[ProblemOut]
    # False when the service has not checked this structure yet, because a scene's checks in one
    # answer are bounded (api/editor.py, CHECK_BUDGET_ATOMS); then chemistry_problems is empty
    # and the validate command checks it.
    chemistry_checked: bool
    # True when the structure holds a metal (core/validation_status.py, METALS); the editor then
    # shows "Metals are unvalidated. Please check your work."
    has_metal: bool = False
    # The scene entry's ID, which stays the same across edits (m1, m2 and so on).
    entry_id: str | None = None


class EditorFileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255,
                      pattern=r"(?i)^([^/\\]+\.(xyz|json|sdf|mol|pdb|ent|cif|mmcif|vasp|poscar|"
                              r"extxyz)|(POSCAR|CONTCAR)([._][^/\\]*)?)$",
                      description="The file's name; its suffix (.xyz, .json for a molecule "
                                  "record, .sdf, .mol, .pdb, .ent, .cif, .mmcif, .vasp, .poscar "
                                  "or .extxyz) or the name POSCAR or CONTCAR says how to read "
                                  "it.")
    text: str = Field(max_length=MAX_EDITOR_FILE_CHARS)
    charge: int | None = Field(default=None, ge=-1000, le=1000,
                               description="The charge of every structure in the file; "
                                           "without it, a molecule record's charge or an SDF "
                                           "or MOL file's formal charges give it, and an XYZ "
                                           "file's structures have charge 0.")


class EditorSessionIn(BaseModel):
    """What a new editor session opens: a structure file, structure records, or neither, for
    one empty structure."""

    model_config = ConfigDict(extra="forbid")

    file: EditorFileIn | None = None
    structures: list[StructureIn] = Field(default_factory=list, max_length=MAX_STRUCTURES)

    @model_validator(mode="after")
    def _one_source(self) -> "EditorSessionIn":
        if self.file is not None and self.structures:
            raise ValueError("send a file or structures, not both")
        return self


class ReactionCoordinateOut(BaseModel):
    """The reaction coordinate marked in the active structure, with its value now."""

    kind: Literal["distance", "angle", "dihedral"]
    atoms: list[int]  # 1-based, in order, as a relaxed scan's settings take them
    value: float  # Å for a distance, degrees otherwise


class EditorStateOut(BaseModel):
    session_id: Id
    # Counts every change of state, so a client can tell whether its copy is current.
    revision: int
    # Every structure of the scene in order. In answers to commands, input, cancel and replay, a
    # structure this client already holds unchanged, with its chemistry check done, is null; the
    # client keeps its copy by entry_id. Opening a session and GET of its state send every one.
    structures: list[StructureOut | None]
    # The entry ID of each structure, in the same order, so a client fills in a null.
    entry_ids: list[str] = Field(default_factory=list)
    active: int  # 0-based index into structures
    selection: list[int]  # 0-based atoms of the active structure
    # Null without a mark, and while the marked value is undefined (three atoms of a dihedral in
    # a straight line).
    reaction_coordinate: ReactionCoordinateOut | None = None
    can_undo: bool
    can_redo: bool
    log_lines: int
    # What the file reader left out or changed when the session opened, such as alternate
    # locations or later models.
    notes: list[str] = Field(default_factory=list)


class ArgOut(BaseModel):
    name: str
    kind: str
    prompt: str
    optional: bool
    selection_default: bool
    choices: list[str]


class ActionOut(BaseModel):
    """What the editor window does for a window command, such as switching tool."""

    name: str
    args: dict[str, Any]


class CommandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line: str = Field(min_length=1, max_length=MAX_LINE_LENGTH)
    source: Source = "typed"


class CommandOut(BaseModel):
    """The outcome of one command line. A command that fails is answered with ok false and the
    reason, and changes nothing."""

    ok: bool
    line: str
    kind: CommandKind | None
    message: str | None
    error: str | None
    action: ActionOut | None
    state: EditorStateOut


class InputIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(default="", max_length=MAX_LINE_LENGTH,
                      description="One entered line; an empty line accepts an optional "
                                  "argument's default or repeats the last command.")
    source: Source = "typed"


class FeedbackOut(BaseModel):
    kind: Literal["prompt", "message", "error", "echo"]
    text: str


class PreviewOut(BaseModel):
    """How a drag moves atoms while the prompt asks for a distance, angle or dihedral value.
    For a distance the atoms translate by axis * sign * (value - current) Å; for an angle or a
    dihedral they rotate by sign * (value - current) degrees about the line through origin
    along axis. The browser draws the preview, and the edit runs on the service when the drag
    ends."""

    kind: Literal["distance", "angle", "dihedral"]
    current: float
    atoms: list[int]
    origin: Vector
    axis: Vector
    sign: float


class InputOut(BaseModel):
    feedback: list[FeedbackOut]
    prompt: str
    expects: ArgOut | None
    command: str | None
    collected: list[str]
    preview: PreviewOut | None
    action: ActionOut | None
    state: EditorStateOut


class CompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=MAX_LINE_LENGTH)


class CompleteOut(BaseModel):
    completions: list[str]


class ReplayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    log: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)


class ReplayOut(BaseModel):
    """ok is false when the log started from another structure, a line failed, or the result
    differs from the one the log records; the lines before the failure stay applied, and error
    names the line."""

    ok: bool
    ran: int
    error: str | None
    state: EditorStateOut


class ExportOut(BaseModel):
    structures: list[StructureOut]
    active: int
    # The active structure as a molecule record for a calculation, or null when it has v1
    # issues; xyz is its XYZ text, or null when it has no atoms.
    molecule: Molecule | None
    xyz: str | None
    log: str
    # The structure the log starts from, as a molecule record with its bonds and bond orders and
    # coordinates that read back as the same floats, and its charge. A job keeps them with the log
    # (core/edit_history.py), so qcw edit run can repeat the edits from the job's record.
    start: StructureRecord
    start_charge: int


class CommandInfo(BaseModel):
    name: str
    aliases: list[str]
    kind: CommandKind
    summary: str
    usage: str
    example: str
    args: list[ArgOut]


class ElementOut(BaseModel):
    symbol: str
    covalent_radius_angstrom: float
    colour: str  # #rrggbb, already lightened to 3:1 against the viewer background


class VocabularyOut(BaseModel):
    commands: list[CommandInfo]
    selection_keywords: list[str]
    elements: list[ElementOut]
    # The 3D view's colours: background, selection, focus, bond and label.
    palette: dict[str, str]
    # The hotkey list's plain words for command lines that are not one command alone, such as
    # ":cancel" or "delete sele"; a line that names one command is described by its summary.
    key_descriptions: dict[str, str]


class FileOut(BaseModel):
    """One structure of the scene written as a file."""

    format: WriteFormat
    file_name: str
    text: str


class FetchedFileOut(BaseModel):
    """An entry downloaded from the RCSB, which the editor opens like a file."""

    file_name: str
    text: str


class LigandIn(BaseModel):
    """A sketched ligand as a MOL block, which the service turns into SMILES and adds with the
    editor's ligand command near the selection."""

    model_config = ConfigDict(extra="forbid")

    molfile: str = Field(min_length=1, max_length=1_000_000)
    source: Source = "mouse"
