"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "b3e05eb31c534357248fc251fdf6832813b09147579a9c6082bc2d8acc5675e1"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
