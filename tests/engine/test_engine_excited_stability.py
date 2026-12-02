"""The UV-Vis step's stability check on both devices. PySCF 2.15.1 and GPU4PySCF 1.9.2 drop
TDHF roots with ω² ≤ 0 without an error, so before this check a TDHF triplet job on ethylene
reported 8.642 eV as its lowest triplet where CIS gives 3.585 eV
(docs/evidence/2026-11-28-uv-vis-gpu-agreement). The expected eigenvalues come from A and B
built by PySCF's get_ab() on the CPU and diagonalised in full."""

import numpy as np
import pytest
from pyscf import gto, scf

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import run_scf
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.excited import (
    TDA_THRESHOLD,
    UnstableReference,
    _td,
    build_uv_vis_scf,
    excited_states,
    lr_eig_module,
    run_excitations,
    watch_subspace_solver,
)

from .test_engine_excited_gpu import ETHYLENE, PYRIDINE

EV = 27.211386245988
DEVICES = ["cpu", pytest.param("gpu", marks=pytest.mark.gpu)]
# H2 stretched to 3.0 Å: the restricted ground state lies far above the triplet, so the lowest
# eigenvalue of the triplet A is negative (-4.3567 eV in probe 4 of
# docs/evidence/2026-12-01-uv-vis-stability).
STRETCHED_H2 = Molecule.from_xyz("H 0 0 0\nH 0 0 3.0", name="stretched H2")
MOLECULES = {"ethylene": ETHYLENE, "pyridine": PYRIDINE, "stretched H2": STRETCHED_H2}


def step(**uv_vis):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis={
        "method": "hf", "basis": "def2-svp", "states": 5, **uv_vis})).uv_vis


@pytest.fixture(scope="module")
def lowest_ab():
    """The lowest eigenvalues (hartree) of A + B and A for each molecule and spin,
    HF/def2-SVP, keyed (molecule, spin, approximation)."""
    lowest = {}
    for name, molecule in MOLECULES.items():
        atoms = zip(molecule.elements, molecule.coordinates_angstrom, strict=True)
        mf = scf.RHF(gto.M(atom=list(atoms), basis="def2-svp", verbose=0))
        mf.conv_tol = 1e-9
        mf.kernel()
        for spin in ("singlet", "triplet"):
            td = mf.TDHF()
            td.singlet = spin == "singlet"
            a, b = td.get_ab()
            n = a.shape[0] * a.shape[1]
            a, b = a.reshape(n, n), b.reshape(n, n)
            lowest[name, spin, "tddft"] = np.linalg.eigvalsh(a + b)[0]
            lowest[name, spin, "tda"] = np.linalg.eigvalsh(a)[0]
    return lowest


@pytest.mark.parametrize("device", DEVICES)
def test_the_tda_threshold_is_the_engines_own_threshold_for_a_kept_root(device):
    mf = build_uv_vis_scf(ETHYLENE, step(approximation="tda"), device)
    assert type(mf.TDA()).positive_eig_threshold == TDA_THRESHOLD == 1e-3


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("spin", ["singlet", "triplet"])
@pytest.mark.parametrize("molecule", ["ethylene", "pyridine"])
def test_the_tdhf_solve_drops_a_root_exactly_when_a_plus_b_from_pyscf_get_ab_has_a_negative_eigenvalue(  # noqa: E501
        device, spin, molecule, lowest_ab):
    s = step(approximation="tddft")
    mf = build_uv_vis_scf(MOLECULES[molecule], s, device)
    run_scf(mf)
    td = _td(mf, s, spin)
    td.nstates = 8
    with watch_subspace_solver(lr_eig_module(device)) as record:
        try:
            td.kernel()
        except UnstableReference:
            pass  # the wrapper stops the TD calculation at the first dropped root
    lowest = lowest_ab[molecule, spin, "tddft"]
    print(f"\nSTABILITY {device} {molecule} {spin} tddft calls={record.calls} "
          f"dropped={record.dropped} failure={record.failure} "
          f"(get_ab A + B lowest {lowest * EV:.6f} eV)")
    assert record.calls > 0 and record.failure is None
    assert bool(record.dropped) == (lowest < 0)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("spin", ["singlet", "triplet"])
