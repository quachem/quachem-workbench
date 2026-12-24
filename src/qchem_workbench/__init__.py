"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "a45faf6eb0bfaf006f782df88597be585b92ad24a020368946c297829f0b7175"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
