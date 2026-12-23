"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "57973d1cfa9c67a66d3258b2e7bdb4e79517989a9bc2d3a36b43160343d0d0bf"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
