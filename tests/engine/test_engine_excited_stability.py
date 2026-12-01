"""The UV-Vis step's stability check on both devices. PySCF 2.15.1 and GPU4PySCF 1.9.2 drop
imaginary TDHF roots without an error, so before this check a TDHF triplet job on ethylene
reported 8.642 eV as its lowest triplet where CIS gives 3.585 eV
(docs/evidence/2026-11-28-uv-vis-gpu-agreement). The expected eigenvalues come from A and B
built by PySCF's get_ab() on the CPU and diagonalised in full."""

import numpy as np
import pytest
from pyscf import gto, scf

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.engine import run_scf
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import (
    build_uv_vis_scf,
    excited_states,
    response_stability,
    run_excitations,
)

from .test_engine_excited_gpu import ETHYLENE, PYRIDINE

EV = 27.211386245988
DEVICES = ["cpu", pytest.param("gpu", marks=pytest.mark.gpu)]


def step(**uv_vis):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis={
        "method": "hf", "basis": "def2-svp", "states": 5, **uv_vis})).uv_vis


@pytest.fixture(scope="module")
def ethylene_ab():
    """The lowest eigenvalues (hartree) of A + B and A for each spin, ethylene HF/def2-SVP."""
    atoms = zip(ETHYLENE.elements, ETHYLENE.coordinates_angstrom, strict=True)
    mf = scf.RHF(gto.M(atom=list(atoms), basis="def2-svp", verbose=0))
    mf.conv_tol = 1e-9
    mf.kernel()
    lowest = {}
    for spin in ("singlet", "triplet"):
        td = mf.TDHF()
        td.singlet = spin == "singlet"
        a, b = td.get_ab()
        n = a.shape[0] * a.shape[1]
        a, b = a.reshape(n, n), b.reshape(n, n)
        lowest[spin, "tddft"] = np.linalg.eigvalsh(a + b)[0]
        lowest[spin, "tda"] = np.linalg.eigvalsh(a)[0]
    return lowest


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("spin", ["singlet", "triplet"])
@pytest.mark.parametrize("approximation", ["tddft", "tda"])
def test_the_stability_eigenvalue_matches_the_full_diagonalisation_of_pyscf_get_ab(
        device, spin, approximation, ethylene_ab):
    s = step(approximation=approximation)
    mf = build_uv_vis_scf(ETHYLENE, s, device)
    run_scf(mf)
    xy = run_excitations(mf, s, spin=spin, nstates=8)[3]
    lowest, converged, threshold = response_stability(mf, s, spin=spin, device=device, xy=xy)
    print(f"\nSTABILITY {device} {spin} {approximation} {lowest * EV:.6f} eV "
          f"(get_ab {ethylene_ab[spin, approximation] * EV:.6f} eV)")
    assert converged and threshold == 1e-3
    assert lowest == pytest.approx(ethylene_ab[spin, approximation], abs=1e-6)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("molecule", [ETHYLENE, PYRIDINE], ids=["ethylene", "pyridine"])
def test_tdhf_triplets_fail_the_step_as_an_unstable_ground_state(device, molecule):
    with pytest.raises(CalculationFailed) as caught:
        excited_states(molecule, step(spin="triplet"), device, device, None, None, None)
    print(f"\nUNSTABLE {device} {molecule.name}: {caught.value.message}")
    assert caught.value.reason == "ground_state_unstable"
    assert "triplet" in caught.value.message
    assert 'approximation = "tda"' in caught.value.suggestions[0]


@pytest.mark.parametrize("device", DEVICES)
def test_the_ethylene_tdhf_failure_states_the_negative_triplet_eigenvalue(device, ethylene_ab):
    with pytest.raises(CalculationFailed) as caught:
        excited_states(ETHYLENE, step(spin="triplet"), device, device, None, None, None)
    assert f"{ethylene_ab['triplet', 'tddft'] * EV:.4f} eV" in caught.value.message


@pytest.mark.parametrize("device", DEVICES)
def test_cis_triplets_of_ethylene_still_run_and_start_at_the_lowest_eigenvalue_of_a(
        device, ethylene_ab):
    r = excited_states(ETHYLENE, step(spin="triplet", approximation="tda"), device, device,
                       None, None, None)
    assert len(r.states) == 5
    assert r.states[0].energy_ev == pytest.approx(ethylene_ab["triplet", "tda"] * EV, abs=1e-4)


@pytest.mark.parametrize("device", DEVICES)
def test_tdhf_singlets_of_ethylene_still_run(device):
    r = excited_states(ETHYLENE, step(), device, device, None, None, None)
    assert len(r.states) == 5 and r.states[0].energy_ev > 7
