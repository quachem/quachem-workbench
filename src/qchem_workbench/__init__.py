"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "18117674245c15089373624eb7faaaa0ecb130ef00eca1f985dbf2ce2777b7bd"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
