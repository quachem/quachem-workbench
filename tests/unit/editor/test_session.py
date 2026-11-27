import pytest

from qchem_workbench.editor.errors import CommandError
from qchem_workbench.editor.parsing import parse_line, split_arguments, strip_comment
from qchem_workbench.editor.session import LogEntry, Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Bond
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()


def session(structure=None) -> Session:
    return Session(REGISTRY, scene_state([structure] if structure else []))


@pytest.mark.parametrize("word, name", [("del 1", "delete"), ("remove 1", "delete"),
                                        ("sel 1", "select"), ("DELETE 1", "delete")])
def test_an_alias_or_any_letter_case_names_the_same_command(word, name):
    assert parse_line(REGISTRY, word).spec.name == name


def test_a_selection_that_is_the_last_argument_takes_the_rest_of_the_line():
    assert split_arguments(REGISTRY.get("delete"), "not hydrogen and elem C") == [
        "not hydrogen and elem C"]


def test_a_comment_after_a_hash_and_a_space_is_ignored():
    assert parse_line(REGISTRY, "delete 1  # mouse").texts == ("1",)


def test_a_hash_inside_a_word_is_not_a_comment():
    assert strip_comment("color #12ab34, 1  # typed") == "color #12ab34, 1"


def test_an_unknown_command_is_refused():
    with pytest.raises(CommandError, match='unknown command "frobnicate"'):
        parse_line(REGISTRY, "frobnicate 1")


def test_every_command_has_a_full_name_an_alias_a_usage_and_an_example():
    for spec in REGISTRY.all():
        assert spec.aliases, spec.name
        assert spec.usage.startswith(spec.name), spec.name
        assert spec.example.split(" ")[0] == spec.name, spec.name


def test_select_sets_the_selection_and_reports_the_count(ethanol):
    s = session(ethanol)
    outcome = s.run("select elem C")
    assert (outcome.ok, outcome.message, s.state.selection) == (True, "2 atoms selected", (0, 1))


def test_delete_removes_atoms_and_renumbers_the_bonds(water):
    s = session(water)
    s.run("delete 2")
    structure = active_structure(s.state)
    assert (structure.elements, structure.bonds) == (("O", "H"), (Bond(0, 1, 1.0),))


def test_delete_without_atoms_uses_the_selection_and_logs_it_as_sele(water):
    s = session(water)
    s.run("select hydrogens")
    outcome = s.run("delete")
    assert (outcome.ok, outcome.line) == (True, "delete sele")
    assert active_structure(s.state).elements == ("O",)


def test_delete_without_atoms_or_a_selection_fails_and_names_what_is_missing(water):
    outcome = session(water).run("delete")
    assert not outcome.ok and outcome.error.startswith("delete needs atoms")


def test_help_delete_shows_the_syntax_aliases_and_an_example():
    outcome = session().run("help delete")
    assert (outcome.kind, outcome.message) == (
        "info", "delete: Delete atoms and their bonds.\nusage: delete <atoms>\n"
                "aliases: del, remove\nexample: delete hydrogens")


def test_help_through_an_alias_shows_the_full_command():
    assert session().run("h sel").message.split("\n")[0] == "select: Select atoms."


def test_each_edit_records_the_hash_of_the_structure_before_it_as_the_parent(water):
    s = session(water)
    s.run("delete 3")
    assert active_structure(s.state).parent_hash == water.content_hash


def test_undo_with_nothing_to_undo_is_refused():
    outcome = session().run("undo")
    assert (outcome.ok, outcome.error) == (False, "nothing to undo")


def test_undo_does_not_step_through_selections(water):
    s = session(water)
    for line in ("delete 3", "select 1", "undo"):
        s.run(line)
    assert active_structure(s.state).elements == ("O", "H", "H")


def test_a_new_edit_after_undo_clears_redo(water):
    s = session(water)
    for line in ("delete 3", "undo", "delete 2"):
        s.run(line)
    assert s.run("redo").error == "nothing to redo"


def test_undo_and_redo_report_the_canonical_line_of_the_edit_they_reverse(water):
    s = session(water)
    s.run("del 3")
    s.run("dist 1, 2, 1.0")
    assert [(o.ok, o.line, o.kind, o.message) for o in (s.run("undo"), s.run("u"),
                                                         s.run("redo"))] == [
        (True, "undo", "history", "undid: distance 1, 2, 1.0"),
        (True, "undo", "history", "undid: delete 3"),
        (True, "redo", "history", "redid: delete 3")]


def test_a_failed_command_changes_nothing_and_is_not_logged(water):
    s = session(water)
    before = s.state
    outcome = s.run("delete 12")
    assert outcome.error == "there is no atom 12; the structure has 3 atoms"
    assert (s.state is before, s.log, s.revision) == (True, [], 0)


def test_the_log_records_the_canonical_line_the_source_the_route_the_actor_and_the_hash(water):
    s = session(water)
    s.run("del 3", "hotkey", route="interface", actor="Ada")
    assert s.log == [LogEntry("delete 3", "hotkey", "edit",
                              active_structure(s.state).content_hash, False, "interface",
                              "Ada")]


def test_every_change_of_state_raises_the_revision(water):
    s = session(water)
    for line in ("select 1", "delete 3", "undo", "help"):
        s.run(line)
    assert s.revision == 3
