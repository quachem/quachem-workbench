"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.3.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "1aba491b9e09315cea4d00621534b80efc696f0d3cc2cf398699ea7f575bfff9"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
