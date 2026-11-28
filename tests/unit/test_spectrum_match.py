"""The provisional score of a predicted IR spectrum against a measured trace or peak list. The
peak-list cases are in tests/fixtures/spectrum-match.json, which the mock's copy also reads."""

import json
import math
from pathlib import Path

import pytest

from qchem_workbench.core.spectrum_match import (
    Peaks,
    Trace,
    best_match,
    match_score,
    predicted_curve,
)

MODES = [(1700.0, 200.0), (2900.0, 50.0)]
GRID = [400.0 + 2 * i for i in range(1801)]
CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "spectrum-match.json")
                   .read_text("utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_a_peak_list_scores_as_the_shared_fixture_says(case):
    modes = [tuple(m) for m in case["modes"]]
    assert match_score(modes, case["factor"], 10.0, Peaks(case["peaks"])) == pytest.approx(
        case["score"], abs=1e-12)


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


def test_the_best_match_is_named_when_it_leads_by_a_tenth():
    assert best_match([("a", 0.9), ("b", 0.8), ("c", None)]) == "a"


def test_no_best_match_is_named_when_the_lead_is_below_a_tenth():
    assert best_match([("a", 0.9), ("b", 0.85)]) is None


def test_no_best_match_is_named_when_every_score_is_zero():
    assert best_match([("a", 0.0), ("b", 0.0)]) is None


def test_two_peaks_on_two_bands_three_wavenumbers_off_score_exp_minus_a_tenth():
    assert match_score(MODES, 1.0, 10.0, Peaks([1703.0, 2897.0])) == pytest.approx(
        math.exp(-3 / 30))


PAIR_CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "measured-peaks.json")
                        .read_text("utf-8"))["pairs"]


@pytest.mark.parametrize("case", PAIR_CASES, ids=[c["name"] for c in PAIR_CASES])
def test_measured_peaks_pair_with_modes_as_the_shared_fixture_says(case):
    from qchem_workbench.core.spectrum_match import pair_peaks

    modes = [tuple(m) for m in case["modes"]]
    by_peak = {k: m + 1 for k, m, _ in pair_peaks(modes, case["factor"], case["peaks"])}
    assert [by_peak.get(k) for k in range(len(case["peaks"]))] == case["paired"]


NEARBY_CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "measured-peaks.json")
                          .read_text("utf-8"))["nearby"]


@pytest.mark.parametrize("case", NEARBY_CASES, ids=[c["name"] for c in NEARBY_CASES])
def test_each_measured_peak_names_its_paired_or_nearby_mode_as_the_shared_fixture_says(case):
    from qchem_workbench.core.spectrum_match import peak_rows

    rows = peak_rows([tuple(m) for m in case["modes"]], case["factor"], case["peaks"])
    assert [None if r is None else [r[0] + 1, r[1]] for r in rows] == case["rows"]
