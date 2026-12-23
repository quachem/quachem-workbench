"""The periodic result, its labels and its dispatch (core/periodic_result.py)."""

import json
from datetime import UTC, datetime

import pytest
from periodic_cases import SILICON, slab
from pydantic import ValidationError

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.core.periodic_result import (
    BandEdges,
    PeriodicProvenance,
    PeriodicResult,
    labels,
    phase_of,
)
from qchem_workbench.core.script_result import parse_job_result

EDGES = BandEdges(vbm_ev=6.4, vbm_kpoint=(0, 0, 0), cbm_ev=7.1, cbm_kpoint=(0.5, 0, 0.5),
                  gap_ev=0.7, direct=False)


def periodic_result(structure=SILICON, request=None, **fields) -> PeriodicResult:
    r = resolve_periodic(PeriodicRequest(**(request or {})), structure)
    now = datetime(2026, 12, 23, tzinfo=UTC)
    provenance = PeriodicProvenance(
        workbench_version="0", engine_versions={"pyscf": "2.15.1"},
        image=EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64),
        task=r.task, settings=r.settings, settings_band_gap=r.band_gap, device="cpu",
        pseudopotential="gth-pbe", basis=r.value("basis"), kmesh=r.value("kmesh"),
        pw_mesh=(27, 27, 27), density_fitting="FFTDF", smearing=r.value("smearing"),
        dropped_basis_functions=0, structure_hash=structure.content_hash, target="local",
        route="cli", actor=None, started_at=now, finished_at=now)
    values = {"result_id": "r1", "job_id": "j1", "status": "completed",
              "phase": phase_of(structure), "energy_hartree": -7.84,
              "final_structure": structure, "band_edges": EDGES, "provenance": provenance}
    return PeriodicResult(**{**values, **fields})


def test_a_slab_result_has_the_phase_periodic_slab():
    found = periodic_result(slab())
    assert found.phase == "periodic-slab" and labels(found)[0] == "Periodic slab"


def test_a_smeared_result_says_that_metals_are_unvalidated():
    assert "Metals are unvalidated. Please check your work." in labels(
        periodic_result(request={"smearing": True}))
    assert "Metals are unvalidated. Please check your work." not in labels(periodic_result())


def test_silicon_carries_the_element_note_and_the_semilocal_gap_label():
    assert labels(periodic_result()) == [
        "Periodic solid", "Crystals with Si are unvalidated. Please check your work.",
        "PBE band gaps underestimate measured gaps; the HSE06 step gives a closer estimate"]


def test_a_result_of_kind_periodic_is_read_as_a_periodic_result():
    found = periodic_result()
    assert parse_job_result(found.model_dump_json()) == found
    assert json.loads(found.model_dump_json())["kind"] == "periodic"


@pytest.mark.parametrize("field", ["energy_hartree", "final_structure", "band_edges"])
def test_a_completed_result_requires_its_energy_structure_and_band_edges(field):
    with pytest.raises(ValidationError, match=field):
        periodic_result(**{field: None})
