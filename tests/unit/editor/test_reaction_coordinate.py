import pytest

from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import scene_state
from qchem_workbench.editor.vocabulary import default_registry

HCN = """3
HCN
C  0.000 0.000 0.000
N  1.156 0.000 0.000
H -1.065 0.000 0.000
"""


@pytest.fixture
def s() -> Session:
    return Session(default_registry(), scene_state([read_xyz(HCN, name="HCN")]))


@pytest.fixture
def ethanol_session(ethanol) -> Session:
    return Session(default_registry(), scene_state([ethanol]))


def test_two_atoms_mark_a_distance_and_report_its_length(s):
    assert s.run("rc 1, 3").message == "reaction coordinate: distance 1-3, 1.0650 Å"
    assert s.state.reaction_coordinate == (0, 2)


def test_three_atoms_mark_an_angle_in_the_order_typed(s):
    assert s.run("rc 3, 1, 2").message == "reaction coordinate: angle 3-1-2, 180.00°"
    assert s.state.reaction_coordinate == (2, 0, 1)


def test_four_atoms_mark_a_dihedral(ethanol_session):
    out = ethanol_session.run("rc 4, 1, 2, 3")
    assert out.message == "reaction coordinate: dihedral 4-1-2-3, 0.00°"


def test_an_atom_named_twice_is_refused(s):
    assert s.run("rc 1, 1").error == "a reaction coordinate names each atom once"
    assert s.state.reaction_coordinate is None


def test_marking_changes_neither_the_structure_nor_the_log_nor_the_undo_steps(s):
    before = s.state.entries
    s.run("rc 1, 3")
    assert (s.state.entries is before, s.log, s.can_undo, s.revision) == (True, [], False, 1)


def test_moving_a_marked_atom_or_adding_an_atom_keeps_the_mark(s):
    s.run("rc 1, 3")
    s.run("distance 1, 3, 1.5")
    s.run("add H, 2")
    assert s.state.reaction_coordinate == (0, 2)


def test_deleting_an_atom_clears_the_mark(s):
    s.run("rc 1, 3")
    s.run("remove 2")
    assert s.state.reaction_coordinate is None


def test_undoing_the_deletion_brings_the_mark_back(s):
    s.run("rc 1, 3")
    s.run("remove 3")
    s.run("undo")
    assert s.state.reaction_coordinate == (0, 2)


def test_switching_to_another_structure_of_the_scene_clears_the_mark(s):
    s.run("scene duplicate")
    s.run("rc 1, 3")
    s.run("scene switch, 1")
    assert s.state.reaction_coordinate is None


def test_rcclear_removes_the_mark(s):
    s.run("rc 1, 2, 3")
    assert s.run("rcclear").message == "reaction coordinate cleared"
    assert s.state.reaction_coordinate is None
