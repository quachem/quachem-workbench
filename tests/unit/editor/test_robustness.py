"""Limits, refusals and fixes found in review: placement of new atoms, hostile input, control
characters, non-finite numbers, large structures, and the small behaviours around them."""

import math
import time

import pytest

from qchem_workbench.editor.errors import EditError, GeometryError, ReplayError, SelectionError
from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.geometry import (
    measure_dihedral,
    rotate_about_bond,
    set_distance,
    translate_atoms,
)
from qchem_workbench.editor.log import format_log, replay_log
from qchem_workbench.editor.selection import evaluate_selection
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Bond, Structure, perceive_bonds
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


def session(structure=None) -> Session:
    return Session(REGISTRY, scene_state([structure] if structure else []))


def select(structure, text):
    return [i + 1 for i in evaluate_selection(text, structure)]


# New atoms


def test_a_fourth_carbon_on_a_chain_gives_a_1_2_3_4_dihedral_of_180_degrees():
    s = session()
    for line in ("add C", "add C, 1", "add C, 2", "add C, 3"):
        s.run(line)
    assert f"{abs(measure_dihedral(active_structure(s.state), 0, 1, 2, 3)):.2f}" == "180.00"


def test_no_two_atoms_of_a_six_carbon_chain_are_closer_than_2_4_angstrom_unless_bonded():
    s = session()
    s.run("add C")
    for i in range(1, 6):
        s.run(f"add C, {i}")
    atoms = active_structure(s.state)
    closest = min(math.dist(atoms.coordinates[i], atoms.coordinates[j])
                  for i in range(6) for j in range(i + 2, 6))
    assert closest >= 2.4


def test_add_takes_a_point_written_with_spaces_only(water):
    s = session(water)
    s.run("add Cl 1.5 0 0")
    assert (active_structure(s.state).coordinates[3], len(active_structure(s.state).bonds)) == (
        (1.5, 0.0, 0.0), 2)


# Hostile input


@pytest.mark.parametrize("text", ["(" * 400 + "1" + ")" * 400, "not " * 1200 + "1"])
def test_a_selection_nested_more_than_64_levels_is_refused(ethanol, text):
    with pytest.raises(SelectionError, match="more than 64 levels deep"):
        select(ethanol, text)


def test_a_chain_of_2000_or_operators_is_evaluated_without_recursion(ethanol):
    assert select(ethanol, " or ".join(["1"] * 2000)) == [1]


def test_an_index_of_5000_digits_is_a_selection_error_not_a_value_error(ethanol):
    with pytest.raises(SelectionError, match="is not a range of atom indices"):
        select(ethanol, "index " + "1" * 5000)


def test_an_element_list_with_a_dangling_plus_names_the_list(ethanol):
    with pytest.raises(SelectionError) as caught:
        select(ethanol, "elem C+")
    assert str(caught.value) == ('"C+" is not an element list such as C+O: a symbol is missing '
                                 'next to a "+"')


def test_bymolecule_of_all_atoms_names_every_atom_once(ethanol):
    assert select(ethanol, "bm. all") == [1, 2, 3, 4, 5, 6, 7, 8, 9]


def test_a_command_line_of_4101_characters_is_refused(water):
    assert session(water).run("x" * 4101).error == (
        "a command line can be at most 4096 characters, but this one has 4101")


def test_a_line_break_inside_a_command_is_refused_so_the_log_keeps_one_line_per_command(water):
    s = session(water)
    outcome = s.run("move all\nand not 1, 0 0 1")
    assert outcome.error == "a command line cannot contain the control character U+000A"
    assert s.log == []


def test_an_actor_label_with_a_line_break_is_refused(water):
    outcome = session(water).run("charge 2", actor="a\nb")
    assert outcome.error == "an actor label cannot contain the control character U+000A"


# Numbers the editor will not hold


