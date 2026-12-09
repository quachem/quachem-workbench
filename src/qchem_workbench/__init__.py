"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "48f602c3013e34bf64eb7fd98d36f23251bfb46f256217a001605c430db706bb"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
