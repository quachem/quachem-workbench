"""The editor's state: the structures of the scene, the active one, and the selection. It is
immutable; a command returns a new state, and undo returns to the identical earlier one."""

from dataclasses import dataclass, replace

from ..core.molecule import hill_formula
from .errors import EditError
from .structure import MAX_ATOMS, Structure


@dataclass(frozen=True)
class SceneEntry:
    """One structure in the scene. Its id stays the same across edits."""

    id: str
    structure: Structure
    # The QM/MM protein system the structure was opened from (core/protein.py), kept so a
    # quantum region selected here becomes a QM/MM setup that names it. None otherwise.
    system: object | None = None


@dataclass(frozen=True)
class EditorState:
    entries: tuple[SceneEntry, ...]
    active: int = 0
    # 0-based indices into the active structure, ascending.
    selection: tuple[int, ...] = ()
    # The atoms of the marked reaction coordinate in order, 0-based in the active structure: two for
    # a distance, three for an angle, four for a dihedral (builtin/reaction.py). None without one.
    reaction_coordinate: tuple[int, ...] | None = None


# A scene holds at most this many structures (docs/decisions.md, "Editor limits").
MAX_SCENE_STRUCTURES = 1000


def scene_atoms(state_or_entries) -> int:
    entries = getattr(state_or_entries, "entries", state_or_entries)
    return sum(len(e.structure.elements) for e in entries)


def check_scene_atoms(entries) -> None:
    """The structure-count and atom limits hold for the whole scene, so several structures
    cannot get past them (docs/decisions.md, "Editor limits")."""
    if len(entries) > MAX_SCENE_STRUCTURES:
        raise EditError(f"a scene holds at most {MAX_SCENE_STRUCTURES} structures; remove "
                        "some before adding another")
    total = scene_atoms(entries)
    if total > MAX_ATOMS:
        raise EditError(f"the editor holds at most {MAX_ATOMS} atoms in all the structures of "
                        f"a scene, but this scene has {total}")


def scene_state(structures=(), systems=()) -> EditorState:
    """A scene holding the given structures, the first one active; an empty structure when
    none is given. Entry ids are m1, m2 and so on. systems gives, for each structure, the QM/MM
    protein system it came from, or None."""
    structures = list(structures) or [Structure()]
    systems = list(systems) + [None] * (len(structures) - len(systems))
    entries = tuple(SceneEntry(f"m{i + 1}", s, systems[i]) for i, s in enumerate(structures))
    check_scene_atoms(entries)
    return EditorState(entries=entries)


def active_structure(state: EditorState) -> Structure:
    return state.entries[state.active].structure


def _keeps_atoms(before: Structure, after: Structure) -> bool:
    """True when every atom of `before` has the same index in `after`: the edit moved atoms,
    changed elements or added atoms at the end. Deleting atoms renumbers the ones after them."""
    n = len(before.elements)
    return len(after.elements) >= n and (
        tuple(after.elements[:n]) == tuple(before.elements)
        or tuple(after.coordinates[:n]) == tuple(before.coordinates))


def with_structure(state: EditorState, structure: Structure, selection=None) -> EditorState:
    """The state with the active structure replaced. Selected atoms that no longer exist are
    dropped, and an edit that removes or renumbers atoms clears the marked reaction coordinate.
    A structure whose formula the edit changed is named by its new formula, because the
    name it had (ethanol, say) no longer describes it, unless the researcher chose the name
    (Structure.name_chosen), which is kept."""
    old = active_structure(state)
    before = old.elements
    if (structure.elements and not structure.name_chosen
            and hill_formula(structure.elements) != hill_formula(before)):
        structure = structure.renamed(hill_formula(structure.elements))
    entries = tuple(replace(e, structure=structure) if i == state.active else e
                    for i, e in enumerate(state.entries))
    kept = tuple(i for i in (state.selection if selection is None else selection)
                 if i < len(structure.elements))
    marked = state.reaction_coordinate if _keeps_atoms(old, structure) else None
    return replace(state, entries=entries, selection=tuple(sorted(set(kept))),
                   reaction_coordinate=marked)


def with_selection(state: EditorState, selection) -> EditorState:
    return replace(state, selection=tuple(sorted(set(selection))))
