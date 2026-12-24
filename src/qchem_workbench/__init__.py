"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "37a7502c7cbb2a746866c20672765d1efee8d43afd6bf651c4950775399c61e6"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
