from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner import run
from qchem_workbench.runner.device import GpuProbe
from qchem_workbench.runner.errors import CalculationFailed

run_module = run

DIGEST = "sha256:" + "d" * 64


@pytest.fixture
def bundle_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task="single-point", device="gpu")),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    return directory


def test_a_job_refused_before_any_device_ran_it_records_no_device(bundle_dir, monkeypatch):
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))
    assert run.run_bundle(bundle_dir) == 2
    result = read_result(bundle_dir / OUTPUT_DIR / RESULT_FILE)
    assert result.failure.reason == "device_unavailable"
    assert result.provenance.device is None
    assert result.provenance.gpu is None and result.provenance.gpu_mode is None


def test_a_device_refusal_records_the_suggestions_of_the_refusal(bundle_dir, monkeypatch):
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))
    run.run_bundle(bundle_dir)
    result = read_result(bundle_dir / OUTPUT_DIR / RESULT_FILE)
    assert result.failure.message == ("the GPU was requested but no NVIDIA GPU was found "
                                      "(probe: no GPU in test)")
    assert result.failure.suggestions == ('Set device = "auto" or "cpu".',)


def test_a_result_that_cannot_be_built_returns_1_and_logs_the_traceback(
    bundle_dir, monkeypatch
):
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))

    def broken(**kwargs):
        raise ValueError("result model rejected the fields")
    monkeypatch.setattr(run, "Result", broken)
    assert run.run_bundle(bundle_dir) == 1
    assert not (bundle_dir / OUTPUT_DIR / RESULT_FILE).exists()
    log = (bundle_dir / OUTPUT_DIR / LOG_FILE).read_text(encoding="utf-8")
    assert "result model rejected the fields" in log and "Traceback" in log


@pytest.mark.parametrize(("method", "device", "task", "expected"), [
    ("r2scan-3c", "auto", "opt-freq", True),
    ("r2scan-3c", "cpu", "opt-freq", False),
    ("r2scan-3c", "gpu", "single-point", True),
    ("b3lyp-d3bj", "auto", "opt-freq", True),
    ("b3lyp-d3bj", "cpu", "opt-freq", False),
    ("wb97x-v", "cpu", "opt", True),
])
def test_the_runner_probes_the_gpu_only_when_the_job_can_use_it_or_must_explain_a_refusal(
    method, device, task, expected,
):
    from qchem_workbench.executors.local import wants_gpu

    basis = None if method == "r2scan-3c" else "def2-svp"
    bundle = JobBundle(job_id="j1", created_at=datetime.now(UTC),
                       molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
                       calculation=resolve(CalculationRequest(task=task, method=method,
                                                              basis=basis, device=device)),
                       image=EngineImage(reference="img", digest=DIGEST))
    assert run._needs_probe(bundle) is expected
    assert wants_gpu(bundle) is expected  # the executor passes --gpus by the same rule


def test_a_provenance_that_cannot_be_built_returns_1_and_logs_the_traceback(
    bundle_dir, monkeypatch
):
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))

    def broken(**kwargs):
        raise ValueError("provenance model rejected the fields")
    monkeypatch.setattr(run, "Provenance", broken)
    assert run.run_bundle(bundle_dir) == 1
    assert not (bundle_dir / OUTPUT_DIR / RESULT_FILE).exists()
    log = (bundle_dir / OUTPUT_DIR / LOG_FILE).read_text(encoding="utf-8")
    assert "provenance model rejected the fields" in log and "Traceback" in log


def test_a_damaged_patch_record_fails_the_job_with_its_own_reason(bundle_dir, monkeypatch):
    def damaged():
        raise ValueError("the engine patch record is not valid JSON")

    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))
    monkeypatch.setattr(run, "installed_patches", damaged)
    run.run_bundle(bundle_dir)
    failure = read_result(bundle_dir / OUTPUT_DIR / RESULT_FILE).failure
    assert failure.reason == "engine_patch_record_invalid"
    assert "not valid JSON" in failure.message


