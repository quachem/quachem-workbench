"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "86c3801118c2b3a1411369ef76322c27316ff162eee08399cbb76a9698059919"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
