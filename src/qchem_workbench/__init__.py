"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "e361dfd826f6de7ff05767e5cd5342c33ad0f7dca73f9c0106d0306c14435dcd"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
