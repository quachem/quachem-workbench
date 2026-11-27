"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.chemistry import CHEMISTRY_COMMANDS
from .builtin.fragment import FRAGMENT
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .builtin.interface import interface_commands
from .builtin.scene import SCENE
from .builtin.view import VIEW_COMMANDS
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE, FRAGMENT, SCENE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS + CHEMISTRY_COMMANDS)
    for spec in interface_commands(lambda: registry) + VIEW_COMMANDS:
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
