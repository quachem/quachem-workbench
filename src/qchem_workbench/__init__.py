"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.7.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.7.0"
ENGINE_INPUTS_SHA256 = "25ce68a2662111ced9668dc20e06e77a029d720308e6299b11ed6b6182e025e2"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
