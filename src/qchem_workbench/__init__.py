"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "4dcfff1a6656b25b86e8cb7155aa1651d8360bf4b038916a61464a3efd24d273"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
