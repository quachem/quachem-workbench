"""The QM/MM guarantees (QM/MM plan, Task 28), named in plain English."""

import json
from pathlib import Path

import pytest

from qchem_workbench.core.defaults import QMMM_DEFAULTS
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmRequest, QmmmSetup
from qchem_workbench.core.qmmm_compare import compare_qmmm
from qchem_workbench.core.qmmm_job import prepare_qmmm_job
from qchem_workbench.core.qmmm_result import (
    MINIMISED_STRUCTURE_WARNING,
    QmmmEnergies,
    QmmmProvenance,
    QmmmResult,
    qmmm_warnings,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SYSTEM_BYTES = (FIXTURES / "ala-dipeptide-water.system.json").read_bytes()
SYSTEM = ProteinSystem.model_validate_json(SYSTEM_BYTES)


def test_a_qmmm_energy_difference_is_shown_only_between_jobs_that_share_a_partition():
    energies = QmmmEnergies(total_hartree=-1.0, embedded_quantum_hartree=-1.0,
                            classical_hartree=0.0, classical_environment_hartree=0.0,
                            quantum_classical_lj_hartree=0.0, boundary_bonded_hartree=0.0)
    results = [(name, QmmmResult.model_construct(status="completed", energies=energies,
                                                 partition_hash=key))
               for name, key in (("a", "sha256:1"), ("b", "sha256:2"))]
    comparison = compare_qmmm(results)
    assert all(len(group.rows) == 1 for group in comparison.groups)
    assert comparison.note is not None


def test_every_qmmm_result_records_its_force_field_files_sha256_boundary_scheme_and_quantum_atoms():
    required = {name for name, field in QmmmProvenance.model_fields.items()
                if field.is_required()}
    assert {"force_field_files", "boundary_scheme", "quantum_atoms"} <= required
    sha = QmmmProvenance.model_fields["force_field_files"].annotation
    assert "sha256" in sha.__args__[0].model_fields


def test_a_qmmm_job_never_starts_with_a_setup_that_its_own_checks_refuse():
    bad = QmmmSetup(system_hash=SYSTEM.content_hash(), quantum_atoms=(14, 15), charge=0)
    with pytest.raises(InputError, match="the QM/MM setup cannot run"):
        prepare_qmmm_job(SYSTEM_BYTES, bad, QmmmRequest())


def test_every_qmmm_result_from_a_prepared_structure_carries_the_minimised_structure_warning():
    data = json.loads(SYSTEM_BYTES)
    data["origin"] = {"preparation_job": "prep-1"}
    prepared = ProteinSystem.model_validate(data)
    assert MINIMISED_STRUCTURE_WARNING in qmmm_warnings(prepared, None)
    assert MINIMISED_STRUCTURE_WARNING not in qmmm_warnings(SYSTEM, None)


def test_every_qmmm_default_records_its_source_and_is_provisional():
    for key, default in QMMM_DEFAULTS.items():
        assert default.source.strip(), key
        assert default.provisional, key
