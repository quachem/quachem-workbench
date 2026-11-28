"""A CUDA error while the runner sets up the GPU, before any calculation, fails the job with the
reason gpu_unavailable (runner/device.py, start_gpu). The fake gpu4pyscf and cupy packages
below stand in for the real ones, which the host does not install; their error class has the
name of CuPy's (cupy_backends.cuda.api.runtime.CUDARuntimeError)."""

import sys
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import GpuInfo, read_result
from qchem_workbench.runner import device, run
from qchem_workbench.runner.device import GpuProbe
from qchem_workbench.runner.errors import GpuUnavailable

DIGEST = "sha256:" + "d" * 64
RTX3070 = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                  total_memory_bytes=8589410304, concurrent_managed_access=True,
                  driver_version=13030, runtime_version=12080)
# The error of the failed ISO34 P27 job of the 2026-11-27 workstation validation run.
DEVICES_UNAVAILABLE = ("cudaErrorDevicesUnavailable: CUDA-capable device(s) is/are busy or "
                       "unavailable")

FAKE_CUDA = "class CUDARuntimeError(RuntimeError):\n    pass\n"


def _fake_packages(tmp_path, monkeypatch, gpu4pyscf_init: str, cupy_init: str) -> None:
    for name, text in (("fakecuda", FAKE_CUDA), ("gpu4pyscf", gpu4pyscf_init),
                       ("cupy", cupy_init)):
        package = tmp_path / name
        package.mkdir()
        (package / "__init__.py").write_text(text, encoding="utf-8")
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))


WORKING_CUPY = ("import types\n"
                "cuda = types.SimpleNamespace(runtime=types.SimpleNamespace(\n"
                "    memGetInfo=lambda: (7 * 2**30, 8 * 2**30)))\n")


def test_a_cuda_error_while_gpu4pyscf_is_imported_raises_gpu_unavailable_with_the_cuda_message(
    tmp_path, monkeypatch,
):
    gpu4pyscf = ("from fakecuda import CUDARuntimeError\n"
                 f"raise CUDARuntimeError({DEVICES_UNAVAILABLE!r})\n")
    _fake_packages(tmp_path, monkeypatch, gpu4pyscf, WORKING_CUPY)
    with pytest.raises(GpuUnavailable) as raised:
        device.start_gpu()
    assert str(raised.value) == ("CUDARuntimeError: cudaErrorDevicesUnavailable: CUDA-capable "
                                 "device(s) is/are busy or unavailable")


def test_a_cuda_error_from_the_first_memory_query_raises_gpu_unavailable(tmp_path, monkeypatch):
    cupy = ("import types\nfrom fakecuda import CUDARuntimeError\n"
            "def mem_get_info():\n"
            "    raise CUDARuntimeError('cudaErrorDevicesUnavailable: CUDA-capable device(s) "
            "is/are busy or unavailable')\n"
            "cuda = types.SimpleNamespace(\n"
            "    runtime=types.SimpleNamespace(memGetInfo=mem_get_info))\n")
    _fake_packages(tmp_path, monkeypatch, "", cupy)
    with pytest.raises(GpuUnavailable, match="^CUDARuntimeError: cudaErrorDevicesUnavailable"):
        device.start_gpu()


def test_a_cuda_error_wrapped_in_another_error_raises_gpu_unavailable(tmp_path, monkeypatch):
    gpu4pyscf = ("from fakecuda import CUDARuntimeError\n"
                 "try:\n"
                 "    raise CUDARuntimeError('cudaErrorNoDevice: no CUDA-capable device is "
                 "detected')\n"
                 "except CUDARuntimeError as exc:\n"
                 "    raise ImportError('gpu4pyscf could not load its CUDA libraries') from exc\n")
    _fake_packages(tmp_path, monkeypatch, gpu4pyscf, WORKING_CUPY)
    with pytest.raises(GpuUnavailable) as raised:
        device.start_gpu()
    assert str(raised.value) == ("CUDARuntimeError: cudaErrorNoDevice: no CUDA-capable device "
                                 "is detected")


