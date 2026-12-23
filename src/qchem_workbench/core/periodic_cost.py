"""The size of a periodic job before it runs: its plane-wave mesh, the element that sets it, and the
memory the job needs on the CPU.

PySCF chooses the plane-wave cutoff from the tightest primitive of the basis set, so that nuclear
attraction integrals keep `precision` (estimate_ke_cutoff in pyscf/pbc/gto/cell.py, Apache-2.0,
whose formula is written out here). One element with a tight primitive, such as magnesium with its
semicore pseudopotential, therefore sets the mesh of the whole cell. core/gth_shells.json holds the
primitives (scripts/gth_shells.py), so nothing here needs an engine.
"""

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np

from .crystal import PeriodicStructure
from .units import BOHR_IN_ANGSTROM

SHELLS_FILE = Path(__file__).with_name("gth_shells.json")
CELL_PRECISION = 1e-8


@cache
def _shells() -> dict:
    return json.loads(SHELLS_FILE.read_text(encoding="utf-8"))["basis"]


def shell_cutoff(angular: int, exponent: float, coefficient: float, precision: float) -> float:
    """The kinetic-energy cutoff in hartree that PySCF estimates for a shell."""
    factor = (32 * math.pi**2 * (2 * math.pi) ** 1.5 * coefficient**2 * (2 * angular + 1)
              / (4 * math.pi) / (2 * exponent) ** (2 * angular + 0.5) / precision)
    cutoff = 20.0
    for _ in range(2):
        cutoff = math.log(factor * (2 * cutoff) ** (angular - 0.5) + 1) * 4 * exponent
    return cutoff


def element_cutoff(basis: str, element: str, precision: float = CELL_PRECISION) -> float:
    """The cutoff in hartree that PySCF estimates for one element of a basis set."""
    return max(shell_cutoff(*shell, precision) for shell in _shells()[basis][element]["shells"])


def hardest_element(basis: str, elements: Iterable[str]) -> str:
    return max(sorted(set(elements)), key=lambda e: element_cutoff(basis, e))


def basis_functions(basis: str, elements: Iterable[str]) -> int:
    return sum(_shells()[basis][e]["functions"] for e in elements)


def plane_wave_mesh(lattice_angstrom, cutoff_hartree: float) -> tuple[int, int, int]:
    """The mesh PySCF makes for a cutoff (cutoff_to_mesh in pyscf/pbc/tools/pbc.py): along each
    reciprocal vector, enough points to hold every plane wave below the cutoff."""
    b = 2 * math.pi * np.linalg.inv(np.array(lattice_angstrom, float) / BOHR_IN_ANGSTROM).T
    reach = math.sqrt(2 * cutoff_hartree)
    # The height of the reciprocal cell over the plane of the other two vectors.
    heights = [abs(np.linalg.qr(b[order].T)[1][2, 2])
               for order in ([1, 2, 0], [2, 0, 1], [0, 1, 2])]
    return tuple(2 * math.ceil(reach / h) + 1 for h in heights)


@dataclass(frozen=True)
class PeriodicSize:
    basis_functions: int
    hardest_element: str
    cutoff_hartree: float
    pw_mesh: tuple[int, int, int]

    @property
    def points(self) -> int:
        return math.prod(self.pw_mesh)


def periodic_size(structure: PeriodicStructure, basis: str) -> PeriodicSize:
    element = hardest_element(basis, structure.elements)
    cutoff = element_cutoff(basis, element)
    return PeriodicSize(basis_functions(basis, structure.elements), element, cutoff,
                        plane_wave_mesh(structure.lattice_vectors_angstrom, cutoff))
