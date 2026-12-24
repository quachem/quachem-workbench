"""reaction_coordinate and clear_reaction_coordinate: mark the distance, angle or dihedral that a
transition-state search or a relaxed scan is about. The mark is part of the editor's state and
changes no structure, so like the display commands it is neither an undo step nor a line in the
structure's log."""

from dataclasses import replace

from .. import geometry as g
from ..commands import ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..state import active_structure

KINDS = {2: "distance", 3: "angle", 4: "dihedral"}


def coordinate_value(structure, atoms) -> tuple[str, float]:
    """The marked coordinate's kind and its value in the structure, in Å or degrees. Raises
    GeometryError where the value is undefined, as for a dihedral through three atoms in line."""
    kind = KINDS[len(atoms)]
    measure = {"distance": g.measure_distance, "angle": g.measure_angle,
               "dihedral": g.measure_dihedral}[kind]
    return kind, measure(structure, *atoms)


def _mark(state, values):
    atoms = tuple(v for v in values if v is not None)
    if len(set(atoms)) != len(atoms):
        raise CommandError("a reaction coordinate names each atom once")
    kind, value = coordinate_value(active_structure(state), atoms)
    label = "-".join(str(a + 1) for a in atoms)
    shown = f"{value:.4f} Å" if kind == "distance" else f"{value:.2f}°"
    return RunResult(replace(state, reaction_coordinate=atoms),
                     f"reaction coordinate: {kind} {label}, {shown}")


def _clear(state, values):
    if state.reaction_coordinate is None:
        return RunResult(message="no reaction coordinate is marked")
    return RunResult(replace(state, reaction_coordinate=None), "reaction coordinate cleared")


REACTION_COMMANDS = (
    CommandSpec(
        "reaction_coordinate", ("rc",), "interface",
        "Mark the reaction coordinate: two atoms for a distance, three for an angle, four for a "
        "dihedral.",
        "reaction_coordinate <atom>, <atom>[, <atom>[, <atom>]]", "reaction_coordinate 1, 3",
        (ArgSpec("first atom", "atom", "pick the first atom or type its index"),
         ArgSpec("second atom", "atom", "pick the second atom or type its index"),
         ArgSpec("third atom", "atom", "pick a third atom for an angle, or press Enter to mark "
                 "the distance", optional=True),
         ArgSpec("fourth atom", "atom", "pick a fourth atom for a dihedral, or press Enter to "
                 "mark the angle", optional=True)), _mark),
    CommandSpec("clear_reaction_coordinate", ("rcclear",), "interface",
                "Remove the mark on the reaction coordinate.", "clear_reaction_coordinate",
                "clear_reaction_coordinate", (), _clear),
)
