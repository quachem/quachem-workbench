"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "3b8bb6fc4c9ad72561bf5b694439375a9deff1cda7236ca26356850696223621"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
