"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "412d6ec681a465bac76b3eb2ce771221d44f49428171489518169ee4c9f59901"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
