"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "4c561fdba9c720b1abed585f535694fc1f03f5c5a5c6dd4fd53f51a5e136c41c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
