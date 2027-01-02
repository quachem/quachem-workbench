"""Magnetic crystals on the CPU (runner/periodic/magnetism.py and the unrestricted parts of the
other modules): the restricted limit, the forces and the stress, the moments and the densities of
states, and whole jobs. Hydrogen atoms far apart are the magnetic crystal, because they need the
fewest electrons (tests/periodic_cases.py, HYDROGEN).

The central differences take 7 SCFs for each order, so they run only with
QCW_LONG_ENGINE_TESTS=1."""

import os

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import (  # noqa: E402
    ANTI,
    DISTORTED_SILICON,
    FERRO,
    HYDROGEN,
    IRON,
    NICKEL_OXIDE,
    cubic,
)

from qchem_workbench.core.magnetism import StartingMoments  # noqa: E402
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic  # noqa: E402
from qchem_workbench.runner.periodic.bands import (  # noqa: E402
    atom_moments,
    band_edges,
    mulliken_populations,
    scf_dos,
    spin_band_energies,
)
from qchem_workbench.runner.periodic.forces import energy_forces_stress  # noqa: E402
from qchem_workbench.runner.periodic.gradient import (  # noqa: E402
    periodic_gradient,
    periodic_stress,
)
from qchem_workbench.runner.periodic.magnetism import (  # noqa: E402
    starting_density,
    total_moment,
)
from qchem_workbench.runner.periodic.scf import (  # noqa: E402
    build_cell,
    build_kscf,
    overlaps,
    run_kscf,
    spin_levels,
    uses_cpu_multigrid,
)
from qchem_workbench.runner.run import run_bundle  # noqa: E402

from .test_engine_periodic_forces import (  # noqa: E402
    STEP_BOHR,
    STRAIN,
    displaced,
    strained,
)
from .test_engine_periodic_run import result_of, write_periodic_bundle  # noqa: E402

long_test = pytest.mark.skipif(os.environ.get("QCW_LONG_ENGINE_TESTS") != "1",
                               reason="takes many minutes; set QCW_LONG_ENGINE_TESTS=1 to run it")
orders = pytest.mark.parametrize("moments", [FERRO, ANTI], ids=["ferro", "antiferro"])
HYDROGEN_SETTINGS = {"method": "pbe", "basis": "gth-dzvp", "pw_cutoff_hartree": 315.0,
                     "kmesh": (3, 1, 1), "device": "cpu"}
SILICON_SETTINGS = {"method": "pbe", "basis": "gth-szv", "kmesh": (2, 2, 1), "device": "cpu"}


def built(structure, moments, mesh=None, integrator="FFTDF", **request):
    resolved = resolve_periodic(PeriodicRequest(**{"scf_conv_tol": 1e-10, **request}), structure,
                                moments)
    cell = build_cell(structure, resolved)
    if mesh is not None:
        cell.mesh = mesh
    return build_kscf(cell, resolved, "cpu", integrator=integrator), resolved


def converged(structure, moments, mesh=None, **request):
    mf, resolved = built(structure, moments, mesh, **request)
    return mf, run_kscf(mf, resolved), resolved


@pytest.fixture(scope="module")
def ferro():
    return converged(HYDROGEN, FERRO, **HYDROGEN_SETTINGS)


@pytest.fixture(scope="module")
def anti():
    return converged(HYDROGEN, ANTI, **HYDROGEN_SETTINGS)


# The starting density ------------------------------------------------------------------------

@pytest.mark.parametrize(("structure", "moments"), [
    (IRON, (2.0,)), (NICKEL_OXIDE, (2.0, -2.0, 0.0, 0.0)), (HYDROGEN, (1.0, -1.0))],
    ids=["iron", "nickel oxide", "hydrogen"])
def test_the_starting_density_holds_the_electrons_of_each_spin_and_the_moments_of_the_atoms(
        structure, moments):
    """No SCF: PySCF's atomic density with the moments put in."""
    mf, _ = built(structure, StartingMoments(atom_moments=moments), method="pbe",
                  kmesh=(1, 1, 1), device="cpu", smearing=True)
    density = starting_density(mf, moments)
    [overlap] = overlaps(mf.cell, mf.kpts)
    held = [np.einsum("ij,ji->", d[0], overlap).real for d in density]
    assert held == pytest.approx(mf.nelec, abs=1e-8)
    population = np.einsum("ij,ji->i", density[0, 0] - density[1, 0], overlap).real
    found = [population[a:b].sum() for _, _, a, b in mf.cell.aoslice_by_atom()]
    print(structure.name, "moments of the starting density", found)
    assert found == pytest.approx(moments, abs=0.3)


# The restricted limit ------------------------------------------------------------------------

