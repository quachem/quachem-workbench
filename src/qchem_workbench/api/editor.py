"""The 3D editor's routes (spec section 4, "Keyboard and commands in the 3D editor").

The service holds each open editor's session (editor/sessions.py). The browser draws the
structures, picks atoms and previews drags; every committed edit, typed line and hotkey comes
here as a command line, and the answer carries the new state. `qcw edit` uses the same routes.
Each route needs a credential like every other, and every logged line records the route and
actor of the caller's credential. Like every route except the service's own, these answer 503
not_ready while the service rebuilds its job index.

An EditorError that leaves a handler is the request's error (422, with the editor's message),
and an unknown session is 404 (api/app.py, _STATUS). A command or replay that fails is not an
HTTP error: the answer says why, and the session is unchanged.
"""

import asyncio
import threading
from dataclasses import replace

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool

from ..chem.editing import Problem, cached_problems, chemistry_problems
from ..core.annotations import Annotations, groups_from
from ..core.ids import is_plain_id
from ..core.validation_status import METALS
from ..editor import commandline
from ..editor.builtin.reaction import coordinate_value
from ..editor.commands import Action, ArgSpec
from ..editor.elements import COVALENT_RADIUS
from ..editor.errors import EditError, EditorError, FileError, ReplayError
from ..editor.files import read_file, write_file
from ..editor.log import format_log, replay_log
from ..editor.palette import DISPLAY_COLOUR, PALETTE
from ..editor.selection import SELECTION_KEYWORDS
from ..editor.sessions import EditorHandle, SessionNotFound
from ..editor.state import EditorState, active_structure
from ..editor.structure import NO_IMAGE, Bond, Structure, check_coordinates, perceive_bonds
from ..editor.vocabulary import KEY_DESCRIPTIONS
from .app import Ctx, Who, errors
from .context import ApiContext
from .editor_models import (
    ActionOut,
    ArgOut,
    CommandIn,
    CommandInfo,
    CommandOut,
    CompleteIn,
    CompleteOut,
    EditorSessionIn,
    EditorStateOut,
    ElementOut,
    ExportOut,
    FeedbackOut,
    FetchedFileOut,
    FileOut,
    InputIn,
    InputOut,
    LigandIn,
    PreviewOut,
    ProblemOut,
    ReactionCoordinateOut,
    ReplayIn,
    ReplayOut,
    StructureIn,
    StructureOut,
    VocabularyOut,
    WriteFormat,
)

router = APIRouter(prefix="/api/v1/editor")


def structure_from(record: StructureIn) -> Structure:
    """The editor's Structure for a record; raises EditError (422) for bonds or coordinates
    that the editor refuses."""
    coordinates = tuple(tuple(c) for c in record.coordinates_angstrom)
    # Checked before bonds are perceived, which needs one finite row for each atom.
    if len(record.elements) != len(coordinates):
        raise EditError(f"{len(record.elements)} elements but {len(coordinates)} coordinate "
                        "rows")
    check_coordinates(coordinates)
    lattice = None if record.lattice is None else tuple(tuple(v) for v in record.lattice)
    pbc = None if lattice is None else tuple(record.pbc or (True, True, True))
    if record.bonds is None:
        bonds = perceive_bonds(record.elements, coordinates, lattice=lattice, pbc=pbc)
    else:
        images = record.bond_images or [NO_IMAGE] * len(record.bonds)
        if len(images) != len(record.bonds):
            raise EditError(f"bond_images has {len(images)} entries for {len(record.bonds)} "
                            "bonds")
        bonds = tuple(Bond(int(a), int(b), float(order), tuple(image))
                      for (a, b, order), image in zip(record.bonds, images, strict=True))
    annotations = Annotations(
        atom_names=None if record.atom_names is None else tuple(record.atom_names),
        residue_index=None if record.residue_index is None else tuple(record.residue_index),
        residues=None if record.residues is None else tuple(record.residues),
        b_factors=None if record.b_factors is None else tuple(record.b_factors),
        groups=groups_from(record.groups))
    return Structure(elements=tuple(record.elements), coordinates=coordinates, bonds=bonds,
                     name=record.name, charge=record.charge, multiplicity=record.multiplicity,
                     parent_hash=record.parent_hash, name_chosen=record.name_chosen,
                     annotations=annotations, lattice=lattice, pbc=pbc)


