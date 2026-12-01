"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "f6a6ac1532b315dbf71131f378fb9ec4fbf62f5fecec6b17736380df6ca8fe8c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
