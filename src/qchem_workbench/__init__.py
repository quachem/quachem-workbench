"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.7.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.7.0"
ENGINE_INPUTS_SHA256 = "7f4e9399d33f26df9e4fdb60525642a7edf9392e2b9e2659d554c96c7d889e3b"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
