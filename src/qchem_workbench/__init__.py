"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.3.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.4.0"
ENGINE_INPUTS_SHA256 = "647d5320144d48a192c25914c56596939fae0baad42c28a161eb4ffa661f1f8e"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
