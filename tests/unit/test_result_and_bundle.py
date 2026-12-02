import errno
import json
import os
import stat
import sys
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from qchem_workbench.core.bundle import BUNDLE_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import (
    Failure,
    Provenance,
    Result,
    Vibrations,
    read_result,
    write_result,
)


def test_vibrations_at_a_stationary_point_with_no_imaginary_mode_are_a_minimum(
    make_gradient, stationary_rows,
):
    vib = Vibrations(frequencies_cm1=[1600.0, 3800.0, 3900.0],
                     ir_intensities_km_mol=[1.0, 2.0, 3.0],
                     residual_gradient=make_gradient(stationary_rows))
    assert vib.imaginary_count == 0 and vib.is_minimum is True


def test_vibrations_with_one_imaginary_mode_are_not_a_minimum(make_gradient, stationary_rows):
    vib = Vibrations(frequencies_cm1=[-850.0, 1600.0, 3400.0],
                     ir_intensities_km_mol=[300.0, 20.0, 5.0],
                     residual_gradient=make_gradient(stationary_rows))
    assert vib.imaginary_count == 1 and vib.is_minimum is False


def test_vibrations_away_from_a_stationary_point_are_not_a_minimum_without_imaginary_modes(
    make_gradient, non_stationary_rows,
):
    vib = Vibrations(frequencies_cm1=[1600.0, 3800.0, 3900.0],
                     ir_intensities_km_mol=[1.0, 2.0, 3.0],
                     residual_gradient=make_gradient(non_stationary_rows))
    assert vib.imaginary_count == 0 and vib.is_minimum is False


def test_vibrations_require_one_intensity_per_frequency(make_gradient, stationary_rows):
    with pytest.raises(ValidationError, match="3 frequencies but 2 intensities"):
        Vibrations(frequencies_cm1=[1.0, 2.0, 3.0], ir_intensities_km_mol=[1.0, 2.0],
                   residual_gradient=make_gradient(stationary_rows))


def test_vibrations_require_a_residual_gradient():
    with pytest.raises(ValidationError, match="residual_gradient"):
        Vibrations(frequencies_cm1=[1600.0], ir_intensities_km_mol=[1.0])


def test_residual_gradient_rms_and_max_are_taken_over_per_atom_norms(make_gradient):
    # Norms 5e-4 and 0: RMS sqrt((5e-4^2 + 0) / 2) = 3.5355339e-4, maximum 5e-4.
    g = make_gradient([(3e-4, 4e-4, 0.0), (0.0, 0.0, 0.0)])
    assert g.rms_hartree_per_bohr == pytest.approx(3.5355339e-4, rel=1e-7)
    assert g.max_hartree_per_bohr == pytest.approx(5e-4, rel=1e-12)


def test_residual_gradient_below_both_thresholds_is_stationary_with_no_warning(
    make_gradient, stationary_rows,
):
    g = make_gradient(stationary_rows)
    assert g.is_stationary is True and g.warning is None


def test_residual_gradient_above_both_thresholds_is_not_stationary(
    make_gradient, non_stationary_rows,
):
    g = make_gradient(non_stationary_rows)
    assert g.rms_hartree_per_bohr == pytest.approx(4.41732e-3, abs=1e-8)
    assert g.is_stationary is False


def test_residual_gradient_above_only_the_maximum_threshold_is_not_stationary(make_gradient):
    # Norms 5e-4, 0, 0 and 0: RMS 2.5e-4 is below 3e-4, maximum 5e-4 is above 4.5e-4.
    g = make_gradient([(5e-4, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)])
    assert g.rms_hartree_per_bohr == pytest.approx(2.5e-4, rel=1e-12)
    assert g.is_stationary is False


def test_residual_gradient_equal_to_a_threshold_is_not_stationary(make_gradient):
    # geomeTRIC accepts a step only when each value is strictly below its threshold.
    g = make_gradient([(4.5e-4, 0.0, 0.0), (4.5e-4, 0.0, 0.0)])
    assert g.is_stationary is False


def test_residual_gradient_warning_names_the_grid_the_values_and_the_remedy(
    make_gradient, non_stationary_rows,
):
    assert make_gradient(non_stationary_rows).warning == (
        "This structure is not at a stationary point for this method on integration grid "
        "level 5. The residual gradient (RMS 4.42e-03, maximum 5.35e-03 hartree/bohr) is above "
        "the optimiser's convergence thresholds (RMS 3.00e-04, maximum 4.50e-04 hartree/bohr), "
        "so the frequencies may be unreliable and the thermochemistry was not computed. "
        "Re-optimise the structure with the same method and grid level (5), then repeat the "
        "frequency calculation."
    )


