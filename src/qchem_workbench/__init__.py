"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "28a59914984539ad0ebfb63ed65ac92f7a58e17b31d4267e8bd8c07c2470d6fc"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
