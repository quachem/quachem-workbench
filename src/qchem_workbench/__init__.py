"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "1e91c40238053bcd70f9e43a98e6ce29c7c5fb1a439679a1b52a84d7b81e8399"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
