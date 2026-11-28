"""Engine probe for the spectroscopy and transition-state design (2026-11-28).

Runs in the engine image (PySCF 2.15.1, GPU4PySCF 1.9.2, pyscf-properties 4eee5a4,
geomeTRIC 1.1.1). Checks what each engine supports; it is not a validation run.
"""
import sys
import time
import traceback
import warnings

import numpy as np

warnings.filterwarnings("ignore")
from pyscf import dft, gto, scf  # noqa: E402

HARTREE_EV = 27.211386245988

FORMALDEHYDE = """
C 0.000000 0.000000 -0.528500
O 0.000000 0.000000 0.677500
H 0.000000 0.934400 -1.111500
H 0.000000 -0.934400 -1.111500
"""
METHANE = """
C 0.000000 0.000000 0.000000
H 0.629118 0.629118 0.629118
H -0.629118 -0.629118 0.629118
H -0.629118 0.629118 -0.629118
H 0.629118 -0.629118 -0.629118
"""
# HCN <-> HNC transition-state guess: H bridging C and N.
HCN_TS_GUESS = """
C 0.000000 0.000000 0.000000
N 1.180000 0.000000 0.000000
H 0.590000 1.050000 0.000000
"""

GPU = "--gpu" in sys.argv


def to_np(x):
    if isinstance(x, (list, tuple)):
        return np.array([to_np(v) for v in x])
    return np.asarray(x.get() if hasattr(x, "get") else x)


def section(title):
    print(f"\n=== {title} ===", flush=True)


def mol(atom, basis):
    return gto.M(atom=atom, basis=basis, verbose=0)


def build(atom, xc, basis, device):
    if xc in ("wb97x-3c", "r2scan-3c"):
        m = dft.RKS(gto.M(atom=atom, verbose=0)).dft3c(xc).mol
        basis_used = "method"
    else:
        m = mol(atom, basis)
        basis_used = basis
    if device == "cpu":
        mf = dft.RKS(m, xc=xc) if xc != "hf" else scf.RHF(m)
        if xc in ("wb97x-3c", "r2scan-3c"):
            mf = dft.RKS(gto.M(atom=atom, verbose=0)).dft3c(xc)
    else:
        from gpu4pyscf.dft import rks
        from gpu4pyscf import scf as gscf
        mf = rks.RKS(m, xc=xc) if xc != "hf" else gscf.RHF(m)
    if hasattr(mf, "grids"):
        mf.grids.level = 3
    mf.conv_tol = 1e-10
    return mf, basis_used


def tddft(atom, xc, basis, device, tda=False, singlet=True, nstates=5):
    mf, _ = build(atom, xc, basis, device)
    t0 = time.perf_counter()
    mf.kernel()
    t1 = time.perf_counter()
    td = mf.TDA() if tda else mf.TDDFT()
    td.nstates = nstates
    td.singlet = singlet
    td.conv_tol = 1e-8
    td.kernel()
    t2 = time.perf_counter()
    e = to_np(td.e) * HARTREE_EV
    f = to_np(td.oscillator_strength()) if singlet else np.zeros_like(e)
    conv = to_np(td.converged)
    return e, f, conv.all(), t1 - t0, t2 - t1


def run_td_cases():
    section("TDDFT/TDA on formaldehyde, def2-SVP unless method-defined, 5 states")
    cases = [("camb3lyp", "def2-svp"), ("pbe0", "def2-svp"), ("b3lyp", "def2-svp"),
             ("wb97x-3c", None), ("r2scan-3c", None), ("hf", "def2-svp")]
    for xc, basis in cases:
        for tda in (False, True):
            label = f"{xc}/{basis or 'method basis'} {'TDA' if tda else 'TDDFT'}"
            results = {}
            for device in (["cpu", "gpu"] if GPU else ["cpu"]):
                try:
                    results[device] = tddft(FORMALDEHYDE, xc, basis, device, tda=tda)
                    e, f, conv, tscf, ttd = results[device]
                    print(f"{label} [{device}] converged={conv} scf {tscf:.1f}s td {ttd:.1f}s")
                    print("   E/eV " + " ".join(f"{x:.4f}" for x in e))
                    print("   f    " + " ".join(f"{x:.4f}" for x in f))
                except Exception as exc:
                    print(f"{label} [{device}] FAILED {type(exc).__name__}: {exc}")
            if "cpu" in results and "gpu" in results:
                de = np.abs(results["cpu"][0] - results["gpu"][0]).max()
                df = np.abs(results["cpu"][1] - results["gpu"][1]).max()
                print(f"   CPU-GPU max |dE| {de:.2e} eV, max |df| {df:.2e}")
    section("Triplets, CAM-B3LYP/def2-SVP TDDFT")
    for device in (["cpu", "gpu"] if GPU else ["cpu"]):
        try:
            e, f, conv, tscf, ttd = tddft(FORMALDEHYDE, "camb3lyp", "def2-svp", device,
                                         singlet=False)
            print(f"[{device}] converged={conv} E/eV " + " ".join(f"{x:.4f}" for x in e))
        except Exception as exc:
            print(f"[{device}] FAILED {type(exc).__name__}: {exc}")


