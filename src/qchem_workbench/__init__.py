"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "68e991cf84b4759b755212c1ef5d4740f0c5f2703dafab15162543cf31461f58"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
