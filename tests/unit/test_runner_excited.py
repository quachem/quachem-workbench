import numpy as np
import pytest

from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import build_states, orbital_pairs

# Two occupied and two virtual orbitals: HOMO is index 1 and LUMO index 2.
MO_OCC = np.array([2.0, 2.0, 0.0, 0.0])
# X² − Y² per pair: 0.49 (HOMO → LUMO), 0.01 (HOMO−1 → LUMO+1) and -0.04 (HOMO → LUMO+1).
# Normalising these as they are would give HOMO → LUMO 0.49 / 0.46 = 1.065.
X = np.array([[0.0, 0.1], [0.7, 0.0]])
Y = np.array([[0.0, 0.0], [0.0, 0.2]])


def test_a_negative_x2_minus_y2_term_counts_as_zero_so_the_weights_stay_in_0_to_1_and_sum_to_1():
    [pairs] = orbital_pairs([(X, Y)], MO_OCC, threshold=0.01)
    assert [(p.label, p.weight) for p in pairs] == [
        ("HOMO → LUMO", pytest.approx(0.98)), ("HOMO−1 → LUMO+1", pytest.approx(0.02))]
    assert all(0 <= p.weight <= 1 for p in pairs)
    assert sum(p.weight for p in pairs) == pytest.approx(1.0)


def test_tda_pair_weights_are_the_squared_amplitudes_normalised():
    [pairs] = orbital_pairs([(np.array([[0.6, 0.0], [0.0, 0.8]]), None)], MO_OCC)
    assert [(p.label, p.weight) for p in pairs] == [
        ("HOMO → LUMO+1", pytest.approx(0.64)), ("HOMO−1 → LUMO", pytest.approx(0.36))]


def _arrays(energies, converged):
    e = np.array(energies)
    return (e, np.zeros_like(e), np.zeros((len(e), 3)), [(X, Y)] * len(e), np.array(converged))


def test_a_negative_excitation_energy_fails_the_job_as_an_unstable_ground_state():
    with pytest.raises(CalculationFailed) as caught:
        build_states("triplet", *_arrays([-0.01, 0.15], [True, True]), MO_OCC, 2)
    assert caught.value.reason == "ground_state_unstable"
    assert "negative excitation energy" in caught.value.message
    assert any("TDA" in s or "tda" in s for s in caught.value.suggestions)


def test_unconverged_states_are_built_without_orbital_pairs():
    states = build_states("singlet", *_arrays([0.15, 0.2], [True, False]), MO_OCC, 2)
    assert [(s.converged, len(s.pairs)) for s in states] == [(True, 1), (False, 0)]
