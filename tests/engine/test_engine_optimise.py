import math

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.optimise import optimise


def oh_distance(mol):
    (ox, oy, oz), (hx, hy, hz) = mol.coordinates_angstrom[0], mol.coordinates_angstrom[1]
    return math.dist((ox, oy, oz), (hx, hy, hz))


def test_r2scan3c_water_optimises_to_the_probe_bond_length(water):
    calc = resolve(CalculationRequest(task=Task.OPT))
    result = optimise(water, calc, "cpu")
    # Probe geometry gives an O-H distance of 0.96173 angstrom.
    assert oh_distance(result) == pytest.approx(0.96173, abs=1e-3)
    assert result.parent_hash == water.content_hash


def test_optimisation_that_runs_out_of_steps_is_reported_as_not_converged(water):
    # Coordinates are in Angstrom.
    stretched = water.with_coordinates([(0, 0, 0.1173), (0, 1.2, -0.6), (0, -1.2, -0.6)])
    calc = resolve(CalculationRequest(task=Task.OPT, opt_max_steps=1))
    with pytest.raises(CalculationFailed) as info:
        optimise(stretched, calc, "cpu")
    assert info.value.reason == "optimisation_not_converged"
    assert info.value.partial_molecule is not None
    assert info.value.partial_molecule.parent_hash == stretched.content_hash


def test_scf_failure_during_optimisation_is_reported_as_scf_not_converged(water):
    calc = resolve(CalculationRequest(task=Task.OPT, scf_max_cycle=1))
    with pytest.raises(CalculationFailed) as info:
        optimise(water, calc, "cpu")
    assert info.value.reason == "scf_not_converged"
