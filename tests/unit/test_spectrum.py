import json
from pathlib import Path

import pytest

from qchem_workbench.core.spectrum import (
    F_PER_EPSILON_INTEGRAL,
    Stick,
    curve_nm,
    epsilon_at,
    ev_to_nm,
    match_bands,
    nm_to_ev,
    uvvis_csv,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "uvvis-spectrum.json"
CASES = json.loads(FIXTURE.read_text("utf-8"))


def test_the_absorptivity_constant_is_hilborns_4_319e_minus_9():
    assert F_PER_EPSILON_INTEGRAL == pytest.approx(CASES["f_per_epsilon_integral"], rel=1e-12)
    assert round(F_PER_EPSILON_INTEGRAL, 12) == 4.319e-9


@pytest.mark.parametrize("ev,nm", CASES["ev_to_nm"])
def test_an_energy_in_ev_converts_to_this_wavelength_in_nm(ev, nm):
    assert ev_to_nm(ev) == pytest.approx(nm, rel=1e-12)


@pytest.mark.parametrize("nm,ev", CASES["nm_to_ev"])
def test_a_wavelength_in_nm_converts_to_this_energy_in_ev(nm, ev):
    assert nm_to_ev(nm) == pytest.approx(ev, rel=1e-12)


@pytest.mark.parametrize("case", CASES["epsilon"])
def test_the_broadened_curve_has_this_molar_absorptivity(case):
    sticks = [Stick(e, f) for e, f in case["sticks"]]
    assert epsilon_at(case["at_ev"], sticks, case["fwhm_ev"], case["shift_ev"]) == pytest.approx(
        case["epsilon"], rel=1e-9)


def test_the_area_under_one_band_gives_back_its_oscillator_strength():
    sticks = [Stick(5.0, 0.1)]
    step = 0.001
    total = sum(epsilon_at(3.0 + i * step, sticks, 0.3) for i in range(4001))
    area_cm1 = total * step * 8065.543937349211
    assert area_cm1 * F_PER_EPSILON_INTEGRAL == pytest.approx(0.1, rel=1e-6)


@pytest.mark.parametrize("case", CASES["match"])
def test_a_measured_band_pairs_with_the_nearest_state_strong_enough_to_see(case):
    sticks = [Stick(e, f) for e, f in case["sticks"]]
    matches = match_bands(case["measured_nm"], sticks, case["min_f"], case["shift_ev"])
    assert [m.state_index for m in matches] == case["state_index"]
    assert [m.difference_ev for m in matches] == pytest.approx(case["difference_ev"], rel=1e-8)
    assert [m.difference_nm for m in matches] == pytest.approx(case["difference_nm"], rel=1e-8)


def test_a_measured_band_with_no_state_strong_enough_pairs_with_none():
    [m] = match_bands([300.0], [Stick(4.0, 0.001)])
    assert (m.state_index, m.difference_ev, m.difference_nm) == (None, None, None)


def test_the_curve_runs_from_190_to_800_nm_in_1_nm_steps_by_default():
    x, y = curve_nm([Stick(5.0, 0.1)], 0.3, 0.0)
    assert (x[0], x[-1], len(x)) == (190.0, 800.0, 611) and max(y) > 8000


def test_the_csv_export_states_the_width_and_the_shift_in_its_header():
    text = uvvis_csv([Stick(5.0, 0.1)], 0.3, -0.1, header=["job 1"])
    assert text.splitlines()[:3] == [
        "# job 1",
        "# Gaussian broadening, FWHM 0.3 eV, on the energy axis",
        "# Uniform energy shift -0.1 eV (an empirical adjustment)",
    ]
    assert text.splitlines()[3] == "wavelength_nm,energy_ev,epsilon_l_per_mol_cm"


def test_the_csv_export_says_so_when_no_energy_shift_is_applied():
    lines = uvvis_csv([Stick(5.0, 0.1)], 0.3, 0.0, header=["job 1"]).splitlines()
    assert lines[2] == "# No energy shift"


def test_a_csv_row_gives_wavelength_energy_and_absorptivity_to_the_stated_digits():
    lines = uvvis_csv([Stick(5.0, 0.1)], 0.3, 0.0, header=["job 1"]).splitlines()
    assert lines[4 + (248 - 190)] == "248.0,4.999363,8989.27"


@pytest.mark.parametrize("call", [
    lambda: nm_to_ev(0.0), lambda: nm_to_ev(-250.0), lambda: ev_to_nm(0.0),
    lambda: ev_to_nm(-5.0), lambda: curve_nm([], 0.3, 0.0, step_nm=0.0),
    lambda: curve_nm([], 0.3, 0.0, step_nm=-1.0), lambda: curve_nm([], 0.3, 0.0, from_nm=0.0),
])
def test_a_zero_or_negative_wavelength_energy_or_step_is_refused(call):
    with pytest.raises(ValueError, match="must be positive"):
        call()


def _jcamp_labels_and_rows(text: str) -> tuple[dict[str, str], list[tuple[float, float]]]:
    labels, rows, table = {}, [], False
    for line in text.splitlines():
        if line.startswith("##"):
            key, _, value = line[2:].partition("=")
            labels[key] = value
            table = key == "XYDATA"
        elif table and line and not line.startswith("$$"):
            x, y = line.split()
            rows.append((float(x), float(y)))
    return labels, rows


def test_the_jcamp_export_gives_wavelength_in_nm_against_molar_absorptivity():
    from qchem_workbench.core.spectrum import uvvis_jcamp

    labels, rows = _jcamp_labels_and_rows(
        uvvis_jcamp([Stick(5.0, 0.1)], 0.3, 0.0, title="water", comments=["job 1"]))
    assert (labels["XUNITS"], labels["YUNITS"], labels["XYDATA"]) == (
        "NANOMETERS", "MOLAR ABSORPTIVITY", "(X++(Y..Y))")
    assert (labels["FIRSTX"], labels["LASTX"], labels["NPOINTS"], len(rows)) == (
        "190.0", "800.0", "611", 611)
    assert rows[248 - 190] == (248.0, 8989.27)
    assert (labels["DELTAX"], labels["OWNER"]) == ("1.0", "")


def test_the_jcamp_export_states_the_width_and_the_shift_in_its_labels():
    from qchem_workbench.core.spectrum import uvvis_jcamp

    text = uvvis_jcamp([Stick(5.0, 0.1)], 0.5, -0.2, title="water", comments=[])
    assert "##$QCW BROADENING=0.5 eV" in text and "##$QCW SHIFT=-0.2 eV" in text
    assert "$$ Uniform energy shift -0.2 eV (an empirical adjustment)" in text
