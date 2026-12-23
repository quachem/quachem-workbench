"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "05f8962b34234379fb26f905a81e1d50a85b6051e8fc383af2aa1a45f67d312e"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
