import numpy as np
import pytest

from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import build_states, check_stability, engine_eps, orbital_pairs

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


# The thresholds: TDA, the engines' filter for a kept TDA root (PySCF 2.15.1
# TDBase.positive_eig_threshold); full response, the step's default conv_tol.
TDA = 1e-3
FULL = 1e-5


def _unstable(*args):
    with pytest.raises(CalculationFailed) as caught:
        check_stability(*args)
    assert caught.value.reason == "ground_state_unstable"
    return caught.value


def test_a_negative_triplet_stability_eigenvalue_fails_tdhf_as_an_unstable_ground_state():
    # Ethylene HF/def2-SVP: the lowest triplet eigenvalue of A + B is -0.0015625 hartree.
    failure = _unstable("triplet", "tddft", -0.0015625, True, FULL)
    assert "-0.0425 eV" in failure.message and "triplet" in failure.message


def test_the_full_response_failure_message_does_not_call_the_roots_imaginary():
    failure = _unstable("triplet", "tddft", 0.000005, True, FULL)
    assert "imaginary" not in failure.message


def test_a_triplet_instability_in_full_tddft_suggests_tda_first():
    failure = _unstable("triplet", "tddft", -0.0015625, True, FULL)
    assert 'approximation = "tda"' in failure.suggestions[0]


def test_a_singlet_instability_does_not_suggest_tda():
    failure = _unstable("singlet", "tddft", -0.002, True, FULL)
    assert not any("tda" in s for s in failure.suggestions)


def test_a_tda_root_below_zero_fails_the_step_with_the_tda_message():
    failure = _unstable("triplet", "tda", -0.002, True, TDA)
    assert "Tamm-Dancoff" in failure.message
    assert not any("tda" in s for s in failure.suggestions)


def test_a_positive_tda_root_below_the_engine_threshold_fails_the_step():
    _unstable("triplet", "tda", 0.0009, True, TDA)


def test_a_tda_root_at_the_engine_threshold_passes():
    assert check_stability("triplet", "tda", TDA, True, TDA) is None


def test_a_full_response_eigenvalue_of_0_0009_hartree_passes():
    assert check_stability("triplet", "tddft", 0.0009, True, FULL) is None


def test_the_hf_triplet_of_ethylene_in_ethanol_passes_under_full_response():
    # Probe 3: the lowest triplet eigenvalue of A + B is 1.0033e-3 hartree (0.0273 eV), and
    # the TDHF calculation reports a real lowest triplet at 0.4385 eV.
    assert check_stability("triplet", "tddft", 1.0033e-3, True, FULL) is None


def test_a_full_response_eigenvalue_below_the_residual_tolerance_fails_the_step():
    _unstable("singlet", "tddft", 0.000009, True, FULL)


def test_an_unconverged_eigenvalue_below_the_threshold_still_fails_the_step():
    _unstable("triplet", "tddft", -0.0015625, False, FULL)


def test_an_unconverged_eigenvalue_above_the_threshold_raises_an_engine_error():
    with pytest.raises(RuntimeError, match="stability check did not converge"):
        check_stability("singlet", "tddft", 0.3, False, FULL)


def test_an_unconverged_tda_root_above_the_threshold_is_left_to_the_convergence_check():
    assert check_stability("singlet", "tda", 0.3, False, TDA) is None


def test_unconverged_states_are_built_without_orbital_pairs():
    states = build_states("singlet", *_arrays([0.15, 0.2], [True, False]), MO_OCC, 2)
    assert [(s.converged, len(s.pairs)) for s in states] == [(True, 1), (False, 0)]


class _FakeScf:
    mo_occ = MO_OCC


