"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "77c657b9ada0aaeb5e884bdbc3a32efa0da6fd65e9d6cefa0d6348a598ddd42e"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
