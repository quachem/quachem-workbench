"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "918725b916f83598a6544ba40e8b10a557232c3ef5bc658c72bca472aa5df935"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
