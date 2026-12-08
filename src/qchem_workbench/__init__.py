"""qchem-workbench: an open quantum-chemistry workbench (working name)."""

__version__ = "0.5.0"

# The engine image's own version: it changes only when the engine's build inputs change, which
# ENGINE_INPUTS_SHA256 records and tests/invariants/test_engine_version.py checks.
ENGINE_VERSION = "0.5.0"
ENGINE_INPUTS_SHA256 = "76a127600e78751e94b2d5191a2517c710a5c8a2e214f248924af34dd00eeccd"
DEFAULT_IMAGE = f"qcw-engine:{ENGINE_VERSION}"
