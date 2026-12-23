"""Residue, class and group selections, and the group command, on structures read from PDB
files (editor/selection.py, editor/builtin/groups.py)."""

from pathlib import Path

import pytest

from qchem_workbench.editor.errors import SelectionError
from qchem_workbench.editor.selection import evaluate_selection
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.pdb import read_pdb

FIXTURES = Path(__file__).parents[2] / "fixtures" / "structures"


def _read(name):
    return read_pdb((FIXTURES / name).read_text(encoding="utf-8")).structures[0]


@pytest.fixture(scope="module")
def gly_ala():
    return _read("gly_ala.pdb")


@pytest.fixture(scope="module")
def classes():
    # Atoms 0-4 ALA A1, 5-9 GLY A2, 10-11 SER B52A, 12-14 EOH A201, 15 and 16 HOH, 17 NA.
    return _read("classes.pdb")


@pytest.mark.parametrize(("text", "atoms"), [
    ("resn GLY", [0, 1, 2, 3]),
    ("r. ala+hoh", [4, 5, 6, 7, 8, 9, 10]),
    ("resi 2", [4, 5, 6, 7, 8, 9]),
    ("resi 1-2", list(range(10))),
    ("i. 101", [10]),
    ("chain A and name CA", [1, 5]),
    ("n. C+O and resi 1", [2, 3]),
    ("byres index 9", [4, 5, 6, 7, 8, 9]),
    ("br. name OXT or resn HOH", [4, 5, 6, 7, 8, 9, 10]),
])
def test_residue_keywords_select_literal_atoms(gly_ala, text, atoms):
    assert evaluate_selection(text, gly_ala) == atoms


def test_resi_with_an_insertion_code(classes):
    assert evaluate_selection("resi 52A", classes) == [10, 11]
    assert evaluate_selection("resi 52", classes) == []
    assert evaluate_selection("chain B", classes) == [10, 11]


@pytest.mark.parametrize(("text", "atoms"), [
    ("polymer", list(range(12))),
    ("protein", list(range(12))),
    ("solvent", [15, 16]),
    ("organic", [12, 13, 14]),
    ("inorganic", [17]),
    ("backbone and chain A", [0, 1, 2, 3, 5, 6, 7, 8, 9]),
    ("sidechain", [4]),
    ("hetatm", [12, 13, 14, 15, 16, 17]),
    ("ss H", list(range(10))),
    ("ss L and protein", [10, 11]),
])
def test_class_keywords_follow_pymol(classes, text, atoms):
    assert evaluate_selection(text, classes) == atoms


def test_residue_keywords_on_a_plain_molecule_keep_the_message():
    from qchem_workbench.structio.common import build

    water = build(("O", "H", "H"), ((0, 0, 0.12), (0, 0.76, -0.47), (0, -0.76, -0.47)),
                  name="water")
    with pytest.raises(SelectionError, match="resn needs residue, chain or atom-name "
                                             "information, which this structure does not carry"):
        evaluate_selection("resn HOH", water)


def _session(structure) -> Session:
    return Session(default_registry(), scene_state([structure]))


def test_group_names_atoms_and_selects_by_name(classes):
    session = _session(classes)
    out = session.run("group site, byres within 3 of resn EOH")
    assert out.ok, out.error
    assert out.message == "group site holds 3 atoms"
    assert evaluate_selection("site", active_structure(session.state)) == [12, 13, 14]
    assert session.run("select site and elem O").message == "1 atom selected"


def test_group_survives_delete_and_undo(classes):
    session = _session(classes)
    assert session.run("group lig, resn EOH").ok
    assert session.run("delete solvent").ok
    assert active_structure(session.state).groups == {"lig": (12, 13, 14)}
    assert session.run("delete index 1").ok
    assert active_structure(session.state).groups == {"lig": (11, 12, 13)}
    assert session.run("undo").ok
    assert active_structure(session.state).groups == {"lig": (12, 13, 14)}


def test_group_is_logged_and_replays(classes):
    from qchem_workbench.editor.log import format_log, replay_log

    session = _session(classes)
    assert session.run("group lig, resn EOH").ok
    assert session.run("group delete lig").ok
    assert session.run("group fixed, name CA").ok
    log = format_log(session.initial, session.log)
    again = _session(classes)
    assert replay_log(again, log) == 3
    assert active_structure(again.state).groups == {"fixed": (1, 6, 11)}


def test_group_list_reports_each_group(classes):
    session = _session(classes)
    session.run("group lig, resn EOH")
    assert session.run("group list").message == "lig: 3 atoms, index 13-15"


def test_group_name_may_not_shadow_a_keyword(classes):
    out = _session(classes).run("group protein, resn EOH")
    assert out.error == '"protein" is a selection keyword, so a group cannot take it as its name'


def test_unknown_word_is_neither_keyword_nor_group(classes):
    with pytest.raises(SelectionError, match='"ligand" is not a selection keyword or a group'):
        evaluate_selection("ligand", classes)