# The atoms of structures whose chemistry check one answer may start, besides the active
# structure, which is always checked. Checks cost about 0.1 ms for each atom (0.18 s for 2,100
# atoms), and results are cached, so a scene of large structures is checked over several
# answers instead of stalling the first one (docs/decisions.md, "Chemistry in the 3D editor:
# formal charges, clean-up, hydrogens and checks"). Provisional.
CHECK_BUDGET_ATOMS = 3000


def has_metal(s: Structure) -> bool:
    """True when the structure holds a metal (core/validation_status.py, METALS), so the editor
    shows "Metals are unvalidated. Please check your work." """
    return not METALS.isdisjoint(s.elements)


def structure_out(s: Structure, problems: tuple[Problem, ...] | None = (),
                  entry_id: str | None = None) -> StructureOut:
    """problems is None for a structure whose check has not been done."""
    a = s.annotations
    images = ([b.image for b in s.bonds] if any(b.image != NO_IMAGE for b in s.bonds)
              else None)
    return StructureOut(schema_version=2 if (s.lattice is not None or not a.empty) else 1,
                        atom_names=None if a.atom_names is None else list(a.atom_names),
                        residue_index=None if a.residue_index is None else list(a.residue_index),
                        residues=None if a.residues is None else list(a.residues),
                        b_factors=None if a.b_factors is None else list(a.b_factors),
                        groups={n: list(x) for n, x in a.groups} or None,
                        lattice=s.lattice, pbc=s.pbc, bond_images=images,
                        has_metal=has_metal(s), entry_id=entry_id,
                        name=s.name, elements=list(s.elements),
                        coordinates_angstrom=list(s.coordinates),
                        charge=s.charge, multiplicity=s.multiplicity,
                        bonds=[(b.a, b.b, b.order) for b in s.bonds], parent_hash=s.parent_hash,
                        name_chosen=s.name_chosen,
                        content_hash=s.content_hash, electrons=s.electrons,
                        v1_issues=s.v1_issues(),
                        chemistry_problems=[ProblemOut(atoms=list(p.atoms), message=p.message,
                                                       fix=p.fix)
                                            for p in problems or ()],
                        chemistry_checked=problems is not None)


def structures_out(entries, active: int, sent: dict | None = None) -> list[StructureOut | None]:
    """Every structure of a scene with its chemistry problems. The active structure is checked
    first, then the others in order while the atoms of the checks started stay within
    CHECK_BUDGET_ATOMS; a structure already checked costs nothing, and one left over is reported
    as not checked yet.

    With `sent`, the structures one client already holds by entry ID (EditorHandle.sent), a
    structure that is the one the client holds, with its check done, is answered as null, and
    `sent` is brought up to date."""
    results: dict[int, tuple[Problem, ...] | None] = {}
    budget = CHECK_BUDGET_ATOMS
    order = [active] + [i for i in range(len(entries)) if i != active]
    held = {} if sent is None else dict(sent)
    for i in order:
        s = entries[i].structure
        if held.get(entries[i].id) == (id(s), True):
            results[i] = None
            continue
        found = cached_problems(s)
        if found is None and (i == active or len(s.elements) <= budget):
            if i != active:
                budget -= len(s.elements)
            found = chemistry_problems(s)
        results[i] = found
    out: list[StructureOut | None] = []
    for i, e in enumerate(entries):
        if held.get(e.id) == (id(e.structure), True):
            out.append(None)
        else:
            out.append(structure_out(e.structure, results[i], e.id))
    if sent is not None:
        sent.clear()
        sent.update({e.id: (id(e.structure), results[i] is not None or held.get(e.id) == (
            id(e.structure), True)) for i, e in enumerate(entries)})
    return out


def reaction_coordinate_out(state: EditorState) -> ReactionCoordinateOut | None:
    atoms = state.reaction_coordinate
    if atoms is None:
        return None
    try:
        kind, value = coordinate_value(active_structure(state), atoms)
    except EditorError:
        return None
    return ReactionCoordinateOut(kind=kind, atoms=[a + 1 for a in atoms], value=value)


