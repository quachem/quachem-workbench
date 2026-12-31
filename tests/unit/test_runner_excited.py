from types import SimpleNamespace

import numpy as np
import pytest

from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import (
    A_PLUS_B_TOLERANCE,
    SubspaceRecord,
    UnstableReference,
    build_states,
    check_tda_lowest_root,
    davidson_space_inc,
    engine_eps,
    orbital_pairs,
    watch_subspace_solver,
)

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


def _tda_failure(lowest):
    with pytest.raises(CalculationFailed) as caught:
        check_tda_lowest_root("triplet", lowest)
    assert caught.value.reason == "ground_state_unstable"
    assert caught.value.suggestions == [
        "Check the ground state: the structure, the charge and the method."]
    return caught.value


def test_a_tda_root_below_zero_fails_the_step_as_an_unstable_ground_state():
    failure = _tda_failure(-0.002)
    assert "-0.0544 eV, below zero" in failure.message
    assert "unstable" in failure.message


def test_a_positive_tda_root_below_the_threshold_fails_the_step_without_calling_it_unstable():
    # 0.0009 hartree = 0.0245 eV; the threshold is 1e-3 hartree = 0.0272 eV.
    failure = _tda_failure(0.0009)
    assert "0.0245 eV, below the workbench's limit of 0.0272 eV" in failure.message
    assert "unstable" not in failure.message


def test_a_tda_root_at_the_threshold_passes():
    assert check_tda_lowest_root("triplet", 1e-3) is None



def test_unconverged_states_are_built_without_orbital_pairs():
    states = build_states("singlet", *_arrays([0.15, 0.2], [True, False]), MO_OCC, 2)
    assert [(s.converged, len(s.pairs)) for s in states] == [(True, 1), (False, 0)]


class _FakeScf:
    mo_occ = MO_OCC


def _fake_step(monkeypatch, converged, unstable=(), first=0.1):
    """Replace the engine calls in runner.excited: the SCF returns -114.0 hartree and each TD
    run returns `nstates` roots from `first` hartree in steps of 0.05 with the given
    convergence flags (as a function of nstates), or, for a spin in `unstable`, fails as a
    full-response calculation that dropped a root. excited.run_calls records the spin and
    state count of each TD run."""
    from qchem_workbench.runner import excited

    excited.run_calls = []

    monkeypatch.setattr(excited, "build_uv_vis_scf", lambda molecule, step, device: _FakeScf())
    monkeypatch.setattr(excited, "run_scf", lambda mf: -114.0)
    # The host has no PySCF; the engine test checks the real Λ.
    excited.lambda_calls = []

    def fake_lambda(mf, xy, approximation):
        excited.lambda_calls.append(len(xy))
        return [0.5] * len(xy)

    monkeypatch.setattr(excited, "overlap_lambda", fake_lambda)

    def run(mf, step, *, spin, nstates, device):
        excited.run_calls.append((spin, nstates))
        if spin in unstable:
            raise excited._instability(spin, SubspaceRecord(calls=3, dropped=1))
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
    # 5 states and 3 extra roots; states 2 and 4 do not converge in any run.
    excited = _fake_step(monkeypatch, lambda n: [True, False, True, False] + [True] * (n - 4))
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert caught.value.reason == "excited_states_not_converged"
    assert caught.value.message.startswith("2 of the 5 requested excited states")
    assert [s.index for s in caught.value.partial_excited_states.states] == [1, 3, 5]
    # Λ is computed for the 3 converged reported states only, in the first run and each retry
    assert excited.lambda_calls == [3, 3, 3]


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
    excited = _fake_step(monkeypatch, lambda n: [True] * n, unstable={"singlet"})
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert caught.value.reason == "ground_state_unstable"
    assert caught.value.partial_excited_states is None


def test_with_both_spins_a_triplet_instability_fails_the_step(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n, unstable={"triplet"})
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5, spin="both"), "cpu", "cpu", None, None,
                               None)
    assert caught.value.reason == "ground_state_unstable" and "triplet" in caught.value.message
    assert excited.run_calls == [("singlet", 8), ("triplet", 8)]


