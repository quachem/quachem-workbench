import pytest

from qchem_workbench.editor.errors import EditError
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Structure
from qchem_workbench.editor.vocabulary import default_registry


def session(*structures) -> Session:
    return Session(default_registry(), scene_state(structures))


def test_scene_new_adds_an_empty_structure_and_makes_it_active(water):
    s = session(water)
    s.run("scene new")
    assert ([e.id for e in s.state.entries], s.state.active) == (["m1", "m2"], 1)
    assert active_structure(s.state).elements == ()


def test_edits_apply_to_the_active_structure_only(water):
    s = session(water)
    s.run("scene new")
    s.run("add C")
    assert [e.structure.elements for e in s.state.entries] == [("O", "H", "H"), ("C",)]


def test_scene_switch_changes_the_active_structure_and_is_not_an_undo_step(water):
    s = session(water)
    for line in ("scene duplicate", "charge 2", "scene switch, 1"):
        s.run(line)
    assert (s.state.active, [e.line for e in s.log]) == (
        0, ["scene duplicate", "charge 2", "scene switch, 1"])
    s.run("undo")
    assert s.state.entries[1].structure.charge == 0


def test_scene_duplicate_copies_the_active_structure_as_a_child(water):
    s = session(water)
    s.run("scene duplicate")
    assert active_structure(s.state).parent_hash == water.content_hash


def test_scene_remove_keeps_at_least_one_structure(water):
    assert session(water).run("scene remove, 1").error == "the scene must keep one structure"


def test_scene_list_names_every_structure_and_marks_the_active_one(ethanol):
    s = session(ethanol)
    s.run("scene new")
    assert s.run("scene list").message.split("\n") == [
        f"  1 ethanol: 9 atoms, {ethanol.content_hash}",
        f"* 2 m2: 0 atoms, {Structure().content_hash}"]


def test_a_session_on_several_structures_opens_them_as_a_scene_with_the_first_active(water,
                                                                                    ethanol):
    s = session(water, ethanol)
    assert ([e.id for e in s.state.entries], active_structure(s.state)) == (["m1", "m2"], water)


def chain_of(n: int, name: str) -> Structure:
    return Structure(name=name, elements=("C",) * n, coordinates=tuple((3.0 * i, 0, 0)
                                                                         for i in range(n)))


def test_a_scene_opened_on_structures_totalling_20001_atoms_is_refused():
    with pytest.raises(EditError, match="at most 20000 atoms in all the structures of a scene, "
                                       "but this scene has 20001"):
        session(chain_of(10_000, "a"), chain_of(10_001, "b"))


def test_scene_duplicate_is_refused_when_the_scene_would_pass_20000_atoms():
    s = session(chain_of(10_001, "a"))
    assert s.run("scene duplicate").error == (
        "the editor holds at most 20000 atoms in all the structures of a scene, but this scene "
        "has 20002")
    assert len(s.state.entries) == 1


def test_scene_duplicate_is_allowed_up_to_exactly_20000_atoms():
    s = session(chain_of(10_000, "a"))
    assert s.run("scene duplicate").ok
    assert len(s.state.entries) == 2


def test_add_to_one_structure_is_refused_when_the_whole_scene_is_at_20000_atoms():
    s = session(chain_of(10_000, "a"), chain_of(10_000, "b"))
    assert "but this scene has 20001" in s.run("add C").error


def test_the_undo_budget_counts_every_structure_so_two_5000_atom_structures_keep_200_steps():
    s = session(chain_of(5_000, "a"), chain_of(5_000, "b"))
    for charge in range(2, 2 * 250 + 1, 2):
        assert s.run(f"charge {charge}").ok
    assert s.undo_steps == 200


def test_a_scene_holds_at_most_1000_structures(water):
    s = session(*[Structure()] * 1000)
    assert s.run("scene new").error == ("a scene holds at most 1000 structures; remove some "
                                        "before adding another")
    assert s.run("scene remove, 1").ok
    assert s.run("scene new").ok


def test_a_scene_opened_on_1001_structures_is_refused():
    with pytest.raises(EditError, match="at most 1000 structures"):
        session(*[Structure()] * 1001)


def test_a_replay_counts_the_atoms_of_every_structure_in_the_scene(water, monkeypatch):
    from qchem_workbench.editor import log as log_module
    from qchem_workbench.editor.errors import ReplayError

    monkeypatch.setattr(log_module, "MAX_REPLAY_ATOM_LINES", 8)
    s = session(water, water)  # 6 atoms in all, so two lines make 12 atom-lines
    with pytest.raises(ReplayError, match=r"for a scene of 6 atoms, more than one replay runs "
                                          r"\(8 atom-lines\)"):
        log_module.replay_log(s, "charge 2\ncharge 0\n")


def test_scene_name_renames_the_active_structure(ethanol):
    s = session(ethanol)
    assert s.run("scene name ether").message == "structure 1 is now named ether"
    assert active_structure(s.state).name == "ether"


def test_scene_name_on_the_second_structure_says_which_one(water, ethanol):
    s = session(water, ethanol)
    s.run("scene switch, 2")
    assert s.run("scene name, diethyl ether").message == "structure 2 is now named diethyl ether"
    assert [e.structure.name for e in s.state.entries] == ["water", "diethyl ether"]


def test_scene_name_can_be_undone_and_keeps_the_structure_and_its_parent(ethanol):
    s = session(ethanol)
    s.run("scene name ether")
    renamed = active_structure(s.state)
    assert renamed.content_hash == ethanol.content_hash
    assert renamed.parent_hash == ethanol.parent_hash
    s.run("undo")
    assert active_structure(s.state) is ethanol


def test_scene_name_without_a_name_says_how_to_give_one(ethanol):
    assert session(ethanol).run("scene name").error == (
        "scene name needs the new name, for example scene name ether")


def test_an_edit_that_changes_the_formula_names_the_structure_by_its_new_formula(ethanol):
    s = session(ethanol)
    s.run("fragment methyl, 9")  # the hydroxyl hydrogen becomes a methyl group: an ether
    assert active_structure(s.state).name == "C3H8O"


def test_an_edit_that_keeps_the_formula_keeps_the_name(ethanol):
    s = session(ethanol)
    s.run("rotate 1, 2, 60")
    assert active_structure(s.state).name == "ethanol"


def test_a_new_structure_is_named_by_its_formula_once_it_has_atoms(water):
    s = session(water)
    s.run("scene new")
    s.run("add C")
    assert active_structure(s.state).name == "C"


def test_scene_switch_still_refuses_a_number_that_is_not_whole(water):
    s = session(water, water)
    assert s.run("scene switch, 1.5").error == 'structure must be a whole number, not "1.5"'


def test_an_edit_that_changes_the_formula_keeps_a_name_set_with_scene_name(ethanol):
    s = session(ethanol)
    s.run("scene name my-ligand")
    s.run("fragment methyl, 9")
    assert active_structure(s.state).name == "my-ligand"


def test_an_edit_that_changes_the_formula_keeps_a_name_the_researcher_typed(ethanol):
    s = session(ethanol.renamed("my-ligand", chosen=True))
    s.run("fragment methyl, 9")
    assert active_structure(s.state).name == "my-ligand"
