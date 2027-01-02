"""The cell and the k-point SCF of periodic jobs (runner/periodic/scf.py) on the CPU: silicon
against the engine probe of 2026-12-08 and a direct PySCF call, a metal with and without
smearing, and the functions dropped near linear dependence."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import ALUMINIUM, DISTORTED_SILICON, HBN, MGO, SILICON, UREA  # noqa: E402

from qchem_workbench.core.gth import COVERAGE_FILE  # noqa: E402
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic  # noqa: E402
from qchem_workbench.core.periodic_cost import element_cutoff, periodic_size  # noqa: E402
from qchem_workbench.runner.errors import CalculationFailed  # noqa: E402
from qchem_workbench.runner.periodic.bands import (  # noqa: E402
    band_edges,
    fermi_level,
    mulliken_populations,
    scf_dos,
)
from qchem_workbench.runner.periodic.scf import (  # noqa: E402
    build_cell,
    build_kscf,
    dropped_functions,
    overlaps,
    run_kscf,
    spin_levels,
)


def scf(structure, *, overlap_threshold=None, **request):
    """The converged SCF of a [periodic] request on the CPU, its energy and its settings."""
    resolved = resolve_periodic(PeriodicRequest(device="cpu", **request), structure)
    if overlap_threshold is not None:
        setting = resolved.settings["overlap_threshold"].model_copy(
            update={"value": overlap_threshold})
        resolved = resolved.model_copy(
            update={"settings": {**resolved.settings, "overlap_threshold": setting}})
    mf = build_kscf(build_cell(structure, resolved), resolved, "cpu")
    return mf, run_kscf(mf, resolved), resolved


def test_silicon_k333_energy_and_indirect_gap_match_the_engine_probe():
    mf, energy, _ = scf(SILICON, method="pbe", basis="gth-dzvp", kmesh=(3, 3, 3))
    assert energy == pytest.approx(-7.84016572, abs=1e-6)
    edges = band_edges(mf)
    assert edges.gap_ev == pytest.approx(0.737, abs=1e-3)
    assert edges.direct is False


def test_the_silicon_scf_equals_a_direct_pyscf_call():
    from pyscf.pbc import dft, gto

    cell = gto.Cell()
    cell.a = (np.ones((3, 3)) - np.eye(3)) * 5.431 / 2
    cell.atom = [["Si", (0, 0, 0)], ["Si", (5.431 / 4,) * 3]]
    cell.basis, cell.pseudo, cell.precision, cell.verbose = "gth-szv", "gth-pbe", 1e-8, 0
    cell.build()
    direct = dft.KRKS(cell, cell.make_kpts([2, 2, 2]), xc="pbe")
    direct.conv_tol = 1e-10
    _, energy, _ = scf(SILICON, method="pbe", basis="gth-szv", kmesh=(2, 2, 2),
                       scf_conv_tol=1e-10)
    assert energy == pytest.approx(direct.kernel(), abs=1e-8)


def test_atoms_outside_the_cell_give_the_energy_of_the_wrapped_structure():
    a, b, _ = np.array(SILICON.lattice_vectors_angstrom)
    outside = SILICON.moved([np.array(SILICON.coordinates_angstrom[0]) + a - b,
                             SILICON.coordinates_angstrom[1]])
    settings = dict(method="pbe", basis="gth-szv", kmesh=(2, 2, 2), scf_conv_tol=1e-10)
    assert scf(outside, **settings)[1] == pytest.approx(scf(SILICON, **settings)[1], abs=1e-8)


def test_the_silicon_dos_holds_8_electrons_below_the_gap():
    mf, _, _ = scf(SILICON, method="pbe", basis="gth-szv", kmesh=(2, 2, 2))
    edges = band_edges(mf)
    dos = scf_dos(mf, 0.02, edges.vbm_ev)
    middle = (edges.vbm_ev + edges.cbm_ev) / 2
    below = np.array(dos.energies_ev) < middle
    assert np.array(dos.total)[below].sum() * 0.01 == pytest.approx(8.0, abs=0.01)


def test_equivalent_atoms_have_equal_charges_on_a_plane_wave_mesh_that_treats_them_alike():
    """PySCF makes its mesh odd, which puts the atom at 0 on a grid point and the one at 1/4
    between two; on 36 points both are on one (docs/evidence/2026-12-23-periodic-differences)."""
    resolved = resolve_periodic(PeriodicRequest(method="pbe", basis="gth-szv", kmesh=(2, 2, 2),
                                                device="cpu"), SILICON)
    cell = build_cell(SILICON, resolved)
    cell.mesh = [36, 36, 36]
    mf = build_kscf(cell, resolved, "cpu")
    run_kscf(mf, resolved)
    assert np.abs(mulliken_populations(mf)).max() < 1e-8


def test_a_metal_without_smearing_fails_with_looks_metallic():
    with pytest.raises(CalculationFailed) as failed:
        scf(ALUMINIUM, method="pbe", basis="gth-szv", kmesh=(3, 3, 3), scf_max_cycle=30)
    assert failed.value.reason == "looks_metallic"
    assert "smearing = true" in failed.value.suggestions[0]


def test_aluminium_with_smearing_converges_and_its_fermi_level_holds_12_electrons():
    mf, energy, resolved = scf(ALUMINIUM, method="pbe", basis="gth-szv", kmesh=(3, 3, 3),
                               smearing=True)
    assert energy == pytest.approx(float(mf.e_free)) and energy < float(mf.e_tot)
    [found] = spin_levels(mf)
    width = resolved.value("smearing_width_ev") / 27.211386245981
    mu = fermi_level(found.energies, 12, width)
    held = [2 / (1 + np.exp((e - mu) / width)) for e in found.energies]
    assert np.abs(np.concatenate(held) - np.concatenate(found.occupations)).max() < 1e-4


GAMMA_DZVP = dict(method="pbe", basis="gth-dzvp", kmesh=(1, 1, 1))


def threshold_that_drops(count: int) -> float:
    """An overlap threshold between two eigenvalues of the 26 DZVP functions at Γ, so that
    exactly `count` of them are dropped. The distorted cell has no degenerate eigenvalues."""
    resolved = resolve_periodic(PeriodicRequest(**GAMMA_DZVP), DISTORTED_SILICON)
    cell = build_cell(DISTORTED_SILICON, resolved)
    eigenvalues = np.linalg.eigvalsh(overlaps(cell, np.zeros((1, 3)))[0])
    return float((eigenvalues[count - 1] + eigenvalues[count]) / 2)


def test_one_dropped_function_of_26_is_counted_and_the_scf_converges():
    threshold = threshold_that_drops(1)
    mf, _, _ = scf(DISTORTED_SILICON, overlap_threshold=threshold, **GAMMA_DZVP)
    assert dropped_functions(mf, threshold) == 1
    assert len(spin_levels(mf)[0].energies[0]) == 25


def test_more_than_5_percent_dropped_functions_fail_with_linear_dependence():
    with pytest.raises(CalculationFailed) as failed:
        scf(DISTORTED_SILICON, overlap_threshold=threshold_that_drops(2), **GAMMA_DZVP)
    assert failed.value.reason == "linear_dependence"
    assert "2 of its 26 functions" in failed.value.message


def test_the_gth_coverage_file_matches_the_installed_pyscf():
    """Each valence charge is the one PySCF's gth-pbe gives, and every listed basis set loads."""
    from pyscf.gto import basis

    data = json.loads(Path(COVERAGE_FILE).read_text(encoding="utf-8"))
    charges = {s: sum(basis.load_pseudo("gth-pbe", s)[0]) for s in data["valence_charge"]}
    assert charges == data["valence_charge"]
    for name, elements in data["basis"].items():
        assert re.fullmatch(r"gth-[a-z0-9-]+", name)
        for symbol in elements:
            assert basis.load(name, symbol), (name, symbol)


