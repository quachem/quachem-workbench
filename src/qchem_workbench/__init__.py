"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "1d49f902ae8d435d2afb5715dabd1d8ae91785276d35bb0b81b275b405c47268"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
