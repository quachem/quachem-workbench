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
    HARTREE_PER_BOHR3_TO_GPA,
    Dispersion,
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


def d3(structure, ewald: bool = False) -> Dispersion:
    """The dispersion term as jobs compute it, or summed without a cutoff (Ewald)."""
    resolved = resolve_periodic(PeriodicRequest(kmesh=(1, 1, 1)), structure)
    cell = build_cell(structure, resolved)
    if not ewald:
        return dispersion(cell, PERIODIC_METHODS["pbe-d3bj"])
    from pyscf.dispersion.dftd3 import DFTD3Dispersion

    model = DFTD3Dispersion(cell, "pbe", version="d3bj")
    model.set_ewald_summation()
    found = model.get_dispersion(grad=True)
    return Dispersion(float(found["energy"]), np.array(found["gradient"]),
                      np.array(found["virial"]))


SHIFTED_HBN = displaced(HBN, 2, 2, 0.1)
# A tenth of the stress threshold of a cell relaxation, as a strain derivative of this cell.
TENTH_OF_THRESHOLD = 0.01 / HARTREE_PER_BOHR3_TO_GPA * (HBN.volume_angstrom3
                                                        / BOHR_IN_ANGSTROM**3)


def strain_differences(ewald: bool) -> np.ndarray:
    return np.array([
        (d3(strained(SHIFTED_HBN, i, j, STRAIN), ewald).energy
         - d3(strained(SHIFTED_HBN, i, j, -STRAIN), ewald).energy) / (2 * STRAIN)
        for i, j in VOIGT])


def components(tensor: np.ndarray) -> np.ndarray:
    return np.array([tensor[i, j] for i, j in VOIGT])


def test_d3bj_forces_match_differences_for_two_layers_of_boron_nitride():
    found = d3(SHIFTED_HBN)
    assert found.energy < 0
    for axis in range(3):
        up, down = (d3(displaced(SHIFTED_HBN, 2, axis, s * STEP_BOHR)).energy for s in (1, -1))
        assert found.gradient[2, axis] == pytest.approx((up - down) / (2 * STEP_BOHR), abs=1e-7)


# Jobs use simple-dftd3's hard pair cutoff of 60 bohr. A strain moves pairs across it, so the
# energy jumps, by an amount that depends on the structure and the step, while the derivative is
# that of a fixed set of pairs (docs/evidence/2026-12-23-periodic-differences). The next test
# therefore checks the derivative's signs, units and lattice on the sum without a cutoff, and the
# one after it bounds what the cutoff changes.
def test_the_d3bj_strain_derivative_matches_differences_when_no_pair_is_cut_off():
    analytic = components(d3(SHIFTED_HBN, ewald=True).strain_derivative)
    # The probe found 4.5e-7 at this step.
    assert np.abs(strain_differences(ewald=True) - analytic).max() < 2e-6


def test_the_d3bj_pair_cutoff_changes_the_stress_by_less_than_a_tenth_of_the_threshold():
    cut, full = d3(SHIFTED_HBN), d3(SHIFTED_HBN, ewald=True)
    analytic = components(cut.strain_derivative)
    assert np.abs(analytic - components(full.strain_derivative)).max() < TENTH_OF_THRESHOLD
    assert np.abs(strain_differences(ewald=False) - analytic).max() < TENTH_OF_THRESHOLD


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


@pytest.mark.parametrize("request_", [{}, {"smearing": True, "basis": "gth-dzvp-molopt-sr"}],
                         ids=["gapped", "smeared"])
def test_the_gradient_in_blocks_equals_pyscfs_own(request_):
    from qchem_workbench.runner.periodic.gradient import periodic_gradient

    mf, _, _ = converged(DISTORTED_SILICON, **request_)
    assert np.allclose(periodic_gradient(mf), mf.Gradients().kernel(), atol=1e-7)


def test_the_forces_do_not_change_when_the_whole_crystal_moves_against_the_mesh():
    from qchem_workbench.runner.periodic.gradient import periodic_gradient

    mf, _, _ = converged(DISTORTED_SILICON)
    moved = periodic_gradient(mf, shift_bohr=(0.05, 0.03, 0.08))
    assert np.allclose(moved, periodic_gradient(mf), atol=1e-6)


def test_the_stress_on_half_of_the_k_points_equals_pyscfs_own():
    from qchem_workbench.runner.periodic.gradient import periodic_stress

    mf, _, _ = converged(DISTORTED_SILICON, kmesh=(3, 2, 1))
    assert np.allclose(periodic_stress(mf), mf.Gradients().get_stress(), atol=1e-9)


def test_a_denser_mesh_for_the_forces_alone_gives_the_same_forces():
    mf, energy, resolved = converged(DISTORTED_SILICON)
    usual, denser = (energy_forces_stress(mf, energy, resolved.method, with_stress=False,
                                          force_cutoff_hartree=cutoff)
                     for cutoff in (None, 145.3))
    assert np.allclose(denser.forces_hartree_per_bohr, usual.forces_hartree_per_bohr, atol=2e-6)
    assert not np.array_equal(denser.forces_hartree_per_bohr, usual.forces_hartree_per_bohr)
