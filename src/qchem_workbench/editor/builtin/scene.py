"""scene: list, add, switch between, duplicate, rename or remove the structures in the scene."""

from dataclasses import replace

from ..commands import ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..parsing import resolve_argument
from ..state import SceneEntry, active_structure
from ..structure import Structure

# The longest structure name, as the editor's API takes one (api/editor_models.py, StructureIn).
MAX_STRUCTURE_NAME_CHARS = 200
_NUMBER = ArgSpec("structure", "integer", "type the structure number")


def _next_id(state) -> str:
    used = [int(e.id[1:]) for e in state.entries if e.id[1:].isdigit()]
    return f"m{max(used, default=0) + 1}"


def _entry_number(state, text) -> int:
    if text is None:
        raise CommandError("this needs a structure number; type scene list")
    value = resolve_argument(_NUMBER, text, state)
    if not 1 <= value <= len(state.entries):
        raise CommandError(f"there is no structure {value}; the scene has {len(state.entries)}")
    return value - 1


def _scene(state, values):
    action, which = values
    count = len(state.entries)
    if action == "name":
        name = (which or "").strip()
        if not name:
            raise CommandError("scene name needs the new name, for example scene name ether")
        if len(name) > MAX_STRUCTURE_NAME_CHARS:
            raise CommandError(f"a structure name has at most {MAX_STRUCTURE_NAME_CHARS} "
                               "characters")
        entries = tuple(replace(e, structure=e.structure.renamed(name, chosen=True))
                        if i == state.active else e for i, e in enumerate(state.entries))
        return RunResult(replace(state, entries=entries),
                         f"structure {state.active + 1} is now named {name}")
    if action == "list":
        return RunResult(message="\n".join(
            f"{'*' if i == state.active else ' '} {i + 1} {e.structure.name or e.id}: "
            f"{len(e.structure.elements)} atoms, {e.structure.content_hash}"
            for i, e in enumerate(state.entries)))
    if action in ("new", "duplicate"):
        s = active_structure(state)
        added = Structure() if action == "new" else s.derive()
        entries = state.entries + (SceneEntry(_next_id(state), added),)
        message = (f"structure {count + 1} added and active" if action == "new" else
                   f"structure {state.active + 1} copied as structure {count + 1}")
        return RunResult(replace(state, entries=entries, active=count, selection=(),
                                 reaction_coordinate=None),
                         message)
    if action == "switch":
        index = _entry_number(state, which)
        return RunResult(replace(state, active=index, selection=(),
                                 reaction_coordinate=None),
                         f"structure {index + 1} is active")
    index = _entry_number(state, str(state.active + 1) if which is None else which)
    if count == 1:
        raise CommandError("the scene must keep one structure")
    entries = tuple(e for i, e in enumerate(state.entries) if i != index)
    active = min(state.active - 1 if state.active > index else state.active, len(entries) - 1)
    return RunResult(replace(state, entries=entries, active=active, selection=(),
                             reaction_coordinate=None),
                     f"structure {index + 1} removed")


def _scene_kind(values) -> str:
    return {"list": "info", "switch": "select"}.get(values[0], "edit")


SCENE = CommandSpec(
    "scene", ("sc",), "edit",
    "List, add, switch between, duplicate, rename or remove the structures in the scene.",
    "scene <list|new|switch|duplicate|remove>[, <structure number>] or scene name <name>",
    "scene switch, 2",
    (ArgSpec("action", "choice", "type list, new, switch, duplicate, name or remove",
             choices=("list", "new", "switch", "duplicate", "name", "remove")),
     ArgSpec("structure", "text",
             "type the structure number, or the new name after name", optional=True)),
    _scene, kind_for=_scene_kind)
