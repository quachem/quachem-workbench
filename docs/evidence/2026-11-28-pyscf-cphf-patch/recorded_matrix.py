"""The projected system of the failed ethylene run (failed-hk.npz, recorded by an instrumented
_per_rhs_refine in diagnostic run eth-diag-2: RHS 12, cycle 37, 105 shared and 38 extension
vectors). Solves it as the unpatched and the patched fallback do."""
import sys

import numpy as np

d = np.load(sys.argv[1])
h_k, g_k, Xs, Xe, AXs, AXe, b = (d[k] for k in ("h_k", "g_k", "Xs", "Xe", "AXs", "AXe", "b"))
# pyscf/scf/cphf.py in PySCF 2.15.1 passes lindep = max(tol**2, eps) to krylov; the recorded
# tolerance was 6e-8 (krylov-diag-eth-diag-2.json).
lindep = max(6e-8**2, np.finfo(float).eps)
sv = np.linalg.svd(h_k, compute_uv=False)
print(f"h_k {h_k.shape}, singular values: largest {sv[0]:.3g}, smallest {sv[-1]:.3g}")
try:
    np.linalg.solve(h_k, g_k)
    print("unpatched solve: no error")
except np.linalg.LinAlgError as exc:
    print("unpatched solve: LinAlgError:", exc)
nd = len(Xs)
s_k = np.block([[Xs @ Xs.T, Xs @ Xe.T], [Xe @ Xs.T, Xe @ Xe.T]])
e, u = np.linalg.eigh(s_k)
t = u[:, e > lindep] / np.sqrt(e[e > lindep])
c = t @ np.linalg.solve(t.T @ h_k @ t, t.T @ g_k)
r = b - (c[:nd] @ Xs + c[nd:] @ Xe) - (c[:nd] @ AXs + c[nd:] @ AXe)
print(f"patched solve: kept {t.shape[1]} of {len(s_k)} directions, residual {np.linalg.norm(r):.3g}")
