"""Reading a command line. Arguments are separated by commas, as in PyMOL
(`dihedral 1, 2, 3, 4, 180`). A line without commas is split at spaces instead, and then a
selection that is the last argument takes the rest of the line (`delete not hydrogen`)."""

import math
import re
import unicodedata
from dataclasses import dataclass

from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from .commands import ArgSpec, AtomAnchor, CommandSpec, PointAnchor, Registry
from .errors import CommandError, SelectionError
from .selection import evaluate_selection
from .state import EditorState, active_structure

_COMMENT = re.compile(r"(^|\s)#(\s|$)")

# The longest command line the editor reads, in characters (docs/decisions.md, "Editor limits").
MAX_LINE_LENGTH = 4096
MAX_LABEL_LENGTH = 100


def check_text(text: str, what: str = "a command line") -> None:
    """Refuses text that is too long or holds a control character. A line break inside a command
    would split it into two lines of the log, and replay would run something else."""
    if len(text) > MAX_LINE_LENGTH:
        raise CommandError(f"{what} can be at most {MAX_LINE_LENGTH} characters, but this one has "
                           f"{len(text)}")
    for ch in text:
        if ch != "	" and (unicodedata.category(ch) in ("Cc", "Zl", "Zp")):
            raise CommandError(f"{what} cannot contain the control character U+{ord(ch):04X}")


def check_label(text: str) -> None:
    """The same rule for an actor label, which the log writes after the command."""
    if len(text) > MAX_LABEL_LENGTH:
        raise CommandError(f"an actor label can be at most {MAX_LABEL_LENGTH} characters")
    for ch in text:
        if unicodedata.category(ch) in ("Cc", "Zl", "Zp"):
            raise CommandError(f"an actor label cannot contain the control character "
                               f"U+{ord(ch):04X}")


@dataclass(frozen=True)
class ParsedLine:
    spec: CommandSpec
    # The text typed for each argument, in order; shorter than spec.args when some are missing.
    texts: tuple[str, ...]


def strip_comment(line: str) -> str:
    """The line without a trailing comment: a "#" at the start or after a space, followed by a
    space or the end of the line. "#12ab34" stays, so colours can be written in hex."""
    match = _COMMENT.search(line)
    return (line[:match.start()] if match else line).strip()


def _usage_error(spec: CommandSpec) -> CommandError:
    required = sum(1 for a in spec.args if not a.optional)
    most = len(spec.args)
    if most == 0:
        count = "no arguments"
    elif required == most:
        count = f"{most} argument{'' if most == 1 else 's'}"
    else:
        count = f"{required} to {most} arguments"
    return CommandError(f"{spec.name} takes {count}; usage: {spec.usage}")


def _is_number(token: str) -> bool:
    try:
        return math.isfinite(float(token))
    except ValueError:
        return False


def split_arguments(spec: CommandSpec, rest: str) -> list[str]:
    text = rest.strip()
    if not text:
        return []
    count = len(spec.args)
    if "," in text:
        texts = [part.strip() for part in text.split(",")]
        if count and spec.args[-1].kind == "text" and len(texts) > count:
            texts = texts[:count - 1] + [", ".join(texts[count - 1:])]
        if any(part == "" for part in texts):
            raise CommandError(f'an argument is empty in "{text}"')
    else:
        tokens, texts, position = text.split(), [], 0
        for i, arg in enumerate(spec.args):
            if position >= len(tokens):
                break
            if arg.kind == "vector":
                texts.append(" ".join(tokens[position:position + 3]))
                position += 3
            elif arg.kind == "anchor" and len(tokens) - position >= 3 and all(
                    _is_number(t) for t in tokens[position:position + 3]):
                # A point written as x y z; three numbers in a row are never an atom and a
                # bond order, which are written with a comma when both are meant.
                texts.append(" ".join(tokens[position:position + 3]))
                position += 3
            elif arg.kind in ("atoms", "text") and i == count - 1:
                texts.append(" ".join(tokens[position:]))
                position = len(tokens)
            else:
                texts.append(tokens[position])
                position += 1
        if position < len(tokens):
            raise _usage_error(spec)
    if len(texts) > count:
        raise _usage_error(spec)
    return texts


