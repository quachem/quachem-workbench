"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "6ea20dceb4eef6547a74ac3deec7072216011367923359fbb41d6a824393cfaf"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
