"""The periodic result, its labels and its dispatch (core/periodic_result.py)."""

import json

import pytest
from periodic_cases import periodic_result, slab
from pydantic import ValidationError

from qchem_workbench.core.periodic_labels import labels
from qchem_workbench.core.script_result import parse_job_result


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
