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
        "status": "failed", "vibrations": None, "thermochemistry": None, "dipole_debye": None,
        "dipole_origin": None, "orbitals": None, "ground_state_complete": False,
        "failure": Failure(reason="scf_not_converged", message="no convergence")})
    summary = result_summary(failed)
    assert (summary["methods_paragraph"], summary["citations"], summary["warnings"]) == (
        None, [], [])
    assert summary["failure"]["reason"] == "scf_not_converged"


def test_a_failed_uv_vis_step_keeps_the_frequencies_and_thermochemistry_in_the_summary(
    completed_result,
):
    from helpers import step_failed_result

    summary = result_summary(step_failed_result(completed_result))
    assert summary["status"] == "failed" and summary["ground_state_kept"] is True
    assert summary["failure"]["reason"] == "excited_states_not_converged"
    assert (summary["is_minimum"], summary["imaginary_count"]) == (True, 0)
    assert summary["thermochemistry"]["gibbs_hartree"] == -76.4148
    assert "thermochemical" in summary["methods_paragraph"].lower()


def test_a_failure_inside_the_ground_state_task_keeps_no_ground_state(completed_result):
    from qchem_workbench.core.result import Failure

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None, "dipole_debye": None,
        "dipole_origin": None, "orbitals": None, "ground_state_complete": False,
        "failure": Failure(reason="scf_not_converged", message="no convergence")})
    assert result_summary(failed)["ground_state_kept"] is False


def test_the_summary_lists_the_uv_vis_warnings_and_its_methods_paragraph(
    uv_result_b3lyp_low_lambda,
):
    summary = result_summary(uv_result_b3lyp_low_lambda)
    assert any(w.startswith("State 2 (258 nm)") for w in summary["warnings"])
    assert "Vertical excitation energies" in summary["methods_paragraph"]
    assert "peach2008" in [c["key"] for c in summary["citations"]]


def test_a_failed_uv_vis_step_adds_no_uv_vis_warnings_to_the_summary(uv_result_pcm):
    from helpers import step_failed_result

    summary = result_summary(step_failed_result(uv_result_pcm))
    assert summary["warnings"] == []
    assert "excitation" not in summary["methods_paragraph"].lower()


def test_a_cpu_fallback_warning_in_the_provenance_is_listed_with_the_warnings(completed_result):
    warning = ("The calculation ran on the CPU although the target gave the job a GPU, because "
               "no NVIDIA GPU was found.")
    prov = completed_result.provenance.model_copy(update={"device_warning": warning})
    summary = result_summary(completed_result.model_copy(update={"provenance": prov}))
    assert summary["warnings"] == [warning]
