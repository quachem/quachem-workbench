"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.10.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.1"
ENGINE_INPUTS_SHA256 = "d5672afcbd342e0788a8b39e572df99a2b20e6ecd1e53a7156c1a47598c4a51d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