def nmr_cpu(atom, xc, basis):
    from pyscf.prop import nmr
    mf, _ = build(atom, xc, basis, "cpu")
    mf.kernel()
    t0 = time.perf_counter()
    obj = nmr.RHF(mf) if xc == "hf" else nmr.RKS(mf)
    tensors = obj.kernel()
    return np.asarray(tensors), time.perf_counter() - t0


def nmr_gpu(atom, xc, basis):
    from gpu4pyscf.properties import shielding
    mf, _ = build(atom, xc, basis, "gpu")
    mf.kernel()
    t0 = time.perf_counter()
    d, p = shielding.eval_shielding(mf)
    return np.asarray((d + p).get()), time.perf_counter() - t0


def iso(t):
    return np.trace(t, axis1=1, axis2=2) / 3


def run_nmr_cases():
    section("NMR shielding (GIAO), methane")
    for xc, basis in (("hf", "def2-svp"), ("b3lyp", "def2-svp"), ("pbe0", "def2-svp"),
                      ("camb3lyp", "def2-svp"), ("wb97x-3c", None), ("r2scan-3c", None),
                      ("wb97x-v", "def2-svp")):
        cpu = gpu = None
        try:
            cpu, tc = nmr_cpu(METHANE, xc, basis)
            print(f"{xc} [cpu] {tc:.1f}s iso C {iso(cpu)[0]:.3f} H {iso(cpu)[1]:.3f} ppm")
        except Exception as exc:
            print(f"{xc} [cpu] FAILED {type(exc).__name__}: {exc}")
        if GPU:
            try:
                gpu, tg = nmr_gpu(METHANE, xc, basis)
                print(f"{xc} [gpu] {tg:.1f}s iso C {iso(gpu)[0]:.3f} H {iso(gpu)[1]:.3f} ppm")
            except Exception as exc:
                print(f"{xc} [gpu] FAILED {type(exc).__name__}: {str(exc)[:200]}")
        if cpu is not None and gpu is not None:
            print(f"   CPU-GPU max |d sigma_iso| {np.abs(iso(cpu) - iso(gpu)).max():.2e} ppm")


def run_ts_case():
    section("TS search, HCN <-> HNC, HF/def2-SVP on CPU, geomeTRIC transition=True")
    from pyscf.geomopt.geometric_solver import kernel as geometric_kernel
    from pyscf.hessian import thermo
    m = mol(HCN_TS_GUESS, "def2-svp")
    mf = scf.RHF(m)
    mf.conv_tol = 1e-10
    evals = []
    t0 = time.perf_counter()
    try:
        conv, ts = geometric_kernel(mf, transition=True, hessian=True, maxsteps=100,
                                    callback=lambda env: evals.append(float(env["energy"])))
        print(f"converged={conv} gradient evaluations={len(evals)} "
              f"time {time.perf_counter() - t0:.1f}s E={evals[-1]:.8f}")
        print(ts.atom_coords(unit="Angstrom").round(4))
        mf2 = scf.RHF(ts)
        mf2.conv_tol = 1e-10
        mf2.kernel()
        h = mf2.Hessian().kernel()
        freq = thermo.harmonic_analysis(ts, h)["freq_wavenumber"]
        print("frequencies cm-1:", np.round(freq, 1))
    except Exception:
        traceback.print_exc()
        return
    section("IRC from the TS, both directions")
    evals.clear()
    t0 = time.perf_counter()
    try:
        mf3 = scf.RHF(ts)
        mf3.conv_tol = 1e-10
        coords = []
        conv, end = geometric_kernel(
            mf3, irc=True, hessian=True, maxsteps=200,
            callback=lambda env: (evals.append(float(env["energy"])),
                                  coords.append(np.array(env["coords"]).reshape(-1, 3))))
        print(f"converged={conv} evaluations={len(evals)} time {time.perf_counter() - t0:.1f}s")
        print("first/min/last energy", evals[0], min(evals), evals[-1])
        print("final geometry (A):")
        print(end.atom_coords(unit="Angstrom").round(4))
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    import pyscf, geometric  # noqa
    from importlib.metadata import version
    print("pyscf", pyscf.__version__, "gpu4pyscf", version("gpu4pyscf-cuda12x"),
          "geometric", geometric.__version__, "gpu run" if GPU else "cpu only")
    run_td_cases()
    run_nmr_cases()
    if not GPU:
        run_ts_case()