@pytest.mark.parametrize("molecule", ["ethylene", "pyridine", "stretched H2"])
def test_the_lowest_tda_root_of_the_step_is_the_lowest_eigenvalue_of_a(
        device, spin, molecule, lowest_ab):
    s = step(approximation="tda", states=2)
    mf = build_uv_vis_scf(MOLECULES[molecule], s, device)
    run_scf(mf)
    e = run_excitations(mf, s, spin=spin, nstates=5, device=device)[0]
    print(f"\nSTABILITY {device} {molecule} {spin} tda {min(e) * EV:.6f} eV "
          f"(get_ab {lowest_ab[molecule, spin, 'tda'] * EV:.6f} eV)")
    assert min(e) == pytest.approx(lowest_ab[molecule, spin, "tda"], abs=1e-6)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("molecule,solvent", [("ethylene", None), ("pyridine", None),
                                              ("pyridine", "ethanol")])
def test_tdhf_triplets_fail_the_step_as_an_unstable_ground_state(device, molecule, solvent):
    with pytest.raises(CalculationFailed) as caught:
        excited_states(MOLECULES[molecule], step(spin="triplet", solvent=solvent), device,
                       device, None, None, None)
    print(f"\nUNSTABLE {device} {molecule} {solvent or 'gas'}: {caught.value.message}")
    assert caught.value.reason == "ground_state_unstable"
    assert "found a triplet excitation whose squared energy is zero or negative" in (
        caught.value.message)
    assert 'approximation = "tda"' in caught.value.suggestions[0]


@pytest.mark.parametrize("device", DEVICES)
def test_cis_triplets_of_stretched_h2_fail_the_step_with_the_negative_root(device, lowest_ab):
    with pytest.raises(CalculationFailed) as caught:
        excited_states(STRETCHED_H2, step(spin="triplet", approximation="tda", states=2),
                       device, device, None, None, None)
    print(f"\nUNSTABLE {device} stretched H2 tda: {caught.value.message}")
    assert caught.value.reason == "ground_state_unstable"
    assert "Tamm-Dancoff" in caught.value.message
    assert f"{lowest_ab['stretched H2', 'triplet', 'tda'] * EV:.4f} eV" in caught.value.message


@pytest.mark.parametrize("device", DEVICES)
def test_cis_triplets_of_ethylene_still_run_and_start_at_the_lowest_eigenvalue_of_a(
        device, lowest_ab):
    r = excited_states(ETHYLENE, step(spin="triplet", approximation="tda"), device, device,
                       None, None, None)
    assert len(r.states) == 5
    assert r.states[0].energy_ev == pytest.approx(
        lowest_ab["ethylene", "triplet", "tda"] * EV, abs=1e-4)


@pytest.mark.parametrize("device", DEVICES)
def test_tdhf_singlets_of_ethylene_still_run_and_start_at_7_94801_ev(device):
    # 7.94801 eV is the lowest TDHF singlet on both devices in the Task 10 singlet run
    # (docs/evidence/2026-11-28-uv-vis-gpu-agreement/engine-tests-singlets.txt, line 50).
    r = excited_states(ETHYLENE, step(), device, device, None, None, None)
    assert len(r.states) == 5
    assert r.states[0].energy_ev == pytest.approx(7.94801, abs=1e-4)


@pytest.mark.parametrize("device", DEVICES)
def test_hf_triplets_of_ethylene_in_ethanol_run_under_full_response(device):
    # The lowest triplet eigenvalue of A + B is +1.0034e-3 hartree (probe 5), so the TDHF
    # solve drops no root (probe 6), and the lowest TDHF triplet is real at 0.4385 eV.
    r = excited_states(ETHYLENE, step(spin="triplet", solvent="ethanol"), device, device,
                       None, None, None)
    print(f"\nSTABLE {device} ethylene hf ethanol triplet {r.states[0].energy_ev:.6f} eV")
    assert r.states[0].energy_ev == pytest.approx(0.4385, abs=1e-4)
