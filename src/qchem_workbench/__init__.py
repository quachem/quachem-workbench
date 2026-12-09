"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "a5417b6ab3bf36934e725c6c1404904ace40303d7f42a55a50d7c94ce5929e26"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
