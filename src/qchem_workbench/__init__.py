"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "b4c215ead5f96ec0a701c3be28836997f4ac36a845f1502dbbd530d6f499c328"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
