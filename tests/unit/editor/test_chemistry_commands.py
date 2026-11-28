import pytest

from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry


@pytest.fixture
def s(water) -> Session:
    return Session(default_registry(), scene_state([water]))


def test_clean_replaces_the_structure_and_keeps_its_name_and_parent(s, water):
    assert s.run("clean").message == "MMFF94: converged"
    cleaned = active_structure(s.state)
    assert (cleaned.name, cleaned.parent_hash) == ("water", water.content_hash)
    assert cleaned.coordinates != water.coordinates


def test_clean_can_be_undone_to_the_identical_structure(s, water):
    s.run("clean")
    s.run("undo")
    assert active_structure(s.state) is water


def test_pointgroup_reports_the_group_symmetry_number_and_tolerance_and_changes_nothing(s):
    outcome = s.run("pg")
    assert (outcome.kind, outcome.message, s.log) == (
        "info", "point group C2v (symmetry number 2, tolerance 0.01 bohr; atoms are within "
                "0.0000 Å of exact symmetry)", [])


def test_validate_with_no_problems_says_so(s):
    assert s.run("check").message == "no problems found"


def test_validate_names_an_over_bonded_atom(s):
    s.run("add H, 1")
    s.run("add H, 1")
    assert s.run("validate").message == "atom 1 (O) has a valence of 4, more than O allows"


def test_addh_fills_a_bare_oxygen_with_two_hydrogens(s):
    s.run("delete hydrogens")
    assert s.run("addh").message == "2 hydrogens added"
    assert active_structure(s.state).elements == ("O", "H", "H")


def test_symmetrize_names_the_group_and_the_largest_move(s):
    s.run("move 3, 0 0.004 0")  # takes the water off its C2 axis by 0.004 Å
    assert s.run("symmetrize C2v").message == (
        "symmetrized to C2v at a tolerance of 0.01 bohr; atoms moved by at most 0.0015 Å")


def test_symmetrize_of_an_already_exact_structure_reports_no_change(s):
    assert s.run("symmetrize C2v").message == "no change"


def test_replicate_adds_the_images_of_the_selected_atoms(s):
    s.run("delete 3")
    assert s.run("replicate C2v, 2").message == "1 atom added"
    assert active_structure(s.state).elements == ("O", "H", "H")


def test_a_chemistry_command_that_cannot_run_changes_nothing_and_says_why(s):
    s.run("scene new")
    before = s.state
    outcome = s.run("clean")
    assert (outcome.ok, outcome.error, s.state is before) == (
        False, "there are no atoms to clean", True)


def test_pointgroup_of_a_structure_without_symmetry_says_so_and_suggests_a_larger_tolerance(
        ethanol):
    s = Session(default_registry(), scene_state([ethanol]))
    s.run("move 4, 0 0 0.5")  # takes the hydrogen off ethanol's mirror plane
    assert s.run("pointgroup").message == (
        "point group C1 (symmetry number 1): no symmetry operation other than the identity "
        "within 0.01 bohr; try a larger tolerance, for example pointgroup 0.05")


def test_symmetrize_without_a_group_suggests_a_higher_one(s):
    s.run("distance 1, 2, 1.1")  # stretches one O-H bond: water keeps only its mirror plane
    before = active_structure(s.state)
    assert s.run("symmetrize").message == (
        "already Cs; name a higher group to try, for example symmetrize C2v")
    assert active_structure(s.state) is before


def test_symmetrize_without_a_group_applies_a_sub_micrometre_move_and_names_its_size():
    s = Session(default_registry(), scene_state([read_xyz(
        "3\nwater\nO 0.000000 0.000000 0.117300\nH 0.000000 0.757200 -0.469200\n"
        "H 0.000000 -0.757201 -0.469200\n", "water")]))
    assert s.run("symmetrize").message == (
        "symmetrized to C2v at a tolerance of 0.01 bohr; atoms moved by at most 3.7e-07 Å; name "
        "a higher group to try, for example symmetrize D2h")
    assert [entry.line for entry in s.log] == ["symmetrize"]


def test_symmetrize_without_a_group_that_moves_atoms_names_the_move_and_a_higher_group(ethanol):
    s = Session(default_registry(), scene_state([ethanol]))
    s.run("move 4, 0 0 0.003")  # takes a hydrogen just off ethanol's mirror plane
    assert s.run("symmetrize").message == (
        "symmetrized to Cs at a tolerance of 0.01 bohr; atoms moved by at most 0.0025 Å; name a "
        "higher group to try, for example symmetrize C2v")


@pytest.mark.parametrize("group, higher", [("C1", "Cs"), ("Cs", "C2v"), ("Ci", "C2h"),
                                           ("C2", "C2v"), ("C3v", "D3h"), ("D3d", "D6h"),
                                           ("S4", "D2d"), ("Td", "Oh"), ("Coov", "Dooh"),
                                           ("Oh", None), ("D6h", None), ("Ih", None)])
def test_each_group_names_a_higher_group_that_contains_it(group, higher):
    from qchem_workbench.editor.builtin.chemistry import higher_group

    assert higher_group(group) == higher