@pytest.mark.parametrize("value", [float("inf"), float("nan"), 1e7])
def test_a_coordinate_that_is_not_finite_or_beyond_1e6_angstrom_is_refused(value):
    with pytest.raises(EditError, match="every coordinate must be a finite number no larger"):
        Structure(elements=("H",), coordinates=((value, 0, 0),))


def test_moving_all_atoms_by_1e308_is_refused_with_the_limit(water):
    assert session(water).run("move all, 1e308 0 0").error == (
        "a displacement can be at most 10000 Å along each axis")


@pytest.mark.parametrize("by", [(1e308, 0, 0), (0, float("inf"), 0), (0, 0, float("nan"))])
def test_a_displacement_beyond_10000_angstrom_or_not_finite_is_refused(water, by):
    with pytest.raises(GeometryError, match="a displacement can be at most 10000 Å along each"):
        translate_atoms(water, [0], by)


def test_a_distance_above_10000_angstrom_is_refused(water):
    with pytest.raises(GeometryError, match="a distance can be at most 10000 Å"):
        set_distance(water, 0, 1, 1e5)


# Large structures


def test_a_structure_of_20001_atoms_is_refused_with_the_limit():
    with pytest.raises(EditError, match="the editor holds at most 20000 atoms, but this "
                                        "structure has 20001"):
        Structure(elements=("H",) * 20001, coordinates=((0, 0, 0),) * 20001)


def test_an_xyz_file_of_20001_atoms_is_refused_before_bonds_are_perceived():
    with pytest.raises(EditError, match="at most 20000 atoms"):
        read_xyz("\n".join(["H 0 0 0"] * 20001))


def test_perceiving_the_bonds_of_3000_atoms_in_a_chain_takes_under_0_3_seconds():
    elements, coordinates = ("C",) * 3000, [(i * 1.5, 0.0, 0.0) for i in range(3000)]
    started = time.perf_counter()
    bonds = perceive_bonds(elements, coordinates)
    assert time.perf_counter() - started < 0.3
    assert (len(bonds), bonds[0], bonds[-1]) == (2999, Bond(0, 1), Bond(2998, 2999))


def test_a_structures_adjacency_is_built_once(water):
    assert water.adjacency == ((1, 2), (0,), (0,))
    assert water.adjacency is water.adjacency


# Geometry of atoms that are not bonded


def test_a_distance_between_unbonded_atoms_of_one_molecule_says_they_are_not_bonded(water):
    with pytest.raises(GeometryError) as caught:
        set_distance(water, 1, 2, 2.0)
    assert str(caught.value) == (
        "atoms 2 and 3 are not bonded to each other but are in the same molecule, so one side "
        "cannot move alone to change the distance")


def test_rotating_about_two_atoms_that_are_not_bonded_is_refused(water):
    with pytest.raises(GeometryError, match="atoms 2 and 3 are not bonded, so there is no bond"):
        rotate_about_bond(water, 1, 2, 30)


def test_a_dihedral_of_a_structure_scaled_to_1e_7_is_still_measured(chain):
    tiny = Structure(elements=chain.elements,
                     coordinates=tuple((x * 1e-7, y * 1e-7, z * 1e-7)
                                       for x, y, z in chain.coordinates), bonds=chain.bonds)
    moved = translate_atoms(tiny, [3], (0, -1e-7, 1e-7))
    assert measure_dihedral(moved, 0, 1, 2, 3) == pytest.approx(90, abs=1e-6)


def test_atoms_in_a_line_to_within_1e_11_are_refused_as_a_straight_line(chain):
    nearly = translate_atoms(chain, [0], (-1, -1, 1e-11))
    with pytest.raises(GeometryError, match="straight line"):
        measure_dihedral(nearly, 0, 1, 2, 3)


# Undo, no-op edits, usage messages and replay


