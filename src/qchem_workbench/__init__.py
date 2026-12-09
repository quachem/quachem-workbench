"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "af9dba555ede17763f0444e1a416778336ff003605610bcf329b43cdb1a7e4f5"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
