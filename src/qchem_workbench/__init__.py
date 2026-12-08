"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "cd8cde3070d80ba02ffb5b97eb8812aa9cf8d56a2cf5982a4a4c1c9707925b71"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
