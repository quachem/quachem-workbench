"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "c3d2319c22277fab2e23c26bf9706814d71475764ca5274bbe465fa840732e72"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
