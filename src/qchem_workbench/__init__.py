"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.2.0"
ENGINE_INPUTS_SHA256 = "5fdba591f033e05d9b20a58a30f405ffb6ec93a07adc94f11eaaf5bfe294c54e"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