def test_a_tda_step_fails_on_its_own_lowest_root(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n, first=-0.002)
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5, approximation="tda"), "cpu", "cpu", None,
                               None, None)
    assert caught.value.reason == "ground_state_unstable"
    assert "-0.0544 eV" in caught.value.message


def test_a_stable_reference_reports_the_states_of_each_spin(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n)
    block = excited.excited_states(water, _step(states=5, spin="both"), "cpu", "cpu", None,
                                   None, None)
    assert [s.spin for s in block.states] == ["singlet"] * 5 + ["triplet"] * 5


def test_the_block_records_the_states_the_solver_followed(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n)
    block = excited.excited_states(water, _step(states=10), "cpu", "cpu", None, None, None)
    assert (block.states_computed, block.solver_states) == (13, 26)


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


class _FakeLrEig:
    """A stand-in for the engines' _lr_eig module. Its subspace solver takes ω² of the
    subspace from `omega2` (one value per row of `a`) and, like the engines' function, drops
    the values at or below zero and returns the first `nroots` of the rest, or raises `error`.
    `requested` records the nroots of each call. MAX_SPACE_INC starts as GPU4PySCF 1.9.2's
    None."""

    def __init__(self, omega2=(0.04, 0.09, 0.16, 0.25), error=None):
        self.omega2, self.error, self.requested = omega2, error, []
        self.TDDFT_subspace_eigen_solver = self.solve
        self.MAX_SPACE_INC = None

    def solve(self, a, b, sigma, pi, nroots):
        self.requested.append(nroots)
        if self.error is not None:
            raise self.error
        w2 = np.array(self.omega2, dtype=float)
        if np.any(w2 <= 0):
            w2 = w2[w2 > 0]
        w2 = w2[:nroots]
        x = np.eye(a.shape[0])[:, :w2.size]
        return np.sqrt(w2), x, np.zeros_like(x)


# The projected a and b of a 4-dimensional subspace: a − b is positive definite for
# B_STABLE (eigenvalues 1) and has the eigenvalue -1 for B_COMPLEX.
SUBSPACE = np.eye(4)
B_STABLE = np.zeros((4, 4))
B_COMPLEX = 2 * np.eye(4)


def solve_watched(module, b=B_STABLE, nroots=2):
    return module.TDDFT_subspace_eigen_solver(SUBSPACE, b, None, None, nroots)


def test_the_watched_solver_asks_for_every_root_and_returns_the_roots_the_engine_would_return():
    module = _FakeLrEig()
    expected = module.solve(SUBSPACE, B_STABLE, None, None, 2)
    with watch_subspace_solver(module) as record:
        omega, x, y = solve_watched(module)
    assert module.requested == [2, 4]
    assert np.array_equal(omega, [0.2, 0.3]) and np.array_equal(omega, expected[0])
    assert np.array_equal(x, expected[1]) and np.array_equal(y, expected[2])
    assert (record.calls, record.dropped, record.failure) == (1, 0, None)


# a + b with the eigenvalue -1 (a negative direction of A + B) and with a zero eigenvalue (the
# zero mode of a linearly dependent trial space): a = I, b = diag(-2, 0, 0, 0) or diag(-1, 0..).
B_NEGATIVE_PLUS = np.diag([-2.0, 0.0, 0.0, 0.0])
B_ZERO_PLUS = np.diag([-1.0, 0.0, 0.0, 0.0])


def test_a_dropped_root_with_a_negative_a_plus_b_is_recorded_and_stops_the_calculation():
    module = _FakeLrEig(omega2=(-0.001, 0.04, 0.09, 0.16))
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, B_NEGATIVE_PLUS)
    assert (record.calls, record.dropped, record.failure) == (1, 1, None)


