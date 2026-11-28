import pytest

from qchem_workbench.editor.geometry import measure_distance
from qchem_workbench.editor.parsing import parse_line, split_arguments
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()


def session(structure) -> Session:
    return Session(REGISTRY, scene_state([structure]))


@pytest.mark.parametrize("line, name", [("ro 2, 3, 120", "rotate"),
                                        ("set_dihedral 1, 2, 3, 4, 180", "dihedral"),
                                        ("torsion 1, 2, 3, 4", "dihedral")])
def test_the_names_researchers_know_are_aliases(line, name):
    assert parse_line(REGISTRY, line).spec.name == name


def test_a_vector_takes_three_numbers():
    assert split_arguments(REGISTRY.get("move"), "3 0 0 0.5") == ["3", "0 0 0.5"]


def test_distance_without_a_length_measures_and_changes_nothing(water):
    s = session(water)
    outcome = s.run("distance 1, 2")
    assert (outcome.kind, outcome.message, s.log) == ("info", "distance 1-2: 0.9578 Å", [])


def test_distance_with_a_length_sets_it(water):
    s = session(water)
    s.run("dist 1 2 1.1")
    assert measure_distance(active_structure(s.state), 0, 1) == pytest.approx(1.1, abs=1e-12)


def test_a_negative_length_is_refused(water):
    assert session(water).run("distance 1, 2, -1").error == "a distance must be greater than 0 Å"


def test_angle_measures_at_the_middle_atom(water):
    assert session(water).run("angle 2, 1, 3").message == "angle 2-1-3: 104.48°"


def test_dihedral_sets_the_chain_to_anti(chain):
    s = session(chain)
    assert s.run("dihedral 1, 2, 3, 4, 180").message == "dihedral 1-2-3-4 set to 180.00°"
    assert s.run("torsion 1, 2, 3, 4").message == "dihedral 1-2-3-4: 180.00°"


def test_rotate_turns_the_smaller_side_about_the_bond(chain, rounded):
    s = session(chain)
    s.run("rotate 2, 3, 180")
    assert rounded(active_structure(s.state).coordinates) == [[0, -1, 0], [0, 0, 0], [1.5, 0, 0],
                                                              [1.5, 1, 0], [1.5, 2, 0]]


def test_move_displaces_atoms(water):
    s = session(water)
    s.run("move 1, 0 0 1")
    assert active_structure(s.state).coordinates[0] == (0.0, 0.0, 1.1173)


def test_a_displacement_that_is_not_a_finite_number_is_refused(water):
    assert session(water).run("move 1, 0 0 nan").error == (
        'displacement must be a number, not "nan"')


def test_an_atom_argument_that_names_two_atoms_is_refused(water):
    assert session(water).run("distance hydrogens, 1").error == (
        'first atom must be one atom, but "hydrogens" names 2')


def test_help_distance_shows_the_syntax_aliases_and_an_example(water):
    assert session(water).run("help distance").message == (
        "distance: Measure the distance between two atoms, or set it by moving the smaller "
        "side.\nusage: distance <atom>, <atom>[, <length in Å>]\naliases: dist\n"
        "example: distance 1, 2, 1.09")


def test_rotate_prints_how_many_atoms_turned_by_how_much_about_which_bond(ethanol):
    # About the C-C bond the smaller side is the methyl group: its three hydrogens turn, and the
    # carbon on the axis stays.
    assert session(ethanol).run("rotate 1, 2, 60").message == (
        "rotated 3 atoms by 60.00° about the bond 1-2")


def test_move_prints_how_many_atoms_moved_and_how_far(ethanol):
    assert session(ethanol).run("move index 4-6, 0 0.72 0.96").message == "moved 3 atoms by 1.200 Å"


def test_move_of_one_atom_says_atom(water):
    assert session(water).run("move 1, 0 0 0.5").message == "moved 1 atom by 0.500 Å"
