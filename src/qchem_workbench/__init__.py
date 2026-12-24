"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "ee0427085b1e1b46c4e2c02f26b7ec03dbb6dccedcfd5f456e7d153ebb4da79c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
