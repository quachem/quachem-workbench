"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "8da3451b05ba67368d16e7fc7212716d4b1524462480c7c75a8829f1b12e626a"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
