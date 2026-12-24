"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "9cf11d02ec9e063761b13f89907fee0659281853f516b186cf18d52c0ea258f2"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
