"""PCM excitation probe for the UV-Vis plan (2026-11-28). Runs in the engine image.
Formaldehyde (the 2026-11-27 probe geometry), def2-SVP or the method's own basis, 5 singlets,
IEF-PCM in ethanol, default TD tolerance (1e-5). Not a validation run."""
import sys, time, traceback, warnings
import numpy as np
warnings.filterwarnings("ignore")
from pyscf import dft, gto, scf

EV = 27.211386245988
FORMALDEHYDE = """C 0 0 -0.5285
O 0 0 0.6775
H 0 0.9344 -1.1115
H 0 -0.9344 -1.1115"""


def to_np(x):
    return np.asarray(x.get() if hasattr(x, "get") else x)


def scf_object(xc, device):
    if xc == "wb97x-3c":
        mol = dft.RKS(gto.M(atom=FORMALDEHYDE, verbose=0)).dft3c(xc).mol
    else:
        mol = gto.M(atom=FORMALDEHYDE, basis="def2-svp", verbose=0)
    if device == "cpu":
        mf = scf.RHF(mol) if xc == "hf" else dft.RKS(mol, xc=xc)
        if xc == "wb97x-3c":
            mf = dft.RKS(gto.M(atom=FORMALDEHYDE, verbose=0)).dft3c(xc)
    else:
        from gpu4pyscf import scf as gscf
        from gpu4pyscf.dft import rks
        mf = gscf.RHF(mol) if xc == "hf" else rks.RKS(mol, xc=xc)
    if hasattr(mf, "grids"):
        mf.grids.level = 3
    mf.conv_tol = 1e-9
    return mf


def run(xc, device, solvent, approx, equilibrium=None):
    mf = scf_object(xc, device)
    if solvent:
        mf = mf.PCM()
        mf.with_solvent.method = "IEF-PCM"
        mf.with_solvent.solvent = solvent
    t0 = time.perf_counter(); mf.kernel(); t1 = time.perf_counter()
    kw = {"equilibrium_solvation": bool(equilibrium)} if solvent else {}
    if approx == "tda":
        td = mf.TDA(**kw)
    elif xc == "hf":
        td = mf.TDHF(**kw)
    else:
        td = mf.TDDFT(**kw)
    td.nstates = 5
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        td.kernel()
    for w in caught:
        print("   WARNING:", str(w.message)[:300])
    t2 = time.perf_counter()
    eps = info = None
    if solvent:
        sol = td.with_solvent  # the solvent object the TD calculation used
        eps = sol.get_eps() if hasattr(sol, "get_eps") else sol.eps
        info = (f"solvent used by TD: equilibrium_solvation={sol.equilibrium_solvation}"
                f" eps={eps} eps_optical={sol.get_eps_optical()} (attributes: eps={sol.eps} eps_optical={sol.eps_optical})")
    return (to_np(td.e) * EV, to_np(td.oscillator_strength()), bool(np.all(to_np(td.converged))),
            t1 - t0, t2 - t1, eps, info)


if __name__ == "__main__":
    gpu = "--gpu" in sys.argv
    from pyscf.solvent import _solvent_data
    print("ethanol row (n, n25, alpha, beta, gamma, epsilon, phi, psi):", _solvent_data.solvent_db["ethanol"])
    for xc in ("camb3lyp", "pbe0", "b3lyp", "wb97x-3c", "hf"):
        for approx in ("tddft", "tda"):
            for solvent, equilibrium in ((None, None), ("ethanol", None), ("ethanol", True)):
                if equilibrium and not (xc == "camb3lyp" and approx == "tddft"):
                    continue
                rows = {}
                for device in (("cpu", "gpu") if gpu else ("cpu",)):
                    label = f"{xc} {approx} {solvent or 'gas'}{' equilibrium=True' if equilibrium else ''} [{device}]"
                    try:
                        rows[device] = run(xc, device, solvent, approx, equilibrium)
                        e, f, conv, ts, tt, eps, info = rows[device]
                        print(f"{label} converged={conv} scf {ts:.1f}s td {tt:.1f}s eps={eps}")
                        if info:
                            print("   " + info)
                        print("   E/eV " + " ".join(f"{x:.5f}" for x in e))
                        print("   f    " + " ".join(f"{x:.5f}" for x in f))
                    except Exception as exc:
                        print(f"{label} FAILED {type(exc).__name__}: {str(exc)[:300]}")
                        traceback.print_exc(limit=3)
                if len(rows) == 2:
                    print(f"   CPU-GPU max |dE| {np.abs(rows['cpu'][0] - rows['gpu'][0]).max():.2e} eV,"
                          f" max |df| {np.abs(rows['cpu'][1] - rows['gpu'][1]).max():.2e}")
