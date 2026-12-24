import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import build_scf, run_scf
from qchem_workbench.runner.frequencies import (
    harmonic_analysis_with_ir,
    hessian_and_dipole_derivatives,
)

from .conftest import pyscf_below_2_15

PLANAR_NH3 = Molecule.from_xyz(
    "N 0 0 0\nH 1.0 0 0\nH -0.5 0.8660254 0\nH -0.5 -0.8660254 0", name="planar ammonia"
)


def analyse(molecule, device="cpu", **request):
    calc = resolve(CalculationRequest(task=Task.FREQ, **request))
    mf = build_scf(molecule, calc, device)
    run_scf(mf)
    return mf, harmonic_analysis_with_ir(mf, calc, device)[:2]


def test_r2scan3c_water_frequencies_at_grid_level_3_match_the_engine_probe(water):
    _, (vib, _) = analyse(water, grid_level=3)
    # Probe values at grid level 3 and the unoptimised probe geometry (probe-result-2.json).
    assert vib.frequencies_cm1 == pytest.approx([1636.5465, 3869.1567, 3990.4555], abs=0.05)


def test_r2scan3c_hessian_below_grid_level_5_logs_the_pyscf_mgga_grid_warning(water, capfd):
    # PySCF writes this warning through its logger (to the engine log in a job), so the pytest
    # warning filters in pyproject.toml cannot hide it. The quoted text is
    # MGGA_HESSIAN_GRID_WARNING.
    from qchem_workbench.core.methods import MGGA_HESSIAN_GRID_WARNING

    calc = resolve(CalculationRequest(task=Task.FREQ, grid_level=3))
    mf = build_scf(water, calc, "cpu")
    run_scf(mf)
    capfd.readouterr()
    mf.Hessian().kernel()
    expected = MGGA_HESSIAN_GRID_WARNING.replace("{grids.level}", "3")
    captured = capfd.readouterr()
    assert f"WARN: {expected}" in captured.out + captured.err  # PySCF warns on stderr


# The default r2SCAN-3c frequency job runs at grid level 5 (MethodSpec.hessian_grid_level),
# with the production SCF settings, on the conftest water fixture. That geometry is the engine
# probe's and was never optimised with r2SCAN-3c, so it is not a stationary point, and a job
# withholds its thermochemistry. The fixture runs the vibrational analysis once; the RRHO tests
# below apply rrho_thermochemistry to its frequencies directly, which checks the RRHO numbers
# independently of the stationarity rule.


@pytest.fixture(scope="module")
def r2scan3c_water_analysis(water):
    from qchem_workbench.runner.frequencies import vibrational_analysis

    calc = resolve(CalculationRequest(task=Task.FREQ))
    assert calc.value("grid_level") == 5
    mf = build_scf(water, calc, "cpu")
    run_scf(mf)
    vib, freq_au = vibrational_analysis(mf, calc, "cpu")
    return mf, calc, vib, freq_au


@pytest.fixture(scope="module")
def r2scan3c_water_job(r2scan3c_water_analysis):
    from qchem_workbench.runner.frequencies import rrho_thermochemistry

    mf, calc, vib, freq_au = r2scan3c_water_analysis
    return mf, vib, rrho_thermochemistry(mf, freq_au, calc)


def test_default_r2scan3c_water_job_gives_these_frequencies(r2scan3c_water_job):
    _, vib, _ = r2scan3c_water_job
    # Literal values from this engine at grid level 5 and the fixture geometry (2026-11-23).
    assert vib.frequencies_cm1 == pytest.approx([1638.1447, 3869.5011, 3991.2195], abs=0.05)


def test_default_r2scan3c_water_job_gives_these_ir_intensities(r2scan3c_water_job):
    _, vib, _ = r2scan3c_water_job
    # Central differences of the dipole at grid level 5 give 77.232, 4.157 and 54.792 km/mol; the
    # difference is the documented grid-response limit (spec section 9).
    assert vib.ir_intensities_km_mol == pytest.approx([77.262, 4.162, 54.811], abs=0.01)


