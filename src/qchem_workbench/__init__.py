"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.8.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.9.0"
ENGINE_INPUTS_SHA256 = "3d91dd73c61447ba44c717b625416df41028fe43a003cd33faa81a642c4d3818"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