def test_a_dropped_root_of_a_dependent_trial_space_is_not_an_instability():
    # a + b has a zero eigenvalue and none below it: the dropped root is a zero mode of a
    # linearly dependent subspace, and the positive roots are returned as the engine gave them.
    module = _FakeLrEig(omega2=(0.0, 0.04, 0.09, 0.16))
    with watch_subspace_solver(module) as record:
        omega, x, y = solve_watched(module, B_ZERO_PLUS)
    assert np.allclose(omega, [0.2, 0.3])
    assert (record.calls, record.dropped, record.zero_modes, record.failure) == (1, 0, 1, None)


def test_a_dropped_zero_mode_in_a_symmetry_sector_returns_every_root_the_sector_asked_for():
    # real_eig solves each symmetry sector for all of its roots (nroots = the sector's size) and
    # stores them in a slice of that size. The zero mode comes back last, above every positive
    # root, with zero vectors, so the solver never follows it.
    module = _FakeLrEig(omega2=(0.0, 0.04, 0.09, 0.16))
    with watch_subspace_solver(module) as record:
        omega, x, y = module.TDDFT_subspace_eigen_solver(SUBSPACE, B_ZERO_PLUS, None, None, 4)
    assert omega.shape == (4,) and x.shape == (4, 4) and y.shape == (4, 4)
    assert np.allclose(omega, [0.2, 0.3, 0.4, 1000.0])
    assert not np.any(x[:, 3]) and not np.any(y[:, 3])
    assert record.zero_modes == 1


def test_a_dropped_root_with_a_plus_b_just_inside_the_tolerance_is_not_an_instability():
    module = _FakeLrEig(omega2=(-1e-12, 0.04, 0.09, 0.16))
    b = np.diag([-1.0 - 0.5 * A_PLUS_B_TOLERANCE, 0.0, 0.0, 0.0])
    with watch_subspace_solver(module) as record:
        solve_watched(module, b)
    assert (record.dropped, record.zero_modes) == (0, 1)


def test_a_dropped_root_with_a_plus_b_just_below_the_tolerance_is_an_instability():
    module = _FakeLrEig(omega2=(-1e-12, 0.04, 0.09, 0.16))
    b = np.diag([-1.0 - 2 * A_PLUS_B_TOLERANCE, 0.0, 0.0, 0.0])
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, b)
    assert record.dropped == 1


def test_a_slightly_negative_a_plus_b_is_an_instability_and_not_a_zero_mode():
    # Nitrosomethane, PBE0/def2-TZVP triplets: the projected A + B has the eigenvalue
    # -7e-6 hartree in an orthonormal trial space, and dropping its root as a zero mode left the
    # lowest triplet state out of the spectrum.
    module = _FakeLrEig(omega2=(-1e-6, 0.04, 0.09, 0.16))
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, np.diag([-1.000007, 0.0, 0.0, 0.0]))
    assert (record.dropped, record.zero_modes) == (1, 0)


def test_a_cholesky_failure_with_a_negative_a_minus_b_is_recorded_as_a_complex_instability():
    # PySCF 2.15.1: scipy.linalg.cholesky raises numpy's LinAlgError.
    module = _FakeLrEig(error=np.linalg.LinAlgError(
        "2-th leading minor of the array is not positive definite"))
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, B_COMPLEX)
    assert "lowest eigenvalue of -1 hartree and the Cholesky factorisation failed" in (
        record.failure)


def test_a_failed_inverse_with_a_negative_a_minus_b_names_the_inverse_in_the_record():
    module = _FakeLrEig(error=np.linalg.LinAlgError("Singular matrix"))
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, B_COMPLEX)
    assert "the inverse failed" in record.failure and "Cholesky" not in record.failure


def test_the_gpu_error_with_a_negative_a_minus_b_is_recorded_as_a_complex_instability():
    # GPU4PySCF 1.9.2 raises this when the subspace matrix has an eigenvalue below -1e-4.
    module = _FakeLrEig(error=RuntimeError(
        "GGT matrix is not positive definite.\nSCF not correctly converged is likely to "
        "cause this error.\n"))
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, B_COMPLEX)
    assert record.failure.startswith("the projected A − B has a lowest eigenvalue")


