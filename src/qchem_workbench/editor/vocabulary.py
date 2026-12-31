"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.biochem import BIOCHEM_COMMANDS
from .builtin.chemistry import CHEMISTRY_COMMANDS, CONFORMERS
from .builtin.crystal import CRYSTAL_COMMANDS
from .builtin.fragment import FRAGMENT
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, PIVOT, ROTATE
from .builtin.groups import GROUP
from .builtin.interface import interface_commands
from .builtin.reaction import REACTION_COMMANDS
from .builtin.scene import SCENE
from .builtin.view import VIEW_COMMANDS
from .commands import Registry

# The hotkey list's words for the default hotkeys' command lines that are not a command alone
# (web/editor/src/ui/keymap.ts, DEFAULT_BINDINGS); a line that names one command alone is
# described by that command's summary.
KEY_DESCRIPTIONS: dict[str, str] = {
    ":keys": "Show the keys",
    ":focus-command-line": "Go to the command line",
    ":cancel": "Cancel the current command",
    "delete sele": "Delete the selected atoms",
    "select all": "Select every atom",
    "select none": "Clear the selection",
}

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, PIVOT, MOVE, FRAGMENT, SCENE, GROUP)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS + CHEMISTRY_COMMANDS + CRYSTAL_COMMANDS
                        + BIOCHEM_COMMANDS + (CONFORMERS,))
    for spec in interface_commands(lambda: registry) + VIEW_COMMANDS + REACTION_COMMANDS:
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
