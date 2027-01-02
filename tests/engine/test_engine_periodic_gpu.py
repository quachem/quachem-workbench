"""Periodic calculations on the GPU against the CPU, one test per case. The CPU values are
committed in tests/fixtures/periodic/ (scripts/periodic_reference.py), so these tests run no CPU
SCF. A method is enabled on the GPU (core/periodic.py, gpu_enabled) only when its cases pass at
these tolerances, which are the design's (section 5.3)."""

import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import (  # noqa: E402
    BAND_KPOINTS,
    CASE_SETTINGS,
    HYBRID_CASES,
    MAGNETIC_CASES,
    SEMILOCAL_CASES,
    SILICON,
)

from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic  # noqa: E402
from qchem_workbench.runner.periodic.bands import (  # noqa: E402
    atom_moments,
    band_edges,
    band_energies,
    spin_band_energies,
)
from qchem_workbench.runner.periodic.forces import energy_forces_stress  # noqa: E402
from qchem_workbench.runner.periodic.scf import build_cell, build_kscf, run_kscf  # noqa: E402

FOLDER = Path(__file__).parents[1] / "fixtures" / "periodic"


def reference(name: str, structure) -> dict:
    path = FOLDER / f"{name}.json"
    assert path.is_file(), f"{path} is missing; write it with scripts/periodic_reference.py {name}"
    values = json.loads(path.read_text(encoding="utf-8"))
    assert values["structure_hash"] == structure.content_hash, "the reference is for another cell"
    return values


@pytest.mark.gpu
@pytest.mark.parametrize("name", SEMILOCAL_CASES)
def test_gpu_energy_forces_stress_and_bands_match_the_cpu(name):
    structure, settings = SEMILOCAL_CASES[name]
    cpu = reference(name, structure)
    r = resolve_periodic(PeriodicRequest(**{**CASE_SETTINGS, **settings}), structure)
    mf = build_kscf(build_cell(structure, r, "gpu"), r, "gpu")
    found = energy_forces_stress(mf, run_kscf(mf, r), r.method)
    bands = band_energies(mf, BAND_KPOINTS, r.value("overlap_threshold"))
    largest = {
        "energy per atom": abs(found.energy_hartree - cpu["energy_hartree"])
        / len(structure.elements),
        "forces": np.abs(found.forces_hartree_per_bohr - cpu["forces_hartree_per_bohr"]).max(),
        "stress": np.abs(found.stress_hartree_per_bohr3
                         - cpu["stress_hartree_per_bohr3"]).max(),
        "bands (eV)": max(np.abs(gpu[:len(row)] - row).max()
                          for gpu, row in zip(bands, cpu["bands_ev"], strict=True))}
    print(name, largest)
    allowed = {"energy per atom": 1e-6, "forces": 1e-5, "stress": 1e-6, "bands (eV)": 1e-3}
    assert {k: v for k, v in largest.items() if v > allowed[k]} == {}


@pytest.mark.gpu
@pytest.mark.parametrize("name", MAGNETIC_CASES)
def test_gpu_energy_forces_stress_moments_and_bands_of_a_magnetic_crystal_match_the_cpu(name):
    structure, moments, settings = MAGNETIC_CASES[name]
    cpu = reference(name, structure)
    r = resolve_periodic(PeriodicRequest(**{**CASE_SETTINGS, **settings}), structure, moments)
    mf = build_kscf(build_cell(structure, r, "gpu"), r, "gpu")
    found = energy_forces_stress(mf, run_kscf(mf, r), r.method,
                                 starting_moments=moments.atom_moments)
    bands = spin_band_energies(mf, BAND_KPOINTS, r.value("overlap_threshold"))
    largest = {
        "energy per atom": abs(found.energy_hartree - cpu["energy_hartree"])
        / len(structure.elements),
        "forces": np.abs(found.forces_hartree_per_bohr - cpu["forces_hartree_per_bohr"]).max(),
        "stress": np.abs(found.stress_hartree_per_bohr3 - cpu["stress_hartree_per_bohr3"]).max(),
        "moments": np.abs(np.array(atom_moments(mf)) - cpu["atom_moments"]).max(),
        "bands (eV)": max(np.abs(one[:len(row)] - row).max()
                          for spin, rows in zip(bands, cpu["bands_ev"], strict=True)
                          for one, row in zip(spin, rows, strict=True))}
    print(name, largest)
    allowed = {"energy per atom": 1e-6, "forces": 1e-5, "stress": 1e-6, "moments": 1e-3,
               "bands (eV)": 1e-3}
    assert {k: v for k, v in largest.items() if v > allowed[k]} == {}


@pytest.mark.gpu
@pytest.mark.parametrize("name", HYBRID_CASES)
def test_gpu_hybrid_energy_and_gap_match_the_cpu_plane_wave_reference(name):
    structure, method, settings = HYBRID_CASES[name]
    cpu = reference(name, structure)["fftdf"]
    r = resolve_periodic(PeriodicRequest(
        **CASE_SETTINGS, **settings, band_gap={"method": method, "kmesh": settings["kmesh"]}),
        structure)
    mf = build_kscf(build_cell(structure, r), r, "gpu", hybrid_step=True)
    energy = run_kscf(mf, r)
    differences = {"energy per atom": abs(energy - cpu["energy_hartree"])
                   / len(structure.elements),
                   "gap (eV)": abs(band_edges(mf).gap_ev - cpu["gap_ev"])}
    print(name, differences)
    assert differences["energy per atom"] < 1e-4 and differences["gap (eV)"] < 0.01


@pytest.mark.gpu
def test_a_cell_relaxation_on_the_gpu_ends_at_the_cpus_lattice_constant():
    from qchem_workbench.runner.periodic.relax import Evaluator, relax

    scale = 5.60 / 5.431
    start = SILICON.moved(np.array(SILICON.coordinates_angstrom) * scale,
                          np.array(SILICON.lattice_vectors_angstrom) * scale)
    r = resolve_periodic(PeriodicRequest(task="relax-cell", method="pbe", basis="gth-szv",
                                         kmesh=(2, 2, 2)), start)
    volumes = [relax(start, r, Evaluator(r, device), lambda *_: None).structure.volume_angstrom3
               for device in ("cpu", "gpu")]
    print("volumes", volumes)
    assert volumes[1] == pytest.approx(volumes[0], rel=1e-4)