def state_out(handle: EditorHandle, full: bool = False) -> EditorStateOut:
    """The session's state. Answers to commands, input, cancel and replay leave out the
    structures this client already holds (structures_out); full sends every structure and is
    what opening a session and GET of its state answer."""
    session = handle.session
    state = session.state
    if full:
        handle.sent.clear()
    # The structure objects the handle has sent are kept alive by it, so their ids stay theirs.
    handle.keep = tuple(e.structure for e in state.entries)
    return EditorStateOut(session_id=handle.session_id, revision=session.revision,
                          structures=structures_out(state.entries, state.active, handle.sent),
                          entry_ids=[e.id for e in state.entries],
                          active=state.active, selection=list(state.selection),
                          reaction_coordinate=reaction_coordinate_out(state),
                          can_undo=session.can_undo, can_redo=session.can_redo,
                          log_lines=len(session.log), notes=list(handle.notes))


def arg_out(arg: ArgSpec) -> ArgOut:
    return ArgOut(name=arg.name, kind=arg.kind, prompt=arg.prompt, optional=arg.optional,
                  selection_default=arg.selection_default, choices=list(arg.choices))


def action_out(action: Action | None) -> ActionOut | None:
    return None if action is None else ActionOut(name=action.name, args=action.args)


def input_out(handle: EditorHandle, reply: commandline.Reply) -> InputOut:
    motion = reply.preview
    preview = None if motion is None else PreviewOut(
        kind=motion.kind, current=motion.current, atoms=sorted(motion.atoms),
        origin=motion.origin, axis=motion.axis, sign=motion.sign)
    return InputOut(feedback=[FeedbackOut(kind=f.kind, text=f.text) for f in reply.feedback],
                    prompt=reply.prompt, expects=arg_out(reply.expects) if reply.expects else None,
                    command=reply.command, collected=list(reply.collected), preview=preview,
                    action=action_out(reply.action), state=state_out(handle))


def _handle(ctx: ApiContext, session_id: str) -> EditorHandle:
    """The open session. A path ID of another form than the workbench's IDs names no session,
    so it is 404, as for jobs and sets."""
    if not is_plain_id(session_id):
        raise SessionNotFound(f"there is no editor session {session_id!r}")
    return ctx.editor_sessions.get(session_id)


@router.get("/vocabulary", response_model=VocabularyOut, responses=errors(validates=False))
def editor_vocabulary(ctx: Ctx, who: Who) -> VocabularyOut:
    """Every command with its arguments and prompts, the selection keywords, and what the 3D
    view draws with: each element's covalent radius and colour, and the view's palette."""
    specs = ctx.editor_sessions.registry.all()
    return VocabularyOut(
        commands=[CommandInfo(name=s.name, aliases=list(s.aliases), kind=s.kind,
                              summary=s.summary, usage=s.usage, example=s.example,
                              args=[arg_out(a) for a in s.args]) for s in specs],
        selection_keywords=list(SELECTION_KEYWORDS),
        elements=[ElementOut(symbol=symbol, covalent_radius_angstrom=radius,
                             colour=DISPLAY_COLOUR[symbol])
                  for symbol, radius in COVALENT_RADIUS.items()],
        palette=dict(PALETTE), key_descriptions=dict(KEY_DESCRIPTIONS))


@router.post("/sessions", response_model=EditorStateOut, status_code=201,
             responses=errors(403))
def create_editor_session(body: EditorSessionIn, ctx: Ctx, who: Who) -> EditorStateOut:
    """Opens a session on a structure file, on structure records, or on one empty structure.
    A file or record the editor cannot read is 422 with the reason. A file's charge, when given,
    is the charge of each of its structures. At most 32 sessions stay open; a new one beyond that
    ends the one used longest ago, and a session unused for a day ends. Close a session with
    DELETE when its window closes."""
    notes: list[str] = []
    systems: list = []
    if body.file is not None:
        result = read_file(body.file.name, body.file.text)
        structures, notes, systems = result.structures, result.notes, result.systems
        if body.file.charge is not None:
            structures = [replace(s, charge=body.file.charge) for s in structures]
    else:
        structures = [structure_from(r) for r in body.structures]
    return state_out(ctx.editor_sessions.create(structures, notes, systems), full=True)


