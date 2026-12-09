"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "88eb1d96bf688cdd891063195284fd1f8058841b9bf9a842cfc1185202cffd87"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
