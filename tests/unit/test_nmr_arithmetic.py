import json
from pathlib import Path

import pytest

from qchem_workbench.core.nmr import (
    ComputedGroup,
    MeasuredShift,
    anisotropy,
    boltzmann_weights,
    fit_shielding_regression,
    isotropic,
    match_shifts,
    shift_from_regression,
    shift_from_tms,
    span,
    weighted_mean,
)

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "nmr-shifts.json").read_text("utf-8"))
TENSOR = [[10.0, 2.0, 0.0], [0.0, 20.0, 0.0], [0.0, 0.0, 60.0]]


def test_the_isotropic_shielding_is_a_third_of_the_trace():
    assert isotropic(TENSOR) == 30.0


def test_the_anisotropy_uses_the_symmetric_part_and_orders_the_eigenvalues():
    # Symmetric part eigenvalues 9.90098, 20.09902, 60: 60 - (9.90098 + 20.09902) / 2 = 45.
    assert anisotropy(TENSOR) == pytest.approx(45.0, abs=1e-12)
    assert span(TENSOR) == pytest.approx(50.099019513592786, abs=1e-12)


def test_a_shift_against_tms_is_the_tms_shielding_minus_the_shielding():
    assert shift_from_tms(50.0, 184.0) == 134.0


def test_a_shift_from_the_regression_is_sigma_minus_intercept_over_slope():
    assert shift_from_regression(27.0, -1.0071428571428571, 31.05) == pytest.approx(
        4.021276595744681, rel=1e-12
    )


@pytest.mark.parametrize("case", CASES["boltzmann"])
def test_boltzmann_weights_at_298_15_k_have_these_literal_values(case):
    assert boltzmann_weights(case["energies_kj_mol"], case["temperature_k"]) == pytest.approx(
        case["weights"], rel=1e-12
    )


def test_a_weighted_mean_of_two_conformer_shieldings_has_this_literal_value():
    [c] = CASES["weighted_mean"]
    assert weighted_mean(c["values"], c["weights"]) == pytest.approx(c["mean"], rel=1e-12)


@pytest.mark.parametrize("case", CASES["match"], ids=[c["name"] for c in CASES["match"]])
def test_measured_shifts_pair_with_computed_groups_as_the_shared_fixture_says(case):
    groups = [ComputedGroup(k, tuple(a), v) for k, a, v in case["groups"]]
    measured = [MeasuredShift(v, tuple(a)) for v, a in case["measured"]]
    got = match_shifts(measured, groups)
    assert [(p.group_key, p.difference_ppm, p.how) for p in got.pairs] == [
        (k, pytest.approx(d, abs=1e-12) if d is not None else None, h) for k, d, h in case["pairs"]
    ]
    assert got.unpaired_groups == case["unpaired_groups"]
    assert got.mae_ppm == pytest.approx(case["mae_ppm"], abs=1e-12)
    assert got.max_abs_ppm == pytest.approx(case["max_abs_ppm"], abs=1e-12)


def test_an_assignment_to_an_atom_outside_every_group_is_refused_with_the_atom_number():
    with pytest.raises(ValueError, match="atom 9"):
        match_shifts([MeasuredShift(1.0, (8,))], [ComputedGroup("a", (0,), 1.0)])


def test_the_regression_fit_gives_these_literal_slope_intercept_and_errors():
    c = CASES["regression"]
    fit = fit_shielding_regression([tuple(p) for p in c["pairs"]])
    assert (fit.slope, fit.intercept) == (
        pytest.approx(c["slope"], rel=1e-12),
        pytest.approx(c["intercept"], rel=1e-12),
    )
    assert fit.rmsd_ppm == pytest.approx(c["rmsd_ppm"], rel=1e-10)
    assert fit.loo_rmsd_ppm == pytest.approx(c["loo_rmsd_ppm"], rel=1e-10)
    assert fit.n == 3
