"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "1355acd93ef663b907a80eac94d851be93eae90c703542038195e618bf13202d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
