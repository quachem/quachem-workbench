"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "e43007674e7509b3ea25cad8b2bb1e9a552a833ee36415faa6739c5a92049ffd"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
