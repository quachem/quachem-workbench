"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.3"
ENGINE_INPUTS_SHA256 = "1a353269d6da8260ebfb23c9f4c8d1b4c56d71f5cfbfe8ffc48174be63ad50aa"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
