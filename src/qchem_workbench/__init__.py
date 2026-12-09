"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "df38b61e76eb35a65b65a0b933fe50959b7712383e95d0db27106329550cdc2c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
