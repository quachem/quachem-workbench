"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "b1e97c53f598b2c01cba2d78bbfe83c7ae8f31d1c0389f002b8ebd8be05dff59"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
