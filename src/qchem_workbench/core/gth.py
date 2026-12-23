"""The GTH pseudopotentials and basis sets of the periodic calculations, and the elements each
covers (core/gth_coverage.json, written by scripts/gth_coverage.py from PySCF's data files)."""

import json
from functools import cache
from pathlib import Path

COVERAGE_FILE = Path(__file__).with_name("gth_coverage.json")

# The names the interface prints. The order is the order of the New job form.
BASIS_DISPLAY: dict[str, str] = {
    "gth-dzvp-molopt-sr": "DZVP-MOLOPT-SR-GTH", "gth-szv-molopt-sr": "SZV-MOLOPT-SR-GTH",
    "gth-tzv2p-molopt": "TZV2P-MOLOPT-GTH", "gth-cc-dzvp": "GTH-cc-pVDZ",
    "gth-cc-tzvp": "GTH-cc-pVTZ", "gth-dzvp": "DZVP-GTH", "gth-tzvp": "TZVP-GTH",
    "gth-tzv2p": "TZV2P-GTH", "gth-szv": "SZV-GTH",
}


@cache
def _coverage() -> dict:
    return json.loads(COVERAGE_FILE.read_text(encoding="utf-8"))


def valence_charges() -> dict[str, int]:
    """Each element of the gth-pbe pseudopotentials with the valence charge PySCF uses."""
    return _coverage()["valence_charge"]


def basis_elements(basis: str) -> frozenset[str]:
    """The elements a GTH basis set covers for the same valence charge as gth-pbe."""
    return frozenset(_coverage()["basis"][basis])


def supported_elements() -> frozenset[str]:
    """The elements with a pseudopotential and at least one basis set."""
    return frozenset().union(*(basis_elements(b) for b in BASIS_DISPLAY))