def test_default_r2scan3c_water_job_records_this_residual_gradient(r2scan3c_water_job):
    _, vib, _ = r2scan3c_water_job
    g = vib.residual_gradient
    # Literal values from this engine at grid level 5 and the fixture geometry (2026-11-23).
    assert g.rms_hartree_per_bohr == pytest.approx(4.41731e-3, abs=1e-7)
    assert g.max_hartree_per_bohr == pytest.approx(5.35388e-3, abs=1e-7)
    assert (g.rms_threshold_hartree_per_bohr, g.max_threshold_hartree_per_bohr) == (3e-4, 4.5e-4)
    assert g.grid_level == 5


def test_default_r2scan3c_job_on_the_unoptimised_water_fixture_is_not_a_minimum(
    r2scan3c_water_job,
):
    _, vib, _ = r2scan3c_water_job
    assert vib.imaginary_count == 0
    assert vib.residual_gradient.is_stationary is False
    assert vib.is_minimum is False
    assert vib.residual_gradient.warning.startswith(
        "This structure is not at a stationary point for this method on integration grid "
        "level 5.")
    assert "the thermochemistry was not computed" in vib.residual_gradient.warning


def test_default_r2scan3c_job_on_the_unoptimised_water_fixture_withholds_thermochemistry(
    r2scan3c_water_analysis, monkeypatch,
):
    # The production function, fed the fixture's own analysis so the Hessian is not repeated.
    from qchem_workbench.runner import frequencies

    mf, calc, vib, freq_au = r2scan3c_water_analysis
    monkeypatch.setattr(frequencies, "vibrational_analysis",
                        lambda *args, **kwargs: (vib, freq_au, None))
    assert frequencies.harmonic_analysis_with_ir(mf, calc, "cpu") == (vib, None, None)


def test_cpu_ir_intensities_equal_pyscf_properties_for_hartree_fock(water):
    from pyscf.prop.infrared import rhf as ir_rhf

    mf, (vib, _) = analyse(water, method="hf", basis="def2-svp")
    reference = ir_rhf.Infrared(mf).run().ir_inten
    assert vib.ir_intensities_km_mol == pytest.approx(list(reference), abs=1e-6)


def test_planar_ammonia_has_one_imaginary_mode_and_no_thermochemistry():
    _, (vib, thermo) = analyse(PLANAR_NH3, method="hf", basis="def2-svp")
    assert vib.imaginary_count == 1
    assert vib.is_minimum is False
    assert thermo is None


def rrho_hand_check(frequencies_cm1, masses_amu, coordinates_angstrom, sigma, t, p):
    """Rigid-rotor harmonic-oscillator thermochemistry of a nonlinear molecule, by hand.

    Returns ZPE, H - E and G - E in hartree and S in hartree/K, from CODATA constants:
    ZPE = 1/2 sum h c nu; H - E = ZPE + E_vib(thermal) + 3/2 RT (translation)
    + 3/2 RT (rotation) + RT (pV) = ZPE + E_vib(thermal) + 4RT;
    S = S_trans (Sackur-Tetrode) + S_rot (rigid rotor, symmetry number sigma) + S_vib.
    """
    from scipy import constants as c

    hartree = c.physical_constants["Hartree energy"][0]
    r = c.k / hartree  # gas constant per molecule, hartree/K
    theta = c.h * c.c * 100 * np.asarray(frequencies_cm1) / c.k  # vibrational temperatures
    x = theta / t
    zpe = 0.5 * r * theta.sum()
    e_vib_thermal = r * (theta / np.expm1(x)).sum()
    s_vib = r * (x / np.expm1(x) - np.log1p(-np.exp(-x))).sum()

    m = np.asarray(masses_amu)
    mass_kg = m.sum() * c.atomic_mass
    q_trans = (2 * np.pi * mass_kg * c.k * t / c.h**2) ** 1.5 * c.k * t / p
    s_trans = r * (2.5 + np.log(q_trans))

    xyz = np.asarray(coordinates_angstrom) * 1e-10
    xyz = xyz - (m[:, None] * xyz).sum(0) / m.sum()
    inertia = np.einsum("i,ir,is->rs", m * c.atomic_mass, xyz, xyz)
    inertia = np.eye(3) * inertia.trace() - inertia
    rot_hz = c.h / (8 * np.pi**2 * np.linalg.eigvalsh(inertia))
    q_rot = np.sqrt(np.pi) / sigma * (c.k * t / c.h) ** 1.5 / np.sqrt(rot_hz.prod())
    s_rot = r * (1.5 + np.log(q_rot))

    h_minus_e = zpe + e_vib_thermal + 4 * r * t
    s = s_trans + s_rot + s_vib
    return zpe, h_minus_e, h_minus_e - t * s, s


