from pathlib import Path

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.errors import SettingError
from qchem_workbench.core.inputfile import parse_job_input
from qchem_workbench.core.nmr_step import check_nmr_basis_covers


def nmr(**step):
    return resolve(CalculationRequest(task=Task.OPT, nmr=step)).nmr


def test_an_empty_nmr_step_resolves_to_b3lyp_pcsseg_2_giao_on_grid_3():
    s = nmr()
    assert {
        k: s[k].value
        for k in ("method", "basis", "gauge", "grid_level", "density_fitting", "shift_nuclei")
    } == {
        "method": "b3lyp",
        "basis": "pcsseg-2",
        "gauge": "giao",
        "grid_level": 3,
        "density_fitting": False,
        "shift_nuclei": ("H", "C"),
    }


def test_every_nmr_default_records_its_source_and_the_chemistry_ones_are_provisional():
    s = nmr()
    assert all(v.source.strip() for v in s.values())
    for key in ("method", "basis", "gauge", "density_fitting", "shift_nuclei"):
        assert s[key].provisional, key


def test_pbe0_d3bj_resolves_to_pbe0_and_records_the_resolution():
    s = nmr(method="PBE0-D3(BJ)")
    assert s["method"].value == "pbe0" and "dispersion" in s["method_resolution"].value


def test_r2scan_3c_is_refused_for_the_nmr_step():
    with pytest.raises(SettingError, match="meta-GGA"):
        nmr(method="r2scan-3c")


def test_a_frequency_job_keeps_grid_level_3_for_its_nmr_step():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ, nmr={}))
    assert (calc.value("grid_level"), calc.nmr["grid_level"].value) == (5, 3)


def test_a_molecule_with_iodine_is_refused_in_pcsseg_2_with_def2_tzvp_suggested():
    with pytest.raises(SettingError, match="does not cover I.*def2-TZVP"):
        check_nmr_basis_covers(nmr(), ["C", "H", "I"])


def test_the_job_file_reads_the_nmr_sub_table():
    job = parse_job_input(
        '[calculation]\ntask = "opt"\n[calculation.nmr]\nbasis = "pcSseg-1"\n'
        '[[molecule]]\nname = "x"\nsmiles = "CC(C)=O"\n',
        Path("job.toml"),
    )
    assert job.calculation.nmr.basis == "pcSseg-1"


def test_an_unknown_key_in_the_nmr_sub_table_is_refused():
    with pytest.raises(Exception, match="reference"):
        nmr(reference="tms")


def test_a_job_with_both_property_steps_resolves_each_with_its_own_method():
    calc = resolve(CalculationRequest(task=Task.OPT, uv_vis={}, nmr={}))
    assert (calc.uv_vis["method"].value, calc.nmr["method"].value) == ("cam-b3lyp", "b3lyp")


def test_the_nmr_provisional_defaults_are_listed_with_their_step_prefix():
    assert "nmr.basis" in resolve(CalculationRequest(task=Task.OPT, nmr={})).provisional_defaults()


def test_a_job_input_whose_nmr_basis_misses_an_element_is_refused_before_submission(tmp_path):
    from qchem_workbench.cli.job_cmds import _check_calculation

    job = parse_job_input(
        '[calculation]\ntask = "opt"\n[calculation.nmr]\n'
        '[[molecule]]\nname = "x"\nsmiles = "CI"\n',
        Path("job.toml"),
    )
    with pytest.raises(SettingError, match="pcSseg-2 does not cover I"):
        _check_calculation(job, None)


def test_the_nmr_step_converges_its_scf_to_1e_10_hartree_and_1e_6_in_gradient_by_default():
    calc = resolve(CalculationRequest(task=Task.OPT, scf_conv_tol=1e-8, nmr={}))
    assert (calc.value("scf_conv_tol"), calc.nmr["scf_conv_tol"].value,
            calc.nmr["scf_conv_tol_grad"].value) == (1e-8, 1e-10, 1e-6)
    assert calc.nmr["scf_conv_tol"].provisional and calc.nmr["scf_conv_tol_grad"].provisional


def test_the_nmr_step_takes_its_own_scf_tolerance_from_the_job_file():
    assert nmr(scf_conv_tol=1e-10)["scf_conv_tol"].value == 1e-10
