"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.4.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.2"
ENGINE_INPUTS_SHA256 = "80c231144efb5b6c2ab61916ac598bc6d70e9a5b04101a8149f250ae7e714b55"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