def test_the_workbench_predicts_pyscfs_cutoff_and_the_mesh_of_a_job():
    from pyscf.pbc.gto.cell import estimate_ke_cutoff

    for structure in (SILICON, MGO, HBN, UREA):
        for basis_set in ("gth-dzvp-molopt-sr", "gth-dzvp"):
            resolved = resolve_periodic(PeriodicRequest(basis=basis_set, kmesh=(1, 1, 1)),
                                        structure)
            cell, size = build_cell(structure, resolved), periodic_size(structure, basis_set)
            assert (tuple(cell.mesh), cell.nao) == (size.pw_mesh, size.basis_functions), (
                structure.name, basis_set)
            assert max(element_cutoff(basis_set, e) for e in structure.elements) == pytest.approx(
                estimate_ke_cutoff(cell, 1e-8), rel=1e-6)


def test_the_scf_on_half_of_the_k_points_equals_pyscfs_scf_on_all_of_them():
    from pyscf.pbc import dft

    mf, energy, resolved = scf(DISTORTED_SILICON, method="pbe", basis="gth-szv", kmesh=(3, 2, 2),
                               scf_conv_tol=1e-11)
    full = dft.KRKS(mf.cell, mf.kpts, xc="pbe")
    full.conv_tol = 1e-11
    assert energy == pytest.approx(full.kernel(), abs=1e-9)
    assert np.allclose(np.array(mf.mo_energy), np.array(full.mo_energy), atol=1e-6)
    # The orbitals of the whole mesh give the energy again without another SCF cycle.
    assert mf.energy_tot(dm=mf.make_rdm1()) == pytest.approx(energy, abs=1e-9)
