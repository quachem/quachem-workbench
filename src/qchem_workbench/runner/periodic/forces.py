"""The energy, forces and stress of a converged periodic SCF, with periodic D3(BJ) added.

Neither engine's periodic SCF adds a dispersion term, so the runner adds simple-dftd3's energy,
gradient and strain derivative through pyscf-dispersion, which passes it the lattice. The stress
is (1/V) dE/dε, positive when the cell wants to shrink, as both engines and ASE define it.

The dispersion sum keeps simple-dftd3's hard pair cutoff of 60 bohr (docs/decisions.md, "Periodic
dispersion").
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ...core.magnetism import symmetry_labels
from ...core.periodic import PeriodicMethod
from ...core.periodic_cost import plane_wave_mesh
from ...core.units import BOHR_IN_ANGSTROM, HARTREE_TO_EV
from ..engine import to_numpy
from .bands import atom_moments
from .gradient import periodic_gradient, periodic_stress
from .magnetism import is_unrestricted
from .scf import with_fftdf
from .symmetry import forces_vanish

# 1 hartree/bohr³ in GPa, from CODATA 2022: 4.3597447222060e-18 J / (5.29177210544e-11 m)³.
HARTREE_PER_BOHR3_TO_GPA = 29421.015
# 1 eV/Å³ in GPa: the elementary charge 1.602176634e-19 C times 1e30 / 1e9 (exact in the SI).
EV_PER_ANGSTROM3_TO_GPA = 160.2176634
HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM = HARTREE_TO_EV / BOHR_IN_ANGSTROM


@dataclass(frozen=True)
class EnergyForcesStress:
    energy_hartree: float  # with the dispersion term
    dispersion_hartree: float | None
    forces_hartree_per_bohr: np.ndarray  # (atoms, 3)
    stress_hartree_per_bohr3: np.ndarray | None  # (3, 3), None for a hybrid

    @property
    def net_force_hartree_per_bohr(self) -> float:
        """The largest component of the sum of the forces. The sum is zero for an energy that
        does not change when the whole crystal moves, so what is left is the error of the
        plane-wave mesh: in the probe it had the size of the largest error of any force. It is
        zero by symmetry in some crystals, where it says nothing."""
        return float(np.abs(self.forces_hartree_per_bohr.sum(axis=0)).max())


@dataclass(frozen=True)
class Dispersion:
    energy: float
    gradient: np.ndarray
    strain_derivative: np.ndarray


def dispersion(cell, method: PeriodicMethod) -> Dispersion | None:
    """The periodic D3(BJ) energy per cell with its derivatives, or None for a method without
    it."""
    if method.dispersion is None:
        return None
    from pyscf.dispersion.dftd3 import DFTD3Dispersion

    found = DFTD3Dispersion(cell, method.xc, version=method.dispersion).get_dispersion(grad=True)
    return Dispersion(float(found["energy"]), np.array(found["gradient"]),
                      np.array(found["virial"]))


def _cpu_gradients() -> tuple[type, ...]:
    from pyscf.pbc.grad import krks, kuks

    return krks.Gradients, kuks.Gradients


def energy_forces_stress(mf, energy: float, method: PeriodicMethod, *,
                         with_stress: bool = True,
                         force_cutoff_hartree: float | None = None,
                         starting_moments: Sequence[float] | None = None) -> EnergyForcesStress:
    """The forces, and for a semilocal functional the stress, of the converged SCF `mf` whose
    energy run_kscf returned. force_cutoff_hartree: compute the forces on the CPU on the mesh of
    this cutoff when it is denser than the SCF's. starting_moments: those of a magnetic crystal,
    whose atoms with different moments are not equivalent."""
    gradients = mf.Gradients()
    ours = isinstance(gradients, _cpu_gradients()) and not method.hybrid
    if ours:
        mf = with_fftdf(mf)
        cell = mf.cell
        # The final moments too, in case the SCF gave equal atoms different moments.
        final = np.round(atom_moments(mf), 2) if is_unrestricted(mf) else None
        still = forces_vanish(cell.lattice_vectors() * BOHR_IN_ANGSTROM,
                              cell.get_scaled_atom_coords(),
                              symmetry_labels(cell.atom_charges(), starting_moments, final))
        lattice = cell.lattice_vectors() * BOHR_IN_ANGSTROM
        mesh = None if force_cutoff_hartree is None else np.maximum(
            cell.mesh, plane_wave_mesh(lattice, force_cutoff_hartree)).tolist()
        gradient = np.zeros((cell.natm, 3)) if still else periodic_gradient(mf, mesh)
    else:
        gradient = to_numpy(gradients.kernel())
    stress = None
    if with_stress and not method.hybrid:
        stress = periodic_stress(mf) if ours else to_numpy(gradients.get_stress())
        stress = (stress + stress.T) / 2
    d3 = dispersion(mf.cell, method)
    if d3 is not None:
        energy += d3.energy
        gradient = gradient + d3.gradient
        if stress is not None:
            stress = stress + (d3.strain_derivative + d3.strain_derivative.T) / 2 / mf.cell.vol
    return EnergyForcesStress(energy, None if d3 is None else d3.energy, -gradient, stress)
