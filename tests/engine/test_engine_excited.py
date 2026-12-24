import pytest
from pyscf import dft, gto

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import excited_states

EV = 27.211386245988
# The 2026-11-27 probe geometry.
FORMALDEHYDE = Molecule.from_xyz(
    "C 0 0 -0.5285\nO 0 0 0.6775\nH 0 0.9344 -1.1115\nH 0 -0.9344 -1.1115", name="formaldehyde")


def step(**kw):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, device="cpu",
                                      uv_vis={"basis": "def2-svp", "states": 5, **kw})).uv_vis


def direct(xc, tda, nstates, solvent=None):
    atoms = zip(FORMALDEHYDE.elements, FORMALDEHYDE.coordinates_angstrom, strict=True)
    mol = gto.M(atom=list(atoms), basis="def2-svp", verbose=0)
    mf = dft.RKS(mol, xc=xc)
    mf.grids.level = 3
    mf.conv_tol = 1e-9
    if solvent:
        mf = mf.PCM()
        mf.with_solvent.method = "IEF-PCM"
        mf.with_solvent.solvent = solvent
    mf.kernel()
    td = mf.TDA() if tda else mf.TDDFT()
    td.nstates = nstates
    td.kernel()
    return td.e * EV, td.oscillator_strength()


@pytest.fixture(scope="module")
def cam_tddft():
    return excited_states(FORMALDEHYDE, step(), "cpu", "the CPU was requested", None, None, None)


def test_cam_b3lyp_tddft_energies_of_formaldehyde_match_a_direct_pyscf_call(cam_tddft):
    e, _ = direct("camb3lyp", False, 8)
    assert [s.energy_ev for s in cam_tddft.states] == pytest.approx(e[:5], abs=1e-4)


def test_cam_b3lyp_tddft_oscillator_strengths_of_formaldehyde_match_a_direct_pyscf_call(cam_tddft):
    _, f = direct("camb3lyp", False, 8)
    assert [s.oscillator_strength for s in cam_tddft.states] == pytest.approx(f[:5], abs=1e-4)


def test_the_first_state_of_formaldehyde_is_the_dark_n_to_pi_star_state_near_4_ev(cam_tddft):
    # Probe evidence, CAM-B3LYP/def2-SVP: 3.9715 eV, f = 0.0000 (probe-cpu.txt, at conv_tol 1e-8).
    first = cam_tddft.states[0]
    assert first.energy_ev == pytest.approx(3.9715, abs=2e-3) and first.oscillator_strength < 1e-3
    assert first.pairs[0].label == "HOMO → LUMO"


def test_the_step_computes_three_more_states_than_it_reports(cam_tddft):
    assert (len(cam_tddft.states), cam_tddft.states_computed) == (5, 8)


def test_tda_energies_of_formaldehyde_match_a_direct_pyscf_call():
    r = excited_states(FORMALDEHYDE, step(approximation="tda"), "cpu", "cpu", None, None, None)
    e, _ = direct("camb3lyp", True, 8)
    assert [s.energy_ev for s in r.states] == pytest.approx(e[:5], abs=1e-4)


def test_pcm_ethanol_energies_of_formaldehyde_match_a_direct_non_equilibrium_pyscf_call():
    r = excited_states(FORMALDEHYDE, step(solvent="ethanol"), "cpu", "cpu", None, None, None)
    e, _ = direct("camb3lyp", False, 8, solvent="ethanol")
    assert [s.energy_ev for s in r.states] == pytest.approx(e[:5], abs=1e-4)
    assert r.solvation.solvent == "ethanol" and r.solvation.epsilon == 24.852


def test_the_pcm_block_records_the_dielectric_constants_the_engine_used():
    r = excited_states(FORMALDEHYDE, step(solvent="ethanol", states=1), "cpu", "cpu", None,
                       None, None)
    # Read from PySCF's own solvent objects: the SCF's static value and the non-equilibrium TD
    # object's optical value, n² of ethanol (Task 2 probe: 24.852 and 1.85259321).
    mf = dft.RKS(gto.M(atom="He", verbose=0)).PCM()
    mf.with_solvent.solvent = "ethanol"
    assert (r.solvation.epsilon, r.solvation.epsilon_optical) == (
        mf.with_solvent.eps, mf.TDDFT().with_solvent.eps)
    assert (r.solvation.epsilon, r.solvation.epsilon_optical) == pytest.approx(
        (24.852, 1.85259321), abs=1e-8)


