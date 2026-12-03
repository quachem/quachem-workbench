"""The memory the engine plans for: PySCF's max_memory (docs/decisions.md, "Job memory").

PySCF plans its integral and grid batches, and chooses between in-memory and on-disk
algorithms, from max_memory, which is 4000 MB unless set (pyscf.lib.param.MAX_MEMORY). A job
given less than that by Slurm or a container is killed before PySCF scales back. The runner
sets max_memory to a fraction of the memory the job can actually use: the job's cgroup limit
when one is set (Slurm, Docker and Apptainer all set one), else the memory Slurm gave the job,
else the memory the computer has available.
"""

import math
import os
from collections.abc import Mapping
from functools import cache
from pathlib import Path

from ..core.result import EngineMemory

# Provisional: the share of the job's memory that PySCF plans for. The rest covers what PySCF
# does not count against max_memory (the Python interpreter and loaded libraries, NumPy
# temporaries, BLAS and Libxc buffers, and file pages that the cgroup charges to the job).
ENGINE_MEMORY_FRACTION = 0.75
# A cgroup v1 memory.limit_in_bytes at or above this is the kernel's "no limit" value.
CGROUP_V1_UNLIMITED = 2**60
MB = 1024 * 1024


def job_memory_limit(cgroup_bytes: int | None, slurm_mem_per_node_mb: int | None,
                     slurm_mem_per_cpu_mb: int | None, slurm_cpus: int | None,
                     system_available_bytes: int | None) -> tuple[int, str] | None:
    """The memory the job can use, in MB, and where that figure comes from: "cgroup",
    "slurm" or "system". None when nothing is known."""
    if cgroup_bytes is not None:
        return cgroup_bytes // MB, "cgroup"
    if slurm_mem_per_node_mb is not None:
        return slurm_mem_per_node_mb, "slurm"
    if slurm_mem_per_cpu_mb is not None and slurm_cpus is not None:
        return slurm_mem_per_cpu_mb * slurm_cpus, "slurm"
    if system_available_bytes is not None:
        return system_available_bytes // MB, "system"
    return None


def engine_memory(limit: tuple[int, str] | None) -> EngineMemory | None:
    """PySCF's max_memory for a job that can use `limit` (job_memory_limit), at least 1 MB."""
    if limit is None:
        return None
    limit_mb, source = limit
    return EngineMemory(max_memory_mb=max(1, math.floor(limit_mb * ENGINE_MEMORY_FRACTION)),
                        limit_mb=limit_mb, source=source)


def _read_int(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="ascii").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None  # cgroup v2 writes "max" for no limit


def _cgroup_paths(proc_cgroup: str) -> tuple[str | None, str | None]:
    """The process's cgroup v2 path and cgroup v1 memory controller path, from
    /proc/self/cgroup (cgroups(7): "hierarchy-ID:controller-list:cgroup-path")."""
    v2 = v1 = None
    for line in proc_cgroup.splitlines():
        parts = line.split(":", 2)
        if len(parts) != 3:
            continue
        if parts[0] == "0" and parts[1] == "":
            v2 = parts[2]
        elif "memory" in parts[1].split(","):
            v1 = parts[2]
    return v2, v1


def _smallest_limit(root: Path, path: str, name: str, unlimited: int | None) -> int | None:
    """The smallest limit in file `name` from the process's cgroup up to `root`. When the
    cgroup's folder is not there (a cgroup namespace shows the process its own cgroup as
    the root), the root's file is read."""
    folder = root / path.lstrip("/")
    if not folder.is_dir():
        folder = root
    smallest = None
    while True:
        value = _read_int(folder / name)
        if value is not None and (unlimited is None or value < unlimited):
            smallest = value if smallest is None else min(smallest, value)
        if folder == root or root not in folder.parents:
            return smallest
        folder = folder.parent


def cgroup_limit_bytes(proc_cgroup: Path = Path("/proc/self/cgroup"),
                       root: Path = Path("/sys/fs/cgroup")) -> int | None:
    """The memory limit of the process's cgroup (v2 memory.max, else v1
    memory.limit_in_bytes), or None when there is none."""
    try:
        v2, v1 = _cgroup_paths(proc_cgroup.read_text(encoding="ascii"))
    except OSError:
        return None
    if v2 is not None and (root / "cgroup.controllers").exists():
        return _smallest_limit(root, v2, "memory.max", None)
    if v1 is not None:
        return _smallest_limit(root / "memory", v1, "memory.limit_in_bytes",
                               CGROUP_V1_UNLIMITED)
    return None


def _env_int(env: Mapping[str, str], name: str) -> int | None:
    value = env.get(name, "").strip()
    return int(value) if value.isdigit() else None


def available_bytes(meminfo: Path = Path("/proc/meminfo")) -> int | None:
    """MemAvailable from /proc/meminfo (proc(5)), in bytes."""
    try:
        lines = meminfo.read_text(encoding="ascii").splitlines()
    except OSError:
        return None
    for line in lines:
        name, _, rest = line.partition(":")
        if name == "MemAvailable" and rest.split() and rest.split()[0].isdigit():
            return int(rest.split()[0]) * 1024
    return None


@cache
def job_engine_memory() -> EngineMemory | None:
    """PySCF's max_memory for this process, read once. Slurm's SLURM_MEM_PER_NODE and
    SLURM_MEM_PER_CPU are in MB (sbatch(1), OUTPUT ENVIRONMENT VARIABLES)."""
    env = os.environ
    cpus = _env_int(env, "SLURM_CPUS_ON_NODE") or _env_int(env, "SLURM_CPUS_PER_TASK")
    return engine_memory(job_memory_limit(
        cgroup_limit_bytes(), _env_int(env, "SLURM_MEM_PER_NODE"),
        _env_int(env, "SLURM_MEM_PER_CPU"), cpus, available_bytes()))
