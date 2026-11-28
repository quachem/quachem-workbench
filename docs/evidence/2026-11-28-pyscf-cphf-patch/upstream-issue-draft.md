# PySCF issue and pull request

Posted on 2026-11-28 as https://github.com/pyscf/pyscf/issues/3688 and https://github.com/pyscf/pyscf/pull/3689. The text below is the draft; the posted versions differ slightly, as each page shows.


## Issue

**Title:** krylov per-RHS fallback raises LinAlgError: Singular matrix when a root repeats a trial vector

In PySCF 2.15.1, `_per_rhs_refine` in `pyscf/lib/linalg_helper.py` solves each root's projected system with an unguarded `numpy.linalg.solve(h_k, g_k)` (line 1570; master has the same line). When a root stalls, it can add a direction that repeats one already in its subspace, so `h_k` gets two equal rows and the solve raises `LinAlgError: Singular matrix`. We see this in CPU CPHF for analytic Hessians (ethylene, ωB97X-3c, failed in 6 of 8 runs, depending on rounding); the main solve in `krylov` already guards this case since #3549 by solving in the eigenvectors of the overlap above `lindep`.

```python
import numpy as np
from pyscf.lib.linalg_helper import _per_rhs_refine

A = np.array([[1., 1, 0, 0], [1, 2, 0, 0], [0, 0, 3, 0], [0, 0, 0, 1]])
b = np.array([[0., 1, 2, 0]])
e1, e2 = np.eye(4)[:2]
xs = [e1, e1.copy(), e2]                      # e1 repeated
g = (np.array(xs) @ b[0])[:, None]
_per_rhs_refine(lambda v: np.atleast_2d(v) @ A.T, b, xs, [A @ v for v in xs], [1., 1, 1],
                np.zeros((3, 1)), g, 1e-10, 1e-14, 30, np.dot, False, 4000, 0, 1)
# 2.15.1: LinAlgError: Singular matrix. Expected x = [-0.2, 0.4, 0.5, 0.0].
```

Proposed fix: build the per-root overlap `s_k` from blocks, as `h_k` is built, and solve in its eigenvectors above `lindep`, the same as the main solve. PR: <link once opened>.

## Pull request

**Title:** krylov: guard the per-RHS fallback solve against linearly dependent trial vectors

Fixes #<issue>. `_per_rhs_refine` now assembles each root's trial-vector overlap from a shared block (computed once) and the root's extension blocks, and solves the projected system in the eigenvectors of that overlap above `lindep`, as the main solve does since #3549. When the vectors are independent the result is the same as before.

Tested with the reproducer from the issue, which raised before the change and returns the exact solution after it, and with CPU ωB97X-3c frequency jobs on ethylene, which failed in 6 of 8 attempts before the change and completed in every attempt after it, with the same frequencies to 1e-5 cm-1. Before opening the PR, add the reproducer as a test case in `pyscf/lib/test/test_linalg_helper.py`.

```diff
--- a/pyscf/lib/linalg_helper.py
+++ b/pyscf/lib/linalg_helper.py
@@ -1488,6 +1488,7 @@
     AXs = numpy.array(ax, dtype=dtype)       # (nd, ndim)
     ip = numpy.asarray(innerprod)
     hs = Xs.conj() @ (Xs + AXs).T            # shared [:nd,:nd] block of h_k
+    ss = Xs.conj() @ Xs.T                    # shared [:nd,:nd] block of s_k
 
     # Shared-subspace Galerkin solution per RHS and its cheap true residual
     x_accum[:] = c.T @ Xs
@@ -1567,7 +1568,18 @@
             g_k = numpy.empty(nd_k, dtype=dtype)
             g_k[:nd] = g[:,k]
             g_k[nd:] = Xe.conj() @ _b[k]
-            ck = numpy.linalg.solve(h_k, g_k)
+            # A root that stalls can add a direction that repeats one already
+            # in [Xs; Xe], and h_k is then singular.  Solve in the eigenvectors
+            # of the overlap of [Xs; Xe] above lindep, as the main solve does.
+            s_k = numpy.empty((nd_k, nd_k), dtype=dtype)
+            s_k[:nd,:nd] = ss
+            s_k[:nd,nd:] = Xs.conj() @ Xe.T
+            s_k[nd:,:nd] = s_k[:nd,nd:].conj().T
+            s_k[nd:,nd:] = Xe.conj() @ Xe.T
+            e_k, u_k = numpy.linalg.eigh(s_k)
+            t_k = u_k[:,e_k > lindep] / numpy.sqrt(e_k[e_k > lindep])
+            ck = t_k @ numpy.linalg.solve(t_k.conj().T @ h_k @ t_k,
+                                          t_k.conj().T @ g_k)
             xk = ck[:nd] @ Xs + ck[nd:] @ Xe
             rk = _b[k] - xk - (ck[:nd] @ AXs + ck[nd:] @ AXe)
             rnorm = abs(dot(rk.conj(), rk).real) ** .5
```
