"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "ccfc4c359513e0676b817580b6525ae18617a612e5e20849ef832440ebb27472"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
