"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "b20c0f066b578ef224092edf64aeeb6550e72171a3901f7dfc163f9cc4914549"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
