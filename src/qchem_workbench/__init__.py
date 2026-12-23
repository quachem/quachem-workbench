"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "cdafa1afbd168caa01017c7471ceb02437efc2441824a76e6878a3144eb710d7"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
