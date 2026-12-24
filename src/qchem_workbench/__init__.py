"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.9.2"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.10.0"
ENGINE_INPUTS_SHA256 = "f3afb8a9c5a6f358f2b0b5b89a3516187c70231293e10674c8435824ae1ee76e"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