def parse_line(registry: Registry, line: str) -> ParsedLine:
    text = strip_comment(line)
    if not text:
        raise CommandError("type a command, or help for the list")
    word, rest = (text.split(None, 1) + [""])[:2]
    spec = registry.get(word)
    if spec is None:
        raise CommandError(f'unknown command "{word}"; type help for the list')
    return ParsedLine(spec, tuple(split_arguments(spec, rest)))


def format_line(spec: CommandSpec, texts) -> str:
    """The canonical form of a command line, as the log records it: full name, comma-separated."""
    return spec.name if not texts else f"{spec.name} {', '.join(texts)}"


def _number(text: str, arg: ArgSpec) -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise CommandError(f'{arg.name} must be a number, not "{text}"')
    return value


def resolve_argument(arg: ArgSpec, text: str, state: EditorState, registry: Registry | None = None):
    structure = active_structure(state)
    try:
        match arg.kind:
            case "atom":
                atoms = evaluate_selection(text, structure, state.selection)
                if len(atoms) != 1:
                    raise CommandError(f'{arg.name} must be one atom, but "{text}" names '
                                       f"{len(atoms)}")
                return atoms[0]
            case "atoms":
                return evaluate_selection(text, structure, state.selection)
            case "number":
                return _number(text, arg)
            case "integer":
                value = _number(text, arg)
                if not value.is_integer():
                    raise CommandError(f'{arg.name} must be a whole number, not "{text}"')
                return int(value)
            case "element":
                symbol = normalise_symbol(text)
                if symbol not in ATOMIC_NUMBER:
                    raise CommandError(f"{text} is not an element symbol")
                return symbol
            case "choice":
                if text.lower() not in arg.choices:
                    raise CommandError(f"{arg.name} must be one of {', '.join(arg.choices)}, "
                                       f'not "{text}"')
                return text.lower()
            case "vector":
                parts = text.split()
                if len(parts) != 3:
                    raise CommandError(f"{arg.name} needs three numbers, x y z in Å")
                return tuple(_number(part, arg) for part in parts)
            case "anchor":
                parts = text.split()
                try:
                    point = tuple(float(p) for p in parts)
                except ValueError:
                    point = ()
                if len(point) == 3 and all(math.isfinite(c) for c in point):
                    return PointAnchor(point)
                atoms = evaluate_selection(text, structure, state.selection)
                if len(atoms) != 1:
                    raise CommandError(f'{arg.name} must be one atom or x y z, but "{text}" names '
                                       f"{len(atoms)} atoms")
                return AtomAnchor(atoms[0])
            case "text":
                return text
            case "command":
                spec = registry.get(text) if registry else None
                if spec is None:
                    raise CommandError(f'unknown command "{text}"')
                return spec.name
    except SelectionError as exc:
        raise CommandError(str(exc)) from None
    raise CommandError(f"unknown argument kind {arg.kind}")


@dataclass(frozen=True)
class ResolvedLine:
    values: list
    # The argument texts as the log records them, with "sele" where the selection filled in.
    texts: tuple[str, ...]


def resolve_arguments(spec: CommandSpec, texts, state: EditorState,
                      registry: Registry | None = None) -> ResolvedLine:
    """Argument texts as values. A missing optional argument becomes None; a missing selection
    argument becomes the current selection when one exists; any other missing argument is an
    error that names it, so no caller ever waits for input."""
    values, logged = [], []
    for i, arg in enumerate(spec.args):
        if i < len(texts):
            values.append(resolve_argument(arg, texts[i], state, registry))
            logged.append(texts[i])
        elif arg.selection_default and state.selection:
            values.append(list(state.selection))
            logged.append("sele")
        elif arg.optional:
            values.append(None)
        else:
            raise CommandError(f"{spec.name} needs {arg.name} ({arg.prompt}); usage: {spec.usage}")
    return ResolvedLine(values, tuple(logged))
