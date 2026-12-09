"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "58a263b4dee3e43bc4369b762757f75e832bb5eae2d0101d90fb2523122da43c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
