import pytest
from pydantic import ValidationError

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.defaults import DEFAULTS
from qchem_workbench.core.errors import SettingError, UnknownMethodError


def test_unspecified_method_resolves_to_r2scan3c_from_the_defaults_table():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ))
    method = calc.settings["method"]
    assert method.value == "r2scan-3c"
    assert method.origin == "default"
    assert "Grimme" in method.source
    assert method.provisional is True


def test_r2scan3c_basis_is_fixed_by_the_method_definition():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT))
    assert calc.value("basis") == "def2-mtzvpp"
    assert calc.settings["basis"].origin == "method"
    assert calc.value("density_fitting") is True


def test_r2scan3c_with_a_different_basis_is_rejected():
    with pytest.raises(SettingError, match="r2SCAN-3c is defined with def2-mTZVPP"):
        resolve(CalculationRequest(task=Task.SINGLE_POINT, basis="def2-svp"))


def test_user_supplied_value_is_marked_as_set_by_the_user():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, scf_conv_tol=1e-10))
    assert calc.value("scf_conv_tol") == 1e-10
    assert calc.settings["scf_conv_tol"].origin == "user"
    assert calc.settings["scf_conv_tol"].provisional is False


def test_dft_method_takes_the_default_basis_def2_tzvp():
    calc = resolve(CalculationRequest(task=Task.FREQ, method="B3LYP-D3BJ"))
    assert calc.value("method") == "b3lyp-d3bj"
    assert calc.value("basis") == "def2-tzvp"
    assert calc.value("density_fitting") is False


def test_unknown_method_error_lists_the_available_methods():
    available = "b3lyp-d3bj, hf, pbe0-d3bj, pbe0-d3zero, r2scan-3c, wb97x-3c, wb97x-v"
    with pytest.raises(UnknownMethodError, match=available):
        resolve(CalculationRequest(task=Task.SINGLE_POINT, method="m06-2x"))


def test_resolved_calculation_survives_a_json_round_trip():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ))
    again = type(calc).model_validate_json(calc.model_dump_json())
    assert again == calc


def test_provisional_defaults_lists_only_unchanged_provisional_settings():
    calc = resolve(CalculationRequest(task=Task.OPT, scf_conv_tol=1e-10))
    names = calc.provisional_defaults()
    assert "method" in names and "scf_conv_tol" not in names and "basis" not in names


def test_wb97x_3c_density_fitting_is_listed_as_a_provisional_workbench_choice():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="wb97x-3c"))
    assert calc.settings["density_fitting"].provisional is True
    assert "density_fitting" in calc.provisional_defaults()


def test_r2scan3c_density_fitting_is_part_of_the_method_and_not_provisional():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT))
    assert calc.settings["density_fitting"].provisional is False
    assert "density_fitting" not in calc.provisional_defaults()


def test_changing_a_resolved_setting_does_not_change_the_defaults_table():
    calc = resolve(CalculationRequest(task=Task.OPT))
    calc.value("opt_convergence")["convergence_energy"] = 1.0
    assert DEFAULTS["opt_convergence"].value["convergence_energy"] == 1e-6


def test_display_name_resolves_to_the_canonical_method():
    assert resolve(CalculationRequest(task=Task.OPT, method="B3LYP-D3(BJ)")).value(
        "method") == "b3lyp-d3bj"
    assert resolve(CalculationRequest(task=Task.OPT, method="ωB97X-3c")).value(
        "method") == "wb97x-3c"


def test_fixed_basis_accepts_its_display_name():
    for basis in ("vDZP", "grimme vdzp"):
        calc = resolve(CalculationRequest(task=Task.OPT, method="wb97x-3c", basis=basis))
        assert calc.value("basis") == "grimme vdzp"


def test_empty_method_name_is_rejected():
    with pytest.raises(ValidationError):
        CalculationRequest(task=Task.OPT, method="")


def test_non_positive_scf_tolerance_is_rejected():
    with pytest.raises(ValidationError):
        CalculationRequest(task=Task.OPT, scf_conv_tol=0)


def test_user_supplied_basis_for_a_dft_method_is_marked_as_set_by_the_user():
    calc = resolve(CalculationRequest(task=Task.OPT, method="b3lyp-d3bj", basis="def2-SVP"))
    assert calc.value("basis") == "def2-svp"
    assert calc.settings["basis"].origin == "user"


def test_r2scan3c_frequency_task_uses_grid_level_5_from_the_method():
    calc = resolve(CalculationRequest(task=Task.FREQ))
    grid = calc.settings["grid_level"]
    assert grid.value == 5
    assert grid.origin == "method"
    assert grid.provisional is True
    assert "grids.level {grids.level} may not be dense enough" in grid.source
    assert "grid_level" in calc.provisional_defaults()


def test_r2scan3c_opt_freq_task_uses_grid_level_5_from_the_method():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ))
    assert calc.value("grid_level") == 5
    assert calc.settings["grid_level"].origin == "method"


def test_r2scan3c_single_point_keeps_the_default_grid_level_3():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT))
    assert calc.value("grid_level") == 3
    assert calc.settings["grid_level"].origin == "default"


def test_r2scan3c_optimisation_keeps_the_default_grid_level_3():
    calc = resolve(CalculationRequest(task=Task.OPT))
    assert calc.value("grid_level") == 3
    assert calc.settings["grid_level"].origin == "default"


def test_user_set_grid_level_wins_over_the_r2scan3c_frequency_grid():
    calc = resolve(CalculationRequest(task=Task.FREQ, grid_level=4))
    assert calc.value("grid_level") == 4
    assert calc.settings["grid_level"].origin == "user"
    assert calc.settings["grid_level"].provisional is False


@pytest.mark.parametrize("method", ["b3lyp-d3bj", "pbe0-d3bj", "wb97x-3c", "wb97x-v", "hf"])
def test_other_methods_keep_the_default_grid_level_3_for_frequencies(method):
    calc = resolve(CalculationRequest(task=Task.FREQ, method=method))
    assert calc.value("grid_level") == 3
    assert calc.settings["grid_level"].origin == "default"


def test_a_misspelled_basis_set_is_rejected_when_the_calculation_is_resolved():
    from qchem_workbench.core.basis import UnknownBasisError

    with pytest.raises(UnknownBasisError, match="def2-svvp"):
        resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj",
                                   basis="def2-svvp"))


def test_core_potentials_from_the_basis_definition_are_a_provisional_default_for_a_plain_basis():
    ecp = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj")).settings["ecp"]
    assert ecp.value == "basis-defined"
    assert ecp.origin == "default" and ecp.provisional is True
    assert "basis-set-exchange" in ecp.source


def test_a_method_with_a_fixed_basis_takes_its_core_potentials_from_its_own_definition():
    ecp = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="wb97x-3c")).settings["ecp"]
    assert ecp.value == "method-defined"
    assert ecp.origin == "method" and ecp.provisional is False
