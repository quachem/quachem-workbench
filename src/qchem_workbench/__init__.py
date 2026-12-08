"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "8d1cb1585b4093207c9ee72cdb6d8ce88900bacdcbdc4a3bc9b39090706a6d05"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
