from qchem_workbench.api.summary import result_summary


def test_a_stationary_minimum_has_no_warnings_and_states_its_thermochemistry(completed_result):
    summary = result_summary(completed_result)
    assert summary["warnings"] == [] and summary["is_minimum"] is True
    assert summary["thermochemistry"]["point_group"] == "C2v"
    assert "thermochemical" in summary["methods_paragraph"].lower()


def test_a_structure_that_is_not_stationary_carries_the_warning_and_no_minimum_claim(
    completed_result, make_gradient, non_stationary_rows,
):
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(non_stationary_rows).model_dump()
    data["thermochemistry"] = None
    summary = result_summary(type(completed_result).model_validate(data))
    assert summary["is_minimum"] is False
    assert summary["warnings"][0].startswith("This structure is not at a stationary point")


def test_a_minimum_without_a_symmetry_number_lists_the_thermochemistry_warning(completed_result):
    result = completed_result.model_copy(update={
        "thermochemistry": None,
        "thermochemistry_warning": "The rotational symmetry number could not be determined."})
    summary = result_summary(result)
    assert summary["warnings"] == ["The rotational symmetry number could not be determined."]


def test_a_failed_result_has_no_methods_paragraph_or_citations(completed_result):
    from qchem_workbench.core.result import Failure

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="no convergence")})
    summary = result_summary(failed)
    assert (summary["methods_paragraph"], summary["citations"], summary["warnings"]) == (
        None, [], [])
    assert summary["failure"]["reason"] == "scf_not_converged"