def test_r2scan3c_water_rrho_thermochemistry_uses_298_15_k_and_1_atm_by_default(r2scan3c_water_job):
    _, _, thermo = r2scan3c_water_job
    assert thermo.temperature_k == 298.15
    assert thermo.pressure_pa == 101325


def test_r2scan3c_water_rrho_thermochemistry_matches_literal_values(r2scan3c_water_job):
    mf, _, thermo = r2scan3c_water_job
    e = mf.e_tot
    # Literal values from this engine at grid level 5 and the fixture geometry (2026-11-23).
    assert thermo.zpe_hartree == pytest.approx(0.0216400075, abs=1e-6)
    assert thermo.enthalpy_hartree - e == pytest.approx(0.0254194999, abs=1e-6)
    assert thermo.gibbs_hartree - e == pytest.approx(0.0040073034, abs=1e-6)
    assert thermo.entropy_hartree_per_k == pytest.approx(7.18168590e-05, abs=1e-9)


def test_r2scan3c_water_rrho_thermochemistry_matches_a_hand_rrho_calculation(r2scan3c_water_job):
    mf, vib, thermo = r2scan3c_water_job
    e = mf.e_tot
    # Water is C2v (sigma = 2), with PySCF's standard atomic masses (O 15.999, H 1.008).
    zpe, h_minus_e, g_minus_e, s = rrho_hand_check(
        vib.frequencies_cm1, [15.999, 1.008, 1.008], mf.mol.atom_coords(unit="Angstrom"),
        sigma=2, t=298.15, p=101325,
    )
    assert thermo.zpe_hartree == pytest.approx(zpe, abs=1e-7)
    assert thermo.enthalpy_hartree - e == pytest.approx(h_minus_e, abs=1e-7)
    assert thermo.gibbs_hartree - e == pytest.approx(g_minus_e, abs=1e-7)
    assert thermo.entropy_hartree_per_k == pytest.approx(s, abs=1e-10)


def test_wb97x_3c_water_frequencies_and_intensities_on_the_cpu(water):
    _, (vib, thermo) = analyse(water, method="wb97x-3c")
    # Probe values at the unoptimised probe geometry (probe4-result.json).
    assert vib.frequencies_cm1 == pytest.approx([1652.9166, 3947.2160, 4049.0572], abs=0.05)
    # Literal intensities from this engine with effective core potentials on oxygen
    # (2026-11-23). Central differences of the dipole give 85.765, 22.735 and 98.549 km/mol.
    assert vib.ir_intensities_km_mol == pytest.approx([85.764, 22.735, 98.551], abs=0.01)


@pytest.mark.gpu
def test_gpu_and_cpu_wb97x_3c_frequencies_and_intensities_agree(water):
    _, (cpu, _) = analyse(water, method="wb97x-3c")
    _, (gpu, _) = analyse(water, device="gpu", method="wb97x-3c")
    assert np.allclose(gpu.frequencies_cm1, cpu.frequencies_cm1, atol=0.5)
    assert np.allclose(gpu.ir_intensities_km_mol, cpu.ir_intensities_km_mol, atol=0.5)


BOHR_IN_ANGSTROM = 0.52917721092


