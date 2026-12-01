"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "669af2c2e75be17b47e0f78a170fc2683ceb5aa81098bf138b6b1faf743e6e24"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
