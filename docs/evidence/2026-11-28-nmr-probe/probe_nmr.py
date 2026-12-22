"""NMR probe for the NMR plan (2026-11-28). Runs in the engine image. Not a validation run.
TMS and acetone (literal geometries below), B3LYP and PBE0 on CPU and GPU, CAM-B3LYP and HF on
the CPU, pcSseg-1 and pcSseg-2, grid level 3, SCF conv_tol 1e-9."""
import inspect, sys, time, traceback, warnings
import numpy as np
warnings.filterwarnings("ignore")
from pyscf import dft, gto, scf

TMS = """Si 0 0 0
C 1.0806 1.0806 1.0806
C -1.0806 -1.0806 1.0806
C -1.0806 1.0806 -1.0806
C 1.0806 -1.0806 -1.0806
H 1.7290 0.4644 1.7290
H 0.4644 1.7290 1.7290
H 1.7290 1.7290 0.4644
H -1.7290 -0.4644 1.7290
H -0.4644 -1.7290 1.7290
H -1.7290 -1.7290 0.4644
H -1.7290 0.4644 -1.7290
H -0.4644 1.7290 -1.7290
H -1.7290 1.7290 -0.4644
H 1.7290 -0.4644 -1.7290
H 0.4644 -1.7290 -1.7290
H 1.7290 -1.7290 -0.4644"""
ACETONE = """C 0.000 0.000 0.180
O 0.000 0.000 1.395
C 0.000 1.285 -0.610
C 0.000 -1.285 -0.610
H 0.000 2.135 0.070
H 0.880 1.335 -1.260
H -0.880 1.335 -1.260
H 0.000 -2.135 0.070
H 0.880 -1.335 -1.260
H -0.880 -1.335 -1.260"""


def scf_object(atom, xc, basis, device):
    mol = gto.M(atom=atom, basis=basis, verbose=0)
    if device == "cpu":
        mf = scf.RHF(mol) if xc == "hf" else dft.RKS(mol, xc=xc)
    else:
        from gpu4pyscf.dft import rks
        mf = rks.RKS(mol, xc=xc)
    if hasattr(mf, "grids"):
        mf.grids.level = 3
    mf.conv_tol = 1e-9
    return mf


def shield(atom, xc, basis, device):
    mf = scf_object(atom, xc, basis, device)
    t0 = time.perf_counter(); mf.kernel(); t1 = time.perf_counter()
    if device == "cpu":
        from pyscf.prop import nmr
        obj = nmr.RHF(mf) if xc == "hf" else nmr.RKS(mf)
        print(f"   cpu CPHF settings: conv_tol={getattr(obj, 'conv_tol', None)} "
              f"max_cycle_cphf={getattr(obj, 'max_cycle_cphf', None)} cphf={getattr(obj, 'cphf', None)}")
        t = np.asarray(obj.kernel())
    else:
        from gpu4pyscf.properties import shielding
        d, p = shielding.eval_shielding(mf)
        t = np.asarray((d + p).get())
    return np.trace(t, axis1=1, axis2=2) / 3, mf.mol.nao, t1 - t0, time.perf_counter() - t1


if __name__ == "__main__":
    gpu = "--gpu" in sys.argv
    from pyscf.prop.nmr import rhf as nmr_rhf
    print("pyscf.prop.nmr.rhf solve_mo1 source (convergence reporting):")
    print(inspect.getsource(nmr_rhf.solve_mo1)[:3000])
    if gpu:
        from gpu4pyscf.properties import shielding
        print("gpu4pyscf eval_shielding signature:", inspect.signature(shielding.eval_shielding))
    for name, atom in (("TMS", TMS), ("acetone", ACETONE)):
        for basis in ("pcsseg-1", "pcsseg-2"):
            for xc in ("b3lyp", "pbe0", "camb3lyp", "hf"):
                rows = {}
                for device in (("cpu", "gpu") if gpu and xc in ("b3lyp", "pbe0") else ("cpu",)):
                    try:
                        iso, nao, ts, tn = shield(atom, xc, basis, device)
                        rows[device] = iso
                        print(f"{name} {basis} {xc} [{device}] nao={nao} scf {ts:.1f}s nmr {tn:.1f}s")
                        print("   iso " + " ".join(f"{x:.4f}" for x in iso))
                    except Exception as exc:
                        print(f"{name} {basis} {xc} [{device}] FAILED {type(exc).__name__}: {str(exc)[:300]}")
                        traceback.print_exc(limit=3)
                if len(rows) == 2:
                    print(f"   CPU-GPU max |d sigma_iso| {np.abs(rows['cpu'] - rows['gpu']).max():.2e} ppm")
    # A PCM SCF object: does either engine refuse it, or ignore the solvent response?
    for device in (("cpu", "gpu") if gpu else ("cpu",)):
        try:
            mf = scf_object(ACETONE, "b3lyp", "pcsseg-1", device).PCM()
            mf.with_solvent.method = "IEF-PCM"; mf.with_solvent.solvent = "chloroform"
            mf.kernel()
            if device == "cpu":
                from pyscf.prop import nmr
                t = np.asarray(nmr.RKS(mf).kernel())
            else:
                from gpu4pyscf.properties import shielding
                d, p = shielding.eval_shielding(mf); t = np.asarray((d + p).get())
            print(f"PCM chloroform [{device}] ran: iso " + " ".join(f"{x:.4f}" for x in np.trace(t, axis1=1, axis2=2) / 3))
        except Exception as exc:
            print(f"PCM chloroform [{device}] FAILED {type(exc).__name__}: {str(exc)[:300]}")