@pytest.mark.gpu
def test_gpu_wb97x_v_gradient_matches_finite_differences_of_its_energy(water):
    # The CPU engine has no ωB97X-V gradient to compare against, so the GPU gradient is
    # checked against central differences of GPU energies (step 1e-3 bohr).
    from qchem_workbench.runner.engine import to_numpy

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="wb97x-v",
                                      basis="def2-svp", scf_conv_tol=1e-11))
    mf = build_scf(water, calc, "gpu")
    run_scf(mf)
    analytic = to_numpy(mf.Gradients().kernel())
    coords = mf.mol.atom_coords()  # bohr
    step = 1e-3
    for atom, axis in [(0, 2), (1, 1), (1, 2)]:
        energies = []
        for sign in (1, -1):
            shifted = coords.copy()
            shifted[atom, axis] += sign * step
            moved = water.with_coordinates(shifted * BOHR_IN_ANGSTROM)
            energies.append(run_scf(build_scf(moved, calc, "gpu")))
        numeric = (energies[0] - energies[1]) / (2 * step)
        assert analytic[atom, axis] == pytest.approx(numeric, abs=2e-5)


@pytest.mark.gpu
def test_gpu_wb97x_v_frequencies_match_finite_differences_of_its_gradient(water):
    from pyscf.hessian import thermo

    from qchem_workbench.runner.engine import to_numpy

    calc = resolve(CalculationRequest(task=Task.FREQ, method="wb97x-v", basis="def2-svp",
                                      scf_conv_tol=1e-11))
    mf = build_scf(water, calc, "gpu")
    run_scf(mf)
    vib, _, _ = harmonic_analysis_with_ir(mf, calc, "gpu")
    coords, natm, step = mf.mol.atom_coords(), mf.mol.natm, 1e-3
    hessian = np.zeros((natm, natm, 3, 3))
    for atom in range(natm):
        for axis in range(3):
            grads = []
            for sign in (1, -1):
                shifted = coords.copy()
                shifted[atom, axis] += sign * step
                moved = water.with_coordinates(shifted * BOHR_IN_ANGSTROM)
                mf_moved = build_scf(moved, calc, "gpu")
                run_scf(mf_moved)
                grads.append(to_numpy(mf_moved.Gradients().kernel()))
            hessian[atom, :, axis, :] = (grads[0] - grads[1]) / (2 * step)
    hessian = 0.5 * (hessian + hessian.transpose(1, 0, 3, 2))
    numeric = thermo.harmonic_analysis(mf.mol, hessian, imaginary_freq=False)["freq_wavenumber"]
    assert vib.frequencies_cm1 == pytest.approx(list(numeric), abs=2.0)


# Every method enabled on the GPU that takes a free basis, in def2-SVP. ωB97X-3c has its own
# test above, and ωB97X-V has no CPU gradient, so its GPU results are checked against finite
# differences instead.
GPU_AGREEMENT_METHODS = ["b3lyp-d3bj", "pbe0-d3bj", "hf"]


@pytest.fixture(scope="module", params=GPU_AGREEMENT_METHODS)
def water_on_cpu_and_gpu(request, water):
    calc = dict(method=request.param, basis="def2-svp")
    return request.param, analyse(water, **calc)[1][0], analyse(water, device="gpu", **calc)[1][0]


@pytest.mark.gpu
def test_gpu_and_cpu_frequencies_and_intensities_agree_in_def2_svp(water_on_cpu_and_gpu):
    _, cpu, gpu = water_on_cpu_and_gpu
    assert np.allclose(gpu.frequencies_cm1, cpu.frequencies_cm1, atol=0.5)
    assert np.allclose(gpu.ir_intensities_km_mol, cpu.ir_intensities_km_mol, atol=0.5)


@pytest.mark.gpu
def test_gpu_dipole_derivative_port_reproduces_gpu4pyscf_where_its_masses_are_right(water):
    from gpu4pyscf.properties import ir as gpu_ir

    mf, (ours, _) = analyse(water, device="gpu", method="b3lyp-d3bj", basis="def2-svp")
    _, upstream = gpu_ir.eval_ir_freq_intensity(mf, mf.Hessian())
    upstream = np.asarray(upstream.get() if hasattr(upstream, "get") else upstream).ravel()
    assert np.allclose(ours.ir_intensities_km_mol, upstream, atol=1e-6)


