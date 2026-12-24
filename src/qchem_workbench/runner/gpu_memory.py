"""Hold a GPU job to its share of the GPU's memory (docs/decisions.md, "GPU memory per job").

GPU4PySCF 1.9.2 limits CuPy's memory pool to 90% of the card when it is imported
(gpu4pyscf/__config__.py), and its __init__.py installs an allocator that sends every request
above 100 MB straight to cudaMalloc, outside the pool and its limit
(lib/cupy_helper.py, set_conditional_mempool_malloc). It plans its batches from
cupy.cuda.runtime.memGetInfo(): directly, or through get_avail_mem() (the device's free memory
plus the pool's free blocks) and its logger's print_mem_info().

After the import, apply_gpu_memory() makes the pool allocate everything again, sets the pool's
limit to the job's share, and replaces memGetInfo in the cupy.cuda.runtime module with one that
reports no more free memory than the pool may still grow by. Every caller in GPU4PySCF looks the
function up there when it calls it, so the batches fit the share. When a request would pass the
limit, CuPy frees the pool's cached blocks and tries again before it raises OutOfMemoryError.
CuPy's own compiled code calls the CUDA function directly and is not affected.

GPU4PySCF's TDDFT-ris (gpu4pyscf/tdscf/ris.py) reads cupy.cuda.Device().mem_info instead; the
workbench does not run it.
"""

import os
import threading
from collections.abc import Callable, Mapping

from ..core.gpu_memory import GPU_MEMORY_VAR, GpuMemoryRequest, job_share
from ..core.result import GpuMemoryUse

# How often the runner reads the pool's size for largest_pool_bytes, in seconds.
SAMPLE_SECONDS = 0.25


def request_from_environment(env: Mapping[str, str] = os.environ) -> GpuMemoryRequest:
    """The share the service asked for in QCW_GPU_MEMORY, or the default when it is not set (a
    job run by an older service or by hand). A malformed value raises ValueError."""
    value = env.get(GPU_MEMORY_VAR)
    return GpuMemoryRequest() if value is None else GpuMemoryRequest.decode(value)


def capped_mem_get_info(real: Callable[[], tuple[int, int]], pool, pool_limit: int,
                        seen: Callable[[int], None] = lambda _: None,
                        ) -> Callable[[], tuple[int, int]]:
    """A memGetInfo that reports as free no more than the pool may still grow by, and the
    pool's limit as the total. `seen` gets the pool's size at each call."""

    def mem_get_info() -> tuple[int, int]:
        free, total = real()
        held = pool.total_bytes()
        seen(held)
        return min(free, max(0, pool_limit - held)), min(total, pool_limit)

    mem_get_info.__wrapped__ = real
    return mem_get_info


class GpuMemoryCap:
    """The cap applied to this process, and the largest pool size seen while it held."""

    def __init__(self, card_bytes: int, request: GpuMemoryRequest, pool) -> None:
        self.request = request
        self.card_bytes = card_bytes
        self.share = job_share(card_bytes, request)
        self.pool = pool
        self._largest = pool.total_bytes()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._sample, name="qcw-gpu-memory",
                                        daemon=True)

    def seen(self, held: int) -> None:
        with self._lock:
            self._largest = max(self._largest, held)

    def _sample(self) -> None:
        while not self._stop.wait(SAMPLE_SECONDS):
            self.seen(self.pool.total_bytes())

    def start(self) -> None:
        self._thread.start()

    def use(self) -> GpuMemoryUse:
        """The record for the result; it reads the pool once more first."""
        self.seen(self.pool.total_bytes())
        with self._lock:
            largest = self._largest
        return GpuMemoryUse(card_bytes=self.card_bytes, budget_bytes=self.share.budget_bytes,
                            pool_limit_bytes=self.share.pool_limit_bytes,
                            source=self.share.source, jobs_per_gpu=self.request.jobs_per_gpu,
                            desktop=self.request.desktop, largest_pool_bytes=largest)


_applied: GpuMemoryCap | None = None


def apply_gpu_memory(request: GpuMemoryRequest) -> GpuMemoryCap:
    """Import GPU4PySCF (which sets its own pool limit), then cap the pool and memGetInfo at the
    job's share of the current device. A second call returns the cap already applied."""
    global _applied
    if _applied is not None:
        return _applied
    import cupy
    import gpu4pyscf  # noqa: F401  # gpu4pyscf/__config__.py sets the pool limit on import

    runtime = cupy.cuda.runtime
    card = int(runtime.getDeviceProperties(runtime.getDevice())["totalGlobalMem"])
    pool = cupy.get_default_memory_pool()
    cap = GpuMemoryCap(card, request, pool)
    cupy.cuda.set_allocator(pool.malloc)
    pool.set_limit(size=cap.share.pool_limit_bytes)
    runtime.memGetInfo = capped_mem_get_info(runtime.memGetInfo, pool,
                                             cap.share.pool_limit_bytes, cap.seen)
    cap.start()
    _applied = cap
    return cap


def applied_gpu_memory() -> GpuMemoryCap | None:
    return _applied


def describe(use: GpuMemoryUse) -> str:
    """One line for the engine log."""
    gb = 1024**3
    where = "the target's setting" if use.source == "target" else (
        "the default, leaving room for the desktop" if use.desktop else "the default")
    shared = f", {use.jobs_per_gpu} jobs per GPU" if use.jobs_per_gpu > 1 else ""
    return (f"GPU memory share {use.budget_bytes / gb:.2f} GB of {use.card_bytes / gb:.2f} GB "
            f"({where}{shared}); CuPy pool limit {use.pool_limit_bytes / gb:.2f} GB")
