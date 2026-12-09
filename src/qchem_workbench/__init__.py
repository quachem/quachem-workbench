"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "7e6c95dd1209fdb3bbd73295901ef464989cabedf080f843efc20e0abf9355e5"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
