"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "c55558efe3f0a4bb9138da4d0079da81bd0f0c3a4376dab6e006a679322ec8bc"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