def _fake_step(monkeypatch, converged, energies_hartree=None, lowest=None, first=0.1):
    """Replace the engine calls in runner.excited: the SCF returns -114.0 hartree, the
    full-response stability check returns the lowest eigenvalue `lowest[spin]` (0.1 hartree
    by default) and each TD run returns `nstates` roots from `first` hartree in steps of 0.05
    with the given convergence flags (as a function of nstates). excited.stability_calls
    records the spin and the number of TD roots each stability check starts from."""
    from qchem_workbench.runner import excited

    lowest = {"singlet": 0.1, "triplet": 0.1, **(lowest or {})}
    excited.stability_calls = []

    def stability(mf, step, *, spin, device, xy):
        excited.stability_calls.append((spin, len(xy)))
        return lowest[spin], True

    monkeypatch.setattr(excited, "response_stability", stability)

    monkeypatch.setattr(excited, "build_uv_vis_scf", lambda molecule, step, device: _FakeScf())
    monkeypatch.setattr(excited, "run_scf", lambda mf: -114.0)
    # The host has no PySCF; the engine test checks the real Λ.
    excited.lambda_calls = []

    def fake_lambda(mf, xy, approximation):
        excited.lambda_calls.append(len(xy))
        return [0.5] * len(xy)

    monkeypatch.setattr(excited, "overlap_lambda", fake_lambda)

    def run(mf, step, *, spin, nstates):
        e = np.array([first + 0.05 * k for k in range(nstates)])
        x = np.array([[0.0, 0.0], [1.0, 0.0]])
        return (e, np.full(nstates, 0.1), np.zeros((nstates, 3)), [(x, None)] * nstates,
                np.array(converged(nstates)), None)

    monkeypatch.setattr(excited, "run_excitations", run)
    return excited


def _step(**uv_vis):
    from qchem_workbench.core.calculation import CalculationRequest, Task, resolve

    return resolve(CalculationRequest(task=Task.SINGLE_POINT,
                                      uv_vis={"basis": "def2-svp", **uv_vis})).uv_vis


def test_an_unconverged_reported_state_fails_the_step_and_the_partial_block_keeps_exactly_the_converged_states(  # noqa: E501
        monkeypatch, water):
    # 5 states and 3 extra roots; states 2 and 4 did not converge.
    excited = _fake_step(monkeypatch, lambda n: [True, False, True, False, True, True, True,
                                                 True])
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert caught.value.reason == "excited_states_not_converged"
    assert caught.value.message.startswith("2 of the 5 requested excited states")
    assert [s.index for s in caught.value.partial_excited_states.states] == [1, 3, 5]
    # Λ is computed for the 3 converged reported states only
    assert excited.lambda_calls == [3]


def test_unconverged_states_have_no_lambda_and_converged_ones_have_one(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True, False, True, True, True, True, True, True])
    states = excited._spin_states(excited.build_uv_vis_scf(water, None, "cpu"),
                                  _step(states=5), "singlet", "cpu")[0]
    assert [s.overlap_lambda for s in states] == [0.5, None, 0.5, 0.5, 0.5]
    assert excited.lambda_calls == [4]


def test_unconverged_extra_states_count_only_the_extra_roots_when_min_wavelength_raised_the_count(  # noqa: E501
        monkeypatch, water):
    # Roots at 0.10 + 0.05 k hartree; 185 nm (6.70 eV) is first reached by root 4 (6.80 eV).
    # The first run (5 roots) reports 2 below it, so the count doubles to 10 and 4 are
    # reported. Roots 5 to 7 are neither reported nor extra; the extra roots are 8 to 10, and
    # one of them did not converge.
    def converged(n):
        return [True] * n if n == 5 else [True] * 4 + [False] * 3 + [False, True, True]

    excited = _fake_step(monkeypatch, converged)
    block = excited.excited_states(water, _step(states=2, min_wavelength_nm=185.0), "cpu",
                                   "cpu", None, None, None)
    assert (len(block.states), block.states_computed, block.unconverged_extra_states) == (4, 10, 1)


def test_an_unstable_reference_fails_the_step_and_reports_no_states(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n, lowest={"singlet": -0.002})
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert caught.value.reason == "ground_state_unstable"
    assert caught.value.partial_excited_states is None


def test_the_stability_check_starts_from_every_root_of_the_last_td_calculation(
        monkeypatch, water):
    # 2 states and 3 extra roots; 185 nm needs root 4, so the second run computes 10 roots.
    excited = _fake_step(monkeypatch, lambda n: [True] * n)
    excited.excited_states(water, _step(states=2, min_wavelength_nm=185.0), "cpu", "cpu",
                           None, None, None)
    assert excited.stability_calls == [("singlet", 10)]


def test_with_both_spins_a_triplet_instability_fails_the_step(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n, lowest={"triplet": -0.0015625})
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5, spin="both"), "cpu", "cpu", None, None,
                               None)
    assert caught.value.reason == "ground_state_unstable" and "triplet" in caught.value.message
    assert [spin for spin, _ in excited.stability_calls] == ["singlet", "triplet"]


