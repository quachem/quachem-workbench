"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "00add2830db8816911f5c3eb7ab8c94ed68968abdb35ff9b1533061487660917"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
