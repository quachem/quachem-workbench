"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "7af10250694b63551789bdf68d6673a6a029151eaf91d568ba9e018358b9703c"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
