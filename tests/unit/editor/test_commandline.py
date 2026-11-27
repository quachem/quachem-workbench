import pytest

from qchem_workbench.editor.commandline import CommandLine, Feedback
from qchem_workbench.editor.geometry import measure_distance
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry


@pytest.fixture
def line(water) -> CommandLine:
    return CommandLine(Session(default_registry(), scene_state([water])))


def test_a_command_typed_without_arguments_prompts_for_the_first_one(line):
    assert line.submit("distance").feedback == (
        Feedback("prompt", "distance: pick the first atom or type its index"),)


def test_each_answer_moves_to_the_next_prompt_and_enter_at_an_optional_prompt_runs(line):
    line.submit("dist")
    assert line.submit("1").feedback == (
        Feedback("echo", "1"),
        Feedback("prompt", "distance: pick the second atom or type its index"))
    line.submit("2")
    assert line.prompt == "distance: type a length in Å, or press Enter to measure"
    reply = line.submit("")
    assert reply.feedback == (Feedback("echo", "distance 1, 2"),
                              Feedback("message", "distance 1-2: 0.9578 Å"))
    assert (reply.command, reply.prompt) == (None, "Command")


def test_a_wrong_answer_is_reported_and_the_same_prompt_stays(line):
    line.submit("distance")
    assert line.submit("12").feedback == (
        Feedback("error", "there is no atom 12; the structure has 3 atoms"),
        Feedback("prompt", "distance: pick the first atom or type its index"))


def test_enter_at_a_required_prompt_asks_again(line):
    line.submit("bond")
    assert line.submit("").feedback == (Feedback(
        "error", "first atom is needed; pick the first atom or type its index, or press Escape "
                 "to cancel"),)


def test_a_complete_line_runs_at_once(line):
    line.submit("distance 1, 2, 1.0")
    assert measure_distance(active_structure(line.session.state), 0, 1) == pytest.approx(1.0)


def test_a_selection_argument_with_no_answer_uses_the_current_selection(line):
    line.submit("select hydrogens")
    assert line.submit("delete").feedback == (Feedback("echo", "delete sele"),
                                              Feedback("message", "2 atoms deleted"))


def test_escape_cancels_the_command_being_collected(line):
    line.submit("angle")
    reply = line.cancel()
    assert (reply.feedback, reply.prompt) == ((Feedback("message", "angle cancelled"),), "Command")


def test_escape_with_no_command_being_collected_says_nothing(line):
    reply = line.cancel()
    assert (reply.feedback, reply.prompt, reply.command) == ((), "Command", None)


def test_enter_on_an_empty_line_repeats_the_last_command_prompting_again(line):
    line.submit("distance 1, 2")
    assert line.submit("").feedback == (
        Feedback("prompt", "distance: pick the first atom or type its index"),)


def test_the_value_prompt_of_a_distance_carries_the_motion_a_drag_previews(chain):
    line = CommandLine(Session(default_registry(), scene_state([chain])))
    line.submit("distance")
    line.submit("3")
    reply = line.submit("2")
    assert (sorted(reply.preview.atoms), reply.preview.axis, reply.preview.sign) == (
        [0, 1], (-1.0, 0.0, 0.0), 1.0)


def test_a_ring_bond_gives_no_drag_preview(ring):
    line = CommandLine(Session(default_registry(), scene_state([ring])))
    for text in ("distance", "1"):
        line.submit(text)
    reply = line.submit("2")
    assert (reply.expects.name, reply.preview) == ("length", None)


def test_a_partial_command_name_completes_to_the_commands_and_aliases_that_start_with_it(line):
    assert line.completions("di") == ["dihe", "dihedral", "dist", "distance"]


def test_a_selection_word_completes_to_selection_keywords(line):
    assert line.completions("select hyd") == ["select hydrogens", "select hydrogen"]


def test_an_element_prompt_completes_element_symbols(line):
    line.submit("element")
    assert line.completions("C") == ["Cl", "Ca", "Cr", "Co", "Cu", "Cd", "Cs", "Ce"]


def test_tool_draw_answers_with_an_action_for_the_window(line):
    reply = line.submit("tool draw")
    assert (reply.action.name, reply.action.args) == ("tool", {"tool": "draw"})
    assert reply.feedback[1].text.startswith("Draw tool: typing sets the element")


def test_bind_checks_the_chord_and_the_command_and_answers_with_an_action(line):
    reply = line.submit("bind ctrl+k, dihedral 1, 2, 3, 4")
    assert (reply.action.name, reply.action.args) == (
        "bind", {"chord": "ctrl+k", "line": "dihedral 1, 2, 3, 4"})


def test_bind_with_none_removes_a_binding(line):
    assert line.submit("bind ctrl+y, none").action.args == {"chord": "ctrl+y", "line": None}


def test_bind_with_an_unknown_command_is_refused(line):
    assert line.submit("bind f2, frobnicate").feedback[1] == Feedback(
        "error", 'unknown command "frobnicate"; type help for the list')


def test_bind_with_a_chord_that_cannot_be_read_is_refused(line):
    assert line.submit("bind ctrl k, view").feedback[1] == Feedback(
        "error", '"ctrl k" is not a key chord such as ctrl+k or f2')


def test_window_commands_are_not_logged(line):
    line.submit("tool draw")
    line.submit("keys")
    assert line.session.log == []


def test_a_window_command_from_the_command_line_route_is_refused(water):
    outcome = Session(default_registry(), scene_state([water])).run("tool draw", route="cli")
    assert outcome.error == ("tool acts on the editor window, which the command line does not "
                             "have")


@pytest.mark.parametrize(("value_source", "logged"), [("typed", "typed"), ("mouse", "mouse")])
def test_a_collected_command_is_logged_with_the_source_of_the_entry_that_completes_it(
        line, value_source, logged):
    line.submit("distance", "typed", route="interface")
    line.submit("1", "hotkey", route="interface")
    line.submit("2", "mouse", route="interface")
    line.submit("1.5", value_source, route="interface")
    [entry] = line.session.log
    assert (entry.line, entry.source, entry.route) == ("distance 1, 2, 1.5", logged, "interface")
