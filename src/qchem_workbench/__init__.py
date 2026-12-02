"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.3.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "d78e1f351e20be6a8cba89910b59de133ca1f80395699217750d8201b3ae72df"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
