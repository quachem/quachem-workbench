"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.3.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "0cd47240d132c6cab719e2c88579d0b13585a38fca87b85bcbe81632c051d4d3"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
