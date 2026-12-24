"""The sentence that names why a structure is not a minimum (core/minimum.py)."""

import pytest

from qchem_workbench.core.minimum import GRADIENT_ABOVE, not_minimum_cause, not_minimum_label


@pytest.mark.parametrize(("imaginary", "gradient_above", "text"), [
    ([-844.91], False, "1 imaginary frequency (845i cm⁻¹)"),
    ([-844.91, -120.2], False, "2 imaginary frequencies (845i and 120i cm⁻¹)"),
    ([-844.91, -120.2, -50.5], False, "3 imaginary frequencies (845i, 120i and 51i cm⁻¹)"),
    ([], True, "the residual gradient is above the optimiser's thresholds"),
    ([-844.91], True, "1 imaginary frequency (845i cm⁻¹) and the residual gradient is above "
                      "the optimiser's thresholds"),
])
def test_the_cause_names_each_imaginary_frequency_and_the_gradient(imaginary, gradient_above,
                                                                   text):
    assert not_minimum_cause(imaginary, gradient_above) == text


def test_the_list_label_counts_imaginary_frequencies_and_is_plain_without_them():
    assert [not_minimum_label(1), not_minimum_label(2), not_minimum_label(0)] == [
        "NOT A MINIMUM: 1 imaginary frequency", "NOT A MINIMUM: 2 imaginary frequencies",
        "NOT A MINIMUM"]


def test_a_transition_state_search_is_marked_by_what_it_looked_for():
    assert [not_minimum_label(n, "ts") for n in (1, 2, 0)] == [
        "1 imaginary frequency, as a transition state has",
        "NOT A TRANSITION STATE: 2 imaginary frequencies", "NOT A TRANSITION STATE"]
    cause = f"1 imaginary frequency (845i cm⁻¹) and {GRADIENT_ABOVE}"
    assert not_minimum_label(1, "ts", cause) == f"NOT A TRANSITION STATE: {cause}"


@pytest.mark.parametrize(("method", "basis", "text"), [
    ("r2scan-3c", "def2-mtzvpp", "r2SCAN-3c"),
    ("b3lyp-d3bj", "def2-tzvp", "B3LYP-D3(BJ)/def2-TZVP"),
    ("hf", "def2-svp", "HF/def2-SVP"),
])
def test_a_method_is_written_as_researchers_write_it(method, basis, text):
    from qchem_workbench.core.methods import method_display
    assert method_display(method, basis) == text