def test_the_result_records_the_engine_patches_the_image_installed(bundle_dir, monkeypatch):
    from qchem_workbench.core.result import EnginePatch

    patch = EnginePatch(name="libxc-host-memory", sha256="a" * 64,
                        source_commit="ec51bd32dcac670abf01a41001239c6b968d6381",
                        libxc_commit="f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9")
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))
    monkeypatch.setattr(run, "installed_patches", lambda: (patch,))
    run.run_bundle(bundle_dir)
    assert read_result(bundle_dir / OUTPUT_DIR / RESULT_FILE).provenance.engine_patches == (patch,)


def test_the_result_records_the_variant_the_image_names(bundle_dir, tmp_path, monkeypatch):
    variant = tmp_path / "variant"
    variant.write_text("gpu-full\n", encoding="utf-8")
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))
    monkeypatch.setattr(run, "VARIANT_FILE", variant)
    run.run_bundle(bundle_dir)
    result = read_result(bundle_dir / OUTPUT_DIR / RESULT_FILE)
    assert result.provenance.engine_variant == "gpu-full"


def test_an_image_without_a_variant_file_records_no_variant(bundle_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))
    monkeypatch.setattr(run, "VARIANT_FILE", tmp_path / "absent")
    run.run_bundle(bundle_dir)
    assert read_result(bundle_dir / OUTPUT_DIR / RESULT_FILE).provenance.engine_variant is None


def run_bundle_for(tmp_path, molecule, **request):
    """Write a bundle for molecule, run it with the image variables set and read its result."""
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC), molecule=molecule,
              calculation=resolve(CalculationRequest(**request)),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    run.run_bundle(directory)
    return read_result(directory / OUTPUT_DIR / RESULT_FILE)


@pytest.fixture
def image_env(monkeypatch):
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)


def test_a_failed_uv_vis_step_keeps_its_converged_states_and_the_optimised_structure(
    monkeypatch, tmp_path, water, image_env,
):
    from helpers import excited_block, excited_state
    moved = water.with_coordinates([(x + 0.01, y, z) for x, y, z in water.coordinates_angstrom])

    def fake_execute(bundle, devices, fields, progress):
        fields["final_molecule"] = moved

    def fake_step(bundle, devices, fields, progress):
        raise CalculationFailed("excited_states_not_converged",
                                "2 of the 3 requested excited states did not converge",
                                partial_excited_states=excited_block(
                                    moved, [excited_state(1), excited_state(2, 8.6, 0.15)]))

    monkeypatch.setattr(run_module, "_execute", fake_execute)
    monkeypatch.setattr(run_module, "_execute_step", fake_step)
    # excited_block records CAM-B3LYP/def2-TZVP/TDDFT, which the result checks against the
    # resolved step, so the step asks for CAM-B3LYP.
    result = run_bundle_for(tmp_path, water, task="opt", method="hf", basis="def2-svp",
                            device="cpu", uv_vis={"method": "cam-b3lyp"})
    assert (result.status, result.failure.reason, len(result.excited_states.states)) == (
        "failed", "excited_states_not_converged", 2)
    assert result.final_molecule.content_hash == moved.content_hash


GROUND_FIELDS = ("energy_hartree", "final_molecule", "dipole_debye", "dipole_origin", "orbitals",
                 "vibrations", "thermochemistry", "scf_converged", "optimisation_converged")


def _finish_opt_freq(completed_result):
    """A fake _execute that records the fields of a finished opt-freq task (completed_result's,
    an r2SCAN-3c opt-freq of water with a minimum and thermochemistry)."""
    def fake_execute(bundle, devices, fields, progress):
        for key in GROUND_FIELDS:
            fields[key] = getattr(completed_result, key)
    return fake_execute


def test_a_failed_uv_vis_step_after_opt_freq_keeps_the_frequencies_and_thermochemistry(
    monkeypatch, tmp_path, water, image_env, completed_result,
):
    def fake_step(bundle, devices, fields, progress):
        raise CalculationFailed("ground_state_unstable", "a negative excitation energy")

    monkeypatch.setattr(run_module, "_execute", _finish_opt_freq(completed_result))
    monkeypatch.setattr(run_module, "_execute_step", fake_step)
    result = run_bundle_for(tmp_path, water, task="opt-freq", device="cpu",
                            uv_vis={"method": "cam-b3lyp"})
    assert (result.status, result.failure.reason, result.excited_states) == (
        "failed", "ground_state_unstable", None)
    assert result.vibrations == completed_result.vibrations
    assert result.thermochemistry == completed_result.thermochemistry
    assert (result.dipole_debye, result.orbitals) == (completed_result.dipole_debye,
                                                      completed_result.orbitals)


