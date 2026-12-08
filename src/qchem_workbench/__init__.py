"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "712f190a0e0b52673cff59016ff3682ca71369fa60ab85cbf23558259ed3fe04"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
