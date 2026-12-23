"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "ac12a8414c959295a8d99520d9a40e4f8daee963e25f8dfe3a6dc9f843ae90f4"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