def test_non_finite_roots_with_a_negative_a_minus_b_are_recorded_as_a_complex_instability():
    # GPU4PySCF 1.9.2 continues with NaN or inf when CuPy's inverse of a singular factor
    # fails quietly.
    module = _FakeLrEig(omega2=(np.nan,) * 4)
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, B_COMPLEX)
    assert "non-finite roots" in record.failure


def test_a_cholesky_failure_with_a_positive_definite_a_minus_b_is_raised_without_a_record():
    # A singular metric of the trial subspace fails the same way and shows no instability.
    module = _FakeLrEig(error=np.linalg.LinAlgError("Singular matrix"))
    with watch_subspace_solver(module) as record, pytest.raises(np.linalg.LinAlgError):
        solve_watched(module)
    assert (record.dropped, record.failure) == (0, None)


def test_the_gpu_error_with_a_positive_definite_a_minus_b_is_raised_without_a_record():
    module = _FakeLrEig(error=RuntimeError("GGT matrix is not positive definite."))
    with watch_subspace_solver(module) as record, pytest.raises(RuntimeError, match="GGT"):
        solve_watched(module)
    assert (record.dropped, record.failure) == (0, None)


def test_non_finite_roots_with_a_positive_definite_a_minus_b_raise_an_engine_error():
    module = _FakeLrEig(omega2=(np.nan,) * 4)
    with watch_subspace_solver(module) as record, pytest.raises(RuntimeError, match="non-finite"):
        solve_watched(module)
    assert (record.dropped, record.failure) == (0, None)


def test_a_cholesky_failure_with_nan_in_b_is_raised_without_a_record():
    # eigvalsh returns NaN for a matrix with a NaN entry; diverged vectors are an engine error.
    module = _FakeLrEig(error=np.linalg.LinAlgError("Singular matrix"))
    b = B_COMPLEX.copy()
    b[0, 0] = np.nan
    with watch_subspace_solver(module) as record, pytest.raises(np.linalg.LinAlgError):
        solve_watched(module, b)
    assert (record.dropped, record.failure) == (0, None)


def test_non_finite_roots_with_inf_in_b_raise_an_engine_error():
    module = _FakeLrEig(omega2=(np.nan,) * 4)
    b = B_COMPLEX.copy()
    b[1, 1] = np.inf
    with watch_subspace_solver(module) as record, pytest.raises(RuntimeError, match="non-finite"):
        solve_watched(module, b)
    assert (record.dropped, record.failure) == (0, None)


def test_a_cholesky_failure_with_a_lowest_a_minus_b_inside_the_tolerance_is_not_recorded():
    # a − b has the lowest eigenvalue -5e-6 hartree, above the -1e-5 tolerance.
    module = _FakeLrEig(error=np.linalg.LinAlgError("Singular matrix"))
    b = np.diag([1.000005, 0.0, 0.0, 0.0])
    with watch_subspace_solver(module) as record, pytest.raises(np.linalg.LinAlgError):
        solve_watched(module, b)
    assert (record.dropped, record.failure) == (0, None)


def test_a_cholesky_failure_with_a_lowest_a_minus_b_just_below_the_tolerance_is_recorded():
    # a − b has the lowest eigenvalue -2e-5 hartree, below the -1e-5 tolerance.
    module = _FakeLrEig(error=np.linalg.LinAlgError("Singular matrix"))
    b = np.diag([1.00002, 0.0, 0.0, 0.0])
    with watch_subspace_solver(module) as record, pytest.raises(UnstableReference):
        solve_watched(module, b)
    assert record.failure.startswith("the projected A − B has a lowest eigenvalue of -2e-05")


