from qchem_workbench.chem.smiles_help import explain_smiles, looks_like_name


def messages(text):
    return [(p.message, p.fix) for p in explain_smiles(text)]


def test_the_digit_zero_is_explained_as_not_oxygen():
    assert messages("0") == [("0 is the digit zero, which SMILES reads as a ring number.",
                              "For oxygen, type the capital letter O; water is O.")]


def test_a_lone_lowercase_o_is_explained_as_an_aromatic_oxygen():
    assert messages("o") == [(
        "Lowercase o is an oxygen in an aromatic ring, and it has no ring here.",
        "For water, type the capital letter O.")]


def test_a_ring_number_that_never_closes_is_named_with_its_position():
    [p] = explain_smiles("O2")
    assert (p.message, p.fix, p.position) == (
        "The 2 after O opens a ring that never closes.",
        "Remove the 2, or add a second 2 where the ring closes, as in C1CCCCC1.", 1)


def test_an_unclosed_bracket_is_named():
    assert messages("[NH4") == [("The [ at position 1 has no closing ].", "Add ] after NH4.")]


def test_a_carbon_with_five_bonds_is_explained_as_a_valence_problem():
    [p] = explain_smiles("C(C)(C)(C)(C)C")
    assert p.message == "Carbon atom 1 has 5 bonds; carbon makes at most 4."


def test_a_valid_string_has_no_problems():
    assert explain_smiles("CCO") == []


def test_a_valid_string_with_a_dot_is_several_molecules_and_not_a_problem():
    assert explain_smiles("CCO.O") == []


def test_a_two_digit_ring_number_that_closes_is_not_a_problem():
    assert explain_smiles("C%10CCCCC%10") == []


def test_a_word_and_a_phrase_read_as_names():
    assert [looks_like_name(t) for t in ("water", "acetic acid")] == [True, True]


def test_smiles_strings_do_not_read_as_names():
    assert [looks_like_name(t) for t in ("CCO", "c1ccccc1", "O")] == [False, False, False]


def test_a_name_is_explained_as_a_name_with_the_water_example():
    assert messages("water") == [("water reads as a name, and a SMILES string is a line of "
                                  "element symbols.",
                                  "Look the name up, or type the SMILES string; water is O.")]


def test_text_with_a_space_is_explained_as_one_line_without_spaces():
    assert messages("C C") == [("A SMILES string is one line without spaces.",
                                "Remove the spaces, or look the text up as a name.")]
