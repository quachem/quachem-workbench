"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "fa0efe0ceade60d4a2aed0bda8ed286668004fc1b3450fbc54956b646aca7c35"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
