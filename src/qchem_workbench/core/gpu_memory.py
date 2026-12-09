"""Each GPU job's share of its GPU's memory (docs/decisions.md, "GPU memory per job").

GPU4PySCF 1.9.2 sets CuPy's memory pool limit to 90% of the card when it is imported
(gpu4pyscf/__config__.py, set_limit(fraction=0.9)) and sizes its batches from the device's free
memory (gpu4pyscf/lib/cupy_helper.py, get_avail_mem), so one job fills most of the card and
CUPY_GPU_MEMORY_LIMIT has no effect. The service tells the runner what share the job has, in the
QCW_GPU_MEMORY variable, and the runner caps the pool and GPU4PySCF's view of free memory at it
(runner/gpu_memory.py). This module holds the parts that need no GPU: the variable's form and
the arithmetic of the default.
"""

import math
import re
from dataclasses import dataclass

GIB = 1024**3
MIB = 1024**2

# The variable the executors set in the engine container. Its value is a plain word (no
# quoting is needed in a remote job script): "<per-job GB or auto>:<jobs per GPU>:<desktop or
# none>", for example "auto:1:desktop" or "3.5:1:none".
GPU_MEMORY_VAR = "QCW_GPU_MEMORY"
_VALUE = re.compile(r"^(auto|[0-9]{1,4}(?:\.[0-9]{1,3})?):([0-9]{1,2}):(desktop|none)$")

# Provisional: a local target's GPU usually also drives the researcher's screen, so a job there
# leaves the larger of 2 GiB and a quarter of the card for the desktop. On 2026-12-09 one job on
# an 8 GB RTX 3070 used 7.4 GB and the desktop froze.
DESKTOP_RESERVE_BYTES = 2 * GIB
DESKTOP_RESERVE_FRACTION = 0.25
# A target with no desktop keeps GPU4PySCF's own share of the card, 90% (gpu4pyscf/__config__.py).
CARD_FRACTION = 0.9
# Provisional: the GPU memory a job uses outside CuPy's pool (the CUDA context, cuBLAS and
# cuSOLVER handles and their workspaces), taken from the job's share before the pool's limit.
# Measured on an RTX 3070 on 2026-12-09 (docs/evidence/2026-12-09-gpu-memory-cap).
OUTSIDE_POOL_BYTES = 1024 * MIB
# The smallest pool the runner gives a job, so that a share smaller than the overhead still
# leaves the job something to run with.
MIN_POOL_BYTES = 256 * MIB


# The range of a target's fixed share, in GB.
MIN_LIMIT_GB, MAX_LIMIT_GB = 0.25, 1024


@dataclass(frozen=True)
class GpuMemoryRequest:
    """What the target asks of a GPU job's memory: a fixed share in GB, or None for the
    default; how many jobs share the GPU; and whether the GPU also drives a desktop."""

    limit_gb: float | None = None
    jobs_per_gpu: int = 1
    desktop: bool = False

    def __post_init__(self) -> None:
        if self.limit_gb is not None and not MIN_LIMIT_GB <= self.limit_gb <= MAX_LIMIT_GB:
            raise ValueError(f"a GPU memory limit of {self.limit_gb} GB is out of range")
        if not 1 <= self.jobs_per_gpu <= 99:
            raise ValueError(f"{self.jobs_per_gpu} jobs per GPU is out of range")

    def encode(self) -> str:
        limit = ("auto" if self.limit_gb is None
                 else f"{self.limit_gb:.3f}".rstrip("0").rstrip("."))
        return f"{limit}:{self.jobs_per_gpu}:{'desktop' if self.desktop else 'none'}"

    @classmethod
    def decode(cls, value: str) -> "GpuMemoryRequest":
        match = _VALUE.fullmatch(value.strip())
        if match is None:
            raise ValueError(f"{GPU_MEMORY_VAR}={value!r} is not of the form "
                             "<GB or auto>:<jobs per GPU>:<desktop or none>")
        limit, jobs, desktop = match.groups()
        return cls(limit_gb=None if limit == "auto" else float(limit), jobs_per_gpu=int(jobs),
                   desktop=desktop == "desktop")


@dataclass(frozen=True)
class GpuMemoryShare:
    """A job's share of the card: the whole budget, and the CuPy pool limit inside it."""

    budget_bytes: int
    pool_limit_bytes: int
    source: str  # "target": the target's setting; "automatic": the default


def job_share(card_bytes: int, request: GpuMemoryRequest) -> GpuMemoryShare:
    """The job's share of a card with `card_bytes` of memory. A target's fixed share is used as
    given, up to the card's size. The default is the card less the desktop's reserve (a local
    target) or 90% of the card (any other), divided among the jobs that share the GPU. The pool
    gets the share less OUTSIDE_POOL_BYTES, and at least MIN_POOL_BYTES."""
    if request.limit_gb is not None:
        budget = min(card_bytes, math.floor(request.limit_gb * GIB))
        source = "target"
    else:
        if request.desktop:
            usable = card_bytes - max(DESKTOP_RESERVE_BYTES,
                                      math.ceil(card_bytes * DESKTOP_RESERVE_FRACTION))
        else:
            usable = math.floor(card_bytes * CARD_FRACTION)
        budget = max(0, usable) // request.jobs_per_gpu
        source = "automatic"
    return GpuMemoryShare(budget_bytes=budget,
                          pool_limit_bytes=max(MIN_POOL_BYTES, budget - OUTSIDE_POOL_BYTES),
                          source=source)
