from qchem_workbench.runner.errors import CalculationFailed


def test_calculation_failed_carries_its_partial_molecule():
    marker = object()
    err = CalculationFailed("optimisation_not_converged", "msg", partial_molecule=marker)
    assert err.partial_molecule is marker
    assert CalculationFailed("r", "m").partial_molecule is None
