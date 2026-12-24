"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "61e082612f44eb8a112cf12390f988fafbe9bd226b2dd94a20d19a19dcf17522"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
