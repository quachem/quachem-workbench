# tests/unit/test_stationary.py
from qchem_workbench.core.stationary import classify_stationary_point, stationary_message

TS = [-1199.7, 2267.3, 2902.4]  # probe-ts-cpu.txt, HF/def2-SVP saddle point of HCN <-> HNC


def test_one_imaginary_frequency_at_a_stationary_structure_is_a_first_order_saddle():
    assert classify_stationary_point(TS, True) == "first-order saddle"
    assert stationary_message(TS, True) is None


def test_two_imaginary_frequencies_make_a_higher_order_saddle():
    assert classify_stationary_point([-1199.7, -320.0, 2267.3], True) == "higher-order saddle"


def test_a_small_second_imaginary_frequency_still_counts_and_the_message_suggests_a_finer_grid():
    freqs = [-1199.7, -30.0, 2267.3]
    assert classify_stationary_point(freqs, True) == "higher-order saddle"
    message = stationary_message(freqs, True)
    assert "2 imaginary frequencies (1199.7i, 30.0i cm⁻¹)" in message and "finer grid" in message


def test_a_second_imaginary_frequency_above_50i_gets_no_grid_suggestion():
    assert "finer grid" not in stationary_message([-1199.7, -60.0, 2267.3], True)


def test_no_imaginary_frequency_at_a_stationary_structure_is_a_minimum():
    assert classify_stationary_point([2267.3, 2902.4], True) == "minimum"


def test_a_structure_with_a_large_residual_gradient_is_not_stationary_whatever_its_frequencies():
    assert classify_stationary_point(TS, False) == "not stationary"
