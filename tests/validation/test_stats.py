import pytest

from qchem_workbench.validation.stats import deviation_stats, fit_scale_factor


def test_deviation_stats_of_three_deviations():
    stats = deviation_stats([0.5, 0.5, -1.0])
    assert stats.n == 3
    assert stats.md == pytest.approx(0.0, abs=1e-15)
    assert stats.mad == pytest.approx(0.6666666666666666)
    assert stats.rmsd == pytest.approx(0.7071067811865476)
    assert stats.max_abs == 1.0


def test_deviation_stats_of_nothing_is_an_error():
    with pytest.raises(ValueError, match="no deviations"):
        deviation_stats([])


def test_fit_scale_factor_of_three_frequency_pairs():
    fit = fit_scale_factor([(100.0, 95.0), (200.0, 192.0), (300.0, 290.0)])
    assert fit.n == 3
    assert fit.factor == pytest.approx(0.9635714285714285, abs=1e-15)
    assert fit.relative_factor == pytest.approx(0.9587907883936201, abs=1e-15)
    assert fit.rms_residual_cm1 == pytest.approx(1.035098339013527, abs=1e-12)
    assert fit.ratio_spread == pytest.approx(0.004791574237499529, abs=1e-15)
    assert fit.standard_error == pytest.approx(0.003388154635894678, abs=1e-15)


def test_a_scale_factor_needs_two_positive_frequency_pairs():
    with pytest.raises(ValueError, match="at least two"):
        fit_scale_factor([(100.0, 95.0)])
    with pytest.raises(ValueError, match="must be positive"):
        fit_scale_factor([(100.0, 95.0), (-50.0, 40.0)])