def test_zero_starting_moments_give_the_energy_forces_and_stress_of_the_restricted_scf():
    restricted, unrestricted = (
        converged(DISTORTED_SILICON, m, **SILICON_SETTINGS)
        for m in (None, StartingMoments(atom_moments=(0.0, 0.0), order="non-magnetic")))
    found = [energy_forces_stress(mf, energy, r.method) for mf, energy, r in
             (restricted, unrestricted)]
    assert found[1].energy_hartree == pytest.approx(found[0].energy_hartree, abs=1e-8)
    assert np.allclose(found[1].forces_hartree_per_bohr, found[0].forces_hartree_per_bohr,
                       atol=1e-6)
    assert np.allclose(found[1].stress_hartree_per_bohr3, found[0].stress_hartree_per_bohr3,
                       atol=1e-7)
    assert atom_moments(unrestricted[0]) == (0.0, 0.0)
    assert band_edges(unrestricted[0]).gap_ev == pytest.approx(
        band_edges(restricted[0]).gap_ev, abs=1e-4)
    assert mulliken_populations(unrestricted[0]) == pytest.approx(
        mulliken_populations(restricted[0]), abs=1e-5)


def test_the_non_magnetic_order_of_a_cell_with_one_electron_keeps_no_moment():
    hydrogen = cubic(3.0, [("H", (0, 0, 0))])
    mf, _, _ = converged(hydrogen, StartingMoments(atom_moments=(0.0,), order="non-magnetic"),
                         smearing=True, **{**HYDROGEN_SETTINGS, "kmesh": (2, 1, 1)})
    assert total_moment(mf) == pytest.approx(0.0, abs=1e-10)
    assert atom_moments(mf) == (0.0,)


# The SCF -------------------------------------------------------------------------------------

@orders
def test_the_magnetic_scf_on_half_of_the_k_points_equals_pyscfs_scf_on_all_of_them(
        moments, request):
    from pyscf.pbc import dft

    mf, energy, _ = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    full = dft.KUKS(mf.cell, mf.kpts, xc="pbe")
    full.conv_tol, full.nelec = 1e-10, mf.nelec
    assert energy == pytest.approx(full.kernel(dm0=starting_density(
        full, moments.atom_moments)), abs=1e-8)
    assert mf.energy_tot(dm=mf.make_rdm1()) == pytest.approx(energy, abs=1e-8)


@orders
def test_multigrid_gives_the_energy_and_the_moments_of_plane_wave_fitting(moments, request):
    mf, energy, _ = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    other, found, _ = converged(HYDROGEN, moments, integrator="multigrid", **HYDROGEN_SETTINGS)
    assert uses_cpu_multigrid(other)
    print("multigrid less FFTDF", found - energy)
    assert found == pytest.approx(energy, abs=2e-6)
    assert atom_moments(other) == pytest.approx(atom_moments(mf), abs=1e-3)


def test_without_smearing_the_total_moment_stays_at_the_sum_of_the_starting_moments(ferro, anti):
    assert total_moment(ferro[0]) == pytest.approx(2.0, abs=1e-10)
    assert total_moment(anti[0]) == pytest.approx(0.0, abs=1e-10)


def test_the_antiferromagnetic_atoms_keep_opposite_moments(anti):
    up, down = atom_moments(anti[0])
    print("antiferromagnetic moments", up, down)
    assert up > 0.5 and down < -0.5


def test_with_smearing_both_spins_share_one_fermi_level_and_the_total_moment_is_free():
    # It starts from a total of 1 and can end at any other.
    start = StartingMoments(atom_moments=(0.5, 0.5))
    mf, energy, resolved = converged(HYDROGEN, start, smearing=True, **HYDROGEN_SETTINGS)
    width = resolved.value("smearing_width_ev") / 27.211386245981
    assert energy == pytest.approx(float(mf.e_free))
    levels = spin_levels(mf)
    partly = [(e, o) for s in levels for es, os_ in zip(s.energies, s.occupations, strict=True)
              for e, o in zip(es, os_, strict=True) if 1e-6 < o < 1 - 1e-6]
    fermi = [e + width * np.log(o / (1 - o)) for e, o in partly]
    print("total moment", total_moment(mf), "levels at the Fermi level", len(partly))
    assert np.ptp(fermi) < 1e-4 if fermi else True
    assert abs(total_moment(mf) - 1.0) > 0.01
    assert sum(float(np.sum(o)) for s in levels for o in s.occupations) / 3 == pytest.approx(2.0)


# The forces and the stress -------------------------------------------------------------------

@orders
def test_the_forces_and_the_stress_of_a_magnetic_crystal_equal_pyscfs_own(moments, request):
    mf, _, _ = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    gradients = mf.Gradients()
    assert np.allclose(periodic_gradient(mf), gradients.kernel(), atol=1e-7)
    assert np.allclose(periodic_stress(mf), gradients.get_stress(), atol=1e-9)


@long_test
@orders
def test_the_forces_of_a_magnetic_crystal_match_central_differences_to_1e_5(moments, request):
    mf, energy, resolved = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    force = energy_forces_stress(mf, energy, resolved.method, with_stress=False,
                                 starting_moments=moments.atom_moments
                                 ).forces_hartree_per_bohr[1, 0]
    up, down = (converged(displaced(HYDROGEN, 1, 0, s * STEP_BOHR), moments, mf.cell.mesh,
                          **HYDROGEN_SETTINGS)[1] for s in (1, -1))
    print("force", force, "difference", -(up - down) / (2 * STEP_BOHR))
    assert force == pytest.approx(-(up - down) / (2 * STEP_BOHR), abs=1e-5)