def test_a_tda_step_fails_on_its_own_lowest_root_and_runs_no_separate_check(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n, first=-0.002)
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5, approximation="tda"), "cpu", "cpu", None,
                               None, None)
    assert caught.value.reason == "ground_state_unstable"
    assert "-0.0544 eV" in caught.value.message
    assert excited.stability_calls == []


def test_a_stable_tda_step_runs_no_separate_check(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n)
    block = excited.excited_states(water, _step(states=5, approximation="tda"), "cpu", "cpu",
                                   None, None, None)
    assert len(block.states) == 5 and excited.stability_calls == []


def test_a_stable_reference_reports_the_states_of_each_spin(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n)
    block = excited.excited_states(water, _step(states=5, spin="both"), "cpu", "cpu", None,
                                   None, None)
    assert [s.spin for s in block.states] == ["singlet"] * 5 + ["triplet"] * 5


class _GpuPcm:
    """GPU4PySCF 1.9.2's PCM: eps stays None after the solvent is named, and get_eps() returns
    eps when it is set and otherwise the static constant from the solvent table."""

    def __init__(self, eps=None):
        self.eps = eps

    def get_eps(self):
        return 24.852 if self.eps is None else self.eps


class _CpuPcm:
    """PySCF 2.15.1's PCM: no get_eps(), and eps is stored when the solvent is named."""

    def __init__(self, eps):
        self.eps = eps


def test_engine_eps_reads_get_eps_when_the_gpu_solvent_object_leaves_eps_unset():
    assert engine_eps(_GpuPcm()) == 24.852


def test_engine_eps_reads_the_optical_constant_the_gpu_td_object_sets_in_eps():
    assert engine_eps(_GpuPcm(eps=1.852321)) == 1.852321


def test_engine_eps_reads_eps_from_a_cpu_solvent_object_without_get_eps():
    assert engine_eps(_CpuPcm(24.852)) == 24.852


def test_engine_eps_is_none_when_the_solvent_object_has_no_constant():
    assert engine_eps(_CpuPcm(None)) is None


class _FailingTd:
    """A TD object whose solve raises `error`, or returns the energies `e` (hartree)."""

    def __init__(self, error=None, e=None):
        self.error, self.e = error, e

    def kernel(self):
        if self.error is not None:
            raise self.error


def _run_with(monkeypatch, td, approximation="tddft"):
    from qchem_workbench.runner import excited

    monkeypatch.setattr(excited, "_td", lambda mf, step, spin: td)
    return excited.run_excitations(None, _step(approximation=approximation), spin="singlet",
                                   nstates=8)


def _complex_unstable(monkeypatch, td):
    with pytest.raises(CalculationFailed) as caught:
        _run_with(monkeypatch, td)
    assert caught.value.reason == "ground_state_unstable"
    assert "complex orbital rotations" in caught.value.message
    assert 'approximation = "tda"' in caught.value.suggestions[0]


def test_a_cpu_cholesky_failure_of_a_minus_b_fails_the_step_as_an_unstable_ground_state(
        monkeypatch):
    # PySCF 2.15.1: scipy.linalg.cholesky raises numpy's LinAlgError.
    _complex_unstable(monkeypatch, _FailingTd(np.linalg.LinAlgError(
        "2-th leading minor of the array is not positive definite")))


def test_the_gpu_error_for_a_minus_b_fails_the_step_as_an_unstable_ground_state(monkeypatch):
    # GPU4PySCF 1.9.2 raises this when the subspace matrix has an eigenvalue below -1e-4.
    _complex_unstable(monkeypatch, _FailingTd(RuntimeError(
        "GGT matrix is not positive definite.\nSCF not correctly converged is likely to "
        "cause this error.\n")))


def test_non_finite_full_response_energies_fail_the_step_as_an_unstable_ground_state(
        monkeypatch):
    # GPU4PySCF 1.9.2 continues with NaN when CuPy's Cholesky factorisation fails quietly.
    _complex_unstable(monkeypatch, _FailingTd(e=np.array([np.nan, 0.2])))


def test_non_finite_tda_energies_raise_an_engine_error(monkeypatch):
    with pytest.raises(RuntimeError, match="non-finite excitation energies"):
        _run_with(monkeypatch, _FailingTd(e=np.array([np.nan, 0.2])), approximation="tda")


def test_another_runtime_error_of_the_td_solve_stays_an_engine_error(monkeypatch):
    with pytest.raises(RuntimeError, match="out of memory"):
        _run_with(monkeypatch, _FailingTd(RuntimeError("out of memory")))
