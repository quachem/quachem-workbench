"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "eca93d3b74aed14743b6c0ec612c8175e876d44c22f6f03b360cc4208553ac67"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
