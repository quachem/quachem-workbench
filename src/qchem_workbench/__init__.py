"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "ea929960323e50716d0c04b3e9f2824c62b9511295faccf260a50f5da7f17103"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