def test_a_failure_in_the_ground_state_task_still_drops_its_frequencies_and_thermochemistry(
    monkeypatch, tmp_path, water, image_env, completed_result,
):
    finish = _finish_opt_freq(completed_result)

    def fake_execute(bundle, devices, fields, progress):
        finish(bundle, devices, fields, progress)
        raise RuntimeError("the frequency step failed")

    monkeypatch.setattr(run_module, "_execute", fake_execute)
    result = run_bundle_for(tmp_path, water, task="opt-freq", device="cpu",
                            uv_vis={"method": "cam-b3lyp"})
    assert (result.failure.reason, result.vibrations, result.thermochemistry,
            result.orbitals) == ("engine_error", None, None, None)
    assert result.energy_hartree == completed_result.energy_hartree


def test_an_engine_error_in_the_uv_vis_step_keeps_the_ground_state_and_no_excited_states(
    monkeypatch, tmp_path, water, image_env, completed_result,
):
    from helpers import excited_block, excited_state

    def fake_step(bundle, devices, fields, progress):
        fields["excited_states"] = excited_block(water, [excited_state(1)])
        raise RuntimeError("the engine used epsilon = 1.0, but the step resolved 78.36")

    monkeypatch.setattr(run_module, "_execute", _finish_opt_freq(completed_result))
    monkeypatch.setattr(run_module, "_execute_step", fake_step)
    result = run_bundle_for(tmp_path, water, task="opt-freq", device="cpu",
                            uv_vis={"method": "cam-b3lyp"})
    assert (result.failure.reason, result.excited_states) == ("engine_error", None)
    assert result.failure.message == ("RuntimeError: the engine used epsilon = 1.0, but the "
                                      "step resolved 78.36")
    assert result.vibrations == completed_result.vibrations


def test_a_job_with_a_uv_vis_step_records_the_steps_resolved_settings(
    monkeypatch, tmp_path, water, image_env,
):
    monkeypatch.setattr(run_module, "_execute", lambda bundle, devices, fields, progress: None)
    monkeypatch.setattr(run_module, "_execute_step",
                        lambda bundle, devices, fields, progress: None)
    result = run_bundle_for(tmp_path, water, task="single-point", method="hf",
                            basis="def2-svp", device="cpu", uv_vis={"method": "pbe0"})
    assert result.provenance.settings_uv_vis["method"].value == "pbe0"


def test_the_runner_probes_the_gpu_for_an_auto_job_whose_uv_vis_step_is_enabled_on_it(
    monkeypatch,
):
    from dataclasses import replace

    from qchem_workbench.core.methods import METHODS, UV_VIS_METHODS
    from qchem_workbench.executors.local import wants_gpu

    # A ground-state method not enabled on the GPU, so only the step can make the job use it.
    monkeypatch.setitem(METHODS, "r2scan-3c", replace(METHODS["r2scan-3c"], gpu_enabled=False))
    monkeypatch.setitem(UV_VIS_METHODS, "pbe0", replace(UV_VIS_METHODS["pbe0"], gpu_enabled=False))
    calc = dict(task="opt", method="r2scan-3c", device="auto", uv_vis={"method": "pbe0"})
    bundle = JobBundle(job_id="j1", created_at=datetime.now(UTC),
                       molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
                       calculation=resolve(CalculationRequest(**calc)),
                       image=EngineImage(reference="img", digest=DIGEST))
    assert (run._needs_probe(bundle), wants_gpu(bundle)) == (False, False)
    monkeypatch.setitem(UV_VIS_METHODS, "pbe0", replace(UV_VIS_METHODS["pbe0"], gpu_enabled=True))
    assert (run._needs_probe(bundle), wants_gpu(bundle)) == (True, True)


