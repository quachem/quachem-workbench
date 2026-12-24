"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "1b67c3933a54ca05c0a1f72a0c86b76f77dd7e8ee34d779376d079c6c1335ab5"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
