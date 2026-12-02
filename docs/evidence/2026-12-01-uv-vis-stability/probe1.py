"""Probe: mf.stability vs lowest eigenvalue of the TD operator (A for TDA, A+B for TDHF)."""
import sys, time
import numpy as np
sys.path.insert(0, "/repo/src"); sys.path.insert(0, "/repo")
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.excited import build_uv_vis_scf
from qchem_workbench.runner.engine import run_scf, to_numpy
from tests.engine.test_engine_excited_gpu import ETHYLENE, PYRIDINE
from tests.engine.test_engine_excited import FORMALDEHYDE

def asnp(a): return to_numpy(a)

def lowest(td, device, approx, sign=1):
    vind, hdiag = td.gen_vind(td._scf)
    if device == "cpu":
        import numpy as xp
        from pyscf.tdscf._lr_eig import eigh
    else:
        import cupy as xp
        from gpu4pyscf.tdscf._lr_eig import eigh
    hdiag = xp.asarray(hdiag).ravel()
    if approx == "tda":
        op = vind
        d = hdiag
    else:
        n = hdiag.size // 2
        d = hdiag[:n]
        def op(xs):
            xs = xp.asarray(xs).reshape(-1, n)
            return vind(xp.hstack([xs, sign * xs]))[:, :n]
    n = d.size
    k = min(3, n)
    order = xp.argsort(d)[:k]
    x0 = xp.zeros((k, n)); x0[xp.arange(k), order] = 1.0
    def precond(r, e, *a):
        dd = d - xp.asarray(e).reshape(-1, 1) if xp.asarray(r).ndim == 2 else d - e
        dd[abs(dd) < 1e-8] = 1e-8
        return r / dd
    def pick(w, v, nroots, envs):
        idx = np.arange(w.size)
        return w, v, idx
    conv, e, v = eigh(op, x0, precond, tol_residual=1e-5, nroots=1, pick=pick, max_cycle=100, verbose=(td if device == "cpu" else td.verbose))
    return float(asnp(e)[0]), bool(np.all(asnp(conv)))

def main(device, mols, methods, solvents):
    for mname in mols:
        mol = {"ethylene": ETHYLENE, "pyridine": PYRIDINE, "formaldehyde": FORMALDEHYDE}[mname]
        for method, basis in methods:
            for solvent in solvents:
                uv = {"method": method, "states": 5}
                if basis: uv["basis"] = basis
                if solvent: uv["solvent"] = solvent
                step = resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis=uv)).uv_vis
                mf = build_uv_vis_scf(mol, step, device)
                run_scf(mf)
                t = time.perf_counter()
                try:
                    _, _, si, se = mf.stability(internal=True, external=True, return_status=True)
                except Exception as exc:
                    si = se = f"ERR {type(exc).__name__}: {exc}"
                tstab = time.perf_counter() - t
                line = f"{device} {mname} {method} {solvent or 'gas'} stability int={si} ext={se} t={tstab:.1f}s"
                for approx in ("tda", "tddft"):
                    for spin in ("singlet", "triplet"):
                        td = mf.TDA() if approx == "tda" else (mf.TDHF() if method == "hf" else mf.TDDFT())
                        td.singlet = spin == "singlet"
                        t = time.perf_counter()
                        lam, ok = lowest(td, device, approx)
                        tl = time.perf_counter() - t
                        td = mf.TDA() if approx == "tda" else (mf.TDHF() if method == "hf" else mf.TDDFT())
                        td.singlet = spin == "singlet"; td.nstates = 4
                        t = time.perf_counter(); td.kernel(); ttd = time.perf_counter() - t
                        e0 = float(asnp(td.e)[0]) * 27.211386245988
                        line += (f"\n   {approx} {spin}: lowest_eig={lam*27.211386245988:.4f} eV conv={ok} "
                                 f"t={tl:.1f}s | td first={e0:.4f} eV t_td4={ttd:.1f}s")
                        if approx == "tddft":
                            t = time.perf_counter(); lm, okm = lowest(td, device, approx, -1)
                            line += f" | A-B={lm*27.211386245988:.4f} eV conv={okm} t={time.perf_counter()-t:.1f}s"
                print(line, flush=True)

if __name__ == "__main__":
    device = sys.argv[1]
    mols = sys.argv[2].split(",")
    methods = [tuple(m.split(":")) if ":" in m else (m, None) for m in sys.argv[3].split(",")]
    methods = [(m, b if b else None) for m, b in methods]
    solvents = [None if s == "gas" else s for s in sys.argv[4].split(",")]
    main(device, mols, methods, solvents)
