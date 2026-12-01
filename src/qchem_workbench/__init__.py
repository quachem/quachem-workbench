"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "23c228ebebe7a2c5db289db6534c6c2e3c1a7a2948086e6ccc6766c9f3f5f5f8"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
