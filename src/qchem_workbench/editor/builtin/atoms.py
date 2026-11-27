"""add, element, bond, unbond and charge."""

from ..commands import ArgSpec, AtomAnchor, CommandSpec, RunResult
from ..edits import add_atom, bonded_position, remove_bond, set_bond, set_element
from ..errors import CommandError
from ..state import active_structure, with_structure
from ..structure import BOND_ORDERS

_ORDER_PROMPT = "type 1, 1.5, 2 or 3, or press Enter for 1"


def bond_order(value) -> float:
    order = 1.0 if value is None else float(value)
    if order not in BOND_ORDERS:
        raise CommandError(f"a bond order must be one of 1, 1.5, 2, 3, not {order:g}")
    return order


def _add(state, values):
    element, where, order = values
    s = active_structure(state)
    if isinstance(where, AtomAnchor):
        position = bonded_position(s, where.atom, element)
        structure = add_atom(s, element, position, (where.atom, bond_order(order)))
    else:
        if order is not None:
            raise CommandError("a bond order needs an atom to bond to")
        structure = add_atom(s, element, where.point if where else (0.0, 0.0, 0.0))
    index = len(structure.elements) - 1
    return RunResult(with_structure(state, structure, (index,)),
                     f"added {element} as atom {index + 1}")


def _element(state, values):
    element, atoms = values
    return RunResult(with_structure(state, set_element(active_structure(state), atoms, element)))


def _bond(state, values):
    a, b, order = values
    return RunResult(with_structure(state, set_bond(active_structure(state), a, b,
                                                    bond_order(order))))


def _unbond(state, values):
    a, b = values
    return RunResult(with_structure(state, remove_bond(active_structure(state), a, b)))


def _charge(state, values):
    [charge] = values
    return RunResult(with_structure(state, active_structure(state).derive(charge=charge)))


_FIRST = ArgSpec("first atom", "atom", "pick the first atom or type its index")
_SECOND = ArgSpec("second atom", "atom", "pick the second atom or type its index")

ADD = CommandSpec(
    "add", ("ad",), "edit", "Add an atom, bonded to an existing atom or at a point.",
    "add <element>[, <atom> or <x y z>][, <bond order>]", "add C, 3, 2",
    (ArgSpec("element", "element", "type an element symbol"),
     ArgSpec("where", "anchor", "pick the atom to bond to, type its index, or type x y z",
             optional=True),
     ArgSpec("bond order", "number", _ORDER_PROMPT, optional=True)), _add)

ELEMENT = CommandSpec(
    "element", ("el",), "edit", "Change the element of atoms.", "element <element>[, <atoms>]",
    "element N, index 3",
    (ArgSpec("element", "element", "type an element symbol"),
     ArgSpec("atoms", "atoms", "pick atoms or type a selection", selection_default=True)),
    _element)

BOND = CommandSpec(
    "bond", ("bo",), "edit", "Add a bond, or change a bond's order.",
    "bond <atom>, <atom>[, <order>]", "bond 1, 2, 2",
    (_FIRST, _SECOND, ArgSpec("order", "number", _ORDER_PROMPT, optional=True)), _bond)

UNBOND = CommandSpec(
    "unbond", ("ub", "~bond"), "edit", "Remove a bond.", "unbond <atom>, <atom>", "unbond 1, 2",
    (_FIRST, _SECOND), _unbond)

CHARGE = CommandSpec(
    "charge", ("chg",), "edit", "Set the structure's total charge.", "charge <integer>",
    "charge 1", (ArgSpec("charge", "integer", "type the total charge, for example -1"),), _charge)
