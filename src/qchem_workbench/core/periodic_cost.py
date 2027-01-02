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
from typing import Literal

import numpy as np

from .crystal import PeriodicStructure
from .units import BOHR_IN_ANGSTROM

SHELLS_FILE = Path(__file__).with_name("gth_shells.json")
CELL_PRECISION = 1e-8
# Provisional: the share of PySCF's cutoff that an element needs in a basis set, for the elements
# whose energies, forces, stress and gap a probe has compared with those at PySCF's own cutoff
# (docs/evidence/2026-12-23-periodic-meshes). A share is at least 0.4 and one step above the lowest
# share from which every tested share up to 1 kept every value within the README's limits, in every
# crystal that tests the element. Any other element keeps PySCF's cutoff.
_MOLOPT = "gth-dzvp-molopt-sr"
TESTED_SHARES: dict[tuple[str, str], float] = {
    (_MOLOPT, "H"): 0.4,  # LiH
    (_MOLOPT, "Li"): 0.51,  # LiH, whose cutoff at hydrogen's 0.4 is 0.51 of lithium's
    (_MOLOPT, "C"): 0.4,  # diamond
    (_MOLOPT, "N"): 0.4,  # AlN
    (_MOLOPT, "F"): 0.5,  # LiF, without its forces
    (_MOLOPT, "O"): 0.5,  # Li2O; SiO2 and CaO pass at 0.4
    (_MOLOPT, "Mg"): 0.5,  # MgO, without its forces
    (_MOLOPT, "Ca"): 0.751,  # CaO, whose cutoff at oxygen's 0.4 is 0.75 of calcium's
    (_MOLOPT, "Zn"): 1.067,  # ZnO, whose cutoff at 0.8 of oxygen's is 1.067 of zinc's
    (_MOLOPT, "Si"): 0.4,  # Si
}
# The elements whose forces need a denser mesh than their energy, stress and gap, with the share for
# the forces, by the same rule. PySCF's own cutoff leaves an error of 6e-5 hartree/bohr in
# magnesium's.
FORCE_SHARES: dict[tuple[str, str], float] = {
    (_MOLOPT, "F"): 1.0,  # LiF with the fluorine off its site
    (_MOLOPT, "Mg"): 1.5,  # MgO, compared with the forces at 1.5
}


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


def default_force_cutoff(basis: str, elements: Iterable[str]) -> float:
    """The cutoff in hartree of the mesh for the forces, at least default_cutoff."""
    elements = set(elements)
    return max(default_cutoff(basis, elements), *(
        round(FORCE_SHARES.get((basis, e), 0.0) * element_cutoff(basis, e), 1) for e in elements))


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


CpuIntegrator = Literal["FFTDF", "multigrid"]
# Provisional: a semilocal SCF on the CPU uses PySCF's multigrid integrator from this many points of
# the plane-wave mesh, and plane-wave density fitting (FFTDF) below it. On 8 threads the SCF was
# faster with FFTDF in diamond (35³ points: 46 s against 204 s) and silicon (41³: 63 s against
# 88 s), and with multigrid in magnesium oxide (99³: 469 s against 1345 s). The limit is about the
# geometric mean of 41³ and 99³. In whole single points at 8 or 9 k-points the two took the same
# time at 65³; more k-points favour multigrid (docs/evidence/2026-12-24-cpu-multigrid).
MULTIGRID_POINTS = 250_000


def cpu_integrator(points: int) -> CpuIntegrator:
    """The integrator of a semilocal SCF on the CPU whose plane-wave mesh has this many points."""
    return "multigrid" if points >= MULTIGRID_POINTS else "FFTDF"


