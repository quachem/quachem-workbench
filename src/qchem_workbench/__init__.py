"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "99cd1ee5d17b30945f220b1857043a989737831181b07960497e158d33b88c72"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