def test_the_result_records_whether_the_ground_state_task_finished(
    monkeypatch, tmp_path, water, image_env, completed_result,
):
    def step_fails(bundle, devices, fields, progress):
        raise CalculationFailed("ground_state_unstable", "a negative excitation energy")

    def ground_fails(bundle, devices, fields, progress):
        _finish_opt_freq(completed_result)(bundle, devices, fields, progress)
        raise RuntimeError("the frequency step failed")

    request = dict(task="opt-freq", device="cpu", uv_vis={"method": "cam-b3lyp"})
    monkeypatch.setattr(run_module, "_execute", _finish_opt_freq(completed_result))
    monkeypatch.setattr(run_module, "_execute_step", lambda *args: None)
    finished = run_bundle_for(tmp_path / "a", water, **request)
    monkeypatch.setattr(run_module, "_execute_step", step_fails)
    step_failed = run_bundle_for(tmp_path / "b", water, **request)
    monkeypatch.setattr(run_module, "_execute", ground_fails)
    ground_failed = run_bundle_for(tmp_path / "c", water, **request)
    results = (finished, step_failed, ground_failed)
    assert [(r.status, r.ground_state_complete) for r in results] == [
        ("completed", True), ("failed", True), ("failed", False)]


def _auto_bundle(tmp_path, monkeypatch, *, gpu_assigned: bool):
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    if gpu_assigned:
        monkeypatch.setenv(run.GPU_ASSIGNED_VAR, "1")
    else:
        monkeypatch.delenv(run.GPU_ASSIGNED_VAR, raising=False)
    monkeypatch.setattr(run, "probe_gpu_detailed",
                        lambda: GpuProbe(None, "CUDARuntimeError: no CUDA-capable device"))

    def no_scf(*args):
        raise CalculationFailed("scf_not_converged", "no convergence in test")
    monkeypatch.setattr(run, "_execute", no_scf)
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task="single-point")),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    run.run_bundle(directory)
    return read_result(directory / OUTPUT_DIR / RESULT_FILE)


def test_an_auto_job_given_a_gpu_that_ran_on_the_cpu_records_a_warning_with_the_reason(
    tmp_path, monkeypatch,
):
    prov = _auto_bundle(tmp_path, monkeypatch, gpu_assigned=True).provenance
    assert prov.device == "cpu"
    assert prov.device_reason == ("no NVIDIA GPU was found (probe: CUDARuntimeError: no "
                                  "CUDA-capable device)")
    assert prov.device_warning == (
        "The calculation ran on the CPU although the target gave the job a GPU, because no "
        "NVIDIA GPU was found (probe: CUDARuntimeError: no CUDA-capable device).")


def test_an_auto_job_on_a_target_without_a_gpu_runs_on_the_cpu_without_a_warning(
    tmp_path, monkeypatch,
):
    prov = _auto_bundle(tmp_path, monkeypatch, gpu_assigned=False).provenance
    assert prov.device == "cpu" and prov.device_warning is None
    assert prov.device_reason.startswith("no NVIDIA GPU was found")


def test_a_failed_ts_search_keeps_its_trajectory_and_last_structure(
    monkeypatch, tmp_path, water, image_env,
):
    from helpers import ts_search_block

    moved = water.with_coordinates([(x + 0.01, y, z) for x, y, z in water.coordinates_angstrom])

    def fake_execute(bundle, devices, fields, progress):
        fields["ts_search"] = ts_search_block(converged=False, steps=3)
        raise CalculationFailed("ts_search_not_converged", "not converged",
                                partial_molecule=moved)

    monkeypatch.setattr(run_module, "_execute", fake_execute)
    result = run_bundle_for(tmp_path, water, task="ts", method="hf", basis="def2-svp",
                            device="cpu")
    assert (result.status, result.failure.reason) == ("failed", "ts_search_not_converged")
    assert result.final_molecule.content_hash == moved.content_hash
    assert len(result.ts_search.trajectory) == 3 and result.vibrations is None


