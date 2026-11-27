"""select, delete, undo, redo and help."""

from collections.abc import Callable

from ..commands import ArgSpec, CommandSpec, Registry, RunResult
from ..edits import delete_atoms
from ..errors import CommandError
from ..state import active_structure, with_selection, with_structure


def atom_count(n: int) -> str:
    return f"{n} atom{'' if n == 1 else 's'}"


def _select(state, values):
    [atoms] = values
    return RunResult(with_selection(state, atoms), f"{atom_count(len(atoms))} selected")


def _delete(state, values):
    [atoms] = values
    structure = delete_atoms(active_structure(state), atoms)
    return RunResult(with_structure(state, structure, ()), f"{atom_count(len(atoms))} deleted")


def _handled_by_session(state, values):
    raise CommandError("undo and redo are handled by the session")


SELECT = CommandSpec(
    "select", ("sel",), "select", "Select atoms.", "select <atoms>",
    "select elem O or within 1.2 of index 1",
    (ArgSpec("atoms", "atoms", "pick atoms or type a selection"),), _select)

DELETE = CommandSpec(
    "delete", ("del", "remove"), "edit", "Delete atoms and their bonds.", "delete <atoms>",
    "delete hydrogens",
    (ArgSpec("atoms", "atoms", "pick atoms to delete or type a selection",
             selection_default=True),), _delete)

UNDO = CommandSpec("undo", ("u",), "history", "Undo the last edit.", "undo", "undo", (),
                   _handled_by_session)

REDO = CommandSpec("redo", ("re",), "history", "Redo the last edit that was undone.", "redo",
                   "redo", (), _handled_by_session)


def help_command(registry: Callable[[], Registry]) -> CommandSpec:
    """help needs the registry it describes, so it is made for one."""

    def run(state, values):
        [name] = values
        specs = registry().all()
        if name is None:
            return RunResult(message="\n".join(f"{s.name} ({', '.join(s.aliases)}): {s.summary}"
                                               for s in specs))
        spec = registry().get(name)
        return RunResult(message="\n".join([
            f"{spec.name}: {spec.summary}", f"usage: {spec.usage}",
            f"aliases: {', '.join(spec.aliases) or 'none'}", f"example: {spec.example}"]))

    return CommandSpec(
        "help", ("h",), "info", "List the commands, or show one command's syntax and an example.",
        "help [command]", "help distance",
        (ArgSpec("command", "command", "type a command name", optional=True),), run)
