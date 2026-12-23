"""The QM/MM result (core/qmmm_result.py) and the result reader's dispatch."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmRequest, resolve_qmmm
from qchem_workbench.core.qmmm_result import (
    QmmmEnergies,
    QmmmProvenance,
    QmmmResult,
    partition_hash,
)
from qchem_workbench.core.script_result import parse_job_result

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SYSTEM = ProteinSystem.model_validate_json(
    (FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
AT = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
ENERGIES = dict(total_hartree=-40.25, embedded_quantum_hartree=-40.2, classical_hartree=-0.05,
                classical_environment_hartree=-0.06, quantum_classical_lj_hartree=0.004,
                boundary_bonded_hartree=0.006)


def provenance(**changes) -> QmmmProvenance:
    resolved = resolve_qmmm(QmmmRequest())
    fields = dict(
        workbench_version="0.9.0", engine_versions={"pyscf": "2.15.1", "openmm": "8.6.1"},
        image=EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64),
        task="single-point", settings=resolved.calculation.settings,
        settings_qmmm=resolved.settings, device="cpu", force_field="amber-ff14sb-tip3p",
        force_field_files=({"name": "amber14-all.xml", "sha256": "b" * 64},),
        openmm_version="8.6.1", openmm_platform="Reference", system_hash=SYSTEM.content_hash(),
        system_origin=SYSTEM.origin, boundary_scheme="rcd", boundary_bonds=((10, 8),),
        link_ratio=0.714, quantum_atoms=(10, 11, 12, 13), movable_atoms=tuple(range(6, 16)),
        charge=0, multiplicity=1, target="local", route="cli", actor=None, started_at=AT,
        finished_at=AT)
    fields.update(changes)
    return QmmmProvenance(**fields)


def result(**changes) -> QmmmResult:
    fields = dict(result_id="r1", job_id="j1", status="completed",
                  energies=QmmmEnergies(**ENERGIES), partition_hash="sha256:" + "c" * 64,
                  provenance=provenance())
    fields.update(changes)
    return QmmmResult(**fields)


def test_qmmm_result_round_trips_with_kind_qmmm():
    original = result(warnings=("Metals are unvalidated. Please check your work.",))
    text = original.model_dump_json()
    assert json.loads(text)["kind"] == "qmmm"
    assert QmmmResult.model_validate_json(text) == original


def test_qmmm_result_energy_components_sum_to_total_within_1e_10():
    energies = QmmmEnergies(**ENERGIES)
    assert energies.classical_environment_hartree + energies.quantum_classical_lj_hartree \
        + energies.boundary_bonded_hartree == pytest.approx(energies.classical_hartree,
                                                            abs=1e-10)
    with pytest.raises(ValidationError, match="do not add up to the classical energy"):
        QmmmEnergies(**{**ENERGIES, "boundary_bonded_hartree": 0.007})
    with pytest.raises(ValidationError, match="do not add up to the total"):
        QmmmEnergies(**{**ENERGIES, "total_hartree": -40.26})


def test_result_reader_reads_kind_qmmm_as_a_qmmm_result():
    assert isinstance(parse_job_result(result().model_dump_json()), QmmmResult)


def test_result_reader_refuses_an_unknown_kind():
    with pytest.raises(Exception, match="kind is not known"):
        parse_job_result(json.dumps({"kind": "something-else"}))


def test_partition_hash_changes_when_one_quantum_atom_changes():
    movable = range(6, 16)
    a = partition_hash(SYSTEM, (10, 11, 12, 13), "rcd", movable)
    assert partition_hash(SYSTEM, (10, 11, 12), "rcd", movable) != a
    assert partition_hash(SYSTEM, (10, 11, 12, 13), "z1", movable) != a


def test_partition_hash_ignores_movable_atom_coordinates():
    movable = list(range(6, 16))
    data = SYSTEM.model_dump(mode="json")
    data["atoms"][10]["xyz"][0] += 0.5
    moved = ProteinSystem.model_validate(data)
    assert partition_hash(moved, (10, 11, 12, 13), "rcd", movable) == partition_hash(
        SYSTEM, (10, 11, 12, 13), "rcd", movable)
    data["atoms"][22]["xyz"][0] += 0.5  # a fixed water
    fixed_moved = ProteinSystem.model_validate(data)
    assert partition_hash(fixed_moved, (10, 11, 12, 13), "rcd", movable) != partition_hash(
        SYSTEM, (10, 11, 12, 13), "rcd", movable)


def test_completed_qmmm_result_needs_its_energies():
    with pytest.raises(ValidationError, match="has its energies"):
        result(energies=None)


def test_qmmm_warnings_put_the_metal_note_then_the_open_shell_warning():
    from qchem_workbench.core.qmmm_result import qmmm_warnings

    assert qmmm_warnings(SYSTEM, "Metals are unvalidated. Please check your work.",
                         "High spin.") == ("Metals are unvalidated. Please check your work.",
                                           "High spin.")