def test_another_runtime_error_of_the_subspace_solve_is_not_recorded():
    module = _FakeLrEig(error=RuntimeError("out of memory"))
    with watch_subspace_solver(module) as record, pytest.raises(RuntimeError):
        solve_watched(module, B_COMPLEX)
    assert (record.dropped, record.failure) == (0, None)


def test_the_engines_solver_is_restored_after_an_error_in_the_block():
    module = _FakeLrEig()
    with pytest.raises(ValueError), watch_subspace_solver(module):
        raise ValueError("the TD calculation failed")
    assert module.TDDFT_subspace_eigen_solver == module.solve


class _FakeTd:
    """A full-response TD object whose kernel calls the module's subspace solver for a 4 × 4
    subspace and 2 roots, through the module as real_eig does, and then returns the energies
    `e` (hartree). `fresh_start` sets what PySCF 2.15.1's real_eig does with a LinAlgError:
    True raises its RuntimeError, False restarts without an error, None lets the error out.
    `calls_solver` False skips the solver, as a TD object that solves for ω² another way.
    `space_inc` records the module's MAX_SPACE_INC while the kernel runs."""

    def __init__(self, module, e=(0.2, 0.3), fresh_start=None, calls_solver=True, b=B_STABLE):
        self.module, self.energies, self.fresh_start, self.b = module, e, fresh_start, b
        self.calls_solver = calls_solver
        self.space_inc = "not run"

    def kernel(self):
        self.space_inc = self.module.MAX_SPACE_INC
        if self.calls_solver:
            try:
                self.module.TDDFT_subspace_eigen_solver(SUBSPACE, self.b, None, None, 2)
            except np.linalg.LinAlgError:
                if self.fresh_start is None:
                    raise
                if self.fresh_start:
                    raise RuntimeError("This error is often caused by a problematic SCF "
                                       "solution, such as a saddle-point solution.") from None
        self.e = np.array(self.energies)
        self.converged = np.ones(len(self.e), dtype=bool)
        self.xy = [(np.ones((2, 2)), np.zeros((2, 2)))] * len(self.e)

    def oscillator_strength(self, gauge):
        return np.full(len(self.e), 0.1)

    def transition_dipole(self):
        return np.zeros((len(self.e), 3))


def _run_with(monkeypatch, td, module=None, approximation="tddft", spin="singlet"):
    from qchem_workbench.runner import excited

    monkeypatch.setattr(excited, "_td", lambda mf, step, spin: td)
    monkeypatch.setattr(excited, "lr_eig_module", lambda device: module)
    mf = SimpleNamespace(mol=SimpleNamespace(symmetry=False))
    return excited.run_excitations(mf, _step(approximation=approximation), spin=spin,
                                   nstates=2, device="cpu")


@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_a_labelled_job_solves_all_symmetries_in_one_trial_space(monkeypatch, approximation):
    # PySCF solves each irreducible representation apart when the molecule has symmetry. On
    # diazirine's slightly asymmetric coordinates every sector then found the same states, and
    # the spectrum listed them three times.
    seen = []

    class Td(_FakeTd):
        def kernel(self):
            seen.append(mol_of_run.symmetry)
            super().kernel()

    from qchem_workbench.runner import excited

    module = _FakeLrEig()
    mol_of_run = SimpleNamespace(symmetry=True)
    monkeypatch.setattr(excited, "_td", lambda mf, step, spin: Td(module))
    monkeypatch.setattr(excited, "lr_eig_module", lambda device: module)
    excited.run_excitations(SimpleNamespace(mol=mol_of_run), _step(approximation=approximation),
                            spin="singlet", nstates=2, device="cpu")
    assert seen == [False] and mol_of_run.symmetry is True


