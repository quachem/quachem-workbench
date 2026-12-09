"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "57f4fd1f15b610df7e583707f45d85ef72a248150cda4b3b0e55af514534197d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
