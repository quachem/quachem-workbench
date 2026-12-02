"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.3.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "509f751939772d3182811b2a2ff5e05d89b02b11e530cb18a30c47a7a88048a5"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