class _SectorTd(_FakeTd):
    """A TD object whose kernel solves one symmetry sector for all 4 of its roots, as real_eig
    does with symmetry, while the trial space has a zero mode, and then reports the energies
    `e` with zero vectors for the states whose energy is a placeholder of the solve."""

    def kernel(self):
        omega, _, _ = self.module.TDDFT_subspace_eigen_solver(SUBSPACE, B_ZERO_PLUS, None,
                                                               None, 4)
        self.placeholders = [w for w in omega[3:]]
        self.e = np.array(self.energies)
        self.converged = np.ones(len(self.e), dtype=bool)
        zero = (np.zeros((2, 2)), np.zeros((2, 2)))
        self.xy = [zero if e in self.placeholders else (np.ones((2, 2)), np.zeros((2, 2)))
                   for e in self.e]


def test_a_lost_zero_mode_leaves_only_real_roots_in_the_reported_states(monkeypatch):
    module = _FakeLrEig(omega2=(0.0, 0.04, 0.09, 0.16))
    e, f, dip, xy, conv, eps = _run_with(monkeypatch, _SectorTd(module, e=(0.2, 0.3)), module)
    assert np.allclose(e, [0.2, 0.3]) and all(np.any(x) for x, _ in xy)


def test_a_placeholder_root_reaching_the_reported_states_is_a_clear_engine_error(monkeypatch):
    # The zero mode's placeholder is 1000 hartree, above every real root; a solve that reports
    # it has fewer real roots than the states requested.
    module = _FakeLrEig(omega2=(0.0, 0.04, 0.09, 0.16))
    with pytest.raises(RuntimeError, match="fewer real roots than the 2 states requested"):
        _run_with(monkeypatch, _SectorTd(module, e=(0.4, 1000.0)), module)


def _unstable_run(monkeypatch, module, spin="singlet", **td):
    with pytest.raises(CalculationFailed) as caught:
        _run_with(monkeypatch, _FakeTd(module, **td), module, spin=spin)
    assert caught.value.reason == "ground_state_unstable"
    assert module.TDDFT_subspace_eigen_solver == module.solve
    return caught.value


def test_a_dropped_triplet_root_fails_tdhf_as_an_unstable_ground_state_and_suggests_tda_first(
        monkeypatch):
    failure = _unstable_run(monkeypatch, _FakeLrEig(omega2=(-0.001, 0.04, 0.09, 0.16)),
                            spin="triplet", b=B_NEGATIVE_PLUS)
    assert "toward triplet excitations" in failure.message
    assert "imaginary" not in failure.message
    assert 'approximation = "tda"' in failure.suggestions[0]


def test_a_dropped_singlet_root_does_not_suggest_tda(monkeypatch):
    failure = _unstable_run(monkeypatch, _FakeLrEig(omega2=(-0.001, 0.04, 0.09, 0.16)),
                            b=B_NEGATIVE_PLUS)
    assert not any("tda" in s for s in failure.suggestions)


def _complex(failure):
    assert "complex orbital rotations" in failure.message
    assert 'approximation = "tda"' in failure.suggestions[0]


def test_a_cpu_cholesky_failure_on_a_fresh_start_fails_the_step_as_a_complex_instability(
        monkeypatch):
    _complex(_unstable_run(monkeypatch, _FakeLrEig(error=np.linalg.LinAlgError("minor")),
                           fresh_start=True, b=B_COMPLEX))


def test_a_cpu_cholesky_failure_followed_by_a_quiet_restart_still_fails_the_step(monkeypatch):
    _complex(_unstable_run(monkeypatch, _FakeLrEig(error=np.linalg.LinAlgError("minor")),
                           fresh_start=False, b=B_COMPLEX))


def test_the_gpu_error_for_a_minus_b_fails_the_step_as_a_complex_instability(monkeypatch):
    _complex(_unstable_run(monkeypatch, _FakeLrEig(
        error=RuntimeError("GGT matrix is not positive definite.\n")),
                           b=B_COMPLEX))


def test_non_finite_roots_of_the_gpu_subspace_solve_fail_the_step_as_a_complex_instability(
        monkeypatch):
    _complex(_unstable_run(monkeypatch, _FakeLrEig(omega2=(np.nan,) * 4),
                           b=B_COMPLEX))


