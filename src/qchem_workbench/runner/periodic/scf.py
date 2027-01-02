"""The cell and the k-point SCF of a periodic job
(docs/superpowers/specs/2026-12-08-periodic-dft-design.md, sections 5.1 to 5.3).

Density fitting follows from the functional, the device and the size of the plane-wave mesh, because
only these combinations give an energy, forces and stress that agree
(docs/evidence/2026-12-08-periodic-probe, docs/evidence/2026-12-24-cpu-multigrid):

- a semilocal functional on the CPU uses FFTDF on a small mesh and PySCF's multigrid integrator on a
  large one, where it is faster (core/periodic_cost.py, cpu_integrator). The forces and the stress
  use FFTDF after either, because PySCF's gradients with Gaussian density fitting fail, and it has
  none for multigrid with k-points;
- a semilocal functional on the GPU uses GPU4PySCF's multigrid integrator, a plane-wave scheme
  that gave the CPU FFTDF energy and stress;
- a hybrid uses Gaussian density fitting (GDF) on both devices.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from ...core.crystal import PeriodicStructure
from ...core.gth import BASIS_DISPLAY
from ...core.periodic import PeriodicMethod, ResolvedPeriodic
from ...core.periodic_cost import CELL_PRECISION, CpuIntegrator, cpu_integrator
from ...core.units import HARTREE_TO_EV
from ..engine import to_numpy
from ..errors import CalculationFailed
from ..memory import job_engine_memory
from .magnetism import (
    first_density,
    is_unrestricted,
    spin_electrons,
    total_moment,
    without_moments,
)
from .time_reversal import solve_on_half

Device = Literal["cpu", "gpu"]
# Provisional: a cell whose gap on the mesh is smaller than this, without smearing, is metallic.
METALLIC_GAP_EV = 0.05
# Provisional: the largest share of the basis functions the SCF may drop at a k-point.
MAX_DROPPED_FRACTION = 0.05
# PySCF and GPU4PySCF fill the place of a dropped orbital with a huge energy (1e30 and above 1e5
# hartree); no real orbital comes near this.
DROPPED_ORBITAL_HARTREE = 1e4
# What the runner changes in PySCF's multigrid on the CPU, for the job's record.
WHOLE_MESH_CORRECTION = (
    "The functions of every atom use the whole mesh (R_RATIO_SUBLOOP = 0), because PySCF's smaller "
    "boxes around atoms cut off part of the density in cells whose lattice vectors are not at "
    "right angles.")


def uses_cpu_multigrid(mf) -> bool:
    from pyscf.pbc.dft.multigrid import MultiGridNumInt

    return isinstance(getattr(mf, "_numint", None), MultiGridNumInt)


def density_fitting(mf, method: PeriodicMethod, device: Device) -> str:
    """The scheme of an object that build_kscf made, for the job's record."""
    if method.hybrid:
        return "GDF"
    return "multigrid" if device == "gpu" or uses_cpu_multigrid(mf) else "FFTDF"


def density_fitting_correction(mf) -> str | None:
    return WHOLE_MESH_CORRECTION if uses_cpu_multigrid(mf) else None


def _with_cpu_multigrid(mf):
    """mf with PySCF's multigrid integrator, without its boxes of mesh points around atoms, or mf
    itself when this PySCF has no setting that turns the boxes off. The setting is a constant of
    PySCF's module that every density build reads, so it stays for the whole process."""
    from pyscf.pbc.dft.multigrid import multigrid

    if not hasattr(multigrid, "R_RATIO_SUBLOOP"):
        print("[qcw] note: this PySCF has no R_RATIO_SUBLOOP, so the SCF uses FFTDF and not the "
              "multigrid integrator")
        return mf
    # PySCF uses a box only when its radius is at most this share of the cell.
    multigrid.R_RATIO_SUBLOOP = 0.0
    return mf.multigrid_numint()


def with_fftdf(mf):
    """A converged CPU object with PySCF's uniform-mesh integrator, which its gradient and stress
    need: mf itself, or a copy with the same orbitals when mf used multigrid."""
    if not uses_cpu_multigrid(mf):
        return mf
    from pyscf.pbc.dft.numint import KNumInt

    copy = mf.copy()
    copy._numint = KNumInt(mf.kpts)
    return copy


