"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "184220f739e6e42d2eec8fb1895a496ef33ddde795e61e78f1b70b52700ecc94"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
