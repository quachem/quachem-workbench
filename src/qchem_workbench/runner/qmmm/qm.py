"""The quantum region of a QM/MM job in the field of the classical charges (electrostatic
embedding; QM/MM design, "What PySCF and GPU4PySCF provide").

The quantum molecule is the quantum atoms followed by one hydrogen link atom per cut bond. It is
built as any calculation is (runner/engine.py, build_scf), unrestricted when the multiplicity is
not 1, and wrapped with pyscf.qmmm.mm_charge on the CPU or gpu4pyscf.qmmm.mm_charge on the GPU,
with point charges in ångström. The wrapped energy holds the quantum energy in the field and the
charge-nucleus interaction, and nothing of the classical region's own energy.
"""

from collections.abc import Sequence

import numpy as np

from ...core.calculation import ResolvedCalculation
from ..engine import QmAtoms, build_scf, run_scf, to_numpy


def quantum_atoms(elements: Sequence[str], coords_angstrom: np.ndarray, quantum: Sequence[int],
                  links: np.ndarray, charge: int, multiplicity: int) -> QmAtoms:
    """The quantum molecule: the quantum atoms in the order given, then the link hydrogens."""
    rows = [tuple(map(float, coords_angstrom[i])) for i in quantum]
    rows += [tuple(map(float, p)) for p in links]
    return QmAtoms(elements=tuple(elements[i] for i in quantum) + ("H",) * len(links),
                   coordinates_angstrom=tuple(rows), charge=charge, multiplicity=multiplicity)


def embedded_scf(atoms: QmAtoms, positions_angstrom: np.ndarray, charges: np.ndarray,
                 calc: ResolvedCalculation, device: str):
    """The SCF object of the quantum region in the field of point charges."""
    mf = build_scf(atoms, calc, device)
    positions = np.asarray(positions_angstrom, dtype=float).reshape(-1, 3)
    values = np.asarray(charges, dtype=float)
    if device == "cpu":
        from pyscf import qmmm

        return qmmm.mm_charge(mf, positions, values, unit="Angstrom")
    from gpu4pyscf import qmmm as gpu_qmmm

    return gpu_qmmm.mm_charge(mf, positions, values, unit="Angstrom")


def embedded_energy_and_gradients(mf, dm0=None) -> tuple[float, np.ndarray, np.ndarray]:
    """Run the SCF (from the density dm0 when given), then return its energy in hartree, the
    gradient on the quantum molecule's atoms and the gradient on the point charges' positions,
    both in hartree/bohr. Raises CalculationFailed when the SCF does not converge."""
    energy = run_scf(mf, dm0)
    grad = mf.nuc_grad_method()
    grad.verbose = 0
    g_qm = to_numpy(grad.kernel())
    dm = mf.make_rdm1()
    if dm.ndim == 3:
        # grad_hcore_mm takes the total density; an unrestricted SCF gives one per spin.
        dm = dm[0] + dm[1]
    g_mm = to_numpy(grad.grad_hcore_mm(dm)) + to_numpy(grad.grad_nuc_mm())
    return energy, np.asarray(g_qm, dtype=float), np.asarray(g_mm, dtype=float)