# --- Hessian reuse -------------------------------------------------------------------------
# The IR intensities reuse the orbital response of the Hessian's own coupled-perturbed solve,
# so the Hessian they come with must be exactly what mf.Hessian().kernel() returns, including
# density fitting, dispersion and gCP terms.

HESSIAN_METHODS = [
    dict(method="r2scan-3c"),
    dict(method="wb97x-3c"),
    dict(method="b3lyp-d3bj", basis="def2-svp"),
    dict(method="pbe0-d3bj", basis="def2-svp"),
    dict(method="hf", basis="def2-svp"),
]


def _converged_scf(molecule, device, **request):
    calc = resolve(CalculationRequest(task=Task.FREQ, **request))
    mf = build_scf(molecule, calc, device)
    run_scf(mf)
    return mf


@pytest.mark.parametrize("request_", HESSIAN_METHODS, ids=lambda r: r["method"])
def test_cpu_frequency_hessian_equals_a_fresh_hessian_kernel(water, request_):
    mf = _converged_scf(water, "cpu", **request_)
    hessian, _ = hessian_and_dipole_derivatives(mf, "cpu")
    reference = np.asarray(mf.Hessian().kernel())
    assert np.abs(hessian - reference).max() < 1e-8


GPU_HESSIAN_METHODS = [
    dict(method="wb97x-3c"),
    dict(method="b3lyp-d3bj", basis="def2-svp"),
    dict(method="pbe0-d3bj", basis="def2-svp"),
    dict(method="wb97x-v", basis="def2-svp"),
    dict(method="hf", basis="def2-svp"),
]


@pytest.mark.gpu
@pytest.mark.parametrize("request_", GPU_HESSIAN_METHODS, ids=lambda r: r["method"])
def test_gpu_frequency_hessian_equals_a_fresh_hessian_kernel(water, request_):
    from qchem_workbench.runner.engine import to_numpy

    mf = _converged_scf(water, "gpu", **request_)
    hessian, _ = hessian_and_dipole_derivatives(mf, "gpu")
    reference = to_numpy(mf.Hessian().kernel())
    assert np.abs(hessian - reference).max() < 1e-8


# --- Dipole derivatives against finite differences -------------------------------------------
# Central differences of mf.dip_moment, step 1e-3 bohr, with conv_tol 1e-11 and conv_tol_grad
# 1e-8. The dipole is not variational, so its error is first order in the SCF residual. With
# PySCF's default conv_tol_grad of sqrt(conv_tol), about 3e-6, the differences for PBE/def2-SVP
# carried 4.7e-4 au of convergence noise, against 3.1e-6 au at conv_tol_grad 1e-8.
# The analytic dipole derivatives then differ from the differences only by the integration-grid
# response, which the analytic CPU and GPU Hessians omit, and by the O(h^2) truncation, which
# is below 1e-6 au here. Hartree-Fock has no grid, and it agreed to 3e-7 au. The measured
# grid response is 1.7e-6 au for B3LYP-D3(BJ)/def2-SVP and 1.8e-5 au for wB97X-3c, so those
# tolerances are 2e-5 and 5e-5 au. r2SCAN-3c frequency jobs run at grid level 5, where its
# grid response is 8.6e-4 au (2.2e-3 au at level 3; spec section 9; docs/decisions.md), so
# its test asserts 1.2e-3 au. The frozen-grid test below removes the grid response and
# checks the rest of the r2SCAN-3c tensors to 2e-5 au (measured 6.9e-6 au at level 5).

APT_CASES = [
    pytest.param(dict(method="r2scan-3c"), 1.2e-3, id="r2scan-3c"),
    pytest.param(dict(method="wb97x-3c"), 5e-5, id="wb97x-3c"),
    # PySCF 2.14's CPHF solve leaves 1.9e-4 au here (the venv-engine job at the version floor,
    # 2026-12-12), against 2e-5 on 2.15.1; docs/decisions.md, "Cluster software on Slurm".
    pytest.param(dict(method="b3lyp-d3bj", basis="def2-svp"),
                 2.5e-4 if pyscf_below_2_15() else 2e-5, id="b3lyp-d3bj"),
    pytest.param(dict(method="hf", basis="def2-svp"), 1e-5, id="hf"),
]


