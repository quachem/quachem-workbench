"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "262d4e7e8e2baf9248d5ea2feffc4d4ac2a9eac549502db2fb3a0f0b0161a0b8"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
