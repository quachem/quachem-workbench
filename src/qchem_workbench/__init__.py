"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "8c90cf6dfbb483c0f66a6f545386912e863b5f97482a75f654db888540f65b59"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
