"""The second-order solver and its stability checks (runner/scf_fallback.py) on the real engine.

The PCl3 tests need GMTKN55's INV24.tar, which states no licence and so is not in the repository.
QCW_INV24_TAR names the file; without it they use the validation suite's download cache
(validation-cache/gmtkn55/INV24.tar) and are skipped when neither exists."""

import hashlib
import os
import tarfile
from pathlib import Path

import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.units import HARTREE_TO_KCAL_PER_MOL
from qchem_workbench.runner.engine import build_scf, energy_terms, run_scf, to_numpy
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.scf_fallback import (
    internal_stability,
    lowest_rotation_cpu,
    second_order_scf,
    solve_from,
    unrestricted_stability,
)

from .conftest import run_and_read

DEVICES = ["cpu", pytest.param("gpu", marks=pytest.mark.gpu)]
# Density fitting with D4 and gCP, a hybrid with D3(BJ), a range-separated hybrid with VV10, and
# Hartree-Fock.
LEVELS = {"r2scan-3c": {}, "b3lyp-d3bj": {"basis": "def2-svp"}, "wb97x-v": {"basis": "def2-svp"},
          "hf": {"basis": "def2-svp"}}


def calc(**request):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, **request))


@pytest.fixture(autouse=True)
def composite_methods(request):
    """PySCF 2.14, the oldest the runner takes, has no r2SCAN-3c."""
    from .conftest import pyscf_below_2_15

    if pyscf_below_2_15() and "r2scan-3c" in request.node.name:
        pytest.skip("PySCF 2.14 has no composite 3c methods")


def stop_early(molecule, device, **request):
    """An SCF object stopped after 3 cycles, with its normal limit restored for the second
    solver, and the failure that run_scf raised."""
    mf = build_scf(molecule, calc(**request), device)
    mf.max_cycle = 3
    with pytest.raises(CalculationFailed) as caught:
        run_scf(mf)
    mf.max_cycle = 100
    return mf, caught.value


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("method", LEVELS)
def test_the_second_solver_reaches_the_energy_the_first_one_converges_to(water, method, device):
    reference = build_scf(water, calc(method=method, **LEVELS[method]), device)
    expected = run_scf(reference)
    mf, failure = stop_early(water, device, method=method, **LEVELS[method])
    records = []
    assert second_order_scf(mf, device, failure, records.append) == pytest.approx(expected,
                                                                                  abs=1e-7)
    assert energy_terms(mf) == pytest.approx(energy_terms(reference), abs=1e-9)
    assert np.allclose(to_numpy(mf.mo_energy), to_numpy(reference.mo_energy), atol=1e-4)
    assert [a.stable for a in records[-1].attempts] == [True, True]
    assert records[-1].unrestricted_stable is True


def homo_lumo_swapped(mf):
    """The orbitals with two electrons moved from the HOMO to the LUMO."""
    homo = int((mf.mo_occ > 0).sum()) - 1
    order = list(range(mf.mo_coeff.shape[1]))
    order[homo], order[homo + 1] = order[homo + 1], order[homo]
    return mf.mo_coeff[:, order]


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("method", LEVELS)
def test_the_stability_check_passes_the_ground_state_and_fails_a_doubly_excited_one(
        water, method, device):
    mf = build_scf(water, calc(method=method, **LEVELS[method]), device)
    run_scf(mf)
    assert internal_stability(mf, device)[0] is True
    mf.mo_coeff = homo_lumo_swapped(mf)
    assert internal_stability(mf, device)[0] is False


@pytest.mark.parametrize("device", DEVICES)
def test_an_excited_hartree_fock_solution_is_followed_to_the_ground_state(water, device):
    mf = build_scf(water, calc(method="hf", basis="def2-svp"), device)
    ground = run_scf(mf)
    # Water's HOMO (b1) and LUMO (a1) differ in symmetry, so no gradient leads back and the
    # Newton solver stays at an excited solution until the stability check finds the way down.
    attempt, solution, _ = solve_from(mf, device, "fresh_guess", mo_coeff=homo_lumo_swapped(mf),
                                      mo_occ=mf.mo_occ)
    print(f"EXCITED {device}: {attempt}; ground {ground}")
    assert attempt.instabilities_followed >= 1
    assert attempt.stable is True
    assert solution.energy == pytest.approx(ground, abs=1e-6)


