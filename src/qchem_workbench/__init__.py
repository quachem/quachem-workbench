"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "acfd54b82c7f25ba5c08f00e3ed92ada32bb336b4fecdbce89e607e6d6de80aa"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