# Provisional: the times below are for 8 threads of a shared cluster. They were fitted to the probe
# of the cutoffs, the engine tests of the ten semilocal cases and whole jobs at the default settings
# (docs/evidence/2026-12-30-periodic-time). The cases took from 0.45 to 1.6 times the estimate.
CYCLES = 10
# One FFTDF cycle, for each point of the mesh: summing the basis functions over the crystal, which
# costs the same for any k-mesh and more in a small cell, and a part for each k-point in use. The
# number of basis functions made no difference between magnesium oxide (22) and quartz (117).
LATTICE_SUM_SECONDS = 3.5e-3  # divided by the cell's volume in Å³
KPOINT_SECONDS = 3.1e-6  # times the k-points in use
# One multigrid cycle, which uses every k-point.
MULTIGRID_SECONDS = 45.0
MULTIGRID_POINT_SECONDS = 4.4e-5
MULTIGRID_KPOINT_SECONDS = 6.7e-9  # times the points, the k-points and the basis functions
# The stress, for each point of the SCF's mesh. It evaluates nine strain derivatives of every basis
# function at every k-point, which is most of a whole job at the default k-point density.
STRESS_LATTICE_SUM_SECONDS = 6.4e-3  # divided by the volume
STRESS_MATRIX_SECONDS = 3.2e-6  # times the k-points in use and the basis functions
# The forces, for each point of their own mesh. Their share that grows with the k-points is not
# known, because quartz is the only whole job that computed them. It is part of the stress's.
FORCE_LATTICE_SUM_SECONDS = 3.1e-3  # divided by the volume
ESTIMATE_THREADS = 8
# Provisional: a silicon SCF, whose mesh is small, used 3.2 GB.
BASE_MEMORY_GB = 3.0
# Provisional: the count gives 8.4 GB for quartz, which peaked at 10.2 GB in a job with 12 GB
# (docs/evidence/2026-12-30-periodic-time).
MEMORY_MARGIN = 1.25
# PySCF's stress evaluates the basis functions in blocks whose size does not follow the job's
# memory: 46 complex numbers for each point, k-point and function, up to this many of those
# (block_loop in pyscf/pbc/dft/numint.py with its default of 2000 MB). Silicon in the probe of the
# cutoffs peaked at 5.9 GB with a full block.
STRESS_BLOCK_FUNCTIONS = 6.25e6
STRESS_BLOCK_GB = 4.6
STRESS_BASE_GB = 1.3
# A magnetic crystal has two spins, so the parts of the time that grow with the k-points are counted
# twice and its arrays over the mesh are larger, by this many bytes for each point (counted from
# runner/periodic/gradient.py and pyscf/pbc/grad/kuks_stress.py). No magnetic job has been timed.
MAGNETIC_STRESS_BYTES = 350
MAGNETIC_FORCE_BYTES = 100
# Provisional: a job is worth a warning above these when its target's memory is not known.
WARN_MEMORY_GB = 8.0
WARN_HOURS = 2.0


def _kpoints_in_use(kmesh: Iterable[int]) -> int:
    """One of each pair k and -k; a mesh has its own partners at zero and at half of an even
    direction."""
    kmesh = tuple(kmesh)
    return (math.prod(kmesh) + math.prod(2 - n % 2 for n in kmesh)) // 2


def _fftdf_cycle_seconds(size: PeriodicSize, volume_angstrom3: float,
                         kmesh: Iterable[int], spins: int) -> float:
    return size.points * (LATTICE_SUM_SECONDS / volume_angstrom3
                          + spins * KPOINT_SECONDS * _kpoints_in_use(kmesh))


def _multigrid_cycle_seconds(size: PeriodicSize, kmesh: Iterable[int], spins: int) -> float:
    return MULTIGRID_SECONDS + spins * size.points * (
        MULTIGRID_POINT_SECONDS
        + MULTIGRID_KPOINT_SECONDS * math.prod(kmesh) * size.basis_functions)


def scf_seconds(size: PeriodicSize, volume_angstrom3: float, kmesh: Iterable[int],
                integrator: CpuIntegrator | None = None, magnetic: bool = False) -> float:
    """A rough time for one semilocal SCF on the CPU. integrator: None for the job's own."""
    spins = 2 if magnetic else 1
    if (integrator or cpu_integrator(size.points)) == "multigrid":
        return CYCLES * _multigrid_cycle_seconds(size, kmesh, spins)
    return CYCLES * _fftdf_cycle_seconds(size, volume_angstrom3, kmesh, spins)


