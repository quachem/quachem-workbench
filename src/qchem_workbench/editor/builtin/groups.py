"""group: name atom sets for later use, such as a ligand, the active site, the atoms an
optimisation keeps fixed or a fragment for an interaction energy. Groups are saved in the
structure record (version 2), follow their atoms through every edit, and a group's name works
as a selection."""

from ...core.annotations import GROUP_NAME, MAX_GROUPS
from ..commands import ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..selection import RESERVED_WORDS, evaluate_selection, index_selection
from ..state import active_structure, with_structure
from .basic import atom_count

# Words the group command itself takes in place of a name.
_ACTIONS = ("list", "delete")


def check_group_name(name: str) -> str:
    if not GROUP_NAME.match(name):
        raise CommandError(f'"{name}" is not a group name: start with a letter, then use up to '
                           "31 letters, digits or underscores")
    if name.lower() in RESERVED_WORDS or name.lower() in _ACTIONS:
        raise CommandError(f'"{name}" is a selection keyword, so a group cannot take it as its '
                           "name")
    return name


def _group(state, values):
    first, rest = values
    s = active_structure(state)
    a = s.annotations
    word = first.strip()
    if word.lower() == "list":
        if not a.groups:
            return RunResult(message="the structure has no groups")
        return RunResult(message="\n".join(f"{n}: {atom_count(len(atoms))}, "
                                           f"{index_selection(atoms)}" for n, atoms in a.groups))
    if word.lower() == "delete":
        name = (rest or "").strip()
        if a.group(name) is None:
            raise CommandError(f"the structure has no group {name or '(no name given)'}; type "
                               "group list")
        return RunResult(with_structure(state, s.with_annotations(a.with_group(name, None))),
                         f"group {name} deleted")
    name = check_group_name(word)
    if rest is None or not rest.strip():
        if not state.selection:
            raise CommandError(f"group {name} needs atoms: select some, or type a selection "
                               f"after a comma, for example group {name}, resn HEM")
        atoms = list(state.selection)
    else:
        atoms = evaluate_selection(rest, s, state.selection)
    if not atoms:
        raise CommandError("the selection names no atoms")
    if a.group(name) is None and len(a.groups) >= MAX_GROUPS:
        raise CommandError(f"a structure holds at most {MAX_GROUPS} groups")
    replaced = a.group(name) is not None
    structure = s.with_annotations(a.with_group(name, atoms))
    return RunResult(with_structure(state, structure),
                     f"group {name} {'now holds' if replaced else 'holds'} "
                     f"{atom_count(len(atoms))}")


def _group_kind(values) -> str:
    return "info" if values[0].strip().lower() == "list" else "edit"


GROUP = CommandSpec(
    "group", ("grp",), "edit",
    "Name a group of atoms, list the groups, or delete one; a group's name works as a "
    "selection.",
    "group <name>[, <atoms>] or group list or group delete <name>",
    "group site, byres within 6 of resn HEM",
    (ArgSpec("name", "text", "type a group name, list or delete"),
     ArgSpec("atoms", "text", "type a selection, or press Enter for the selected atoms",
             optional=True)),
    _group, kind_for=_group_kind)
