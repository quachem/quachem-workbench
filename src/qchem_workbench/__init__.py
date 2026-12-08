"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "d7a9d26cabd1a28dc9f0aaa25136ee9415d2d7acac28450131cbc67c1d7ad1c3"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
