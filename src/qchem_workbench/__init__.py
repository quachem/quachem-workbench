"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "a42c02117478456cf35e96e5a05e1df511702e892639c5f54327dd951683065d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
