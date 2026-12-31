"""python trace.py BUNDLE old|new NSTATES MAXCYCLE"""
import json, sys, time
import numpy as np, scipy.linalg
sys.path.insert(0, sys.argv[5])
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.setting import ResolvedSetting
from qchem_workbench.runner import excited as X
from qchem_workbench.runner.engine import run_scf
from pyscf.tdscf import _lr_eig as L
name, kind, n, cyc = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
b = json.load(open(name + ".json"))
step = {k: ResolvedSetting(**v) for k, v in b["calculation"]["uv_vis"].items()}
print("settings", {k: v.value for k, v in step.items()})
step["max_cycle"] = step["max_cycle"].model_copy(update={"value": cyc})
orth = [0.0]
gs = L.VW_Gram_Schmidt_fill_holder
def gsw(Vh, Wh, Xn, Yn, lindep=1e-12):
    V, W = gs(Vh, Wh, Xn, Yn, lindep)
    if kind == "twice" and len(V):
        V, W = gs(Vh, Wh, V.T.copy(), W.T.copy(), lindep)
    A = np.hstack([Vh, V.T]); B = np.hstack([Wh, W.T])
    dev = 0
    for M in (A + B, A - B):
        s = M.T @ M; dev = max(dev, abs(s - np.eye(len(s))).max())
    orth[0] = max(orth[0], dev) if Vh.shape[1] > len(V) else dev
    return V, W
L.VW_Gram_Schmidt_fill_holder = gsw

def canon(m, tol=1e-10):
    d = np.abs(np.diag(m)) ** -.5
    e, u = np.linalg.eigh(m * d[:, None] * d)
    if e[0] < -1e-6: raise RuntimeError(f"negative {e[0]}")
    k = e > tol
    return d[:, None] * u[:, k] * e[k] ** -.5
def new(a, b, sigma, pi, nroots):
    p, q = canon(a + b), canon(a - b)
    u, s, vt = np.linalg.svd(p.T @ (sigma - pi) @ q, full_matrices=False)
    k = s > 1e-8
    w = 1 / s[k]; x_p = p @ u[:, k] * w ** .5; x_m = q @ vt.T[:, k] * w ** .5
    x, y = (x_p + x_m) / 2, (x_p - x_m) / 2
    return w[:nroots], x[:, :nroots], y[:, :nroots]
orig = L.TDDFT_subspace_eigen_solver
hist = []; ncall = [0]
def tr(a, b, sigma, pi, nroots):
    ncall[0] += 1; m = len(a)
    s = np.linalg.svd(sigma - pi, compute_uv=False)
    try: wo = orig(a, b, sigma, pi, m)[0]
    except Exception as ex: wo = np.array([]); print(ncall[0], "orig raised", ex)
    try: wn = new(a, b, sigma, pi, m)[0]
    except Exception as ex: wn = np.array([]); print(ncall[0], "new raised", ex)
    k = min(3, len(wo), len(wn)); bad = len(wo) < m or len(wn) < m or (k and abs(wo[:k] - wn[:k]).max() > 1e-6)
    if bad or ncall[0] % 20 == 1 or s[-1] < 1e-7:
        print(ncall[0], "m", m, "metric smin %.1e" % s[-1], "a+b min %.1e" % np.linalg.eigvalsh(a+b)[0], "a-b min %.1e" % np.linalg.eigvalsh(a-b)[0],
              "orth dev %.1e" % orth[0], "old", len(wo), np.round(wo[:4]*27.2114, 3), "new", len(wn), np.round(wn[:4]*27.2114, 3), flush=True)
    if kind != "new": return orig(a, b, sigma, pi, nroots)
    w, x, y = new(a, b, sigma, pi, m)
    return X._padded(w, x, y, nroots)
L.TDDFT_subspace_eigen_solver = tr
mf = X.build_uv_vis_scf(Molecule.model_validate(b["molecule"]), step, "cpu")
print("scf", run_scf(mf)); t = time.time()
if "nosym" in kind:
    import pyscf.tdscf.rhf as R
    g = R.TDA.init_guess
    print("symmetry flag", mf.mol.symmetry)
    mf.mol.symmetry = False
re_ = L.real_eig
def rl(*a, **k):
    ir = k.get("x0sym"); print("x0sym", None if ir is None else np.unique(ir)); return re_(*a, **k)
L.real_eig = rl
import pyscf.tdscf.rhf as R2
if hasattr(R2, "real_eig"): R2.real_eig = rl

try:
    r = X.run_excitations(mf, step, spin="triplet", nstates=n, device="cpu")
    print("RESULT", name, kind, n, cyc, np.round(np.sort(r[0]) * 27.211386, 4), r[4].astype(int), "calls", ncall[0], "%.0f s" % (time.time() - t))
except Exception as ex: print("RESULT", name, kind, n, cyc, "raised", type(ex).__name__, ex, getattr(ex, "message", ""))
