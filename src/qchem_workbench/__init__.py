"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "ff0ef1dc0f9baf2c80f8ac9e5b9a50709261975cc9123d34bdcf10c4a48efd7d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