def test_hartree_fock_residual_gradient_warning_names_no_grid(make_gradient, non_stationary_rows):
    warning = make_gradient(non_stationary_rows, grid_level=None).warning
    assert "for this method. The residual gradient" in warning
    assert "with the same method, then repeat" in warning


def test_result_rejects_thermochemistry_for_a_non_stationary_structure_with_no_imaginary_mode(
    completed_result, make_gradient, non_stationary_rows,
):
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(non_stationary_rows).model_dump()
    with pytest.raises(ValidationError, match="only for a structure that is a minimum"):
        Result.model_validate(data)
    data["thermochemistry"] = None
    assert Result.model_validate(data).vibrations.is_minimum is False


def test_result_rejects_a_residual_gradient_without_one_row_per_atom(
    completed_result, make_gradient, stationary_rows,
):
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(stationary_rows[:2]).model_dump()
    with pytest.raises(ValidationError, match="one row per atom"):
        Result.model_validate(data)


def test_result_rejects_a_residual_gradient_on_another_grid_than_the_job_resolved(
    completed_result, make_gradient, stationary_rows,
):
    assert completed_result.provenance.settings["grid_level"].value == 5
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(
        stationary_rows, grid_level=3).model_dump()
    with pytest.raises(ValidationError, match="grid level 3 but the job resolved grid level 5"):
        Result.model_validate(data)


def test_hartree_fock_result_records_its_residual_gradient_without_a_grid_level(
    completed_result, make_gradient, stationary_rows, make_prov, water,
):
    data = completed_result.model_dump()
    data["provenance"] = make_prov(water, method="hf").model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(
        stationary_rows, grid_level=None).model_dump()
    assert Result.model_validate(data).vibrations.residual_gradient.grid_level is None
    data["vibrations"]["residual_gradient"] = make_gradient(
        stationary_rows, grid_level=3).model_dump()
    with pytest.raises(ValidationError, match="grid level 3 but the job resolved grid level None"):
        Result.model_validate(data)


def test_result_file_stores_the_residual_gradient_warning(
    tmp_path, completed_result, make_gradient, non_stationary_rows,
):
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(non_stationary_rows).model_dump()
    data["thermochemistry"] = None
    path = tmp_path / "result.json"
    write_result(path, Result.model_validate(data))
    stored = json.loads(path.read_text(encoding="utf-8"))["vibrations"]["residual_gradient"]
    assert stored["is_stationary"] is False
    assert stored["warning"].startswith("This structure is not at a stationary point")
    assert read_result(path).vibrations.residual_gradient == make_gradient(non_stationary_rows)


def test_result_round_trips_through_its_file(tmp_path, completed_result):
    path = tmp_path / "result.json"
    write_result(path, completed_result)
    assert read_result(path) == completed_result


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_published_result_is_readable_by_group_and_others(tmp_path, completed_result):
    path = tmp_path / "result.json"
    write_result(path, completed_result)
    assert stat.S_IMODE(os.stat(path).st_mode) & 0o044 == 0o044


def test_failed_result_requires_a_failure(completed_result):
    data = completed_result.model_dump()
    data["status"] = "failed"
    with pytest.raises(ValidationError, match="a failed result needs a failure"):
        Result.model_validate(data)


def test_failed_result_with_failure_validates(completed_result):
    data = completed_result.model_dump()
    data.update(status="failed", failure=Failure(
        reason="scf_not_converged", message="SCF did not converge in 1 cycles",
        suggestions=["Increase scf_max_cycle"], last_energy_hartree=-76.3).model_dump())
    assert Result.model_validate(data).failure.reason == "scf_not_converged"


def test_bundle_round_trips_through_its_folder(tmp_path, water):
    bundle = JobBundle(
        job_id="33333333-3333-4333-8333-333333333333",
        created_at=datetime(2026, 11, 23, tzinfo=UTC),
        molecule=water,
        calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
        image=EngineImage(reference="qcw-engine:0.1.0", digest="sha256:" + "b" * 64),
    )
    path = bundle.write(tmp_path / "job")
    assert path.name == BUNDLE_FILE
    assert JobBundle.read(tmp_path / "job") == bundle


def test_write_result_leaves_no_temporary_file_behind(tmp_path, completed_result):
    write_result(tmp_path / "result.json", completed_result)
    assert [p.name for p in tmp_path.iterdir()] == ["result.json"]


def test_write_result_falls_back_when_hard_links_are_unsupported(
    tmp_path, completed_result, monkeypatch
):
    def no_link(src, dst):
        raise OSError(errno.EPERM, "not supported")

    monkeypatch.setattr(os, "link", no_link)
    path = tmp_path / "result.json"
    write_result(path, completed_result)
    assert read_result(path) == completed_result
    with pytest.raises(FileExistsError):
        write_result(path, completed_result)
    assert [p.name for p in tmp_path.iterdir()] == ["result.json"]


