"""QM/MM job bundles run by the runner (runner/qmmm/run.py) on the capped alanine fixture with
the alanine side chain (atoms 10-13) quantum, HF/6-31G*."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("openmm")

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle  # noqa: E402
from qchem_workbench.core.bundle import write_bundle_files  # noqa: E402
from qchem_workbench.core.ids import new_id  # noqa: E402
from qchem_workbench.core.protein import ProteinSystem  # noqa: E402
from qchem_workbench.core.qmmm import QmmmRequest, QmmmSetup  # noqa: E402
from qchem_workbench.core.qmmm_job import prepare_qmmm_job  # noqa: E402
from qchem_workbench.core.qmmm_result import MINIMISED_STRUCTURE_WARNING  # noqa: E402
from qchem_workbench.core.script_result import read_job_result  # noqa: E402
from qchem_workbench.runner.run import run_bundle  # noqa: E402

from .conftest import runs_in  # noqa: E402

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"


def system_bytes(prepared: bool = False) -> bytes:
    data = json.loads((FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
    if prepared:
        data["origin"] = {"preparation_job": "prep-1"}
    return json.dumps(data).encode()


def bundle_dir(parent: Path, *, prepared=False, scf_max_cycle=None, **request) -> Path:
    data = system_bytes(prepared)
    system = ProteinSystem.model_validate_json(data)
    setup = QmmmSetup(system_hash=system.content_hash(), quantum_atoms=(10, 11, 12, 13),
                      charge=0)
    resolved, record, _, files = prepare_qmmm_job(
        data, setup, QmmmRequest(method="hf", basis="6-31g*", movable_radius_angstrom=2.0,
                                 scf_max_cycle=scf_max_cycle, **request))
    bundle = JobBundle(job_id=new_id(), created_at=datetime.now(UTC), molecule=None,
                       calculation=resolved.calculation, qmmm=record, **runs_in())
    directory = parent / bundle.job_id
    bundle.write(directory)
    write_bundle_files(directory, bundle.files(files))
    return directory


def test_qmmm_bundle_single_point_writes_result_with_components(tmp_path):
    directory = bundle_dir(tmp_path)
    assert run_bundle(directory) == 0
    result = read_job_result(directory / OUTPUT_DIR / RESULT_FILE)
    e = result.energies
    assert result.kind == "qmmm" and result.status == "completed"
    assert e.total_hartree == pytest.approx(e.embedded_quantum_hartree + e.classical_hartree,
                                            abs=1e-8)
    assert e.embedded_quantum_hartree == pytest.approx(-40.2, abs=0.2)
    assert result.provenance.boundary_bonds == ((10, 8),)
    assert result.provenance.force_field_files[0].name == "amber14-all.xml"
    assert len(result.link_atoms_angstrom) == 1


def test_qmmm_bundle_optimisation_writes_final_system_pdb_and_mmcif(tmp_path):
    directory = bundle_dir(tmp_path, task="opt")
    assert run_bundle(directory) == 0
    out = directory / OUTPUT_DIR
    result = read_job_result(out / RESULT_FILE)
    assert result.optimisation_converged is True
    assert len(result.final_movable_coordinates_angstrom) == 10
    assert (out / "system.pdb").read_text().count("ATOM") + \
        (out / "system.pdb").read_text().count("HETATM") == 28
    assert "_atom_site" in (out / "system.cif").read_text()
    assert (out / "quantum-region.xyz").read_text().splitlines()[0] == "5"


def test_qmmm_scf_not_converged_fails_with_last_energy_and_keeps_steps(tmp_path):
    directory = bundle_dir(tmp_path, scf_max_cycle=1)
    assert run_bundle(directory) == 2
    result = read_job_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert result.failure.reason == "scf_not_converged"
    assert result.failure.last_energy_hartree is not None
    assert result.scf_converged is False


def test_qmmm_result_carries_the_minimised_structure_warning_for_a_prepared_system(tmp_path):
    directory = bundle_dir(tmp_path, prepared=True)
    assert run_bundle(directory) == 0
    result = read_job_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert result.warnings == (MINIMISED_STRUCTURE_WARNING,)


def test_qmmm_result_has_no_such_warning_for_an_imported_topology(tmp_path):
    directory = bundle_dir(tmp_path)
    assert run_bundle(directory) == 0
    assert read_job_result(directory / OUTPUT_DIR / RESULT_FILE).warnings == ()
