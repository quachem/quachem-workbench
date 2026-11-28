import pytest

from qchem_workbench.editor.errors import ReplayError
from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.log import format_log, parse_log, replay_log
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


def session(structure) -> Session:
    return Session(REGISTRY, scene_state([structure]))


def test_a_log_names_its_starting_structure_one_command_per_line_and_how_each_was_made(water):
    s = session(water)
    s.run("delete 3", "mouse", route="interface")
    s.run("delete 2", "script", route="cli", actor="agent-1")
    assert format_log(s.initial, s.log) == (
        f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3  # mouse interface\n"
        "delete 2  # script cli actor agent-1\n"
        "# end sha256:d2727ecf97c3fb8a5d55c9d89454d01160fcb796f2b5190521a6fef887c25040\n")


def test_a_parsed_log_keeps_the_start_and_each_line_without_its_comment():
    parsed = parse_log(f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3  # typed\n\n")
    assert (parsed.start_hash, [line.line for line in parsed.lines]) == (WATER_HASH, ["delete 3"])


def test_a_log_refuses_to_replay_onto_a_different_structure(chain):
    text = f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3\n"
    with pytest.raises(ReplayError, match="the log starts from sha256:cc6cb0c4"):
        replay_log(session(chain), text)


def test_replay_stops_at_the_first_failing_line_and_names_it(water):
    with pytest.raises(ReplayError) as caught:
        replay_log(session(water), "delete 3\ndelete 3\n")
    assert (str(caught.value), caught.value.ran) == (
        'line 2, "delete 3": there is no atom 3; the structure has 2 atoms', 1)


def test_replayed_lines_stay_in_the_session_and_undo_takes_them_back(water):
    s = session(water)
    assert replay_log(s, "delete 3\ndelete 2\n") == 2
    s.run("undo")
    s.run("undo")
    assert active_structure(s.state) is water


# Water read from an XYZ file written with 6 decimals, one hydrogen 1e-6 Å off the mirror plane.
# 0.1.0's symmetrize moved it onto exact C2v symmetry (a move of 3.7e-7 Å, which the 9-decimal
# content hash records) and logged the line with the result hash below.
WATER_6_DECIMALS = """3
water
O 0.000000 0.000000 0.117300
H 0.000000 0.757200 -0.469200
H 0.000000 -0.757201 -0.469200
"""
LOG_FROM_0_1_0 = """# qcw editor log 1
# start sha256:277f5b1ccfd962a1cb415c5d182f50e5f0414d16ac28ddcee2daed1175df7a50
symmetrize  # typed result sha256:f0b65f8d06107a4fb80de100d821a54304704733ca54ee95ef842241ba92dfdc
# end sha256:f0b65f8d06107a4fb80de100d821a54304704733ca54ee95ef842241ba92dfdc
"""


def test_a_0_1_0_log_that_symmetrizes_6_decimal_water_replays_to_its_recorded_hash():
    s = session(read_xyz(WATER_6_DECIMALS, "water"))
    assert replay_log(s, LOG_FROM_0_1_0) == 1
    assert active_structure(s.state).content_hash == (
        "sha256:f0b65f8d06107a4fb80de100d821a54304704733ca54ee95ef842241ba92dfdc")
