"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "a3752a225fb66a432ab35b7ec13580e61c64b8032e43a37ff35af5e6cf4f4bf5"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
