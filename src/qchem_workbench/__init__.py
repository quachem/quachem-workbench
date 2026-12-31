"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.11.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.11.0"
ENGINE_INPUTS_SHA256 = "9d3318aa39aa2579d5009b513a72be7bd5ff109d22ab9ce519f79aa6792c83fa"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
