"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "575399ffde8d3967b2c7cc3ed0f88392100f6623d50d240ff8412e6fb444c2e4"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