def finite_difference_dipole_derivatives(molecule, device, step=1e-3, frozen_grid=None,
                                         **request):
    """Central differences of the dipole at the grid level a frequency job would use.

    With ``frozen_grid`` set to (coords, weights) from the reference geometry, every displaced
    SCF integrates on that fixed grid, so the differences contain no grid response.
    """
    from qchem_workbench.runner.engine import to_numpy

    grid_level = resolve(CalculationRequest(task=Task.FREQ, **request)).value("grid_level")
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, scf_conv_tol=1e-11,
                                      grid_level=grid_level, **request))
    coords = build_scf(molecule, calc, device).mol.atom_coords()  # bohr
    natm = len(coords)
    derivatives = np.zeros((natm, 3, 3))  # [atom, coordinate, dipole component]
    for atom in range(natm):
        for axis in range(3):
            dipoles = []
            for sign in (1, -1):
                shifted = coords.copy()
                shifted[atom, axis] += sign * step
                mf = build_scf(molecule.with_coordinates(shifted * BOHR_IN_ANGSTROM), calc,
                               device)
                mf.conv_tol_grad = 1e-8
                if frozen_grid is not None:
                    grids = mf.grids
                    grids.coords, grids.weights = frozen_grid
                    grids.build = lambda *args, grids=grids, **kwargs: grids
                run_scf(mf)
                dipoles.append(to_numpy(mf.dip_moment(unit="AU", verbose=0)))
            derivatives[atom, axis] = (dipoles[0] - dipoles[1]) / (2 * step)
    return derivatives


def _analytic_scf_and_dipole_derivatives(molecule, device, **request):
    calc = resolve(CalculationRequest(task=Task.FREQ, scf_conv_tol=1e-11, **request))
    mf = build_scf(molecule, calc, device)
    mf.conv_tol_grad = 1e-8
    run_scf(mf)
    return mf, hessian_and_dipole_derivatives(mf, device)[1]


def _analytic_dipole_derivatives(molecule, device, **request):
    return _analytic_scf_and_dipole_derivatives(molecule, device, **request)[1]


@pytest.mark.parametrize(("request_", "tolerance"), APT_CASES)
def test_cpu_dipole_derivatives_match_finite_differences_of_the_dipole(water, request_,
                                                                       tolerance):
    analytic = _analytic_dipole_derivatives(water, "cpu", **request_)
    numeric = finite_difference_dipole_derivatives(water, "cpu", **request_)
    assert np.abs(analytic - numeric).max() < tolerance


def test_cpu_r2scan3c_dipole_derivatives_match_finite_differences_on_a_frozen_grid(water):
    # Every displaced SCF integrates on the reference geometry's grid, so the differences
    # omit the grid response exactly as the analytic tensors do.
    mf, analytic = _analytic_scf_and_dipole_derivatives(water, "cpu", method="r2scan-3c")
    assert mf.grids.level == 5
    frozen = (mf.grids.coords.copy(), mf.grids.weights.copy())
    numeric = finite_difference_dipole_derivatives(water, "cpu", frozen_grid=frozen,
                                                   method="r2scan-3c")
    assert np.abs(analytic - numeric).max() < 2e-5


# On the GPU, ωB97X-3c's analytic dipole derivatives differ from the differences by 6.1e-5 au at
# its grid level 3. The CPU and GPU differences agree to 6e-6 au, and the GPU's analytic DFT
# response in the vDZP basis differs from the CPU's (B3LYP/vDZP: 5.0e-5 au on the GPU, 3.1e-6
# au on the CPU; docs/decisions.md), so the tolerance of 1e-4 au covers that measured
# GPU4PySCF 1.9.2 gap. The gap does not shrink on a finer grid (9.7e-5 au at level 5), so
# this bound would have little margin if ωB97X-3c frequency jobs moved to level 5.
GPU_APT_CASES = [
    pytest.param(dict(method="b3lyp-d3bj", basis="def2-svp"), 2e-5, id="b3lyp-d3bj"),
    pytest.param(dict(method="wb97x-3c"), 1e-4, id="wb97x-3c"),
]


