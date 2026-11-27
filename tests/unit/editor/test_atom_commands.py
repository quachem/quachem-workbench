import pytest

from qchem_workbench.editor.errors import CommandError
from qchem_workbench.editor.geometry import measure_angle
from qchem_workbench.editor.parsing import parse_line, split_arguments
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Bond
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()


def session(structure=None) -> Session:
    return Session(REGISTRY, scene_state([structure] if structure else []))


def structure(s: Session):
    return active_structure(s.state)


def test_tilde_bond_is_an_alias_of_unbond():
    assert parse_line(REGISTRY, "~bond 1, 2").spec.name == "unbond"


@pytest.mark.parametrize("rest", ["1, 2, 2", "1 2 2"])
def test_commas_or_spaces_separate_arguments(rest):
    assert split_arguments(REGISTRY.get("bond"), rest) == ["1", "2", "2"]


def test_too_many_arguments_are_refused_with_the_usage():
    with pytest.raises(CommandError, match="usage: unbond <atom>, <atom>"):
        parse_line(REGISTRY, "unbond 1 2 3")


def test_add_c_to_an_empty_structure_puts_it_at_the_origin():
    s = session()
    s.run("add C")
    assert structure(s).coordinates == ((0.0, 0.0, 0.0),)


def test_add_h_bonded_to_a_lone_carbon_puts_it_1_07_angstrom_along_x(rounded):
    s = session()
    s.run("add C")
    s.run("add H, 1")
    assert rounded(structure(s).coordinates) == [[0, 0, 0], [1.07, 0, 0]]
    assert structure(s).bonds == (Bond(0, 1, 1.0),)


def test_a_third_carbon_on_a_chain_makes_the_tetrahedral_angle():
    s = session()
    for line in ("add C", "add C, 1", "add C, 2"):
        s.run(line)
    assert measure_angle(structure(s), 0, 1, 2) == pytest.approx(109.4712206, abs=1e-6)


def test_add_with_a_point_places_a_free_atom_there(water):
    s = session(water)
    s.run("add Cl, 3 0 0")
    assert (structure(s).coordinates[3], len(structure(s).bonds)) == ((3.0, 0.0, 0.0), 2)


def test_add_selects_the_new_atom(water):
    s = session(water)
    s.run("add H, 1")
    assert s.state.selection == (3,)


def test_element_changes_the_element_of_the_named_atoms(water):
    s = session(water)
    s.run("element S, 1")
    assert structure(s).elements == ("S", "H", "H")


def test_bond_with_an_order_changes_an_existing_bonds_order(water):
    s = session(water)
    s.run("bond 1, 2, 2")
    assert structure(s).bonds == (Bond(0, 1, 2.0), Bond(0, 2, 1.0))


def test_a_bond_order_of_4_is_refused(water):
    assert session(water).run("bond 1, 2, 4").error == (
        "a bond order must be one of 1, 1.5, 2, 3, not 4")


def test_unbond_removes_a_bond(water):
    s = session(water)
    s.run("unbond 1, 3")
    assert structure(s).bonds == (Bond(0, 1, 1.0),)


def test_unbond_of_atoms_that_are_not_bonded_is_refused(water):
    assert session(water).run("unbond 2, 3").error == "atoms 2 and 3 are not bonded"


def test_charge_sets_the_total_charge(water):
    s = session(water)
    s.run("charge -2")
    assert structure(s).charge == -2


def test_a_charge_that_is_not_a_whole_number_is_refused(water):
    assert session(water).run("charge 0.5").error == 'charge must be a whole number, not "0.5"'
