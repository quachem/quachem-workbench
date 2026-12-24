"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "bcaf3fca04dc46052f4f759538483a2bc2eadf5438bada5d3f67bfba68387628"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
