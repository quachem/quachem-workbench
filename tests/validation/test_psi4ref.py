import pytest

from qchem_workbench.validation.psi4ref import assigned_value, output_total_energies

INPUT = """#! RHF test
nucenergy =    2.6458860533     #TEST
refenergy =  -25.10354689562797 #TEST

refENuc = [ 9.78588587740,  9.780670144878629,     #TEST
             8.807297289661147 ] #TEST

compare_values(nucenergy, bh.nuclear_repulsion_energy(), 9, "Nuclear repulsion energy")
"""

OUTPUT = """    Nuclear Repulsion Energy =              9.1638301459659299
    Total Energy =                        -76.4445770970312708
   @DF-RKS iter   1:   -76.40000000000000
    Total Energy =                        -75.9741547597007667
"""


def test_assigned_value_reads_a_number_assigned_at_the_start_of_a_line():
    assert assigned_value(INPUT, "nucenergy") == 2.6458860533
    assert assigned_value(INPUT, "refenergy") == -25.10354689562797


def test_assigned_value_reads_a_list_that_spans_lines_with_test_comments():
    assert assigned_value(INPUT, "refENuc") == [9.7858858774, 9.780670144878629,
                                                8.807297289661147]


def test_assigned_value_rejects_a_name_that_is_never_assigned():
    with pytest.raises(ValueError, match="found 0"):
        assigned_value(INPUT, "refscf")


def test_assigned_value_error_names_the_source_and_the_lines_of_a_repeated_assignment():
    text = "refenergy = -1.0\nother = 2.0\nrefenergy = -2.0\n"
    with pytest.raises(ValueError) as info:
        assigned_value(text, "refenergy", source="psi4 test")
    assert str(info.value) == (
        "psi4 test: expected one assignment to 'refenergy', found 2 (lines 1, 3)"
    )


def test_output_total_energies_lists_every_total_energy_line_in_order():
    assert output_total_energies(OUTPUT) == [-76.44457709703127, -75.97415475970077]


def test_assigned_value_rejects_a_non_numeric_token_in_a_list_and_names_its_line():
    text = "refENuc = [1.0, abc, 2.0]\n"
    with pytest.raises(ValueError) as info:
        assigned_value(text, "refENuc", source="psi4 test")
    assert str(info.value) == (
        "psi4 test, line 1: expected a number in 'refENuc', found 'abc'"
    )


def test_assigned_value_rejects_a_list_without_a_closing_bracket_and_names_its_start_line():
    text = "nucenergy = 1.0\nrefENuc = [1.0,\n    2.0\nother = 3.0\n"
    with pytest.raises(ValueError) as info:
        assigned_value(text, "refENuc", source="psi4 test")
    assert str(info.value) == "psi4 test, line 2: list 'refENuc' is not closed with ']'"
