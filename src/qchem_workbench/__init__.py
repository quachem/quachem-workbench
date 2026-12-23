"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "23759b945819710392625a5f17b6b539f027ca29149f01456101e94a2e252b61"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
