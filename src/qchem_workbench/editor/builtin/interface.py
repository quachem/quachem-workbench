"""tool, bind and keys: commands for the editor window's own settings. The service parses and
checks them like every command and answers with an Action, which the browser carries out
(web/editor/src/ui/MoleculeEditor.tsx). They change no structure and are not logged."""

import re

from ..commands import Action, ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..parsing import parse_line

# A key chord as the browser writes it (web/editor/src/ui/keymap.ts, chordOf): modifiers in the
# order ctrl, alt, shift, then one key name, for example "ctrl+shift+z", "f2" or "?".
_CHORD = re.compile(r"^(ctrl\+)?(alt\+)?(shift\+)?([^+\s]+|\+)$")


def normalise_chord(text: str) -> str:
    chord = text.strip().lower()
    if not _CHORD.match(chord):
        raise CommandError(f'"{text}" is not a key chord such as ctrl+k or f2')
    return chord


def interface_commands(registry) -> tuple[CommandSpec, ...]:
    """The window commands. bind checks that its command line names a command, so it needs the
    registry it belongs to."""

    def tool(state, values):
        [name] = values
        message = ("Draw tool: typing sets the element and 1, 2 or 3 the bond order; press / to "
                   "type a command" if name == "draw" else "Select tool: typing goes to the "
                   "command line")
        return RunResult(message=message, action=Action("tool", {"tool": name}))

    def bind(state, values):
        chord_text, line = values
        chord = normalise_chord(chord_text)
        text = line.strip()
        if text.lower() == "none":
            return RunResult(message=f"{chord} is no longer bound",
                             action=Action("bind", {"chord": chord, "line": None}))
        if not text.startswith(":"):
            parse_line(registry(), text)  # the bound line must name a command
        return RunResult(message=f"{chord} runs {text}",
                         action=Action("bind", {"chord": chord, "line": text}))

    def keys(state, values):
        return RunResult(action=Action("keys"))

    return (
        CommandSpec(
            "tool", ("t",), "interface", "Switch between the Select tool and the Draw tool.",
            "tool <select|draw>", "tool draw",
            (ArgSpec("tool", "choice", "type select or draw", choices=("select", "draw")),),
            tool),
        CommandSpec(
            "bind", ("bi",), "interface",
            "Bind a key chord to a command line, or remove a binding with none.",
            "bind <chord>, <command line or none>", "bind ctrl+k, dihedral",
            (ArgSpec("chord", "text", "type a chord such as ctrl+k or f2"),
             ArgSpec("command line", "text", "type the command line, or none")), bind),
        CommandSpec(
            "keys", ("k",), "interface", "List every hotkey and the command it runs.", "keys",
            "keys", (), keys),
    )