def test_a_failing_metric_with_a_positive_definite_a_minus_b_stays_an_engine_error(
        monkeypatch):
    module = _FakeLrEig(error=np.linalg.LinAlgError("Singular matrix"))
    with pytest.raises(np.linalg.LinAlgError, match="Singular"):
        _run_with(monkeypatch, _FakeTd(module), module)
    assert module.TDDFT_subspace_eigen_solver == module.solve


def test_the_tdhf_solve_stops_at_the_first_dropped_root_and_restores_the_solver(monkeypatch):
    module = _FakeLrEig(omega2=(-0.001, 0.04, 0.09, 0.16))
    td = _FakeTd(module, b=B_NEGATIVE_PLUS)
    kernel = td.kernel

    def kernel_with_a_second_call():
        kernel()
        module.TDDFT_subspace_eigen_solver(SUBSPACE, B_STABLE, None, None, 2)

    td.kernel = kernel_with_a_second_call
    with pytest.raises(CalculationFailed):
        _run_with(monkeypatch, td, module)
    assert module.requested == [4]
    assert module.TDDFT_subspace_eigen_solver == module.solve


def test_another_runtime_error_of_the_td_solve_stays_an_engine_error(monkeypatch):
    module = _FakeLrEig(error=RuntimeError("out of memory"))
    with pytest.raises(RuntimeError, match="out of memory"):
        _run_with(monkeypatch, _FakeTd(module), module)


def test_a_stable_full_response_calculation_returns_its_roots_and_restores_the_solver(
        monkeypatch):
    module = _FakeLrEig()
    e = _run_with(monkeypatch, _FakeTd(module), module)[0]
    assert np.array_equal(e, [0.2, 0.3])
    assert module.requested == [4]
    assert module.TDDFT_subspace_eigen_solver == module.solve


def test_a_full_response_calculation_that_never_calls_the_subspace_solver_raises_an_engine_error(  # noqa: E501
        monkeypatch):
    module = _FakeLrEig()
    with pytest.raises(RuntimeError, match="did not call the subspace solver"):
        _run_with(monkeypatch, _FakeTd(module, calls_solver=False), module)


def test_non_finite_tda_energies_raise_an_engine_error(monkeypatch):
    module = _FakeLrEig()
    td = _FakeTd(module, e=(np.nan, 0.2), calls_solver=False)
    with pytest.raises(RuntimeError, match="non-finite excitation energies"):
        _run_with(monkeypatch, td, module, approximation="tda")


@pytest.mark.parametrize("nstates,expected", [(1, 20), (8, 20), (10, 20), (11, 22), (53, 106)])
def test_the_davidson_solver_follows_twice_the_roots_and_at_least_20(nstates, expected):
    assert davidson_space_inc(nstates) == expected


@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_the_td_solve_runs_with_the_workbench_space_increment_and_restores_the_engines(
        monkeypatch, approximation):
    module = _FakeLrEig()
    td = _FakeTd(module, calls_solver=approximation == "tddft")
    _run_with(monkeypatch, td, module, approximation=approximation)
    assert td.space_inc == 20
    assert module.MAX_SPACE_INC is None


def test_the_engines_space_increment_is_restored_after_a_failed_td_solve(monkeypatch):
    module = _FakeLrEig(error=RuntimeError("out of memory"))
    module.MAX_SPACE_INC = 7
    with pytest.raises(RuntimeError, match="out of memory"):
        _run_with(monkeypatch, _FakeTd(module), module)
    assert module.MAX_SPACE_INC == 7


# Retrying unconverged excited states ----------------------------------------------------------