@pytest.mark.gpu
@pytest.mark.parametrize(("request_", "tolerance"), GPU_APT_CASES)
def test_gpu_dipole_derivatives_match_finite_differences_of_the_dipole(water, request_,
                                                                       tolerance):
    analytic = _analytic_dipole_derivatives(water, "gpu", **request_)
    numeric = finite_difference_dipole_derivatives(water, "gpu", **request_)
    assert np.abs(analytic - numeric).max() < tolerance


# --- Residual gradient -----------------------------------------------------------------------
# Every frequency result records the nuclear gradient of the Hessian's SCF at its geometry. The
# gradient omits the integration-grid response, as the optimiser's gradient does, so it is the
# exact derivative of the energy on a grid frozen at the reference geometry. Central differences
# of the energy on that frozen grid (step 1e-3 bohr, conv_tol 1e-11) therefore check every term
# of the analytic gradient, including dispersion and gCP. On the water fixture the r2SCAN-3c gCP
# gradient reaches 1.46e-3 and its D4 gradient 9.2e-6 hartree/bohr, and the B3LYP-D3(BJ)/def2-SVP
# D3(BJ) gradient reaches 2.3e-6 hartree/bohr (PySCF Gradients.get_gcp and get_dispersion,
# 2026-11-23). The measured gaps are 2.6e-7 hartree/bohr for r2SCAN-3c at grid level 5 and
# 1.4e-7 for B3LYP-D3(BJ) at level 3, so the tolerances (1e-6 and 5e-7) sit above the gaps
# and below the smallest dispersion term, and a missing term fails the test.

GRADIENT_CASES = [
    pytest.param(dict(method="r2scan-3c"), 1e-6, id="r2scan-3c"),
    pytest.param(dict(method="b3lyp-d3bj", basis="def2-svp"), 5e-7, id="b3lyp-d3bj"),
]


def finite_difference_gradient_on_a_frozen_grid(mf, molecule, calc, step=1e-3):
    frozen = (mf.grids.coords.copy(), mf.grids.weights.copy())
    coords = mf.mol.atom_coords()  # bohr
    gradient = np.zeros_like(coords)
    for atom in range(len(coords)):
        for axis in range(3):
            energies = []
            for sign in (1, -1):
                shifted = coords.copy()
                shifted[atom, axis] += sign * step
                moved = build_scf(molecule.with_coordinates(shifted * BOHR_IN_ANGSTROM), calc,
                                  "cpu")
                grids = moved.grids
                grids.coords, grids.weights = frozen
                grids.build = lambda *args, grids=grids, **kwargs: grids
                energies.append(run_scf(moved))
            gradient[atom, axis] = (energies[0] - energies[1]) / (2 * step)
    return gradient


@pytest.mark.parametrize(("request_", "tolerance"), GRADIENT_CASES)
def test_cpu_residual_gradient_matches_energy_differences_on_a_frozen_grid(water, request_,
                                                                           tolerance):
    from qchem_workbench.runner.frequencies import residual_gradient

    calc = resolve(CalculationRequest(task=Task.FREQ, scf_conv_tol=1e-11, **request_))
    mf = build_scf(water, calc, "cpu")
    run_scf(mf)
    analytic = np.asarray(residual_gradient(mf, calc).gradient_hartree_per_bohr)
    numeric = finite_difference_gradient_on_a_frozen_grid(mf, water, calc)
    assert np.abs(analytic - numeric).max() < tolerance


