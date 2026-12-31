"""What a command is: its names, its arguments with their prompts, what it changes, and the
function that applies it. The registry holds the vocabulary by full name and every alias."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from .state import EditorState

ArgKind = Literal[
    "atom",  # a selection that names exactly one atom
    "atoms",  # any selection
    "number",
    "integer",
    "element",
    "choice",
    "vector",  # three numbers, x y z in Å
    "anchor",  # one atom, or a point written as x y z in Å
    "text",  # free text; as the last argument it takes the rest of the line, commas included
    "command",  # a command name, for help
]

# What a command does to the session:
# - "edit" changes a structure; it is undoable and logged.
# - "select" changes only the selection or the active structure; it is logged so a replay can
#   repeat later edits, and undo does not step through it.
# - "history" is undo and redo; logged, and handled by the session.
# - "info" reports something (measurements, help); not logged.
# - "interface" acts on the editor window (tools, hotkeys, the view, the marked reaction
#   coordinate); not logged, and refused on
#   the command line, which has no window.
CommandKind = Literal["edit", "select", "history", "info", "interface"]


@dataclass(frozen=True)
class ArgSpec:
    name: str
    kind: ArgKind
    # The command line's prompt, for example "pick the first atom or type its index".
    prompt: str
    optional: bool = False
    # For "atoms": use the current selection when it is not empty and the argument is missing.
    selection_default: bool = False
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class AtomAnchor:
    atom: int


@dataclass(frozen=True)
class PointAnchor:
    point: tuple[float, float, float]


@dataclass(frozen=True)
class Action:
    """Something the editor window does for an interface command, such as switching tool or
    turning the view. The browser carries it out; the structure does not change."""

    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RunResult:
    state: EditorState | None = None
    message: str | None = None
    action: Action | None = None


@dataclass(frozen=True)
class CommandSpec:
    name: str
    aliases: tuple[str, ...]
    kind: CommandKind
    summary: str
    usage: str
    example: str
    args: tuple[ArgSpec, ...]
    run: Callable[[EditorState, list[Any]], RunResult]
    # Some commands are an edit only with certain arguments: `distance 1, 2` measures and
    # `distance 1, 2, 1.5` sets. This gives the kind for the resolved argument values.
    kind_for: Callable[[list[Any]], CommandKind] | None = None
    # True for commands whose result comes from RDKit or the symmetry code (Plan 5b). Their log
    # lines record the resulting content hash, and replay checks it, because a library update
    # can change the answer.
    chemistry: bool = False


class Registry:
    """The command vocabulary: each command by its full name and by every alias."""

    def __init__(self, specs=()):
        self._by_word: dict[str, CommandSpec] = {}
        self._specs: list[CommandSpec] = []
        for spec in specs:
            self.add(spec)

    def add(self, spec: CommandSpec) -> None:
        for word in (spec.name, *spec.aliases):
            existing = self._by_word.get(word.lower())
            if existing is not None:
                raise ValueError(f'"{word}" names both {existing.name} and {spec.name}')
            self._by_word[word.lower()] = spec
        self._specs.append(spec)

    def get(self, word: str) -> CommandSpec | None:
        return self._by_word.get(word.lower())

    def all(self) -> list[CommandSpec]:
        return list(self._specs)

    def words(self) -> list[str]:
        """Every full name and alias, for completion."""
        return sorted(self._by_word)
