"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.10.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "8dafa53e04e4514464cbe3085e200d7a98882a124d56ae50f1f19c1377a3fa2c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
