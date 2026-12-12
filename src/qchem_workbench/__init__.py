"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.7.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.7.0"
ENGINE_INPUTS_SHA256 = "1ecda457ee55ca75dc5ae6fbcafcdefb9215b75118c0b56a65e574cec7acd0b3"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