@pytest.mark.gpu
def test_gpu_frequency_job_records_the_cpu_residual_gradient_in_def2_svp(water_on_cpu_and_gpu):
    # The CPU B3LYP-D3(BJ) gradient, D3(BJ) term included, is checked against energy
    # differences above; Hartree-Fock has no grid.
    method, cpu, gpu = water_on_cpu_and_gpu
    assert gpu.residual_gradient.grid_level == (None if method == "hf" else 3)
    assert np.allclose(gpu.residual_gradient.gradient_hartree_per_bohr,
                       cpu.residual_gradient.gradient_hartree_per_bohr, atol=1e-6)
    assert gpu.residual_gradient.is_stationary is False


def test_cpu_b3lyp_d3bj_residual_gradient_of_the_water_fixture_has_this_rms(water):
    # Literal value from this engine's CPU run at the unoptimised fixture (2026-11-23).
    _, (vib, _) = analyse(water, method="b3lyp-d3bj", basis="def2-svp")
    assert vib.residual_gradient.rms_hartree_per_bohr == pytest.approx(1.010302e-2, abs=1e-6)


def test_cpu_frequency_job_does_not_import_pyscf_prop(water_xyz):
    # Importing any pyscf.prop module imports the whole package, whose modules warn at import
    # that they are under testing. A fresh interpreter shows what a real job imports. The
    # conftest water geometry reaches it through the QCW_TEST_XYZ environment variable.
    import os
    import subprocess
    import sys

    code = (
        "import os, sys\n"
        "from qchem_workbench.core.calculation import CalculationRequest, Task, resolve\n"
        "from qchem_workbench.core.molecule import Molecule\n"
        "from qchem_workbench.runner.engine import build_scf, run_scf\n"
        "from qchem_workbench.runner.frequencies import harmonic_analysis_with_ir\n"
        "water = Molecule.from_xyz(os.environ['QCW_TEST_XYZ'])\n"
        "calc = resolve(CalculationRequest(task=Task.FREQ, method='hf', basis='def2-svp'))\n"
        "mf = build_scf(water, calc, 'cpu')\n"
        "run_scf(mf)\n"
        "harmonic_analysis_with_ir(mf, calc, 'cpu')\n"
        "print(sorted(m for m in sys.modules if m.startswith('pyscf.prop')))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          check=True, env={**os.environ, "QCW_TEST_XYZ": water_xyz})
    assert done.stdout.strip().splitlines()[-1] == "[]"


@pytest.mark.gpu
def test_gpu_wb97x_3c_frequency_job_records_the_cpu_residual_gradient(water):
    # ωB97X-3c adds D4 dispersion and no gCP. Its D4 gradient on the water fixture reaches
    # 7.9e-5 hartree/bohr, and the GPU and CPU residual gradients agree to 3.6e-7
    # (docs/evidence/2026-11-23-residual-gradient/result.json). The 2e-6 tolerance sits above
    # that gap and far below the D4 term, so a GPU gradient without dispersion fails the test.
    from qchem_workbench.runner.engine import to_numpy
    from qchem_workbench.runner.frequencies import residual_gradient

    calc = resolve(CalculationRequest(task=Task.FREQ, method="wb97x-3c"))
    cpu_mf = _converged_scf(water, "cpu", method="wb97x-3c")
    gpu_mf = _converged_scf(water, "gpu", method="wb97x-3c")
    d4 = np.abs(to_numpy(gpu_mf.Gradients().get_dispersion())).max()
    print(f"wB97X-3c D4 gradient term on water: {d4:.3e} hartree/bohr")
    assert d4 > 1e-5
    cpu = np.asarray(residual_gradient(cpu_mf, calc).gradient_hartree_per_bohr)
    gpu = np.asarray(residual_gradient(gpu_mf, calc).gradient_hartree_per_bohr)
    assert np.abs(gpu - cpu).max() < 2e-6


def test_a_water_frequency_job_records_three_normal_modes_of_three_atoms(make_bundle, water):
    from .conftest import run_and_read

    r = run_and_read(make_bundle(water, task="freq", method="hf", basis="def2-svp",
                                 device="cpu"))
    modes = r.vibrations.normal_modes
    assert len(modes) == 3 and all(len(m) == 3 for m in modes)
    assert r.vibrations.stationary_point in ("minimum", "not stationary")
