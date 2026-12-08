"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "612e908b2379c18c435208f152c23e37bf6eba101754ec6ed8c45b972d34eda0"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
