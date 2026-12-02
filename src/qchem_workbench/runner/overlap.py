"""The Λ overlap diagnostic of Peach, Benfield, Helgaker and Tozer (J. Chem. Phys. 2008, 128,
044118, eq. 3): Λ = Σ κ²_ia O_ia / Σ κ²_ia, with κ = X + Y (TDDFT) or X (TDA) and
O_ia = ∫ |φ_i(r)| |φ_a(r)| dr. A low Λ marks a state with little orbital overlap, typical of the
charge-transfer states that global hybrids underestimate.

The integral runs on the CPU with NumPy whatever the step's device, in blocks of grid points.
"""

import numpy as np

from .engine import to_numpy


def _overlap_matrix(mf, block_size: int) -> np.ndarray:
    """O_ia on the host grid, computed once per SCF object and kept on it, so the singlet and
    triplet runs of one job share it."""
    from pyscf import dft
    from pyscf.dft import numint

    cached = getattr(mf, "_qcw_overlap_matrix", None)
    if cached is not None:
        return cached
    mol = mf.mol
    mo = np.asarray(to_numpy(mf.mo_coeff))
    nocc = int((np.asarray(to_numpy(mf.mo_occ)) > 0).sum())
    grids = dft.gen_grid.Grids(mol)
    grids.level = getattr(getattr(mf, "grids", None), "level", 3)
    grids.build()
    o = np.zeros((nocc, mo.shape[1] - nocc))
    for start in range(0, len(grids.weights), block_size):
        sl = slice(start, start + block_size)
        phi = np.abs(numint.eval_ao(mol, grids.coords[sl]) @ mo)
        o += (phi[:, :nocc] * grids.weights[sl, None]).T @ phi[:, nocc:]
    mf._qcw_overlap_matrix = o
    return o


def overlap_lambda(mf, xy: list, approximation: str, block_size: int = 20000) -> list[float]:
    """Λ for each (X, Y) pair of `xy`; an empty list gives an empty list. The grid is rebuilt on
    the host at the SCF's grid level (level 3 for Hartree-Fock, whose SCF has no grid), not the
    custom atom grid of a 3c method. That is acceptable because the warning applies only to
    global hybrids, whose SCF uses the plain level grid."""
    if not xy:
        return []
    o = _overlap_matrix(mf, block_size)
    nocc, nvir = o.shape
    result = []
    for x, y in xy:
        k = np.asarray(to_numpy(x)).reshape(nocc, nvir)
        if approximation != "tda" and y is not None and not isinstance(y, int):
            k = k + np.asarray(to_numpy(y)).reshape(nocc, nvir)
        k2 = k ** 2
        result.append(float((k2 * o).sum() / k2.sum()))
    return result
