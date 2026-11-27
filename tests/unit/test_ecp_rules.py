from qchem_workbench.runner.ecp import contracted_s_count, occupied_s_shells


def test_an_element_has_as_many_occupied_s_shells_as_its_period_number():
    expected = {"H": 1, "He": 1, "Li": 2, "Ne": 2, "Na": 3, "Ar": 3, "K": 4, "Kr": 4,
                "Rb": 5, "I": 5, "Xe": 5, "Cs": 6, "Tl": 6, "Rn": 6}
    assert {symbol: occupied_s_shells(symbol) for symbol in expected} == expected


def test_contracted_s_functions_are_counted_from_the_columns_of_every_s_shell():
    shells = [[0, [10.0, 0.5, 0.0], [1.0, 0.5, 1.0]],  # two contracted s functions
              [0, [0.1, 1.0]],  # one more
              [1, [1.0, 1.0]]]  # a p shell, not counted
    assert contracted_s_count(shells) == 3
