"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "6064b9278ef4baa073382ca03a088419a4bacceee76f548f278a856a5248683a"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
