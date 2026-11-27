"""fragment: attach a common group."""

from ..commands import ArgSpec, CommandSpec, RunResult
from ..fragments import FRAGMENT_NAMES, attach_fragment
from ..state import active_structure, with_structure


def _fragment(state, values):
    group, atom = values
    structure = attach_fragment(active_structure(state), group, atom)
    return RunResult(with_structure(state, structure, ()), f"{group} attached")


FRAGMENT = CommandSpec(
    "fragment", ("frag", "fuse"), "edit",
    "Attach a common group at an atom; on a hydrogen it replaces the hydrogen. Groups: "
    + ", ".join(FRAGMENT_NAMES) + ".",
    "fragment <group>, <atom>", "fragment methyl, 5",
    (ArgSpec("group", "choice", "type a group: " + ", ".join(FRAGMENT_NAMES),
             choices=FRAGMENT_NAMES),
     ArgSpec("atom", "atom", "pick the atom to attach to, or a hydrogen to replace")), _fragment)
