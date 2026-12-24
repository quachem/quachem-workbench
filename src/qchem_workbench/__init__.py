"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "807cc3954cb6cac60d69db824ddf3c5d221524dd6ca9ee3fc1e8b9da8eb22673"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
