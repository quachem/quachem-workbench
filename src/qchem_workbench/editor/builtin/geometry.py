"""distance, angle, dihedral, rotate and move. distance, angle and dihedral measure when the
value is left out (an info command) and set it when it is given (an edit)."""

from .. import geometry as g
from ..commands import ArgSpec, CommandSpec, RunResult
from ..state import active_structure, with_structure
from .basic import atom_count


def _edit_when_value_given(values) -> str:
    return "info" if values[-1] is None else "edit"


def _label(atoms) -> str:
    return "-".join(str(a + 1) for a in atoms)


def _distance(state, values):
    i, j, value = values
    s = active_structure(state)
    if value is None:
        return RunResult(message=f"distance {_label([i, j])}: {g.measure_distance(s, i, j):.4f} Å")
    return RunResult(with_structure(state, g.set_distance(s, i, j, value)),
                     f"distance {_label([i, j])} set to {value:.4f} Å")


def _angle(state, values):
    i, j, k, value = values
    s = active_structure(state)
    if value is None:
        return RunResult(message=f"angle {_label([i, j, k])}: {g.measure_angle(s, i, j, k):.2f}°")
    return RunResult(with_structure(state, g.set_angle(s, i, j, k, value)),
                     f"angle {_label([i, j, k])} set to {value:.2f}°")


def _dihedral(state, values):
    i, j, k, l, value = values  # noqa: E741
    s = active_structure(state)
    if value is None:
        return RunResult(message=f"dihedral {_label([i, j, k, l])}: "
                                 f"{g.measure_dihedral(s, i, j, k, l):.2f}°")
    return RunResult(with_structure(state, g.set_dihedral(s, i, j, k, l, value)),
                     f"dihedral {_label([i, j, k, l])} set to {value:.2f}°")


def _rotate(state, values):
    j, k, angle = values
    s = active_structure(state)
    motion = g.bond_rotation(s, j, k)
    # The two bond atoms lie on the axis, so the atoms that turn are the rest of the side.
    turned = len(motion.atoms - {j, k})
    return RunResult(with_structure(state, motion.apply(s, angle)),
                     f"rotated {atom_count(turned)} by {angle:.2f}° about the bond "
                     f"{_label([j, k])}")


def _move(state, values):
    atoms, by = values
    distance = sum(c * c for c in by) ** 0.5
    return RunResult(with_structure(state, g.translate_atoms(active_structure(state), atoms, by)),
                     f"moved {atom_count(len(atoms))} by {distance:.3f} Å")


def _atom(ordinal: str, what: str = "atom") -> ArgSpec:
    return ArgSpec(f"{ordinal} {what}", "atom", f"pick the {ordinal} {what} or type its index")


_FIRST, _SECOND, _THIRD, _FOURTH = (_atom(o) for o in ("first", "second", "third", "fourth"))
_ANGLE_VALUE = ArgSpec("angle", "number", "type an angle in degrees, or press Enter to measure",
                       optional=True)

DISTANCE = CommandSpec(
    "distance", ("dist",), "edit",
    "Measure the distance between two atoms, or set it by moving the smaller side.",
    "distance <atom>, <atom>[, <length in Å>]", "distance 1, 2, 1.09",
    (_FIRST, _SECOND, ArgSpec("length", "number", "type a length in Å, or press Enter to measure",
                              optional=True)),
    _distance, kind_for=_edit_when_value_given)

ANGLE = CommandSpec(
    "angle", ("ang",), "edit",
    "Measure the angle at the middle atom, or set it by turning the smaller side.",
    "angle <atom>, <vertex atom>, <atom>[, <degrees>]", "angle 2, 1, 3, 104.5",
    (_FIRST, ArgSpec("vertex atom", "atom", "pick the middle atom or type its index"), _THIRD,
     _ANGLE_VALUE),
    _angle, kind_for=_edit_when_value_given)

DIHEDRAL = CommandSpec(
    "dihedral", ("dihe", "torsion", "set_dihedral"), "edit",
    "Measure a dihedral angle, or set it by rotating the smaller side about the middle bond.",
    "dihedral <atom>, <atom>, <atom>, <atom>[, <degrees>]", "dihedral 1, 2, 3, 4, 180",
    (_FIRST, _SECOND, _THIRD, _FOURTH, _ANGLE_VALUE),
    _dihedral, kind_for=_edit_when_value_given)

ROTATE = CommandSpec(
    "rotate", ("ro",), "edit",
    "Rotate part of the structure about a bond by an angle, for building conformers.",
    "rotate <atom>, <atom>, <degrees>", "rotate 2, 3, 120",
    (_atom("first", "bond atom"), _atom("second", "bond atom"),
     ArgSpec("angle", "number", "type the rotation in degrees")), _rotate)

MOVE = CommandSpec(
    "move", ("mv",), "edit", "Move atoms by a displacement in Å.", "move <atoms>, <dx dy dz>",
    "move sele, 0 0 0.5",
    (ArgSpec("atoms", "atoms", "pick atoms or type a selection"),
     ArgSpec("displacement", "vector", "type dx dy dz in Å")), _move)


_AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}


def axis_value(text: str):
    """x, y or z, or a direction written as three numbers."""
    from ..errors import CommandError

    word = text.strip().lower()
    if word in _AXES:
        return _AXES[word]
    try:
        values = tuple(float(v) for v in word.replace(",", " ").split())
    except ValueError:
        values = ()
    if len(values) != 3:
        raise CommandError(f'"{text.strip()}" is not an axis: type x, y or z, or three numbers '
                           "such as 0 0 1")
    return values


def _pivot(state, values):
    atoms, axis, angle = values
    s = active_structure(state)
    turned = g.pivot_atoms(s, atoms, axis_value(axis), angle)
    return RunResult(with_structure(state, turned),
                     f"turned {atom_count(len(atoms))} by {angle:.2f}° about their centre")


PIVOT = CommandSpec(
    "pivot", ("piv",), "edit",
    "Turn atoms as one rigid body about their centre, such as a placed ligand; rotate turns "
    "about a bond instead.", "pivot <atoms>, <x|y|z or ax ay az>, <degrees>", "pivot ligand, y, 30",
    (ArgSpec("atoms", "atoms", "pick atoms or type a selection, such as sele or ligand"),
     ArgSpec("axis", "text", "type x, y or z, or a direction such as 0 0 1"),
     ArgSpec("angle", "number", "type the angle in degrees")), _pivot)
