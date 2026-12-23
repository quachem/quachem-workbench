# tests/unit/test_ts_settings.py
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.errors import SettingError
from qchem_workbench.core.paths import measure
from qchem_workbench.core.ts_settings import check_scan_atoms

WATER = ((0, 0, 0.1173), (0, 0.7572, -0.4692), (0, -0.7572, -0.4692))
SCAN_OH = {
    "coordinates": [{"kind": "distance", "atoms": [1, 2], "start": 0.9, "stop": 1.1, "points": 3}]
}


def test_a_ts_job_resolves_irc_on_with_300_steps_and_no_restarts_each_provisional():
    calc = resolve(CalculationRequest(task=Task.TS))
    assert {k: calc.ts[k].value for k in ("irc", "irc_max_steps", "hessian_restarts")} == {
        "irc": True,
        "irc_max_steps": 300,
        "hessian_restarts": 0,
    }
    assert all(calc.ts[k].provisional for k in ("irc", "irc_max_steps", "hessian_restarts"))
    assert calc.ts["imaginary_noise_threshold_cm1"].value == 50.0


def test_a_ts_job_with_r2scan_3c_uses_the_hessian_grid_level_5():
    assert resolve(CalculationRequest(task=Task.TS)).value("grid_level") == 5


def test_a_scan_job_keeps_the_grid_level_3_because_it_computes_no_hessian():
    assert resolve(CalculationRequest(task=Task.SCAN, scan=SCAN_OH)).value("grid_level") == 3


def test_a_scan_job_without_its_section_is_refused_with_the_reason():
    with pytest.raises(SettingError, match=r"\[calculation.scan\]"):
        resolve(CalculationRequest(task=Task.SCAN))


def test_a_ts_section_on_an_opt_job_is_refused():
    with pytest.raises(SettingError, match='task = "ts"'):
        resolve(CalculationRequest(task=Task.OPT, ts={"irc": False}))


def test_a_property_step_on_a_ts_job_is_refused_with_the_reason():
    with pytest.raises(SettingError, match="runs at a minimum"):
        resolve(CalculationRequest(task=Task.TS, uv_vis={}))


def test_a_dihedral_with_a_repeated_atom_is_refused_naming_the_atoms():
    bad = {
        "coordinates": [
            {"kind": "dihedral", "atoms": [1, 2, 2, 4], "start": 0, "stop": 180, "points": 7}
        ]
    }
    with pytest.raises(SettingError, match="1, 2, 2, 4"):
        resolve(CalculationRequest(task=Task.SCAN, scan=bad))


def test_a_scan_with_more_than_441_points_is_refused():
    big = {
        "coordinates": [
            {"kind": "distance", "atoms": [1, 2], "start": 1, "stop": 2, "points": 51},
            {"kind": "distance", "atoms": [2, 3], "start": 1, "stop": 2, "points": 51},
        ]
    }
    with pytest.raises(SettingError, match="2601 points"):
        resolve(CalculationRequest(task=Task.SCAN, scan=big))


def test_an_atom_number_beyond_the_molecule_is_refused(water):
    calc = resolve(
        CalculationRequest(
            task=Task.SCAN,
            scan={
                "coordinates": [
                    {"kind": "distance", "atoms": [1, 9], "start": 1, "stop": 2, "points": 3}
                ]
            },
        )
    )
    with pytest.raises(SettingError, match="Atom 9 is not in this molecule, which has 3 atoms"):
        check_scan_atoms(water, calc.scan)


def test_the_water_o_h_distance_and_angle_are_measured_with_1_based_atoms():
    assert measure("distance", (1, 2), WATER) == pytest.approx(0.9577755948028744, rel=1e-12)
    assert measure("angle", (2, 1, 3), WATER) == pytest.approx(104.47983881836642, rel=1e-12)


def test_interpolation_is_refused_with_the_reason():
    with pytest.raises(SettingError, match="nudged elastic band"):
        resolve(CalculationRequest(task=Task.TS, ts={"guess": "interpolate"}))
