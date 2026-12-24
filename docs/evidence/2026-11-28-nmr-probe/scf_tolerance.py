"""Acetone B3LYP/pcSseg-1 GIAO shieldings on the CPU and the GPU at SCF conv_tol 1e-9 and 1e-12
and grid levels 3 and 5: the largest CPU-GPU isotropic difference. Runs in the engine image."""
import sys, warnings
import numpy as np
warnings.filterwarnings("ignore")
from pyscf import dft, gto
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
for tol, level in ((1e-9, 3), (1e-12, 3), (1e-12, 5)):
    out = {}
    for device in ("cpu", "gpu"):
        mol = gto.M(atom=ACETONE, basis="pcsseg-1", verbose=0)
        if device == "cpu":
            mf = dft.RKS(mol, xc="b3lyp")
        else:
            from gpu4pyscf.dft import rks
            mf = rks.RKS(mol, xc="b3lyp")
        mf.grids.level = level; mf.conv_tol = tol; mf.kernel()
        if device == "cpu":
            from pyscf.prop import nmr
            t = np.asarray(nmr.RKS(mf).kernel())
        else:
            from gpu4pyscf.properties import shielding
            d, p = shielding.eval_shielding(mf); t = np.asarray((d + p).get())
        out[device] = (np.trace(t, axis1=1, axis2=2) / 3, float(mf.e_tot))
    d = np.abs(out["cpu"][0] - out["gpu"][0])
    print(f"conv_tol {tol:g} grid {level}: max |d iso| {d.max():.2e} ppm at atom {d.argmax()}, dE {abs(out['cpu'][1]-out['gpu'][1]):.1e}", flush=True)