@router.get("/sessions/{session_id}", response_model=EditorStateOut,
            responses=errors(404, validates=False))
def show_editor_session(session_id: str, ctx: Ctx, who: Who) -> EditorStateOut:
    handle = _handle(ctx, session_id)
    with handle.lock:
        return state_out(handle, full=True)


@router.delete("/sessions/{session_id}", status_code=204,
               responses=errors(403, 404, validates=False))
def close_editor_session(session_id: str, ctx: Ctx, who: Who) -> Response:
    if not is_plain_id(session_id):
        raise SessionNotFound(f"there is no editor session {session_id!r}")
    ctx.editor_sessions.close(session_id)
    return Response(status_code=204)


@router.post("/sessions/{session_id}/commands", response_model=CommandOut,
             responses=errors(403, 404))
def run_editor_command(session_id: str, body: CommandIn, ctx: Ctx, who: Who) -> CommandOut:
    """Runs one whole command line, as a hotkey, the mouse or `qcw edit` sends it. A window
    command (tool, bind, keys) is refused on the command line's token, which has no window."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        outcome = handle.session.run(body.line, body.source, route=who.route, actor=who.actor)
        return CommandOut(ok=outcome.ok, line=outcome.line, kind=outcome.kind,
                          message=outcome.message, error=outcome.error,
                          action=action_out(outcome.action), state=state_out(handle))


@router.post("/sessions/{session_id}/ligand", response_model=CommandOut,
             responses=errors(403, 404))
def add_sketched_ligand(session_id: str, body: LigandIn, ctx: Ctx, who: Who) -> CommandOut:
    """Adds a sketched ligand: RDKit turns the MOL block into SMILES, and the session runs the
    logged line `ligand <SMILES>`, which places it near the selection, so a replayed log needs no
    sketch. A sketch RDKit cannot read is 422 with the reason."""
    from ..chem.ligand import smiles_from_molblock

    smiles = smiles_from_molblock(body.molfile)
    handle = _handle(ctx, session_id)
    with handle.lock:
        outcome = handle.session.run(f"ligand {smiles}", body.source, route=who.route,
                                     actor=who.actor)
        return CommandOut(ok=outcome.ok, line=outcome.line, kind=outcome.kind,
                          message=outcome.message, error=outcome.error,
                          action=action_out(outcome.action), state=state_out(handle))


@router.post("/sessions/{session_id}/input", response_model=InputOut,
             responses=errors(403, 404))
def enter_editor_input(session_id: str, body: InputIn, ctx: Ctx, who: Who) -> InputOut:
    """One line entered on the window's command line: a new command, or the answer to the
    current prompt. A command missing arguments prompts for each one."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        reply = handle.line.submit(body.text, body.source, route=who.route, actor=who.actor)
        return input_out(handle, reply)


@router.post("/sessions/{session_id}/cancel", response_model=InputOut,
             responses=errors(403, 404, validates=False))
def cancel_editor_input(session_id: str, ctx: Ctx, who: Who) -> InputOut:
    """Escape: cancels the command being collected."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        return input_out(handle, handle.line.cancel())


@router.post("/sessions/{session_id}/complete", response_model=CompleteOut,
             responses=errors(403, 404))
def complete_editor_input(session_id: str, body: CompleteIn, ctx: Ctx,
                          who: Who) -> CompleteOut:
    """Tab: the completions of the word being typed, as whole replacement lines."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        return CompleteOut(completions=handle.line.completions(body.text))


@router.post("/sessions/{session_id}/replay", response_model=ReplayOut,
             responses=errors(403, 404))