@pytest.mark.parametrize("method", ["hf", "b3lyp-d3bj"])
def test_the_cpu_stability_eigenvalue_is_the_lowest_one_of_pyscfs_dense_orbital_hessian(
        water, method):
    from pyscf.soscf import newton_ah

    mf = build_scf(water, calc(method=method, basis="sto-3g"), "cpu")
    run_scf(mf)
    _, product, diagonal = newton_ah.gen_g_hop_rhf(mf, mf.mo_coeff, mf.mo_occ)
    dense = np.array([2 * product(row) for row in np.eye(diagonal.size)])
    converged, value, _ = lowest_rotation_cpu(mf)
    assert converged
    assert value == pytest.approx(np.linalg.eigvalsh((dense + dense.T) / 2)[0], abs=1e-5)


@pytest.mark.parametrize("device", DEVICES)
def test_stretched_hydrogen_is_stable_as_restricted_and_unstable_as_unrestricted(device):
    mf = build_scf(Molecule.from_xyz("H 0 0 0\nH 0 0 2.5"), calc(method="hf", basis="def2-svp"),
                   device)
    run_scf(mf)
    assert internal_stability(mf, device)[0] is True
    assert unrestricted_stability(mf) is False


@pytest.mark.parametrize("task", ["single-point", "freq"])
def test_a_job_that_runs_out_of_cycles_completes_with_the_second_solver(make_bundle, water, task):
    # Six cycles are too few for the first solver at 1e-9 hartree and enough for Newton's.
    request = dict(method="hf", basis="def2-svp", device="cpu")
    result = run_and_read(make_bundle(water, task=task, scf_max_cycle=6, **request))
    assert result.status == "completed", result.failure
    assert result.scf_fallback.first_solver_cycles == 6
    reference = build_scf(water, calc(**request), "cpu")
    assert result.energy_hartree == pytest.approx(run_scf(reference), abs=1e-7)
    if task == "freq":
        from qchem_workbench.runner.frequencies import vibrational_analysis

        expected, _ = vibrational_analysis(
            reference, resolve(CalculationRequest(task=Task.FREQ, **request)), "cpu")
        assert result.vibrations.frequencies_cm1 == pytest.approx(expected.frequencies_cm1,
                                                                  abs=0.5)


# PCl3 -----------------------------------------------------------------------------------------

def inv24(system: str) -> Molecule:
    from qchem_workbench.validation.sources import load_sources

    path = Path(os.environ.get("QCW_INV24_TAR")
                or Path(__file__).parents[2] / "validation-cache" / "gmtkn55" / "INV24.tar")
    if not path.is_file():
        pytest.skip("GMTKN55's INV24.tar is not here; set QCW_INV24_TAR")
    expected = load_sources()["gmtkn55/INV24.tar"].sha256
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    with tarfile.open(path) as tar:
        text = tar.extractfile(f"INV24/{system}/struc.xyz").read().decode("utf-8")
    return Molecule.from_xyz("\n".join(text.splitlines()[2:]), name=system)


@pytest.mark.parametrize("device", DEVICES)
def test_the_pcl3_transition_state_completes_at_the_lower_of_its_two_r2scan_3c_solutions(
        make_bundle, device):
    result = run_and_read(make_bundle(inv24("PCl3_TS"), task="single-point", method="r2scan-3c",
                                      device=device))
    print(f"PCL3_TS {device}: {result.energy_hartree} {result.scf_fallback} {result.failure}")
    assert result.status == "completed", result.failure
    assert result.scf_fallback is not None
    # The developer's two Newton runs gave -1721.8154 and -1721.7892 hartree.
    assert result.energy_hartree == pytest.approx(-1721.8154, abs=2e-4)


def test_the_pcl3_inversion_barrier_matches_the_published_r2scan_3c_value(make_bundle):
    molecule, saddle = (run_and_read(make_bundle(inv24(system), task="single-point",
                                                 method="r2scan-3c", device="cpu"))
                        for system in ("PCl3", "PCl3_TS"))
    barrier = (saddle.energy_hartree - molecule.energy_hartree) * HARTREE_TO_KCAL_PER_MOL
    print(f"PCL3 barrier {barrier:.3f} kcal/mol")
    # GMTKN55's r2SCAN-3c page for INV24, reaction 9: reference 79.7 and deviation 3.22 kcal/mol
    # (results/INV24/r2SCAN-3c/result.html, read 2027-01-02). The other solution is 16 higher.
    assert barrier == pytest.approx(82.92, abs=0.5)