def test_a_session_keeps_1000_undo_steps_and_drops_the_oldest(water):
    s = session(water)
    for _ in range(1005):
        assert s.run("move 1, 0 0 0.001").ok
    undone = 0
    while s.run("undo").ok:
        undone += 1
    assert (undone, len([e for e in s.log if e.line.startswith("move")])) == (1000, 1005)


def test_an_edit_that_changes_nothing_is_reported_and_creates_no_undo_step(water):
    s = session(water)
    outcome = s.run("bond 1, 2")
    assert (outcome.ok, outcome.message, s.log, s.can_undo, s.revision) == (
        True, "no change", [], False, 0)


def test_a_usage_error_counts_only_the_required_arguments(water):
    s = session(water)
    assert s.run("unbond 1 2 3").error == "unbond takes 2 arguments; usage: unbond <atom>, <atom>"
    assert s.run("bond 1 2 3 4").error == (
        "bond takes 2 to 3 arguments; usage: bond <atom>, <atom>[, <order>]")
    assert s.run("tool draw extra").error == "tool takes 1 argument; usage: tool <select|draw>"
    assert s.run("keys 1").error == "keys takes no arguments; usage: keys"


def test_a_log_whose_final_structure_differs_from_the_recorded_end_is_reported(water):
    text = f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3\n# end sha256:{'0' * 64}\n"
    with pytest.raises(ReplayError, match="the log ends at sha256:0000") as caught:
        replay_log(session(water), text)
    assert caught.value.ran == 1


def test_a_log_whose_final_structure_matches_the_recorded_end_replays(water):
    s = session(water)
    s.run("delete 3")
    assert replay_log(session(water), format_log(s.initial, s.log)) == 1


# Memory and work bounds (final review of Plan 5a)

