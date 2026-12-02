"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.2.1"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.3.0"
ENGINE_INPUTS_SHA256 = "e9513469be686c62353473f42f707291475465d9729560dc31ad46bc1ea2d07d"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
