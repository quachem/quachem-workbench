"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "748f5f4b3c3a8512b268537e3db0779c314ed04e31d6da5aed43c1152b3aa8b4"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
