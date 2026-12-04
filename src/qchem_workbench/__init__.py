"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "4d4ccb629ee53bc968e041f5f80a01ff6eb033b8e46fda29f0d8efe86d6be562"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
