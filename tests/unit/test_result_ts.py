import pytest
from helpers import scan_result, ts_result
from pydantic import ValidationError

from qchem_workbench.core.result import Result


def test_one_imaginary_frequency_at_a_stationary_structure_reads_as_a_first_order_saddle():
    r = ts_result(frequencies=(-1199.7, 2267.3, 2902.4))
    assert r.vibrations.stationary_point == "first-order saddle"


def test_thermochemistry_at_a_first_order_saddle_in_a_ts_job_leaves_out_the_imaginary_mode():
    r = ts_result(frequencies=(-1199.7, 2267.3, 2902.4), thermochemistry=True)
    assert r.thermochemistry.excluded_imaginary_cm1 == -1199.7


def test_thermochemistry_at_a_higher_order_saddle_is_refused():
    with pytest.raises(ValidationError, match="first-order saddle"):
        ts_result(frequencies=(-1199.7, -320.0, 2902.4), thermochemistry=True)


def test_thermochemistry_at_a_saddle_outside_a_ts_job_is_refused():
    with pytest.raises(ValidationError, match="minimum"):
        ts_result(frequencies=(-1199.7, 2267.3, 2902.4), thermochemistry=True, task="freq")


def test_an_irc_at_a_higher_order_saddle_is_refused():
    with pytest.raises(ValidationError, match="IRC"):
        ts_result(frequencies=(-1199.7, -320.0, 2902.4), irc=True)


def test_an_irc_with_both_ends_reads_back_from_json():
    r = ts_result(irc=True)
    again = Result.model_validate_json(r.model_dump_json())
    assert [e.direction for e in again.irc.ends] == ["forward", "backward"]
    assert again.irc.ends[1].optimised_energy_hartree == -92.8013889099


def test_normal_modes_need_one_row_per_atom():
    with pytest.raises(ValidationError, match="one row per atom"):
        ts_result(frequencies=(-1199.7, 2267.3, 2902.4), mode_rows=2)


def test_a_scan_needs_as_many_points_as_its_grid():
    with pytest.raises(ValidationError, match="3 points"):
        scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, -76.1))


def test_a_scan_guess_must_be_a_converged_point():
    with pytest.raises(ValidationError, match="converged"):
        scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, None, -76.2), guess_point=1)


def test_a_ts_search_in_an_opt_freq_job_is_refused():
    data = ts_result().model_dump(mode="json")
    data["provenance"]["task"] = "opt-freq"
    with pytest.raises(ValidationError, match="belong to a ts job"):
        Result.model_validate(data)


def test_a_new_result_is_schema_version_3_and_a_version_2_result_still_reads(completed_result):
    assert completed_result.schema_version == 3
    data = completed_result.model_dump(mode="json") | {"schema_version": 2}
    assert Result.model_validate(data).schema_version == 2