def _settling_step(monkeypatch, settles):
    """Like _fake_step, but whether state 2 converges depends on the run's settings:
    settles(max_cycle, nstates) says whether it does. excited.run_calls records the spin, the
    state count and max_cycle of each TD run."""
    excited = _fake_step(monkeypatch, lambda n: [True] * n)

    def run(mf, step, *, spin, nstates, device):
        cycles = step["max_cycle"].value
        excited.run_calls.append((spin, nstates, cycles))
        e = np.array([0.1 + 0.05 * k for k in range(nstates)])
        x = np.array([[0.0, 0.0], [1.0, 0.0]])
        conv = [True] * nstates
        conv[1] = settles(cycles, nstates)
        return (e, np.full(nstates, 0.1), np.zeros((nstates, 3)), [(x, None)] * nstates,
                np.array(conv), None)

    monkeypatch.setattr(excited, "run_excitations", run)
    return excited


def test_a_state_that_settles_in_300_iterations_is_retried_once_and_reported(monkeypatch, water):
    excited = _settling_step(monkeypatch, lambda cycles, n: cycles >= 300)
    block = excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert excited.run_calls == [("singlet", 8, 100), ("singlet", 8, 300)]
    assert [s.converged for s in block.states] == [True] * 5
    assert [r.model_dump() for r in block.retries] == [
        {"spin": "singlet", "max_cycle": 300, "states_computed": 8, "unconverged_states": 0,
         "converged": True}]


def test_a_state_that_needs_more_roots_is_retried_twice_and_only_the_requested_states_reported(
    monkeypatch, water,
):
    excited = _settling_step(monkeypatch, lambda cycles, n: n >= 13)
    block = excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert excited.run_calls == [("singlet", 8, 100), ("singlet", 8, 300), ("singlet", 13, 300)]
    assert len(block.states) == 5
    assert [(r.max_cycle, r.states_computed, r.converged) for r in block.retries] == [
        (300, 8, False), (300, 13, True)]


def test_a_state_that_never_settles_fails_naming_the_retry_and_keeps_the_retries(
    monkeypatch, water,
):
    excited = _settling_step(monkeypatch, lambda cycles, n: False)
    with pytest.raises(CalculationFailed) as caught:
        excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert caught.value.message == (
        "1 of the 5 requested excited states did not converge in 100 iterations, nor when the "
        "workbench ran them again with 300 iterations and 13 roots.")
    partial = caught.value.partial_excited_states
    assert [s.index for s in partial.states] == [1, 3, 4, 5]
    assert [r.converged for r in partial.retries] == [False, False]


def test_a_retry_runs_three_times_the_jobs_own_max_cycle(monkeypatch, water):
    excited = _settling_step(monkeypatch, lambda cycles, n: cycles >= 600)
    excited.excited_states(water, _step(states=5, max_cycle=200), "cpu", "cpu", None, None, None)
    assert [c for _, _, c in excited.run_calls] == [200, 600]


def test_with_both_spins_only_the_spin_with_an_unconverged_state_is_retried(monkeypatch, water):
    excited = _fake_step(monkeypatch, lambda n: [True] * n)

    def run(mf, step, *, spin, nstates, device):
        excited.run_calls.append((spin, step["max_cycle"].value))
        conv = [True] * nstates
        conv[0] = spin == "singlet" or step["max_cycle"].value >= 300
        e = np.array([0.1 + 0.05 * k for k in range(nstates)])
        x = np.array([[0.0, 0.0], [1.0, 0.0]])
        return (e, np.full(nstates, 0.1), np.zeros((nstates, 3)), [(x, None)] * nstates,
                np.array(conv), None)

    monkeypatch.setattr(excited, "run_excitations", run)
    block = excited.excited_states(water, _step(states=2, spin="both"), "cpu", "cpu", None,
                                   None, None)
    assert excited.run_calls == [("singlet", 100), ("triplet", 100), ("triplet", 300)]
    assert [r.spin for r in block.retries] == ["triplet"]


def test_a_step_whose_states_converge_at_once_records_no_retry_and_its_json_has_none(
    monkeypatch, water,
):
    excited = _fake_step(monkeypatch, lambda n: [True] * n)
    block = excited.excited_states(water, _step(states=5), "cpu", "cpu", None, None, None)
    assert block.retries == ()
    assert "retries" not in block.model_dump(mode="json")