def build_cell(structure: PeriodicStructure, resolved: ResolvedPeriodic, device: Device = "cpu"):
    """PySCF's Cell of the structure, with every atom wrapped into it."""
    from pyscf.pbc import gto

    s = structure.wrapped()
    cell = gto.Cell()
    cell.unit = "Angstrom"
    cell.a = np.array(s.lattice_vectors_angstrom)
    cell.atom = [(e, xyz) for e, xyz in zip(s.elements, s.coordinates_angstrom, strict=True)]
    cell.basis = resolved.value("basis")
    cell.pseudo = resolved.value("pseudopotential")
    # The GPU computes the forces on the mesh of the SCF, where a dense mesh costs little.
    cutoff = "pw_cutoff_hartree" if device == "cpu" else "force_cutoff_hartree"
    cell.precision, cell.ke_cutoff = CELL_PRECISION, resolved.value(cutoff)
    cell.charge, cell.spin = s.charge, 0
    cell.verbose = 4
    if (memory := job_engine_memory()) is not None:
        cell.max_memory = memory.max_memory_mb
    cell.build()
    return cell


def build_kscf(cell, resolved: ResolvedPeriodic, device: Device, *, hybrid_step: bool = False,
               integrator: CpuIntegrator | None = None):
    """The k-point Kohn-Sham object of the job, or of its band-gap step: unrestricted for a job
    with starting moments, and restricted otherwise. integrator: the one of a semilocal SCF on the
    CPU, or None for the one that suits the cell's mesh."""
    method = resolved.band_gap_method if hybrid_step else resolved.method
    kmesh = (resolved.band_gap if hybrid_step else resolved.settings)["kmesh"].value
    kpts = cell.make_kpts(list(kmesh))
    if device == "cpu":
        from pyscf.pbc import dft
    else:
        from gpu4pyscf.pbc import dft
    magnetism = resolved.magnetism
    mf = (dft.KRKS if magnetism is None else dft.KUKS)(cell, kpts, xc=method.xc)
    if method.hybrid:
        mf = mf.density_fit()
        if device == "cpu":
            # density_fit replaces the uniform mesh with atom-centred grids, which GPU4PySCF does
            # not do (docs/evidence/2026-12-23-periodic-meshes).
            mf.grids = dft.gen_grid.UniformGrids(cell)
    elif device == "gpu":
        mf = mf.multigrid_numint()
    elif (integrator or cpu_integrator(int(np.prod(cell.mesh)))) == "multigrid":
        mf = _with_cpu_multigrid(mf)
    if resolved.value("smearing") is not None:
        mf = mf.smearing(sigma=resolved.value("smearing_width_ev") / HARTREE_TO_EV,
                         method="fermi")
    if magnetism is not None:
        mf.nelec = spin_electrons(cell.tot_electrons(), magnetism.total, len(kpts))
        if not magnetism.magnetic:
            mf = without_moments(mf)
    mf.conv_tol = resolved.value("scf_conv_tol")
    mf.max_cycle = resolved.value("scf_max_cycle")
    return mf


@contextmanager
def overlap_threshold(value: float):
    """Both engines drop the overlap eigenvectors below a threshold that is a constant of their
    module scf.hf; it is this job's threshold inside the block."""
    import sys

    from pyscf.scf import hf

    modules = [hf] + [m for m in (sys.modules.get("gpu4pyscf.scf.hf"),) if m is not None]
    saved = [m.overlap_zero_eigenvalue_threshold for m in modules]
    for m in modules:
        m.overlap_zero_eigenvalue_threshold = value
    try:
        yield
    finally:
        for m, old in zip(modules, saved, strict=True):
            m.overlap_zero_eigenvalue_threshold = old


def overlaps(cell, kpts) -> list[np.ndarray]:
    """The overlap matrix at each k-point, on the CPU."""
    return [np.asarray(s) for s in cell.pbc_intor("int1e_ovlp", hermi=1,
                                                  kpts=np.asarray(kpts).reshape(-1, 3))]


def dropped_functions(mf, threshold: float) -> int:
    """The most overlap eigenvectors at or below the threshold at any k-point, which the SCF
    drops."""
    return max(int((np.linalg.eigvalsh(s) <= threshold).sum())
               for s in overlaps(mf.cell, to_numpy(mf.kpts)))


@dataclass(frozen=True)
class Levels:
    """The orbital energies (hartree) and occupations of a finished SCF, or of one spin of it, one
    array per k-point without the dropped orbitals, the k-points in fractional coordinates, and
    the electrons a level can hold: 2, or 1 for one spin."""

    energies: tuple[np.ndarray, ...]
    occupations: tuple[np.ndarray, ...]
    kpoints: np.ndarray
    capacity: int = 2

    def filled(self, k: int) -> np.ndarray:
        """The energies of the levels at a k-point that are more than half full."""
        return self.energies[k][self.occupations[k] > self.capacity / 2]

    def empty(self, k: int) -> np.ndarray:
        return self.energies[k][self.occupations[k] <= self.capacity / 2]


def spin_levels(mf) -> tuple[Levels, ...]:
    """The levels of a restricted SCF, or those of spin up and of spin down."""
    if not is_unrestricted(mf):
        return (_levels(mf, mf.mo_energy, mf.mo_occ, 2),)
    return tuple(_levels(mf, e, o, 1) for e, o in zip(mf.mo_energy, mf.mo_occ, strict=True))


