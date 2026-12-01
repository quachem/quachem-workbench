"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "7b98683ed64e45ffce571ce7da6a38184726011df515a2b04998d989688c5805"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