def test_a_scan_result_records_its_resolved_scan_settings(monkeypatch, tmp_path, water, image_env):
    from helpers import scan_result

    block = scan_result().scan

    def fake_execute(bundle, devices, fields, progress):
        fields["scan"] = block
        fields["final_molecule"] = water
        fields["energy_hartree"] = -76.2

    monkeypatch.setattr(run_module, "_execute", fake_execute)
    result = run_bundle_for(tmp_path, water, task="scan", method="hf", basis="def2-svp",
                            device="cpu", scan={"coordinates": [
                                {"kind": "distance", "atoms": [1, 2], "start": 0.9,
                                 "stop": 1.1, "points": 3}]})
    assert result.status == "completed"
    assert result.provenance.settings_scan["coordinates"].value == [
        {"kind": "distance", "atoms": [1, 2], "start": 0.9, "stop": 1.1, "points": 3}]
    assert [p.energy_hartree for p in result.scan.points] == [-76.0, -76.1, -76.2]


@pytest.fixture
def nmr_engine(monkeypatch):
    """The host's packages lack pyscf-properties, which the engine image installs; these tests
    replace the NMR step, so the runner's feature check is told the image's versions."""
    monkeypatch.setattr(run_module, "_engine_versions",
                        lambda: {"pyscf": "2.15.1", "pyscf-properties": "0.1.0"})


def test_a_failed_nmr_step_after_opt_freq_keeps_the_ground_state_and_names_the_step(
    monkeypatch, tmp_path, water, image_env, completed_result, nmr_engine,
):
    def fake_nmr(bundle, devices, fields, progress):
        raise RuntimeError("the shielding calculation stopped")

    monkeypatch.setattr(run_module, "_execute", _finish_opt_freq(completed_result))
    monkeypatch.setattr(run_module, "_execute_nmr", fake_nmr)
    result = run_bundle_for(tmp_path, water, task="opt-freq", device="cpu", nmr={})
    assert (result.status, result.failure.reason, result.nmr) == ("failed", "engine_error", None)
    assert (result.failed_step, result.failed_step_name) == ("nmr", "NMR")
    assert result.vibrations == completed_result.vibrations
    assert result.final_molecule == completed_result.final_molecule


def test_a_failed_nmr_step_keeps_the_finished_uv_vis_states(
    monkeypatch, tmp_path, water, image_env, completed_result, nmr_engine,
):
    from helpers import excited_block, excited_state

    def fake_step(bundle, devices, fields, progress):
        fields["excited_states"] = excited_block(water, [excited_state(1)])

    def fake_nmr(bundle, devices, fields, progress):
        raise RuntimeError("the shielding calculation stopped")

    monkeypatch.setattr(run_module, "_execute", _finish_opt_freq(completed_result))
    monkeypatch.setattr(run_module, "_execute_step", fake_step)
    monkeypatch.setattr(run_module, "_execute_nmr", fake_nmr)
    result = run_bundle_for(tmp_path, water, task="opt-freq", device="cpu",
                            uv_vis={"method": "cam-b3lyp"}, nmr={})
    assert (result.failed_step, len(result.excited_states.states)) == ("nmr", 1)
    assert result.uv_vis_finished


def test_a_failed_uv_vis_step_never_runs_the_nmr_step_and_names_the_uv_vis_step(
    monkeypatch, tmp_path, water, image_env, completed_result, nmr_engine,
):
    ran = []

    def fake_step(bundle, devices, fields, progress):
        raise CalculationFailed("ground_state_unstable", "a negative excitation energy")

    monkeypatch.setattr(run_module, "_execute", _finish_opt_freq(completed_result))
    monkeypatch.setattr(run_module, "_execute_step", fake_step)
    monkeypatch.setattr(run_module, "_execute_nmr", lambda *a: ran.append(a))
    result = run_bundle_for(tmp_path, water, task="opt-freq", device="cpu",
                            uv_vis={"method": "cam-b3lyp"}, nmr={})
    assert (result.failed_step, ran) == ("uv_vis", [])


def test_a_job_with_an_nmr_step_records_the_steps_resolved_settings(
    monkeypatch, tmp_path, water, image_env, nmr_engine,
):
    monkeypatch.setattr(run_module, "_execute", lambda bundle, devices, fields, progress: None)
    monkeypatch.setattr(run_module, "_execute_nmr", lambda bundle, devices, fields, progress: None)
    result = run_bundle_for(tmp_path, water, task="single-point", method="hf",
                            basis="def2-svp", device="cpu", nmr={"method": "hf"})
    assert result.provenance.settings_nmr["method"].value == "hf"
