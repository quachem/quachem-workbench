"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.6.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.6.0"
ENGINE_INPUTS_SHA256 = "1cc3e766af732beb6a218a5a8239ee8d2b45e9485d09d86baf4adcdc86ca2eb5"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
