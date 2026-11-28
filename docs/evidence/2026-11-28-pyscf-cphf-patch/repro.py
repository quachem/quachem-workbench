"""Minimal reproducer: pyscf.lib.linalg_helper._per_rhs_refine with a repeated trial vector.

The shared subspace holds e1 twice, as a stalled root holds a repeated direction. All numbers
are small and exact, so the projected matrix has two equal rows and LAPACK meets an exact zero
pivot. (1 + A) keeps span(e1, e2, e3) invariant and b lies in it, so the exact solution of
(1 + A) x = b is x = (-0.2, 0.4, 0.5, 0).
"""
import numpy as np
import pyscf
from pyscf.lib.linalg_helper import _per_rhs_refine

A = np.array([[1., 1, 0, 0], [1, 2, 0, 0], [0, 0, 3, 0], [0, 0, 0, 1]])
b = np.array([[0., 1, 2, 0]])
e1, e2 = np.eye(4)[:2]
xs = [e1, e1.copy(), e2]
ax = [A @ v for v in xs]
g = (np.array(xs) @ b[0])[:, None]
print("pyscf", pyscf.__version__)
try:
    x = _per_rhs_refine(lambda v: np.atleast_2d(v) @ A.T, b, xs, ax, [1., 1, 1],
                        np.zeros((3, 1)), g, 1e-10, 1e-14, 30, np.dot, False, 4000, 0, 1)
    print("x =", x[0].tolist())
except np.linalg.LinAlgError as exc:
    print("LinAlgError:", exc)
