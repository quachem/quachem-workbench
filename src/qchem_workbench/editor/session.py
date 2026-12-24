"""The one command model. Typed lines, hotkeys, the mouse, `qcw edit` and replayed logs all
call Session.run(), so every operation is parsed, applied, made undoable and logged in the same
way (spec section 4, "Keyboard and commands in the 3D editor")."""

from collections import deque
from dataclasses import dataclass
from typing import Literal

from .commands import Action, CommandKind, Registry
from .errors import CommandError, EditorError
from .parsing import check_label, check_text, format_line, parse_line, resolve_arguments
from .state import EditorState, active_structure, check_scene_atoms

# How a command reached the session: typed on the command line, from a hotkey, from the mouse,
# or from a script (`qcw edit` and replayed logs). Every log entry records it.
Source = Literal["typed", "hotkey", "mouse", "script"]
# The API route of the caller, from its credential: the browser session gives "interface" and
# the command line's token gives "cli" (Plan 2b, Provenance.route). None outside the service.
Route = Literal["cli", "interface"]


@dataclass(frozen=True)
class LogEntry:
    line: str  # the canonical command line, which replay runs again
    source: Source
    kind: CommandKind
    hash: str  # the content hash of the active structure after the command
    chemistry: bool  # the result came from RDKit or the symmetry code; the log records the hash
    route: Route | None = None
    actor: str | None = None


@dataclass(frozen=True)
class Outcome:
    ok: bool
    line: str
    kind: CommandKind | None = None
    message: str | None = None
    error: str | None = None
    action: Action | None = None


# How many undo steps a session keeps; the oldest is dropped first. The log keeps every command
# (docs/decisions.md, "Editor limits").
MAX_UNDO_STEPS = 1000
# Undo steps are also bounded by the atoms they hold: a step counts the atoms of every structure
# in its state, and the oldest steps are dropped while the total exceeds this. Structures share
# unchanged coordinates and bonds (Structure.derive), so this bounds the memory of a session on
# a large structure (docs/decisions.md, "Editor limits").
MAX_UNDO_ATOM_STEPS = 2_000_000
# The command log keeps every line, up to this many bytes of command lines; an edit beyond it
# is refused, and the researcher exports the structure and its log and opens a new session.
MAX_LOG_BYTES = 8 * 1024 * 1024


def _atoms(state: EditorState) -> int:
    return max(1, sum(len(e.structure.elements) for e in state.entries))


def _same_content(a: EditorState, b: EditorState) -> bool:
    """True when two states hold the same structures (atoms, coordinates, charge, multiplicity,
    lattice, bonds, name, residues and groups), so an edit that produced the second from the
    first changed nothing."""
    return a.active == b.active and len(a.entries) == len(b.entries) and all(
        x.id == y.id and x.structure.content_hash == y.structure.content_hash
        and x.structure.bonds == y.structure.bonds and x.structure.name == y.structure.name
        and x.structure.annotations == y.structure.annotations
        for x, y in zip(a.entries, b.entries, strict=True))


class Session:
    def __init__(self, registry: Registry, initial: EditorState):
        self.registry = registry
        self.initial = initial
        self.state = initial
        self.log: list[LogEntry] = []
        self.revision = 0  # counts every change of state, for clients that cache it
        # Each step is the state to return to and the canonical line of the edit it reverses,
        # so undo and redo can say what they did.
        self._undo: deque[tuple[EditorState, str]] = deque()
        self._redo: list[tuple[EditorState, str]] = []
        self._undo_atoms = 0  # the atoms held by the undo steps, for MAX_UNDO_ATOM_STEPS
        self._log_bytes = 0

    @property
    def undo_steps(self) -> int:
        return len(self._undo)

    def _push_undo(self, step: tuple[EditorState, str]) -> None:
        self._undo.append(step)
        self._undo_atoms += _atoms(step[0])
        while len(self._undo) > MAX_UNDO_STEPS or (
                self._undo_atoms > MAX_UNDO_ATOM_STEPS and len(self._undo) > 1):
            self._undo_atoms -= _atoms(self._undo.popleft()[0])

    def _pop_undo(self) -> tuple[EditorState, str]:
        step = self._undo.pop()
        self._undo_atoms -= _atoms(step[0])
        return step

    def _check_log_room(self, line: str) -> None:
        if self._log_bytes + len(line.encode("utf-8")) > MAX_LOG_BYTES:
            raise CommandError(f"this session's command log holds {MAX_LOG_BYTES // 2**20} MiB "
                               "of command lines, the most a session keeps; export the "
                               "structure and its log, and open a new session to go on")

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def run(self, line: str, source: Source = "typed", *, route: Route | None = None,
            actor: str | None = None) -> Outcome:
        """Runs one command line. A command that fails changes nothing and is not logged."""
        canonical = line.strip()
        try:
            check_text(line)
            if actor is not None:
                check_label(actor)
            parsed = parse_line(self.registry, line)
            spec, texts = parsed.spec, parsed.texts
            if spec.kind == "history":
                self._check_log_room(spec.name)
                return self._history(spec.name, source, route, actor)
            if spec.kind == "interface" and route == "cli":
                raise CommandError(f"{spec.name} acts on the editor window, which the command "
                                   "line does not have")
            resolved = resolve_arguments(spec, texts, self.state, self.registry)
            canonical = format_line(spec, resolved.texts)
            kind = spec.kind_for(resolved.values) if spec.kind_for else spec.kind
            result = spec.run(self.state, resolved.values)
            if result.state is not None and (
                    _atoms(result.state) > _atoms(self.state)
                    or len(result.state.entries) > len(self.state.entries)):
                check_scene_atoms(result.state.entries)
            if (kind == "edit" and result.state is not None
                    and _same_content(self.state, result.state)):
                return Outcome(True, canonical, kind, "no change")
            if kind in ("edit", "select") and result.state is not None:
                self._check_log_room(canonical)
            if kind == "edit" and result.state is not None and result.state != self.state:
                self._push_undo((self.state, canonical))
                self._redo.clear()
                self._change(result.state)
                self._record(canonical, source, kind, spec.chemistry, route, actor)
            elif kind == "select" and result.state is not None:
                self._change(result.state)
                self._record(canonical, source, kind, False, route, actor)
            elif kind == "interface" and result.state is not None:
                self._change(result.state)  # a mark on the structure: neither undone nor logged
            return Outcome(True, canonical, kind, result.message, action=result.action)
        except EditorError as exc:
            return Outcome(False, canonical, error=str(exc))

    def _change(self, state: EditorState) -> None:
        self.state = state
        self.revision += 1

    def _history(self, name: str, source: Source, route, actor) -> Outcome:
        if not (self._undo if name == "undo" else self._redo):
            raise CommandError(f"nothing to {name}")
        if name == "undo":
            state, line = self._pop_undo()
            self._redo.append((self.state, line))
        else:
            state, line = self._redo.pop()
            self._push_undo((self.state, line))
        self._change(state)
        self._record(name, source, "history", False, route, actor)
        return Outcome(True, name, "history", f"{'undid' if name == 'undo' else 'redid'}: {line}")

    def _record(self, line, source, kind, chemistry, route, actor) -> None:
        self._log_bytes += len(line.encode("utf-8"))
        self.log.append(LogEntry(line, source, kind, active_structure(self.state).content_hash,
                                 chemistry, route, actor))
