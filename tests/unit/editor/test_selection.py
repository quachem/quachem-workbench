import pytest

from qchem_workbench.editor.errors import SelectionError
from qchem_workbench.editor.selection import evaluate_selection, index_selection


def select(structure, text, current=()):
    """The 1-based atoms a selection names, as researchers write them."""
    return [i + 1 for i in evaluate_selection(text, structure, current)]


@pytest.mark.parametrize("text, expected", [
    ("all", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
    ("*", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
    ("none", []),
    ("elem O", [3]),
    ("e. c", [1, 2]),
    ("elem C+O", [1, 2, 3]),
    ("symbol O", [3]),
    ("hydrogens", [4, 5, 6, 7, 8, 9]),
    ("h.", [4, 5, 6, 7, 8, 9]),
    ("index 1-3+9", [1, 2, 3, 9]),
    ("idx. 2", [2]),
    ("4", [4]),
    ("1-2+5", [1, 2, 5]),
])
def test_a_selection_keyword_selects_the_atoms_it_names(ethanol, text, expected):
    assert select(ethanol, text) == expected


@pytest.mark.parametrize("text, expected", [
    ("not hydrogen", [1, 2, 3]),
    ("! h.", [1, 2, 3]),
    ("elem C and index 2-9", [2]),
    ("elem C & index 2-9", [2]),
    ("elem O or index 1", [1, 3]),
    ("elem O | index 1", [1, 3]),
    ("not elem H and not elem O", [1, 2]),
    ("not (elem H or elem O)", [1, 2]),
    ("elem H or elem O and index 3", [3, 4, 5, 6, 7, 8, 9]),
    ("hydrogens within 1.2 of elem O", [9]),
    ("within 1.2 of elem O", [3, 9]),
    ("w. 1.2 of elem O", [3, 9]),
    ("neighbor elem O", [2, 9]),
    ("nbr. index 1", [2, 4, 5, 6]),
    ("bymolecule index 9", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
])
def test_a_selection_operator_combines_the_atoms_as_pymol_does(ethanol, text, expected):
    assert select(ethanol, text) == expected


def test_sele_is_the_current_selection(ethanol):
    assert select(ethanol, "sele and elem C", current=(0, 2, 3)) == [1]


@pytest.mark.parametrize("text, message", [
    ("index 12", "there is no atom 12; the structure has 9 atoms"),
    ("elem Xq", "Xq is not an element symbol"),
    ("resn ALA", "resn needs residue, chain or atom-name information"),
    ("chain A", "chain needs residue, chain or atom-name information"),
    ("(elem O", 'a "(" has no matching ")"'),
    ("elem O banana", 'did not expect "banana" here'),
    ("carbon", '"carbon" is not a selection keyword'),
    ("", "the selection is empty"),
    ("within 3 elem O", 'within needs "of"'),
])
def test_a_selection_that_cannot_be_read_is_refused_with_a_reason(ethanol, text, message):
    with pytest.raises(SelectionError) as caught:
        select(ethanol, text)
    assert message in str(caught.value)


def test_atoms_0_1_2_6_and_8_are_written_as_index_1_3_7_9():
    assert index_selection([8, 0, 2, 1, 6]) == "index 1-3+7+9"


def test_no_atoms_are_written_as_none():
    assert index_selection([]) == "none"
