"""The GPU, the launch mode and the Libxc patch record, as one JSON document, for use inside the
engine image: `python -m qchem_workbench.runner engine-info`. The image installs the runner's
packages only, so the command line (`qcw engine info`, which starts the container from the host)
does not run there; this command gives the same fields without it."""

import json

from ..core.gpu import gpu_is_usable, launch_mode, no_gpu_reason
from .device import probe_gpu_detailed

GPU_FIELDS = ("name", "compute_capability", "total_memory_bytes", "driver_version",
              "runtime_version", "concurrent_managed_access")


def engine_info(probe=None) -> dict:
    """The fields of `qcw engine info --json` under "gpu", from the probe (run when not given)."""
    probe = probe if probe is not None else probe_gpu_detailed()
    gpu = probe.gpu
    usable = gpu_is_usable(gpu)
    return {
        "schema": "qcw.engine-runner-info.v1",
        "gpu": {
            "found": gpu is not None,
            **{k: getattr(gpu, k) if gpu else None for k in GPU_FIELDS},
            "usable": usable,
            "reason": None if usable else no_gpu_reason(gpu, probe.reason),
            "launch_mode": launch_mode(gpu, probe.patches) if usable else None,
            "engine_patches": [p.model_dump() for p in probe.patches],
            "engine_patch_error": probe.patch_error,
        },
    }


def main() -> int:
    print(json.dumps(engine_info()))
    return 0
