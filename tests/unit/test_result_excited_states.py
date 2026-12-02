import pytest
from helpers import excited_block, excited_state, uv_result_for
from pydantic import ValidationError

from qchem_workbench.core.result import Failure, Result


@pytest.fixture
def uv_result(water):
    return lambda block, **kw: uv_result_for(water, block, **kw)


def test_a_result_with_excited_states_at_its_final_structure_validates(uv_result, water):
    r = uv_result(excited_block(water, [excited_state(1, 4.0), excited_state(2, 8.6, 0.15)]))
    assert r.schema_version == 2 and r.excited_states.states[1].oscillator_strength == 0.15


def test_excited_states_at_another_structure_are_refused(uv_result, water):
    with pytest.raises(ValidationError, match="final structure"):
        uv_result(excited_block(water, [excited_state()], molecule_hash="sha256:" + "b" * 64))


def test_a_completed_result_cannot_carry_an_unconverged_state(uv_result, water):
    with pytest.raises(ValidationError, match="converged"):
        uv_result(excited_block(water, [excited_state(converged=False)]))


def test_a_triplet_with_an_oscillator_strength_is_refused(uv_result, water):
    with pytest.raises(ValidationError, match="triplet"):
        uv_result(excited_block(water, [excited_state(spin="triplet", f=0.01)]))


def test_a_version_1_result_still_reads(completed_result):
    data = completed_result.model_dump(mode="json") | {"schema_version": 1}
    assert Result.model_validate(data).schema_version == 1


def test_states_out_of_energy_order_within_a_spin_are_refused(uv_result, water):
    with pytest.raises(ValidationError, match="order of energy"):
        uv_result(excited_block(water, [excited_state(1, 5.0), excited_state(2, 4.0)]))


def test_a_failed_result_may_carry_only_its_converged_states(uv_result, water):
    failure = Failure(reason="excited_states_not_converged", message="m")
    r = uv_result(excited_block(water, [excited_state()]), status="failed", failure=failure)
    assert r.status == "failed" and len(r.excited_states.states) == 1
    with pytest.raises(ValidationError, match="converged"):
        uv_result(excited_block(water, [excited_state(converged=False)]), status="failed",
                  failure=failure)


def test_excited_states_need_the_uv_vis_settings_in_the_provenance(uv_result, water):
    data = uv_result(excited_block(water, [excited_state()])).model_dump(mode="json")
    data["provenance"]["settings_uv_vis"] = None
    with pytest.raises(ValidationError, match="settings_uv_vis"):
        Result.model_validate(data)


def test_excited_states_must_match_the_resolved_method(uv_result, water):
    data = uv_result(excited_block(water, [excited_state()])).model_dump(mode="json")
    data["excited_states"]["method"] = "pbe0"
    with pytest.raises(ValidationError, match="method"):
        Result.model_validate(data)
