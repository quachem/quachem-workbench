from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner import run
from qchem_workbench.runner.device import GpuProbe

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
    ("r2scan-3c", "auto", "opt-freq", False),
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
    assert run._needs_probe(device, bundle) is expected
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
