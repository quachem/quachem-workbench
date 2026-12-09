"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "db7c58d9d932e0c2dd0b551e11d52f03d141fb5279573643b03c201f5a148925"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
