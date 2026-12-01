"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "8bbffe968c686934ff847df91080c4d105dbca33c4130d1686a7ab47218b7db6"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
