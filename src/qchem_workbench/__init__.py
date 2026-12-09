"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "bbc8a815ebd32ec994c48dbe8ceec7b4759c55c1a60c9fe42887b18aaec66216"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
