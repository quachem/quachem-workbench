"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "6bc012ad636f988f5bae33ff442512456f024ce97cce4ec1ec64bdb5ef13209d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
