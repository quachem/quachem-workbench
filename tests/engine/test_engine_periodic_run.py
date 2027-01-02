"""Periodic job bundles run by the runner (runner/periodic/run.py) on the CPU: a silicon single
point from the bundle to the result file, and a failed SCF."""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import SILICON  # noqa: E402

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle  # noqa: E402
from qchem_workbench.core.ids import new_id  # noqa: E402
from qchem_workbench.core.periodic import PeriodicRequest, prepare_periodic_job  # noqa: E402
from qchem_workbench.core.periodic_labels import labels  # noqa: E402
from qchem_workbench.core.progress import PROGRESS_FILE, read_progress_file  # noqa: E402
from qchem_workbench.core.script_result import read_job_result  # noqa: E402
from qchem_workbench.runner.run import run_bundle  # noqa: E402

from .conftest import runs_in  # noqa: E402


def write_periodic_bundle(parent: Path, structure, magnetism=None, **request) -> Path:
    bundle = JobBundle(
        job_id=new_id(), created_at=datetime.now(UTC), molecule=None, calculation=None,
        periodic=prepare_periodic_job(structure, PeriodicRequest(**request), magnetism),
        **runs_in())
    directory = parent / bundle.job_id
    bundle.write(directory)
    return directory


def result_of(directory: Path):
    return read_job_result(directory / OUTPUT_DIR / RESULT_FILE)


@pytest.fixture(scope="module")
def silicon(tmp_path_factory):
    """The default method and basis set on silicon with a 2 x 2 x 2 mesh."""
    directory = write_periodic_bundle(tmp_path_factory.mktemp("silicon"), SILICON,
                                      kmesh=(2, 2, 2))
    code = run_bundle(directory)
    log = (directory / OUTPUT_DIR / "engine.log").read_text(encoding="utf-8")
    assert code == 0, log[-4000:]
    return directory


def test_a_silicon_bundle_writes_a_completed_result_with_its_energy_gap_and_space_group(silicon):
    result = result_of(silicon)
    assert (result.status, result.kind, result.phase) == (
        "completed", "periodic", "periodic-solid")
    assert result.scf_converged is True
    assert result.space_group_initial.symbol == "Fd-3m"
    assert result.space_group_final.number == 227
    assert 0.3 < result.band_edges.gap_ev < 1.5 and result.band_edges.direct is False
    assert result.dispersion_hartree < 0
    assert result.energy_per_atom_ev == pytest.approx(
        result.energy_hartree * 27.211386245981 / 2)
    assert result.density_g_per_cm3 == pytest.approx(2.329, abs=2e-3)
    assert labels(result)[0] == "Periodic solid"


def test_symmetric_silicon_has_no_forces_no_charges_and_an_isotropic_stress(silicon):
    result = result_of(silicon)
    assert np.abs(result.forces_ev_per_angstrom).max() < 1e-3
    # At the default settings the plane-wave mesh and the SCF threshold leave up to about 3e-5 e
    # on equivalent atoms (docs/evidence/2026-12-23-periodic-differences).
    assert result.mulliken_charges == pytest.approx((0.0, 0.0), abs=1e-4)
    stress = np.array(result.stress_gpa)
    assert np.abs(stress - np.eye(3) * np.trace(stress) / 3).max() < 0.05


def test_a_periodic_result_records_its_pseudopotential_k_mesh_plane_wave_mesh_and_fitting(
        silicon):
    p = result_of(silicon).provenance
    assert (p.pseudopotential, p.basis, p.kmesh) == ("gth-pbe", "gth-dzvp-molopt-sr", (2, 2, 2))
    assert p.density_fitting == "FFTDF" and min(p.pw_mesh) > 10
    assert p.dropped_basis_functions == 0 and p.device == "cpu"
    assert (p.ase_version, p.spglib_version) == ("3.30.0", "2.8.0")
    assert p.structure_hash == SILICON.content_hash


def test_a_silicon_single_point_reports_the_scf_stage(silicon):
    records, _ = read_progress_file(silicon / OUTPUT_DIR / PROGRESS_FILE, 0)
    assert [r.stage for r in records] == ["scf"]


def test_an_scf_that_runs_out_of_cycles_fails_with_its_last_energy(tmp_path):
    directory = write_periodic_bundle(tmp_path, SILICON, basis="gth-szv", kmesh=(2, 2, 2),
                                      scf_max_cycle=1)
    assert run_bundle(directory) == 2
    result = result_of(directory)
    assert result.failure.reason == "scf_not_converged"
    assert result.failure.last_energy_hartree is not None
    assert result.scf_converged is False and result.energy_hartree is None
