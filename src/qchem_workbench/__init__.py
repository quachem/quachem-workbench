"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "7b99b610fa025f993082c177085f6e0385e30612cd6b284a9b2a52099a0e1e50"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
