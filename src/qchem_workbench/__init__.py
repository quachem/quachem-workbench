"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "0ee0abb71cf071e9a62e06aeadee81c6e93c293c29dc2c54c3d7c366bd8ec75b"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