def single_point_seconds(size: PeriodicSize, volume_angstrom3: float, kmesh: Iterable[int],
                         force_points: int | None = None,
                         integrator: CpuIntegrator | None = None,
                         magnetic: bool = False) -> float:
    """A rough time for one SCF on the CPU with its forces and stress. force_points: the points
    of the mesh for the forces, when it is another one. integrator: the SCF's, or None for the
    job's own."""
    kmesh = tuple(kmesh)
    spins = 2 if magnetic else 1
    stress = size.points * (STRESS_LATTICE_SUM_SECONDS / volume_angstrom3
                            + spins * STRESS_MATRIX_SECONDS * _kpoints_in_use(kmesh)
                            * size.basis_functions)
    forces = (force_points or size.points) * FORCE_LATTICE_SUM_SECONDS / volume_angstrom3
    return scf_seconds(size, volume_angstrom3, kmesh, integrator, magnetic) + stress + forces


def memory_gb(size: PeriodicSize, atoms: int, kmesh: Iterable[int],
              force_points: int | None = None, magnetic: bool = False) -> float:
    """The memory in GB that the job needs on the CPU: the larger of the arrays over the whole
    mesh, counted from the code (docs/evidence/2026-12-23-periodic-meshes) with a margin, and the
    stress's block of basis functions. force_points: the points of the mesh for the forces, when
    it is another one."""
    stress = 1300 + 32 * size.basis_functions  # bytes for each point
    forces = 300 + 24 * atoms
    if magnetic:
        stress, forces = stress + MAGNETIC_STRESS_BYTES, forces + MAGNETIC_FORCE_BYTES
    arrays = BASE_MEMORY_GB + max(size.points * stress,
                                  (force_points or size.points) * forces) / 1e9
    functions = size.points * _kpoints_in_use(kmesh) * size.basis_functions
    block = STRESS_BASE_GB + STRESS_BLOCK_GB * min(1.0, functions / STRESS_BLOCK_FUNCTIONS)
    return max(MEMORY_MARGIN * arrays, block)


@dataclass(frozen=True)
class PeriodicCost:
    size: PeriodicSize
    memory_gb: float
    # One SCF with its forces and stress on ESTIMATE_THREADS CPU threads.
    single_point_hours: float
    magnetic: bool = False

    def warning(self, target_memory_gb: float | None = None) -> str | None:
        """What to tell the user before the job runs on the CPU, or None for a job that fits.
        target_memory_gb: what the target gives a job, or None when the workbench does not know
        it."""
        short = target_memory_gb is not None and self.memory_gb > target_memory_gb
        large = target_memory_gb is None and self.memory_gb > WARN_MEMORY_GB
        if not (short or large or self.single_point_hours > WARN_HOURS):
            return None
        mesh = " × ".join(str(n) for n in self.size.pw_mesh)
        text = (f"{self.size.hardest_element} needs a dense plane-wave mesh, {mesh} points in this "
                f"cell. On the CPU the job needs about {self.memory_gb:.0f} GB of memory by the "
                f"workbench's estimate, and a single point takes roughly "
                f"{_duration(self.single_point_hours)} on {ESTIMATE_THREADS} threads. The jobs "
                "measured so far took from half to 1.6 times their estimates"
                + (", and no magnetic crystal was among them" if self.magnetic else "")
                + ". A relaxation takes about that long for each step.")
        if short:
            text += (f" The target gives a job {target_memory_gb:g} GB, so the job would probably "
                     "run out of memory.")
        return text


def _duration(hours: float) -> str:
    if hours < 1:
        return f"{max(1, round(hours * 60))} minutes"
    return f"{hours:.0f} hour{'' if round(hours) == 1 else 's'}"


def periodic_cost(structure: PeriodicStructure, basis: str, kmesh: Iterable[int],
                  cutoff_hartree: float | None = None,
                  force_cutoff_hartree: float | None = None, *,
                  magnetic: bool = False) -> PeriodicCost:
    """magnetic: the job has starting moments, so its SCF holds two spins."""
    kmesh = tuple(kmesh)
    size = periodic_size(structure, basis, cutoff_hartree)
    for_forces = None if force_cutoff_hartree is None else math.prod(
        plane_wave_mesh(structure.lattice_vectors_angstrom, force_cutoff_hartree))
    return PeriodicCost(
        size, memory_gb(size, len(structure.elements), kmesh, for_forces, magnetic),
        single_point_seconds(size, structure.volume_angstrom3, kmesh, for_forces,
                             magnetic=magnetic) / 3600, magnetic)
