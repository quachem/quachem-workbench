import pytest

from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import scene_state
from qchem_workbench.editor.vocabulary import default_registry


@pytest.fixture
def s(water) -> Session:
    return Session(default_registry(), scene_state([water]))


@pytest.mark.parametrize("line, name, args", [
    ("view", "fit", {"atoms": None}),
    ("zoom elem O", "fit", {"atoms": [0]}),
    ("center 2", "center", {"atoms": [1]}),
    ("turn y, 90", "turn", {"axis": "y", "degrees": 90.0}),
    ("style stick", "style", {"style": "stick"}),
    ("color cyan, hydrogens", "colour", {"atoms": [1, 2], "colour": "#4de1ff"}),
    ("colour element, all", "colour", {"atoms": [0, 1, 2], "colour": None}),
    ("color #12ab34, 1", "colour", {"atoms": [0], "colour": "#12ab34"}),
    ("show labels", "shown", {"what": "labels", "shown": True}),
    ("hide hydrogens", "shown", {"what": "hydrogens", "shown": False}),
])
def test_a_display_command_answers_with_the_action_the_viewer_carries_out(s, line, name, args):
    outcome = s.run(line)
    assert (outcome.ok, outcome.kind, outcome.action.name, outcome.action.args) == (
        True, "interface", name, args)


def test_display_commands_change_neither_the_structure_nor_the_log(s):
    before = s.state
    s.run("style sphere")
    assert (s.state is before, s.log) == (True, [])


def test_an_unknown_colour_is_refused_with_the_choices(s):
    assert s.run("color mauve, 1").error.startswith("mauve is not a colour; use a name (red, ")


def test_zoom_without_atoms_uses_the_selection(s):
    s.run("select hydrogens")
    assert s.run("zoom").action.args == {"atoms": [1, 2]}


@pytest.mark.parametrize(("line", "name", "args"), [
    ("show sticks, index 1", "represent",
     {"representation": "sticks", "atoms": [0], "shown": True}),
    ("hide cartoon", "represent", {"representation": "cartoon", "atoms": None, "shown": False}),
    ("show cell", "shown", {"what": "cell", "shown": True}),
    ("color bychain, all", "colour", {"atoms": [0, 1, 2], "colour": None, "scheme": "chain"}),
    ("color bfactor, index 1", "colour", {"atoms": [0], "colour": None, "scheme": "bfactor"}),
])
def test_representations_and_colour_schemes_answer_with_their_actions(water, line, name, args):
    from qchem_workbench.editor.session import Session
    from qchem_workbench.editor.state import scene_state
    from qchem_workbench.editor.vocabulary import default_registry

    out = Session(default_registry(), scene_state([water])).run(line)
    assert (out.ok, out.action.name, out.action.args) == (True, name, args)