def _grid(n: int) -> Structure:
    elements = ("C",) * n
    coordinates = tuple(((i % 30) * 1.5, ((i // 30) % 30) * 1.5, (i // 900) * 1.5)
                        for i in range(n))
    return Structure(elements=elements, coordinates=coordinates,
                     bonds=perceive_bonds(elements, coordinates))


def test_a_charge_or_element_edit_shares_the_coordinates_and_bonds_of_its_parent(water):
    charged = water.derive(charge=1)
    nitrogen = water.derive(elements=("N", "H", "H"))
    assert (charged.coordinates is water.coordinates, charged.bonds is water.bonds) == (True, True)
    assert (nitrogen.coordinates is water.coordinates, nitrogen.bonds is water.bonds) == (
        True, True)


def test_moving_one_atom_shares_the_rows_of_the_atoms_that_did_not_move(water):
    s = session(water)
    assert s.run("move 1, 0 0 0.5").ok
    moved = active_structure(s.state)
    assert [moved.coordinates[i] is water.coordinates[i] for i in range(3)] == [False, True, True]
    assert moved.coordinates[0] == (0.0, 0.0, 0.6173)
    assert moved.bonds is water.bonds


def test_twenty_element_edits_of_a_2000_atom_structure_hold_less_than_1_mb():
    import tracemalloc

    s = session(_grid(2000))
    tracemalloc.start()
    before = tracemalloc.get_traced_memory()[0]
    for i in range(20):
        assert s.run(("element N, 1", "element C, 1")[i % 2]).ok
    grown = tracemalloc.get_traced_memory()[0] - before
    tracemalloc.stop()
    assert (s.undo_steps, grown < 1_000_000) == (20, True)


def test_the_undo_history_is_bounded_by_2_000_000_atom_steps():
    from qchem_workbench.editor import session as session_module

    assert session_module.MAX_UNDO_ATOM_STEPS == 2_000_000


def test_undo_steps_beyond_the_atom_step_budget_drop_the_oldest(water, monkeypatch):
    from qchem_workbench.editor import session as session_module

    monkeypatch.setattr(session_module, "MAX_UNDO_ATOM_STEPS", 30)  # 10 steps of water
    s = session(water)
    for i in range(15):
        assert s.run(f"charge {i + 1}").ok
    undone = []
    while (outcome := s.run("undo")).ok:
        undone.append(outcome.message)
    assert (len(undone), undone[0], undone[-1]) == (10, "undid: charge 15", "undid: charge 6")


def test_an_edit_that_would_take_the_command_log_past_its_size_is_refused(water, monkeypatch):
    from qchem_workbench.editor import session as session_module

    monkeypatch.setattr(session_module, "MAX_LOG_BYTES", 20)
    s = session(water)
    assert s.run("charge 2").ok and s.run("charge 0").ok  # 16 bytes of command lines
    outcome = s.run("charge 1")
    assert (outcome.ok, active_structure(s.state).charge, len(s.log)) == (False, 0, 2)
    assert outcome.error.startswith("this session's command log holds 0 MiB of command lines")


def test_the_command_log_holds_at_most_8_mib_of_command_lines():
    from qchem_workbench.editor import session as session_module

    assert session_module.MAX_LOG_BYTES == 8 * 1024 * 1024


def test_a_log_that_would_act_on_more_atoms_than_one_replay_runs_is_refused_before_it_starts(
        water, monkeypatch):
    from qchem_workbench.editor import log as log_module

    assert log_module.MAX_REPLAY_ATOM_LINES == 10_000_000
    monkeypatch.setattr(log_module, "MAX_REPLAY_ATOM_LINES", 5)
    s = session(water)
    with pytest.raises(ReplayError, match=r"this log has 2 lines for a scene of 3 atoms, "
                                          r"more than one replay runs \(5 atom-lines\)") as error:
        replay_log(s, "charge 2\ncharge 0\n")
    assert (error.value.ran, s.log) == (0, [])


def test_a_replay_stops_between_lines_when_its_session_is_closed(water):
    from qchem_workbench.editor.sessions import EditorSessions

    sessions = EditorSessions()
    handle = sessions.create([water])
    run = handle.session.run

    def run_then_close(*args, **kwargs):
        outcome = run(*args, **kwargs)
        sessions.close(handle.session_id)  # as a DELETE does while the replay runs
        return outcome

    handle.session.run = run_then_close
    with pytest.raises(ReplayError, match="the replay stopped before line 2: the editor "
                                          "session was closed") as error:
        replay_log(handle.session, "charge 2\ncharge 0\ncharge 4\n",
                   stop_reason=lambda: "the editor session was closed"
                   if handle.closed.is_set() else None)
    assert error.value.ran == 1


def test_a_replayed_clean_counts_3600_atom_lines_for_each_atom_so_9_cleans_of_500_atoms_fit(water):
    from qchem_workbench.editor import log as log_module

    atoms = 498
    waters = Structure(
        elements=("O", "H", "H") * 166,
        coordinates=tuple(p for k in range(166)
                          for p in ((4.0 * (k % 20), 4.0 * (k // 20), 0.0),
                                    (4.0 * (k % 20) + 0.96, 4.0 * (k // 20), 0.0),
                                    (4.0 * (k % 20) - 0.25, 4.0 * (k // 20) + 0.93, 0.0))),
        bonds=tuple(b for k in range(166)
                    for b in (Bond(3 * k, 3 * k + 1), Bond(3 * k, 3 * k + 2))))
    assert 498 * 3600 * 5 < log_module.MAX_REPLAY_ATOM_LINES < 498 * 3600 * 6
    five = "# qcw editor log 1\n" + "clean\n" * 5
    six = "# qcw editor log 1\n" + "clean\n" * 6
    assert replay_log(session(waters), five) == 5
    with pytest.raises(ReplayError, match=r"this log has 6 lines for a scene of 498 atoms, more "
                                          r"than one replay runs \(10,000,000 atom-lines\); "
                                          r"clean-up, hydrogen, symmetry and check lines count "
                                          r"3,600 times as much"):
        replay_log(session(waters), six)
    assert atoms == len(waters.elements)
