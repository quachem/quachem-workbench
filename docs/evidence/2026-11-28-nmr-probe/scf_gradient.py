import warnings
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
for grad in (1e-6, 1e-7):
    iso, conv = {}, {}
    for device in ("cpu", "gpu"):
        mol = gto.M(atom=ACETONE, basis="pcsseg-1", verbose=0)
        if device == "cpu":
            mf = dft.RKS(mol, xc="b3lyp")
        else:
            from gpu4pyscf.dft import rks
            mf = rks.RKS(mol, xc="b3lyp")
        mf.grids.level = 3; mf.conv_tol = 1e-10; mf.conv_tol_grad = grad; mf.max_cycle = 100
        mf.kernel()
        conv[device] = mf.converged
        if device == "cpu":
            from pyscf.prop import nmr
            t = np.asarray(nmr.RKS(mf).kernel())
        else:
            from gpu4pyscf.properties import shielding
            d, p = shielding.eval_shielding(mf); t = np.asarray((d + p).get())
        iso[device] = np.trace(t, axis1=1, axis2=2) / 3
    print(f"conv_tol 1e-10 conv_tol_grad {grad:g}: converged {conv}, max |d iso| "
          f"{np.abs(iso['cpu'] - iso['gpu']).max():.2e} ppm", flush=True)
