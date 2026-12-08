"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "0e6ec611acbe0e3d54d4f2ab8a9cb7fbf25b3f0fb0bf933c819f236c6f061612"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