def _levels(mf, mo_energy, mo_occ, capacity: int) -> Levels:
    energies, occupations = [], []
    for e, o in zip(mo_energy, mo_occ, strict=True):
        e, o = to_numpy(e), to_numpy(o)
        kept = e < DROPPED_ORBITAL_HARTREE
        energies.append(e[kept])
        occupations.append(o[kept])
    return Levels(tuple(energies), tuple(occupations),
                  np.asarray(mf.cell.get_scaled_kpts(to_numpy(mf.kpts))).reshape(-1, 3), capacity)


def mesh_gap_ev(*spins: Levels) -> float | None:
    """The gap between the highest occupied and the lowest empty level on the mesh, of all the
    spins given, or None when every level is occupied."""
    occupied = [s.filled(k) for s in spins for k in range(len(s.energies))]
    empty = [s.empty(k) for s in spins for k in range(len(s.energies))]
    if not any(e.size for e in empty):
        return None
    return (min(e.min() for e in empty if e.size)
            - max(e.max() for e in occupied if e.size)) * HARTREE_TO_EV


def halves_its_mesh(mf, smeared: bool) -> bool:
    """True for a semilocal FFTDF SCF on the CPU without smearing
    (runner/periodic/time_reversal.py). The multigrid's time hardly depends on the k-points."""
    from pyscf.pbc.dft import krks, kuks
    from pyscf.pbc.dft.numint import KNumInt

    plain = type(mf) is krks.KRKS or isinstance(mf, kuks.KUKS)
    return (plain and type(mf._numint) is KNumInt and not smeared
            and not mf._numint.is_hybrid_xc(mf.xc))


def _fixed_total(resolved: ResolvedPeriodic) -> str:
    """What else can close the gap of a cell that started with moments."""
    if resolved.magnetism is None or not resolved.magnetism.magnetic:
        return ""
    return (f" The total moment was fixed at {resolved.magnetism.total:g} Bohr magnetons, and "
            "another total may have a gap. Smearing leaves the total free.")


def run_kscf(mf, resolved: ResolvedPeriodic, dm0: Any = None) -> float:
    """Run the SCF and return its energy per cell in hartree: the total energy, or with smearing
    the free energy E - TS, whose derivatives the engine's forces and stress are. dm0: the density
    to start from, or None for the engine's guess with the job's starting moments. Raises
    CalculationFailed when the basis is too close to linear dependence, the SCF does not
    converge, or the cell has no gap and no smearing."""
    threshold = resolved.value("overlap_threshold")
    smeared = resolved.value("smearing") is not None
    dropped, functions = dropped_functions(mf, threshold), mf.cell.nao
    if dropped > MAX_DROPPED_FRACTION * functions:
        raise CalculationFailed(
            "linear_dependence",
            f"The basis set {BASIS_DISPLAY[resolved.value('basis')]} is nearly linearly "
            f"dependent in this cell: {dropped} of its {functions} functions would be dropped "
            "at one k-point.",
            suggestions=["Choose a smaller or short-range basis set, such as "
                         "gth-dzvp-molopt-sr or gth-szv-molopt-sr."])
    if dm0 is None:
        dm0 = first_density(mf, resolved)
    with overlap_threshold(threshold):
        if halves_its_mesh(mf, smeared):
            energy = solve_on_half(mf, dm0)
        else:
            energy = float(mf.kernel() if dm0 is None else mf.kernel(dm0=dm0))
    gap = mesh_gap_ev(*spin_levels(mf))
    if (not smeared and is_unrestricted(mf)
            and abs(total_moment(mf) - resolved.magnetism.total) > 1e-6):
        # The engine fills every level equal to the highest occupied one, so levels that meet at
        # the Fermi level gave one spin too many electrons.
        gap = 0.0
    # Tested before convergence, because a metal without smearing often does not converge.
    if not smeared and gap is not None and gap < METALLIC_GAP_EV:
        raise CalculationFailed(
            "looks_metallic",
            f"The gap on the k-mesh is {gap:.3f} eV, so this cell looks metallic, and a metal "
            "needs smearing." + _fixed_total(resolved),
            suggestions=["Set smearing = true in the [periodic] table.",
                         "Use a denser k-mesh (a larger kpoint_density)."],
            last_energy_hartree=energy)
    if not mf.converged:
        raise CalculationFailed(
            "scf_not_converged", f"The SCF did not converge in {mf.max_cycle} cycles.",
            suggestions=["Increase scf_max_cycle in the [periodic] table.",
                         "Check the structure for atoms that are too close."],
            last_energy_hartree=energy)
    return float(mf.e_free) if smeared else energy
