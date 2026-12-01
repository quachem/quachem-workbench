"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "8cf6ee0a642354a519000de34555792c8179fad3693648f924170b43f59a3055"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
