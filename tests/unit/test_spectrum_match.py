"""The provisional score of a predicted IR spectrum against a measured trace or peak list."""

import math

import pytest

from qchem_workbench.core.spectrum_match import Peaks, Trace, match_score, predicted_curve

MODES = [(1700.0, 200.0), (2900.0, 50.0)]
GRID = [400.0 + 2 * i for i in range(1801)]


def test_a_spectrum_matches_itself_with_score_one():
    y = predicted_curve(MODES, 1.0, 10.0, GRID)
    assert match_score(MODES, 1.0, 10.0, Trace(x=GRID, y=y, kind="absorbance")) == pytest.approx(
        1.0, abs=1e-9)


def test_a_transmittance_trace_of_the_same_spectrum_scores_one():
    y = predicted_curve(MODES, 1.0, 10.0, GRID)
    trace = Trace(x=GRID, y=[100 - 40 * v / max(y) for v in y], kind="transmittance")
    assert match_score(MODES, 1.0, 10.0, trace) == pytest.approx(1.0, abs=1e-9)


def test_a_trace_with_its_band_elsewhere_scores_below_a_tenth():
    y = predicted_curve([(3600.0, 200.0)], 1.0, 10.0, GRID)
    assert match_score(MODES, 1.0, 10.0, Trace(x=GRID, y=y, kind="absorbance")) < 0.1


def test_a_trace_outside_400_to_4000_wavenumbers_is_refused():
    with pytest.raises(ValueError, match="does not cover"):
        match_score(MODES, 1.0, 10.0, Trace(x=[4100.0, 4200.0], y=[1.0, 2.0], kind="absorbance"))


def test_peaks_far_from_every_mode_score_zero():
    assert match_score([(1700.0, 200.0)], 1.0, 10.0, Peaks([3600.0])) == 0.0


def test_two_peaks_on_two_modes_three_wavenumbers_off_score_exp_minus_a_tenth():
    score = match_score(MODES, 1.0, 10.0, Peaks([1703.0, 2897.0]))
    assert score == pytest.approx(math.exp(-3 / 30))


def test_two_peaks_near_one_mode_pair_only_one_and_score_half():
    assert match_score([(1700.0, 200.0)], 1.0, 10.0, Peaks([1700.0, 1710.0])) == pytest.approx(0.5)


def test_the_scale_factor_moves_the_modes_onto_the_peaks():
    assert match_score([(1800.0, 200.0)], 0.95, 10.0, Peaks([1710.0])) == pytest.approx(1.0)


def test_an_imaginary_mode_is_never_paired():
    assert match_score([(-1700.0, 200.0)], 1.0, 10.0, Peaks([1700.0])) == 0.0
