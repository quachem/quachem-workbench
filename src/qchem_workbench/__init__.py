"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "fe08c27a9a7d411988715294a09ac02d382de6833f50d56d2563f22eea342182"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
