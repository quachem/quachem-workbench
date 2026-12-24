from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.nmr_level import level_of_calculation, same_level


def level(**nmr):
    return level_of_calculation(resolve(CalculationRequest(task=Task.OPT, nmr=nmr)))


def test_the_default_level_is_b3lyp_pcsseg_2_at_r2scan_3c_structures():
    assert level().label() == "B3LYP/pcSseg-2 at r2SCAN-3c structures"


def test_a_different_nmr_basis_is_a_different_level():
    assert not same_level(level(), level(basis="pcsseg-1"))


def test_a_different_device_is_the_same_level():
    a = level_of_calculation(resolve(CalculationRequest(task=Task.OPT, device="cpu", nmr={})))
    b = level_of_calculation(resolve(CalculationRequest(task=Task.OPT, device="gpu", nmr={})))
    assert same_level(a, b)


def test_a_frequency_job_and_an_optimisation_share_a_level_when_their_grids_match():
    a = level_of_calculation(resolve(CalculationRequest(task=Task.OPT, grid_level=5, nmr={})))
    b = level_of_calculation(resolve(CalculationRequest(task=Task.OPT_FREQ, nmr={})))
    assert same_level(a, b)
