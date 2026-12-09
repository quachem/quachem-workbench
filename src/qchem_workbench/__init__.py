"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "202f43bb89da66b6d51aa70600e39c0efb3f12028fdc1ceea6bdf60f9f4b24a8"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
