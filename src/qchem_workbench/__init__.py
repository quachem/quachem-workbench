"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.12.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.13.0"
ENGINE_INPUTS_SHA256 = "4e3a4c800b4e77e6c55148246e739959bee7216eef8c754224299d9b3df1b572"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
