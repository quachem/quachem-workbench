"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "f74c5b6c6dfcf8ad84e559bfd771ec0d205cc6b5a8fb6eeadb21c73f58dada1a"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
