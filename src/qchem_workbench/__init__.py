"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "2ee7e5173a46d8bc82806fa26e05a6e3b536e615a09587f194895bf818def5ee"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
