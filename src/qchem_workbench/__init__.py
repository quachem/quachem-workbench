"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "ca549e6fc81ddceac23fdff8b0375990c25b736e06c9842a2a3394e682db3408"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