def test_an_error_that_is_not_a_cuda_error_propagates_unchanged_from_gpu_start(
    tmp_path, monkeypatch,
):
    _fake_packages(tmp_path, monkeypatch, "raise ValueError('a broken gpu4pyscf install')\n",
                   WORKING_CUPY)
    with pytest.raises(ValueError, match="^a broken gpu4pyscf install$"):
        device.start_gpu()


def test_a_gpu_that_cuda_accepts_starts_without_an_error(tmp_path, monkeypatch):
    _fake_packages(tmp_path, monkeypatch, "", WORKING_CUPY)
    assert device.start_gpu() is None


@pytest.fixture
def gpu_bundle_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    monkeypatch.setattr(run, "installed_patches", lambda: ())
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(RTX3070, "a GPU was found"))
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task="single-point", method="b3lyp-d3bj",
                                                     basis="def2-svp", device="gpu")),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    return directory


def _refuse_gpu():
    raise GpuUnavailable(f"CUDARuntimeError: {DEVICES_UNAVAILABLE}")


def test_a_job_whose_gpu_cuda_refuses_at_start_fails_with_reason_gpu_unavailable(
    gpu_bundle_dir, monkeypatch,
):
    monkeypatch.setattr(run, "start_gpu", _refuse_gpu)
    assert run.run_bundle(gpu_bundle_dir) == 2
    failure = read_result(gpu_bundle_dir / OUTPUT_DIR / RESULT_FILE).failure
    assert failure.reason == "gpu_unavailable"


def test_a_gpu_unavailable_failure_says_the_gpu_could_not_be_used_and_a_rerun_usually_works(
    gpu_bundle_dir, monkeypatch,
):
    monkeypatch.setattr(run, "start_gpu", _refuse_gpu)
    run.run_bundle(gpu_bundle_dir)
    failure = read_result(gpu_bundle_dir / OUTPUT_DIR / RESULT_FILE).failure
    assert failure.message == (
        "The GPU could not be used when the job started, so no calculation ran. CUDA reported "
        "CUDARuntimeError: cudaErrorDevicesUnavailable: CUDA-capable device(s) is/are busy or "
        "unavailable. This is usually a passing state of the GPU or the computer, and running "
        "the job again usually works.")
    assert failure.suggestions == (
        "Run the job again (Run again on the job's page, or qcw jobs rerun <job id>).",
        "If it fails the same way again, check the GPU with qcw engine info and close other "
        "programs that use a lot of memory or the GPU.",
    )


def test_a_gpu_unavailable_result_records_the_gpu_device_and_no_energy(
    gpu_bundle_dir, monkeypatch,
):
    monkeypatch.setattr(run, "start_gpu", _refuse_gpu)
    run.run_bundle(gpu_bundle_dir)
    result = read_result(gpu_bundle_dir / OUTPUT_DIR / RESULT_FILE)
    assert (result.status, result.energy_hartree) == ("failed", None)
    assert (result.provenance.device, result.provenance.gpu) == ("gpu", RTX3070)


def test_a_cuda_error_during_the_calculation_stays_an_engine_error(gpu_bundle_dir, monkeypatch):
    class CUDARuntimeError(RuntimeError):
        pass

    def failing_calculation(*args):
        raise CUDARuntimeError("cudaErrorIllegalAddress: an illegal memory access was "
                               "encountered")

    monkeypatch.setattr(run, "start_gpu", lambda: None)
    monkeypatch.setattr(run, "_execute", failing_calculation)
    run.run_bundle(gpu_bundle_dir)
    failure = read_result(gpu_bundle_dir / OUTPUT_DIR / RESULT_FILE).failure
    assert failure.reason == "engine_error"
    assert failure.message == ("CUDARuntimeError: cudaErrorIllegalAddress: an illegal memory "
                               "access was encountered")


def test_a_cpu_job_never_starts_the_gpu(tmp_path, monkeypatch):
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    monkeypatch.setattr(run, "installed_patches", lambda: ())
    started = []
    monkeypatch.setattr(run, "start_gpu", lambda: started.append(True))
    monkeypatch.setattr(run, "_execute", lambda *args: None)
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task="single-point", device="cpu")),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    run.run_bundle(directory)
    assert started == []
