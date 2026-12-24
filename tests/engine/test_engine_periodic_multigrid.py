"""PySCF's multigrid integrator on the CPU, which jobs use for large plane-wave meshes
(runner/periodic/scf.py), against plane-wave fitting (FFTDF). The cases compare with the committed
FFTDF values that the GPU tests use too (scripts/periodic_reference.py). Each case is one
independent test, and they are too long for continuous integration, so they run only with
QCW_LONG_ENGINE_TESTS=1:

    QCW_LONG_ENGINE_TESTS=1 pytest "tests/engine/test_engine_periodic_multigrid.py::<test>[mgo]"
"""

import json
import os
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import (  # noqa: E402
    BAND_KPOINTS,
    CASE_SETTINGS,
    DISTORTED_SILICON,
    MGO,
    SEMILOCAL_CASES,
    SILICON,
)

from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic  # noqa: E402
from qchem_workbench.core.periodic_methods import periodic_methods_paragraph  # noqa: E402
from qchem_workbench.runner.periodic.bands import band_energies  # noqa: E402
from qchem_workbench.runner.periodic.forces import energy_forces_stress  # noqa: E402
from qchem_workbench.runner.periodic.scf import (  # noqa: E402
    WHOLE_MESH_CORRECTION,
    build_cell,
    build_kscf,
    run_kscf,
    uses_cpu_multigrid,
)
from qchem_workbench.runner.run import run_bundle  # noqa: E402

from .test_engine_periodic_run import result_of, write_periodic_bundle  # noqa: E402

FOLDER = Path(__file__).parents[1] / "fixtures" / "periodic"
long_test = pytest.mark.skipif(os.environ.get("QCW_LONG_ENGINE_TESTS") != "1",
                               reason="takes many minutes; set QCW_LONG_ENGINE_TESTS=1 to run it")


@long_test
@pytest.mark.parametrize("name", SEMILOCAL_CASES)
def test_multigrid_energy_bands_forces_and_stress_match_plane_wave_fitting(name):
    structure, settings = SEMILOCAL_CASES[name]
    fftdf = json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))
    assert fftdf["structure_hash"] == structure.content_hash
    r = resolve_periodic(PeriodicRequest(device="cpu", **{**CASE_SETTINGS, **settings}), structure)
    mf = build_kscf(build_cell(structure, r), r, "cpu", integrator="multigrid")
    assert uses_cpu_multigrid(mf)
    energy = run_kscf(mf, r)
    print(name, "SCF energy without D3", energy, "cycles", mf.cycles, flush=True)
    bands = band_energies(mf, BAND_KPOINTS, r.value("overlap_threshold"))
    largest = {"bands (eV)": max(np.abs(found[:len(row)] - row).max()
                                 for found, row in zip(bands, fftdf["bands_ev"], strict=True))}
    print(name, largest, flush=True)
    found = energy_forces_stress(mf, energy, r.method,
                                 force_cutoff_hartree=r.value("force_cutoff_hartree"))
    largest |= {
        "energy per atom": abs(found.energy_hartree - fftdf["energy_hartree"])
        / len(structure.elements),
        "forces": np.abs(found.forces_hartree_per_bohr
                         - fftdf["forces_hartree_per_bohr"]).max(),
        "stress": np.abs(found.stress_hartree_per_bohr3
                         - fftdf["stress_hartree_per_bohr3"]).max()}
    print(name, largest, flush=True)
    allowed = {"energy per atom": 1e-6, "forces": 1e-5, "stress": 1e-6, "bands (eV)": 1e-3}
    assert {k: v for k, v in largest.items() if v > allowed[k]} == {}


def test_magnesium_oxide_keeps_all_its_electrons_only_without_pyscfs_boxes(monkeypatch):
    """One density of the starting guess, without an SCF. When the second assertion fails, PySCF
    has corrected its boxes and the runner no longer needs to turn them off."""
    from pyscf.pbc.dft.multigrid import multigrid

    r = resolve_periodic(PeriodicRequest(method="pbe", kmesh=(1, 1, 1), device="cpu"), MGO)
    mf = build_kscf(build_cell(MGO, r), r, "cpu")
    density = np.asarray(mf.get_init_guess())
    held = np.einsum("kij,kji->", density, np.asarray(mf.get_ovlp())).real

    def on_the_mesh() -> float:
        return float(mf._numint.nr_rks(mf.cell, None, mf.xc, density, 0, 1, mf.kpts)[0])

    assert on_the_mesh() == pytest.approx(held, abs=1e-5)
    monkeypatch.setattr(multigrid, "R_RATIO_SUBLOOP", 0.6)  # PySCF's default
    assert abs(on_the_mesh() - held) > 5e-5


def test_a_large_mesh_gets_multigrid_and_a_small_one_or_another_pyscf_gets_fftdf(monkeypatch):
    from pyscf.pbc.dft.multigrid import multigrid

    def multigrid_for(structure) -> bool:
        r = resolve_periodic(PeriodicRequest(kmesh=(1, 1, 1), device="cpu"), structure)
        return uses_cpu_multigrid(build_kscf(build_cell(structure, r), r, "cpu"))

    assert (multigrid_for(MGO), multigrid_for(SILICON)) == (True, False)
    monkeypatch.delattr(multigrid, "R_RATIO_SUBLOOP")
    assert multigrid_for(MGO) is False


def test_an_scf_restarted_from_its_own_density_gives_the_same_energy_in_fewer_cycles():
    r = resolve_periodic(PeriodicRequest(method="pbe", basis="gth-szv", kmesh=(2, 2, 2),
                                         device="cpu"), DISTORTED_SILICON)
    first, again = (build_kscf(build_cell(DISTORTED_SILICON, r), r, "cpu", integrator="multigrid")
                    for _ in range(2))
    energy = run_kscf(first, r)
    assert run_kscf(again, r, np.asarray(first.make_rdm1())) == pytest.approx(energy, abs=1e-7)
    assert again.cycles < first.cycles


def test_a_job_with_a_large_mesh_records_multigrid_and_the_correction(tmp_path):
    # Silicon needs no such mesh; the high cutoff gives it 63 points along each vector.
    directory = write_periodic_bundle(tmp_path, SILICON, method="pbe", basis="gth-szv",
                                      kmesh=(2, 2, 2), pw_cutoff_hartree=350.0, device="cpu")
    assert run_bundle(directory) == 0
    result = result_of(directory)
    p = result.provenance
    assert (p.pw_mesh, p.density_fitting) == ((63, 63, 63), "multigrid")
    assert p.density_fitting_correction == WHOLE_MESH_CORRECTION
    assert "with the multigrid integrator for the SCF" in periodic_methods_paragraph(result)
    assert result.stress_gpa is not None