def test_completed_result_with_a_failure_is_rejected(completed_result):
    data = completed_result.model_dump()
    data["failure"] = Failure(reason="engine_error", message="boom").model_dump()
    with pytest.raises(ValidationError, match="a completed result cannot carry a failure"):
        Result.model_validate(data)


def test_result_lists_are_immutable_tuples_that_round_trip(
    tmp_path, completed_result, make_gradient, stationary_rows,
):
    vib = Vibrations(frequencies_cm1=[1.0], ir_intensities_km_mol=[2.0],
                     residual_gradient=make_gradient(stationary_rows))
    assert isinstance(vib.frequencies_cm1, tuple)
    assert isinstance(vib.residual_gradient.gradient_hartree_per_bohr[0], tuple)
    fail = Failure(reason="engine_error", message="x", suggestions=["a"])
    assert fail.suggestions == ("a",)
    data = completed_result.model_dump()
    data["vibrations"] = vib.model_dump()
    res = Result.model_validate(data)
    path = tmp_path / "result.json"
    write_result(path, res)
    assert read_result(path) == res


def test_a_result_naming_an_unknown_method_fails_validation(completed_result):
    data = completed_result.model_dump()
    data["provenance"]["settings"]["method"]["value"] = "not-a-method"
    with pytest.raises(ValidationError, match="no known method"):
        Result.model_validate(data)


def test_a_dft_frequency_result_without_a_grid_level_setting_fails_validation(completed_result):
    data = completed_result.model_dump()
    del data["provenance"]["settings"]["grid_level"]
    with pytest.raises(ValidationError, match="does not record which integration grid"):
        Result.model_validate(data)


def test_a_minimum_can_carry_a_thermochemistry_warning_instead_of_thermochemistry(
    completed_result,
):
    data = completed_result.model_dump()
    data["thermochemistry"] = None
    data["thermochemistry_warning"] = "The rotational symmetry number could not be determined."
    result = Result.model_validate(data)
    assert result.vibrations.frequencies_cm1 == (1636.55, 3869.16, 3990.46)
    assert result.thermochemistry is None


def test_a_thermochemistry_warning_beside_thermochemistry_fails_validation(completed_result):
    data = completed_result.model_dump()
    data["thermochemistry_warning"] = "The rotational symmetry number could not be determined."
    with pytest.raises(ValidationError, match="thermochemistry warning"):
        Result.model_validate(data)


def test_provenance_records_the_core_potentials_it_used_and_defaults_to_none(
        completed_result):
    assert completed_result.provenance.ecp is None  # recorded before ECPs were assigned
    none_needed = completed_result.provenance.model_copy(update={"ecp": {}})
    assert Provenance.model_validate_json(none_needed.model_dump_json()).ecp == {}
    prov = completed_result.provenance.model_copy(update={"ecp": {"I": "def2-svp"}})
    again = Provenance.model_validate_json(prov.model_dump_json())
    assert again.ecp == {"I": "def2-svp"}


def test_the_result_provenance_has_no_edit_history_until_the_service_adds_one(completed_result):
    assert completed_result.provenance.edit is None


def test_a_failed_result_carries_ground_state_fields_only_when_its_ground_state_task_finished(
    completed_result,
):
    from qchem_workbench.core.result import Failure, Result

    data = completed_result.model_dump()
    data.update(status="failed", failure=Failure(reason="engine_error", message="m").model_dump())
    with pytest.raises(ValueError, match="ground-state task finished"):
        Result.model_validate({**data, "ground_state_complete": False})
    kept = Result.model_validate({**data, "ground_state_complete": True})
    assert kept.keeps_ground_state and kept.vibrations is not None


def test_a_completed_result_has_a_finished_ground_state_task(completed_result):
    from qchem_workbench.core.result import Result

    assert completed_result.ground_state_complete is True
    with pytest.raises(ValueError, match="finished ground-state task"):
        Result.model_validate({**completed_result.model_dump(), "ground_state_complete": False})


def test_a_result_written_before_the_flag_existed_still_loads(completed_result):
    from qchem_workbench.core.result import Failure, Result

    old = completed_result.model_dump()
    del old["ground_state_complete"]
    old["schema_version"] = 1
    assert Result.model_validate(old).ground_state_complete is True
    failed = {**old, "status": "failed", "vibrations": None, "thermochemistry": None,
              "dipole_debye": None, "dipole_origin": None, "orbitals": None,
              "failure": Failure(reason="scf_not_converged", message="m").model_dump()}
    loaded = Result.model_validate(failed)
    assert (loaded.ground_state_complete, loaded.keeps_ground_state) == (False, False)
