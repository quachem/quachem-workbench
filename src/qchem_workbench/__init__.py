"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.3"
ENGINE_INPUTS_SHA256 = "aaf7051348be8125a1d15fdb3a6ac9ae7b02c3d855de77761521b32ec5463f35"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
