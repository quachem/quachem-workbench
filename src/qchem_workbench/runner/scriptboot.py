"""Run a researcher's script as `python <script>` would, after the runner's runtime patches
(runner/runtime_patches.py), so a script computes with the same fixed PySCF as a preset job:
`python -m qchem_workbench.runner.scriptboot <script> [args]`. The script runs as __main__, with
sys.argv and sys.path[0] as a direct run sets them."""

import runpy
import sys
from pathlib import Path


def main() -> None:
    script = sys.argv[1]
    try:
        from .runtime_patches import apply_runtime_patches, pending_patches

        if pending_patches():
            apply_runtime_patches()
    except ImportError:
        pass  # without PySCF there is nothing to patch
    sys.argv = sys.argv[1:]
    sys.path[0] = str(Path(script).resolve().parent)
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
