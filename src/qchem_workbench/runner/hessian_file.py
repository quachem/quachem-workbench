"""Write an analytic Hessian in the file format geomeTRIC reads with hessian="file:<path>".

geomeTRIC 1.1.1 reads the file with numpy.loadtxt as the (3N, 3N) Cartesian Hessian in
hartree/bohr^2, rows and columns in atom-major order (atom 1 x, y, z, atom 2 x, ...). PySCF
returns the Hessian as (natm, natm, 3, 3), indexed [atom i, atom j, coordinate of i,
coordinate of j], so the matrix is that array with its middle axes swapped (docs/decisions.md,
"Transition-state engine routes").
"""

from pathlib import Path

import numpy as np


def cartesian_hessian(hessian) -> np.ndarray:
    """PySCF's (natm, natm, 3, 3) Hessian as the (3N, 3N) Cartesian matrix."""
    h = np.asarray(hessian, dtype=float)
    n = h.shape[0]
    return h.transpose(0, 2, 1, 3).reshape(3 * n, 3 * n)


def write_hessian(path: Path, hessian) -> None:
    np.savetxt(path, cartesian_hessian(hessian))
