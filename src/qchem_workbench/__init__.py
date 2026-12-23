"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "88d7ac363c9df0deed898d9458ac9e56a5a0d28bae5dc771808e7c5864426bec"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
