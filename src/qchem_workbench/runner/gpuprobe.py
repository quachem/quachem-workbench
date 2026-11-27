"""Print the first GPU's properties, and the image's engine patch record, as one JSON line.

The runner calls this in a child process, because CUDA reads CUDA_LAUNCH_BLOCKING when it
creates a context: the parent must decide the launch mode before it imports CuPy itself.
"""

import json

from qchem_workbench.runner.patches import installed_patches


def _patches() -> dict:
    """The record's patches, or why it could not be read, without hiding the GPU."""
    try:
        return {"engine_patches": [p.model_dump() for p in installed_patches()]}
    except ValueError as exc:
        return {"engine_patches": [], "engine_patch_error": str(exc)}


def main() -> None:
    try:
        import cupy as cp

        if cp.cuda.runtime.getDeviceCount() == 0:
            print(json.dumps({"available": False, "reason": "no CUDA devices"}))
            return
        p = cp.cuda.runtime.getDeviceProperties(0)
        name = p["name"].decode() if isinstance(p["name"], bytes) else str(p["name"])
        print(json.dumps({
            "available": True,
            "name": name,
            "compute_capability": f"{p['major']}.{p['minor']}",
            "total_memory_bytes": int(p["totalGlobalMem"]),
            "concurrent_managed_access": bool(p["concurrentManagedAccess"]),
            "driver_version": int(cp.cuda.runtime.driverGetVersion()),
            "runtime_version": int(cp.cuda.runtime.runtimeGetVersion()),
            **_patches(),
        }))
    except Exception as exc:  # no driver, no device, or CuPy missing
        print(json.dumps({"available": False, "reason": f"{type(exc).__name__}: {exc}"}))


if __name__ == "__main__":
    main()
