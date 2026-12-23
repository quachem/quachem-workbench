"""Forces and stress of periodic jobs (runner/periodic/forces.py) against central differences of
the energy on the CPU: the SCF part with SZV, a smeared metal's free energy, and D3(BJ)."""

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import ALUMINIUM, DISTORTED_SILICON, HBN  # noqa: E402

from qchem_workbench.core.periodic import (  # noqa: E402
    PERIODIC_METHODS,
    PeriodicRequest,
    resolve_periodic,
)
from qchem_workbench.core.units import BOHR_IN_ANGSTROM  # noqa: E402
from qchem_workbench.runner.periodic.forces import (  # noqa: E402
    dispersion,
    energy_forces_stress,
)
from qchem_workbench.runner.periodic.scf import build_cell, build_kscf, run_kscf  # noqa: E402

STEP_BOHR = 1e-3
STRAIN = 1e-3
VOIGT = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]


def displaced(structure, atom: int, axis: int, bohr: float):
    xyz = np.array(structure.coordinates_angstrom)
    xyz[atom, axis] += bohr * BOHR_IN_ANGSTROM
    return structure.moved(xyz)


def strained(structure, i: int, j: int, strain: float):
    """The structure under the symmetric strain with this ij component."""
    e = np.eye(3)
    e[i, j] += strain / 2
    e[j, i] += strain / 2
    return structure.moved(np.array(structure.coordinates_angstrom) @ e,
                           np.array(structure.lattice_vectors_angstrom) @ e)


def converged(structure, mesh=None, **request):
    """The SCF at a tight threshold, on a given plane-wave mesh so that differences compare
    energies on the same mesh."""
    request = {"method": "pbe", "basis": "gth-szv", "kmesh": (2, 2, 2), "device": "cpu",
               "scf_conv_tol": 1e-10, **request}
    resolved = resolve_periodic(PeriodicRequest(**request), structure)
    cell = build_cell(structure, resolved)
    if mesh is not None:
        cell.mesh = mesh
    mf = build_kscf(cell, resolved, "cpu")
    return mf, run_kscf(mf, resolved), resolved


def test_silicon_forces_match_central_differences_to_1e_5():
    mf, energy, resolved = converged(DISTORTED_SILICON)
    forces = energy_forces_stress(mf, energy, resolved.method,
                                  with_stress=False).forces_hartree_per_bohr
    for axis in range(3):
        up, down = (converged(displaced(DISTORTED_SILICON, 1, axis, s * STEP_BOHR), mf.cell.mesh)[1]
                    for s in (1, -1))
        assert forces[1, axis] == pytest.approx(-(up - down) / (2 * STEP_BOHR), abs=1e-5)


def test_silicon_stress_matches_strain_differences_to_1e_6():
    mf, energy, resolved = converged(DISTORTED_SILICON)
    stress = energy_forces_stress(mf, energy, resolved.method).stress_hartree_per_bohr3
    for i, j in VOIGT:
        up, down = (converged(strained(DISTORTED_SILICON, i, j, s * STRAIN), mf.cell.mesh)[1]
                    for s in (1, -1))
        assert stress[i, j] == pytest.approx((up - down) / (2 * STRAIN) / mf.cell.vol,
                                             abs=1e-6), (i, j)


def test_forces_of_a_smeared_metal_are_those_of_its_free_energy():
    moved = displaced(ALUMINIUM, 0, 0, 0.2)
    mf, energy, resolved = converged(moved, smearing=True)
    force = energy_forces_stress(mf, energy, resolved.method,
                                 with_stress=False).forces_hartree_per_bohr[0, 0]
    up, down = (converged(displaced(moved, 0, 0, s * STEP_BOHR), mf.cell.mesh,
                          smearing=True)[1] for s in (1, -1))
    assert force == pytest.approx(-(up - down) / (2 * STEP_BOHR), abs=1e-5)


def d3(structure):
    resolved = resolve_periodic(PeriodicRequest(kmesh=(1, 1, 1)), structure)
    cell = build_cell(structure, resolved)
    return dispersion(cell, PERIODIC_METHODS["pbe-d3bj"]), cell.vol


def test_d3bj_forces_and_stress_match_differences_for_two_layers_of_boron_nitride():
    shifted = displaced(HBN, 2, 2, 0.1)
    found, _ = d3(shifted)
    assert found.energy < 0
    for axis in range(3):
        up, down = (d3(displaced(shifted, 2, axis, s * STEP_BOHR))[0].energy for s in (1, -1))
        assert found.gradient[2, axis] == pytest.approx((up - down) / (2 * STEP_BOHR), abs=1e-7)
    for i, j in VOIGT:
        up, down = (d3(strained(shifted, i, j, s * STRAIN))[0].energy for s in (1, -1))
        assert found.strain_derivative[i, j] == pytest.approx((up - down) / (2 * STRAIN),
                                                              abs=1e-5), (i, j)


def test_d3bj_is_added_to_the_energy_the_forces_and_the_stress():
    mf, energy, _ = converged(DISTORTED_SILICON)
    plain = energy_forces_stress(mf, energy, PERIODIC_METHODS["pbe"])
    with_d3 = energy_forces_stress(mf, energy, PERIODIC_METHODS["pbe-d3bj"])
    term = dispersion(mf.cell, PERIODIC_METHODS["pbe-d3bj"])
    assert plain.dispersion_hartree is None
    assert with_d3.energy_hartree == pytest.approx(plain.energy_hartree + term.energy, abs=1e-12)
    assert np.allclose(with_d3.forces_hartree_per_bohr,
                       plain.forces_hartree_per_bohr - term.gradient, atol=1e-10)
    assert np.allclose(with_d3.stress_hartree_per_bohr3,
                       plain.stress_hartree_per_bohr3 + term.strain_derivative / mf.cell.vol,
                       atol=1e-10)
