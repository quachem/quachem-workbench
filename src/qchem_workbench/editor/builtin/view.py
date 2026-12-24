"""Display and view commands: view, zoom, center, turn, style, color, show and hide. They change
how the structure is drawn and where the camera points, never the structure. The service parses
them and resolves their selections like every command, and answers with an Action that the
browser's viewer carries out. They are neither undo steps nor lines in the structure's log
(docs/decisions.md, "The 3D editor's command language runs on the service")."""

import re

from ..commands import Action, ArgSpec, CommandSpec, RunResult
from ..errors import CommandError

# Named colours, plus any #rrggbb.
NAMED_COLOURS = {
    "red": "#ff4d4d", "green": "#4dd970", "blue": "#5b8cff", "yellow": "#ffe14d",
    "orange": "#ff9f40", "magenta": "#ff5cf0", "cyan": "#4de1ff", "white": "#ffffff",
    "grey": "#a0a0a0", "gray": "#a0a0a0",
}
SHOWN = ("labels", "hydrogens", "scene", "cell")
# PyMOL's representations, shown or hidden per selection; everything is all of them.
REPRESENTATIONS = ("cartoon", "lines", "sticks", "spheres", "everything")
# Colour schemes computed in the browser from each atom's chain, secondary structure or
# B-factor (PyMOL's util.cbc, color by ss and spectrum b).
SCHEMES = {"bychain": "chain", "byss": "ss", "bfactor": "bfactor", "byelement": None}
_HEX = re.compile(r"^#[0-9a-f]{6}$")


def colour_value(text: str) -> str | None:
    """A #rrggbb colour, or None for "element", which returns atoms to their element colours."""
    t = text.lower()
    if t == "element":
        return None
    if _HEX.match(t):
        return t
    if t not in NAMED_COLOURS:
        raise CommandError(f"{text} is not a colour; use a name ({', '.join(NAMED_COLOURS)}), "
                           "#rrggbb, or element")
    return NAMED_COLOURS[t]


def _action(name, build):
    return lambda state, values: RunResult(action=Action(name, build(values)))


_ATOMS = ArgSpec("atoms", "atoms", "pick atoms or type a selection", selection_default=True)
_WHAT = ArgSpec("what", "choice", "type labels, hydrogens, scene, cell, or a representation: "
                "cartoon, lines, sticks, spheres or everything", choices=SHOWN + REPRESENTATIONS)
_SOME = ArgSpec("atoms", "atoms", "type a selection, or press Enter for every atom",
                optional=True)


def _shown(shown: bool):
    def build(values):
        what, atoms = values
        if what in REPRESENTATIONS:
            return Action("represent", {"representation": what, "atoms": atoms,
                                        "shown": shown})
        return Action("shown", {"what": what, "shown": shown})
    return lambda state, values: RunResult(action=build(values))


def _colour(values):
    text, atoms = values
    scheme = text.lower()
    if scheme in SCHEMES:
        return {"atoms": atoms, "colour": None, "scheme": SCHEMES[scheme]}
    return {"atoms": atoms, "colour": colour_value(text)}

VIEW_COMMANDS = (
    CommandSpec("view", ("vi", "orient"), "interface", "Fit the whole structure in the view.",
                "view", "view", (), _action("fit", lambda v: {"atoms": None})),
    CommandSpec("zoom", ("zo",), "interface", "Fit the given atoms in the view.",
                "zoom <atoms>", "zoom elem O", (_ATOMS,),
                _action("fit", lambda v: {"atoms": v[0]})),
    CommandSpec("center", ("ce", "centre"), "interface",
                "Turn the view about the centre of the given atoms.", "center <atoms>",
                "center index 3", (_ATOMS,), _action("center", lambda v: {"atoms": v[0]})),
    CommandSpec("turn", ("tu",), "interface", "Turn the view about a screen axis by an angle.",
                "turn <x|y|z>, <degrees>", "turn y, 90",
                (ArgSpec("axis", "choice", "type x, y or z", choices=("x", "y", "z")),
                 ArgSpec("angle", "number", "type the angle in degrees")),
                _action("turn", lambda v: {"axis": v[0], "degrees": v[1]})),
    CommandSpec("style", ("sty",), "interface",
                "Draw atoms as balls and sticks, sticks, or space-filling spheres.",
                "style <ball|stick|sphere>", "style stick",
                (ArgSpec("style", "choice", "type ball, stick or sphere",
                         choices=("ball", "stick", "sphere")),),
                _action("style", lambda v: {"style": v[0]})),
    CommandSpec("color", ("colour", "col"), "interface",
                "Colour atoms, return them to element colours with element, or colour them by "
                "chain, secondary structure or B-factor with bychain, byss or bfactor.",
                "color <colour or scheme>, <atoms>", "color cyan, elem C",
                (ArgSpec("colour", "text", "type a colour name, #rrggbb, element, bychain, byss "
                         "or bfactor"), _ATOMS),
                _action("colour", _colour)),
    CommandSpec("show", ("sh",), "interface",
                "Show labels, hydrogens, the scene's other structures or the unit cell, or a "
                "representation (cartoon, lines, sticks, spheres, everything) for atoms.",
                "show <what>[, <atoms>]", "show sticks, resn HEM", (_WHAT, _SOME), _shown(True)),
    CommandSpec("hide", ("hi",), "interface",
                "Hide labels, hydrogens, the scene's other structures or the unit cell, or a "
                "representation for atoms.",
                "hide <what>[, <atoms>]", "hide hydrogens", (_WHAT, _SOME), _shown(False)),
)
