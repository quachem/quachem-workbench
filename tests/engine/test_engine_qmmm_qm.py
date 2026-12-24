"""The embedded quantum region (runner/qmmm/qm.py): water in the field of a TIP3P water's three
point charges, the geometry and charges of Psi4's tests/extern1 (commit f2492db1)."""

import numpy as np
import pytest

pytest.importorskip("pyscf")

from pyscf import dft, gto, qmmm, scf  # noqa: E402

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve  # noqa: E402
from qchem_workbench.core.units import BOHR_IN_ANGSTROM  # noqa: E402
from qchem_workbench.runner.engine import QmAtoms  # noqa: E402
from qchem_workbench.runner.qmmm.qm import (  # noqa: E402
    embedded_energy_and_gradients,
    embedded_scf,
    quantum_atoms,
)

WATER = QmAtoms(elements=("O", "H", "H"),
                coordinates_angstrom=((-0.778803, 0.0, 1.132683), (-0.666682, 0.764099, 1.706291),
                                      (-0.666682, -0.764099, 1.706290)))
CHARGE_XYZ = np.array([[1.649232019048, 0.0, -2.356023604706],
                       [0.544757019107, 0.0, -3.799961446760],
                       [0.544757019107, 0.0, -0.912085762652]])
CHARGES = np.array([-0.834, 0.417, 0.417])
ZINC_WATER = QmAtoms(elements=("Zn", "O", "H", "H"),
                     coordinates_angstrom=((0.0, 0.0, 0.0), (0.0, 0.0, 2.0), (0.76, 0.0, 2.6),
                                           (-0.76, 0.0, 2.6)), charge=1, multiplicity=2)
ZINC_CHARGES_XYZ = np.array([[0.0, 3.5, 0.0], [3.5, 0.0, 0.0]])
ZINC_CHARGES = np.array([-0.5, -0.5])


def hf(basis="6-31g*"):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis=basis))


def test_embedded_energy_equals_direct_pyscf_mm_charge_call():
    ours = embedded_energy_and_gradients(embedded_scf(WATER, CHARGE_XYZ, CHARGES, hf(), "cpu"))[0]
    mol = gto.M(atom=list(zip(WATER.elements, WATER.coordinates_angstrom, strict=True)),
                basis="6-31g*", unit="Angstrom", verbose=0)
    direct = qmmm.mm_charge(scf.RHF(mol), CHARGE_XYZ, CHARGES, unit="Angstrom")
    direct.conv_tol = 1e-9
    assert ours == pytest.approx(direct.kernel(), abs=1e-8)


@pytest.mark.gpu
def test_embedded_energy_on_gpu_matches_cpu():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="wb97x-3c"))
    cpu = embedded_energy_and_gradients(embedded_scf(WATER, CHARGE_XYZ, CHARGES, calc, "cpu"))
    gpu = embedded_energy_and_gradients(embedded_scf(WATER, CHARGE_XYZ, CHARGES, calc, "gpu"))
    assert gpu[0] == pytest.approx(cpu[0], abs=1e-6)
    assert gpu[2] == pytest.approx(cpu[2], abs=1e-6)


def test_embedded_gradient_on_charges_matches_finite_difference():
    calc = hf()
    _, _, g_mm = embedded_energy_and_gradients(embedded_scf(WATER, CHARGE_XYZ, CHARGES, calc,
                                                            "cpu"))
    step = 1e-4 * BOHR_IN_ANGSTROM
    for i in range(3):
        for k in range(3):
            plus, minus = CHARGE_XYZ.copy(), CHARGE_XYZ.copy()
            plus[i, k] += step
            minus[i, k] -= step
            ep = embedded_energy_and_gradients(embedded_scf(WATER, plus, CHARGES, calc, "cpu"))[0]
            em = embedded_energy_and_gradients(embedded_scf(WATER, minus, CHARGES, calc,
                                                            "cpu"))[0]
            assert g_mm[i, k] == pytest.approx((ep - em) / 2e-4, abs=1e-5)


def test_quantum_molecule_has_link_hydrogens_after_the_quantum_atoms():
    coords = np.array([[0.0, 0, 0], [1.0, 0, 0], [2.0, 0, 0], [3.0, 0, 0]])
    atoms = quantum_atoms(["C", "N", "C", "O"], coords, [2, 3], np.array([[1.3, 0.0, 0.0]]),
                          charge=0, multiplicity=1)
    assert atoms.elements == ("C", "O", "H")
    assert atoms.coordinates_angstrom == ((2.0, 0.0, 0.0), (3.0, 0.0, 0.0), (1.3, 0.0, 0.0))


def test_open_shell_embedded_zinc_complex_energy_equals_direct_pyscf_call():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="pbe0-d3bj",
                                      basis="def2-svp"))
    ours = embedded_energy_and_gradients(embedded_scf(ZINC_WATER, ZINC_CHARGES_XYZ, ZINC_CHARGES,
                                                      calc, "cpu"))[0]
    mol = gto.M(atom=list(zip(ZINC_WATER.elements, ZINC_WATER.coordinates_angstrom,
                              strict=True)), basis="def2-svp", unit="Angstrom", charge=1, spin=1,
                verbose=0)
    direct = qmmm.mm_charge(dft.UKS(mol, xc="pbe0-d3bj"), ZINC_CHARGES_XYZ, ZINC_CHARGES,
                            unit="Angstrom")
    direct.conv_tol = 1e-9
    assert ours == pytest.approx(direct.kernel(), abs=1e-8)
    assert ours == pytest.approx(-1855.0410737, abs=1e-6)


def test_qmmm_quantum_region_takes_the_jobs_memory(monkeypatch):
    from qchem_workbench.core.result import EngineMemory
    from qchem_workbench.runner import engine

    monkeypatch.setattr(engine, "job_engine_memory", lambda: EngineMemory(
        max_memory_mb=6144, limit_mb=8192, source="cgroup"))
    mf = embedded_scf(WATER, CHARGE_XYZ, CHARGES, hf(), "cpu")
    assert mf.mol.max_memory == 6144