@long_test
@orders
@pytest.mark.parametrize(("i", "j"), [(0, 0), (0, 1)], ids=["xx", "xy"])
def test_the_stress_of_a_magnetic_crystal_matches_strain_differences_to_1e_6(
        moments, i, j, request):
    mf, energy, resolved = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    stress = energy_forces_stress(mf, energy, resolved.method).stress_hartree_per_bohr3[i, j]
    up, down = (converged(strained(HYDROGEN, i, j, s * STRAIN), moments, mf.cell.mesh,
                          **HYDROGEN_SETTINGS)[1] for s in (1, -1))
    difference = (up - down) / (2 * STRAIN) / mf.cell.vol
    print("stress", stress, "difference", difference)
    assert stress == pytest.approx(difference, abs=1e-6)


# The sums over atoms and spins ---------------------------------------------------------------

@orders
def test_the_atom_moments_add_up_to_the_total_moment(moments, request):
    mf, _, _ = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    assert sum(atom_moments(mf)) == pytest.approx(total_moment(mf), abs=1e-3)


@orders
def test_the_densities_of_states_of_the_two_spins_add_up_to_the_whole(moments, request):
    mf, _, _ = request.getfixturevalue("ferro" if moments is FERRO else "anti")
    edges = band_edges(mf)
    dos = scf_dos(mf, 0.02, edges.vbm_ev)
    up, down = np.array(dos.spin_up.total), np.array(dos.spin_down.total)
    assert np.allclose(up + down, dos.total, atol=3e-6)
    below = np.array(dos.energies_ev) < (edges.vbm_ev + edges.cbm_ev) / 2
    assert (up - down)[below].sum() * 0.01 == pytest.approx(sum(moments.atom_moments), abs=0.01)
    assert np.array(dos.total)[below].sum() * 0.01 == pytest.approx(2.0, abs=0.01)


def test_the_bands_of_each_spin_at_the_meshs_own_k_points_equal_the_scf_levels(ferro):
    mf, _, resolved = ferro
    levels = spin_levels(mf)
    bands = spin_band_energies(mf, levels[0].kpoints, resolved.value("overlap_threshold"))
    for spin, found in zip(bands, levels, strict=True):
        for band, level in zip(spin, found.energies, strict=True):
            assert band / 27.211386245981 == pytest.approx(np.sort(level), abs=1e-5)


# Whole jobs ----------------------------------------------------------------------------------

def test_an_antiferromagnetic_job_writes_its_moments_bands_and_hybrid_step(tmp_path):
    directory = write_periodic_bundle(
        tmp_path, HYDROGEN, StartingMoments(atom_moments=(1.0, -1.0), order="G type"),
        bands=True, band_gap={"method": "hse06", "kmesh": (1, 1, 1)},
        **HYDROGEN_SETTINGS)
    assert run_bundle(directory) == 0
    result = result_of(directory)
    found = result.magnetism
    assert (found.order, found.total_moment_rule, found.total_moment) == ("G type", "fixed", 0.0)
    assert found.atom_moments[0] > 0.5 and found.atom_moments[1] < -0.5
    assert found.spin_up_edges.gap_ev >= result.band_edges.gap_ev - 1e-6
    assert len(result.bands.energies_down_ev) == len(result.bands.energies_ev)
    assert result.dos.spin_up is not None and result.warnings == ()
    step = result.band_gap_step
    print("HSE06 gap", step.band_edges.gap_ev, "moments", step.magnetism.atom_moments)
    assert step.magnetism.atom_moments[0] > 0.5
    assert step.band_edges.gap_ev > result.band_edges.gap_ev


def test_a_cell_with_one_electron_runs_with_a_moment_of_one(tmp_path):
    directory = write_periodic_bundle(
        tmp_path, cubic(3.0, [("H", (0, 0, 0))]), StartingMoments(atom_moments=(1.0,)),
        **{**HYDROGEN_SETTINGS, "kmesh": (2, 1, 1)})
    assert run_bundle(directory) == 0
    found = result_of(directory).magnetism
    assert found.total_moment == 1.0
    assert found.atom_moments == pytest.approx((1.0,), abs=1e-3)


@long_test
def test_a_ferromagnetic_job_relaxes_its_atoms_and_keeps_its_total_moment(tmp_path):
    # Atoms with parallel spins repel each other, so the second one goes back to the middle.
    directory = write_periodic_bundle(tmp_path, HYDROGEN, FERRO, task="relax-atoms",
                                      **HYDROGEN_SETTINGS)
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.relaxation_converged and len(result.relaxation_trajectory) > 1
    assert result.magnetism.total_moment == 2.0
    first, last = result.relaxation_trajectory[0], result.relaxation_trajectory[-1]
    assert last.energy_hartree < first.energy_hartree
