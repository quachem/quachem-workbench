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
# Provisional: the share of PySCF's cutoff that an element needs in a basis set, for the elements
# whose energies, forces, stress and gap a probe has compared with those at PySCF's own cutoff
# (docs/evidence/2026-12-23-periodic-meshes). Any other element keeps PySCF's cutoff.
TESTED_SHARES: dict[tuple[str, str], float] = {}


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


def default_element_cutoff(basis: str, element: str) -> float:
    """The cutoff in hartree that the workbench gives an element."""
    return TESTED_SHARES.get((basis, element), 1.0) * element_cutoff(basis, element)


def hardest_element(basis: str, elements: Iterable[str]) -> str:
    """The element of a cell whose default cutoff is the highest, which the cell gets."""
    return max(sorted(set(elements)), key=lambda e: default_element_cutoff(basis, e))


def default_cutoff(basis: str, elements: Iterable[str]) -> float:
    """The plane-wave cutoff in hartree of a job whose input gives none."""
    return round(default_element_cutoff(basis, hardest_element(basis, elements)), 1)


def cutoff_source(basis: str, elements: Iterable[str]) -> str:
    """Where default_cutoff comes from, for the job's record."""
    element = hardest_element(basis, elements)
    share = TESTED_SHARES.get((basis, element))
    estimate = f"PySCF's estimate for {element}, the element of the cell that needs the most"
    return (f"{estimate}, because nobody has tested a lower cutoff for it" if share is None
            else f"{share:.0%} of {estimate} (docs/evidence/2026-12-23-periodic-meshes)")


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


def periodic_size(structure: PeriodicStructure, basis: str,
                  cutoff_hartree: float | None = None) -> PeriodicSize:
    """cutoff_hartree: the job's cutoff, or None for the default."""
    cutoff = cutoff_hartree or default_cutoff(basis, structure.elements)
    return PeriodicSize(basis_functions(basis, structure.elements),
                        hardest_element(basis, structure.elements), cutoff,
                        plane_wave_mesh(structure.lattice_vectors_angstrom, cutoff))


# One SCF of silicon on 27 k-points, 68921 plane-wave points and 26 basis functions took 39.6 s on
# 8 CPU threads (docs/evidence/2026-12-23-periodic-differences). Provisional: the time of other
# cells is scaled from it by the three numbers, and measured times have been up to twice as long.
SILICON_SCF_SECONDS = 39.6 / (27 * 68921 * 26)
ESTIMATE_THREADS = 8
# Provisional: a silicon SCF, whose mesh is small, used 3.2 GB.
BASE_MEMORY_GB = 3.0
# Provisional: a job is worth a warning above these when its target's memory is not known.
WARN_MEMORY_GB = 8.0
WARN_SCF_HOURS = 2.0


def scf_seconds(size: PeriodicSize, kpoints: int) -> float:
    return SILICON_SCF_SECONDS * kpoints * size.points * size.basis_functions


def memory_gb(size: PeriodicSize, atoms: int) -> float:
    """The least memory in GB that the forces and the stress need on the CPU: arrays over the
    whole mesh, counted from the code (docs/evidence/2026-12-23-periodic-meshes), and
    BASE_MEMORY_GB for everything else. Provisional until a measured job confirms it."""
    stress = 1300 + 32 * size.basis_functions  # bytes for each point
    forces = 300 + 24 * atoms
    return BASE_MEMORY_GB + size.points * max(stress, forces) / 1e9


@dataclass(frozen=True)
class PeriodicCost:
    size: PeriodicSize
    memory_gb: float
    scf_hours: float  # one SCF on ESTIMATE_THREADS CPU threads

    def warning(self, target_memory_gb: float | None = None) -> str | None:
        """What to tell the user before the job runs on the CPU, or None for a job that fits.
        target_memory_gb: what the target gives a job, or None when the workbench does not know
        it."""
        short = target_memory_gb is not None and self.memory_gb > target_memory_gb
        large = target_memory_gb is None and self.memory_gb > WARN_MEMORY_GB
        if not (short or large or self.scf_hours > WARN_SCF_HOURS):
            return None
        mesh = " × ".join(str(n) for n in self.size.pw_mesh)
        text = (f"{self.size.hardest_element} needs a dense plane-wave mesh, {mesh} points in this "
                f"cell. On the CPU the job needs at least {self.memory_gb:.0f} GB of memory by the "
                f"workbench's estimate, and each SCF takes roughly {_duration(self.scf_hours)} on "
                f"{ESTIMATE_THREADS} threads.")
        if short:
            text += (f" The target gives a job {target_memory_gb:g} GB, so the job would probably "
                     "run out of memory.")
        return text


def _duration(hours: float) -> str:
    if hours < 1:
        return f"{max(1, round(hours * 60))} minutes"
    return f"{hours:.0f} hour{'' if round(hours) == 1 else 's'}"


def periodic_cost(structure: PeriodicStructure, basis: str, kmesh: Iterable[int],
                  cutoff_hartree: float | None = None) -> PeriodicCost:
    size = periodic_size(structure, basis, cutoff_hartree)
    return PeriodicCost(size, memory_gb(size, len(structure.elements)),
                        scf_seconds(size, math.prod(kmesh)) / 3600)
