"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "77a71505bdc5cff73ebc4d27b08d37c16ac004bc09e5a5f0d8c02183f034dfd0"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