def test_wb97x_3c_resolves_the_basis_its_dft3c_molecule_is_built_in():
    from qchem_workbench.runner.excited import build_uv_vis_scf

    resolved = resolve(CalculationRequest(task=Task.SINGLE_POINT, device="cpu",
                                          uv_vis={"method": "wb97x-3c"})).uv_vis
    assert resolved["basis"].value == "grimme vdzp"
    assert build_uv_vis_scf(FORMALDEHYDE, resolved, "cpu").mol.basis == "Grimme vDZP"


def test_triplets_are_reported_with_zero_oscillator_strength():
    r = excited_states(FORMALDEHYDE, step(spin="triplet", states=2), "cpu", "cpu", None, None, None)
    assert [s.spin for s in r.states] == ["triplet", "triplet"]
    assert all(s.oscillator_strength == 0 for s in r.states)


def test_hartree_fock_tddft_runs_as_tdhf_and_tda_as_cis():
    for approx in ("tddft", "tda"):
        r = excited_states(FORMALDEHYDE, step(method="hf", approximation=approx, states=3),
                           "cpu", "cpu", None, None, None)
        assert len(r.states) == 3 and r.states[0].energy_ev > 4.3


def test_orbital_pair_weights_of_each_state_sum_to_at_most_one_and_list_only_pairs_above_a_tenth(  # noqa: E501
        cam_tddft):
    for s in cam_tddft.states:
        assert all(p.weight >= 0.1 for p in s.pairs) and sum(p.weight for p in s.pairs) <= 1 + 1e-9


def test_min_wavelength_raises_the_state_count_until_the_last_state_reaches_it():
    r = excited_states(FORMALDEHYDE, step(states=2, min_wavelength_nm=140.0), "cpu", "cpu",
                       None, None, None)
    assert r.states[-1].wavelength_nm <= 140.0 and len(r.states) > 2


def test_unconverged_states_fail_the_job_and_keep_the_converged_ones():
    with pytest.raises(CalculationFailed) as caught:
        excited_states(FORMALDEHYDE, step(max_cycle=1), "cpu", "cpu", None, None, None)
    assert caught.value.reason == "excited_states_not_converged"
    # One Davidson iteration converges none of the 8 roots, so the partial block is empty;
    # tests/unit/test_runner_excited.py checks a block that keeps some states.
    assert caught.value.partial_excited_states.states == ()
    assert any("max_cycle" in t or "TDA" in t for t in caught.value.suggestions)


# Retrying unconverged states (runner/excited.py, retry_steps). The default step of
# formaldehyde needs more than 6 Davidson iterations; with max_cycle 6 it converges on the
# first retry (18 iterations), and with max_cycle 5 only on the second (15 iterations and 13
# roots). Measured on the CPU, PySCF 2.15.1, 2026-12-09.

def test_a_step_that_does_not_converge_in_6_iterations_converges_when_retried_with_18(cam_tddft):
    r = excited_states(FORMALDEHYDE, step(max_cycle=6), "cpu", "cpu", None, None, None)
    assert [(x.max_cycle, x.states_computed, x.converged) for x in r.retries] == [(18, 8, True)]
    assert [s.energy_ev for s in r.states] == pytest.approx(
        [s.energy_ev for s in cam_tddft.states], abs=1e-4)


def test_a_step_that_needs_more_roots_converges_on_the_second_retry_and_reports_five(cam_tddft):
    r = excited_states(FORMALDEHYDE, step(max_cycle=5), "cpu", "cpu", None, None, None)
    assert [(x.max_cycle, x.states_computed, x.converged) for x in r.retries] == [
        (15, 8, False), (15, 13, True)]
    assert len(r.states) == 5
    assert [s.energy_ev for s in r.states] == pytest.approx(
        [s.energy_ev for s in cam_tddft.states], abs=1e-4)
