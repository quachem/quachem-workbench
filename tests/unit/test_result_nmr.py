import pytest
from helpers import nmr_block, nmr_result_for
from pydantic import ValidationError


def test_a_result_with_shieldings_for_every_atom_at_its_final_structure_validates(water):
    r = nmr_result_for(water, nmr_block(water, [330.0, 31.0, 31.0]))
    assert [a.isotropic_ppm for a in r.nmr.atoms] == [330.0, 31.0, 31.0]


def test_shieldings_at_another_structure_are_refused(water):
    with pytest.raises(ValidationError, match="final structure"):
        nmr_result_for(
            water, nmr_block(water, [330.0, 31.0, 31.0], molecule_hash="sha256:" + "b" * 64)
        )


def test_shieldings_that_miss_an_atom_are_refused(water):
    with pytest.raises(ValidationError, match="every atom"):
        nmr_result_for(water, nmr_block(water, [330.0, 31.0]))


def test_an_isotropic_value_that_disagrees_with_its_tensor_is_refused(water):
    block = nmr_block(water, [330.0, 31.0, 31.0])
    bad = block.model_copy(
        update={
            "atoms": (block.atoms[0].model_copy(update={"isotropic_ppm": 300.0}),) + block.atoms[1:]
        }
    )
    with pytest.raises(ValidationError, match="trace"):
        nmr_result_for(water, bad)


def test_a_completed_result_cannot_carry_unconverged_shieldings(water):
    with pytest.raises(ValidationError, match="converged"):
        nmr_result_for(water, nmr_block(water, [330.0, 31.0, 31.0], cphf_converged=False))


def test_a_result_whose_engine_does_not_report_cphf_convergence_validates(water):
    assert (
        nmr_result_for(
            water, nmr_block(water, [330.0, 31.0, 31.0], cphf_converged=None)
        ).nmr.cphf_converged
        is None
    )


def test_a_result_written_at_schema_version_2_without_shieldings_still_reads(completed_result):
    from qchem_workbench.core.result import Result

    data = completed_result.model_dump(mode="json") | {"schema_version": 2}
    data.pop("nmr")
    assert Result.model_validate(data).schema_version == 2
