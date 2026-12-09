"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "419502e61d0a0e2ba6c6368beaa8739eeb697ac28cea9e429e700d9c69b8b615"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
