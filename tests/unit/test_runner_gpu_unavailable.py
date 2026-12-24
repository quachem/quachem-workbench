"""A CUDA error while the runner sets up the GPU, before any calculation, fails the job with the
reason gpu_unavailable (runner/device.py, start_gpu). The fake gpu4pyscf and cupy packages
below stand in for the real ones, which the host does not install; their error class has the
name of CuPy's (cupy_backends.cuda.api.runtime.CUDARuntimeError)."""

import sys
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.gpu_memory import GpuMemoryRequest
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import GpuInfo, GpuMemoryUse, read_result
from qchem_workbench.runner import device, gpu_memory, run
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


# A CuPy that CUDA accepts: an 8 GiB card with 7 GiB free and a memory pool that records its
# limit and holds 1 GiB.
WORKING_CUPY = """import types
class Pool:
    limit = None
    def set_limit(self, size=None, fraction=None):
        self.limit = size
    def total_bytes(self):
        return 2**30
    def malloc(self, size):
        raise MemoryError
pool = Pool()
allocators = []
def get_default_memory_pool():
    return pool
cuda = types.SimpleNamespace(
    runtime=types.SimpleNamespace(memGetInfo=lambda: (7 * 2**30, 8 * 2**30),
                                  getDevice=lambda: 0,
                                  getDeviceProperties=lambda d: {"totalGlobalMem": 8 * 2**30}),
    set_allocator=allocators.append)
"""
THREE_GB = GpuMemoryRequest(limit_gb=3)


@pytest.fixture(autouse=True)
def no_cap_applied(monkeypatch):
    """Each test starts in a process that has applied no GPU memory cap; the cap's sampling
    thread is not started."""
    monkeypatch.setattr(gpu_memory, "_applied", None)
    monkeypatch.setattr(gpu_memory.GpuMemoryCap, "start", lambda self: None)


def test_a_cuda_error_while_gpu4pyscf_is_imported_raises_gpu_unavailable_with_the_cuda_message(
    tmp_path, monkeypatch,
):
    gpu4pyscf = ("from fakecuda import CUDARuntimeError\n"
                 f"raise CUDARuntimeError({DEVICES_UNAVAILABLE!r})\n")
    _fake_packages(tmp_path, monkeypatch, gpu4pyscf, WORKING_CUPY)
    with pytest.raises(GpuUnavailable) as raised:
        device.start_gpu(THREE_GB)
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
        device.start_gpu(THREE_GB)


def test_a_cuda_error_wrapped_in_another_error_raises_gpu_unavailable(tmp_path, monkeypatch):
    gpu4pyscf = ("from fakecuda import CUDARuntimeError\n"
                 "try:\n"
                 "    raise CUDARuntimeError('cudaErrorNoDevice: no CUDA-capable device is "
                 "detected')\n"
                 "except CUDARuntimeError as exc:\n"
                 "    raise ImportError('gpu4pyscf could not load its CUDA libraries') from exc\n")
    _fake_packages(tmp_path, monkeypatch, gpu4pyscf, WORKING_CUPY)
    with pytest.raises(GpuUnavailable) as raised:
        device.start_gpu(THREE_GB)
    assert str(raised.value) == ("CUDARuntimeError: cudaErrorNoDevice: no CUDA-capable device "
                                 "is detected")


def test_an_error_that_is_not_a_cuda_error_propagates_unchanged_from_gpu_start(
    tmp_path, monkeypatch,
):
    _fake_packages(tmp_path, monkeypatch, "raise ValueError('a broken gpu4pyscf install')\n",
                   WORKING_CUPY)
    with pytest.raises(ValueError, match="^a broken gpu4pyscf install$"):
        device.start_gpu(THREE_GB)


def test_a_gpu_that_cuda_accepts_starts_with_the_job_held_to_its_share(tmp_path, monkeypatch):
    _fake_packages(tmp_path, monkeypatch, "", WORKING_CUPY)
    cap = device.start_gpu(THREE_GB)
    import cupy

    assert cap.share.budget_bytes == 3 * 2**30
    assert cupy.pool.limit == cap.share.pool_limit_bytes == 2 * 2**30
    assert cupy.allocators == [cupy.pool.malloc]
    # Free: the pool's limit less the 1 GiB it holds, not the card's 7 GiB.
    assert cupy.cuda.runtime.memGetInfo() == (1 * 2**30, cap.share.pool_limit_bytes)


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


class _Cap:
    """The cap start_gpu returns: 3 GB of an 8 GB card, of which the pool reached 2.5 GB."""

    def use(self) -> GpuMemoryUse:
        return GpuMemoryUse(card_bytes=8 * 2**30, budget_bytes=3 * 2**30,
                            pool_limit_bytes=2 * 2**30, source="target",
                            jobs_per_gpu=1, desktop=False, largest_pool_bytes=5 * 2**29)


def _refuse_gpu(request):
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

    monkeypatch.setattr(run, "start_gpu", lambda request: _Cap())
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
    monkeypatch.setattr(run, "start_gpu", lambda request: started.append(True))
    monkeypatch.setattr(run, "_execute", lambda *args: None)
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task="single-point", device="cpu")),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    run.run_bundle(directory)
    assert started == []


def test_a_gpu_job_records_its_share_of_the_gpu_memory_in_the_provenance(
    gpu_bundle_dir, monkeypatch,
):
    class OutOfMemoryError(MemoryError):
        pass

    def out_of_memory(*args):
        raise OutOfMemoryError("Out of memory allocating 536,609,280 bytes")

    monkeypatch.setattr(run, "start_gpu", lambda request: _Cap())
    monkeypatch.setattr(run, "_execute", out_of_memory)
    run.run_bundle(gpu_bundle_dir)
    result = read_result(gpu_bundle_dir / OUTPUT_DIR / RESULT_FILE)
    assert result.provenance.gpu_memory == _Cap().use()


def test_a_gpu_out_of_memory_failure_names_the_jobs_share_and_how_to_raise_it(
    gpu_bundle_dir, monkeypatch,
):
    class OutOfMemoryError(MemoryError):
        pass

    def out_of_memory(*args):
        raise OutOfMemoryError("Out of memory allocating 536,609,280 bytes")

    monkeypatch.setattr(run, "start_gpu", lambda request: _Cap())
    monkeypatch.setattr(run, "_execute", out_of_memory)
    run.run_bundle(gpu_bundle_dir)
    failure = read_result(gpu_bundle_dir / OUTPUT_DIR / RESULT_FILE).failure
    assert failure.reason == "gpu_out_of_memory"
    assert failure.message == ("The GPU ran out of memory. The job could use 3 GB of the "
                               "GPU's 8 GB.")
    assert failure.suggestions[0] == ("If the GPU has room, give each job more GPU memory with "
                                      "qcw targets set local --gpu-memory <GB>.")


def test_the_runner_reads_the_share_the_service_set_in_qcw_gpu_memory(monkeypatch):
    monkeypatch.setenv("QCW_GPU_MEMORY", "auto:2:desktop")
    assert gpu_memory.request_from_environment() == GpuMemoryRequest(jobs_per_gpu=2,
                                                                     desktop=True)


def test_a_runner_given_no_share_uses_the_default_for_a_gpu_without_a_desktop(monkeypatch):
    monkeypatch.delenv("QCW_GPU_MEMORY", raising=False)
    assert gpu_memory.request_from_environment() == GpuMemoryRequest()
