"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "112e9d4e933b7ffc2ae0c490d9ca0ee4b348818ebdd141da628c020f0b861822"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