async def replay_editor_log(session_id: str, body: ReplayIn, request: Request, ctx: Ctx,
                            who: Who) -> ReplayOut:
    """Runs a saved command log on the active structure, which must be the one the log
    started from. A log is refused when its lines would act on more than 10,000,000 atoms in
    all (one line counts the atoms of the structure it acts on). The replay stops between
    lines when the session is closed or the caller disconnects."""
    handle = _handle(ctx, session_id)
    gone = threading.Event()

    def stop_reason() -> str | None:
        if handle.closed.is_set():
            return "the editor session was closed"
        if gone.is_set():
            return "the caller disconnected"
        return None

    def replay() -> ReplayOut:
        with handle.lock:
            try:
                ran = replay_log(handle.session, body.log, route=who.route, actor=who.actor,
                                 stop_reason=stop_reason)
                error = None
            except ReplayError as exc:
                ran, error = exc.ran, str(exc)
            return ReplayOut(ok=error is None, ran=ran, error=error, state=state_out(handle))

    async def watch() -> None:
        while not await request.is_disconnected():
            await asyncio.sleep(0.25)
        gone.set()

    watcher = asyncio.create_task(watch())
    try:
        return await run_in_threadpool(replay)
    finally:
        watcher.cancel()


@router.get("/sessions/{session_id}/export", response_model=ExportOut,
            responses=errors(404, validates=False))
def export_editor_session(session_id: str, ctx: Ctx, who: Who) -> ExportOut:
    """The structures, the active one as a molecule record and XYZ text, and the command log,
    for a calculation, a file or the structure's provenance. The XYZ text has 9 decimals, the
    precision of the content hash, so a job that runs it has the molecule_hash the log ends on
    (with the same charge). start and start_charge give the structure the log starts from, as a
    molecule record with its bonds and bond orders and coordinates that read back as the same
    floats, so the log replays on it to the same end."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        session = handle.session
        active = active_structure(session.state)
        start = active_structure(session.initial)
        return ExportOut(
            structures=structures_out(session.state.entries, session.state.active),
            active=session.state.active,
            molecule=None if active.v1_issues() else active.to_molecule(),
            xyz=active.to_xyz() if active.elements else None,
            log=format_log(session.initial, session.log),
            start=start.to_record(), start_charge=start.charge)


_SUFFIX = {"xyz": ".xyz", "json": ".json", "sdf": ".sdf", "pdb": ".pdb", "mmcif": ".cif",
           "cif": ".cif", "poscar": ".vasp", "extxyz": ".extxyz", "qmmm": ".qmmm.json"}


@router.get("/sessions/{session_id}/file", response_model=FileOut,
            responses=errors(404))
def write_editor_file(session_id: str, ctx: Ctx, who: Who, format: WriteFormat,
                      structure: int | None = None) -> FileOut:
    """One structure of the scene, the active one unless `structure` (1-based) names another,
    written as a file: xyz, json (the molecule record, version 2 when it has residues, groups or
    a lattice), sdf, pdb, mmcif, cif (crystallographic, in P 1), poscar, extxyz, or qmmm: the
    QM/MM setup of the qm group of a structure opened from a QM/MM protein system. A format that
    cannot hold the structure, such as POSCAR without a lattice, or a quantum region a QM/MM job
    would refuse, is 422 with the reason."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        entries = handle.session.state.entries
        index = handle.session.state.active if structure is None else structure - 1
        if not 0 <= index < len(entries):
            raise FileError(f"there is no structure {structure}; the scene has {len(entries)}")
        s, system = entries[index].structure, entries[index].system
        stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in (s.name or "structure"))
        return FileOut(format=format, file_name=(stem[:80] or "structure") + _SUFFIX[format],
                       text=write_file(s, format, system))


@router.get("/fetch", response_model=FetchedFileOut, responses=errors(409))
def fetch_pdb_entry(ctx: Ctx, who: Who, pdb_id: str) -> FetchedFileOut:
    """Download an entry from the RCSB Protein Data Bank as mmCIF by its PDB ID, such as 1L2Y;
    only the ID is sent. The editor opens the text like a file (POST /editor/sessions). 409
    while lookups are turned off in the settings, 422 for an ID of the wrong form, an entry the
    RCSB does not have, or a network that does not answer."""
    from ..chem.pubchem import LookupTurnedOff
    from ..structio.rcsb import fetch_mmcif

    if not ctx.settings.load().name_lookup:
        raise LookupTurnedOff("lookups are turned off in the settings, so nothing is sent to "
                              "the RCSB; turn them on, or download the file and open it")
    name, text = fetch_mmcif(pdb_id)
    return FetchedFileOut(file_name=name, text=text)
