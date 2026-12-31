# Triplet (external) stability of the restricted wB97X-3c ground state, by PySCF's own analysis.
import time

from pyscf import dft, gto
from pyscf.dft import dft3c

XYZ = {"formaldehyde (control)": "C 0 0 -0.6; O 0 0 0.6; H 0.935 0 -1.18; H -0.935 0 -1.18",
"nitroxyl": "O 0.1116547300 0 1.1401777800; N -0.2369488600 0 -0.0189935500; H 0.6252939300 0 -0.6211844200",
"criegee_intermediate": "C -1.13346376 0.24579986 0; O -0.06463761 -0.45004618 0; O 1.11010432 0.20292766 0; H -2.04576274 -0.32760417 0; H -1.05059381 1.32285744 0"}
for name, xyz in XYZ.items():
    t = time.time()
    mf = dft3c.dft3c(dft.RKS(gto.M(atom=xyz, verbose=0)), "wb97x-3c")
    mf.conv_tol = 1e-10; e = mf.kernel()
    print("RESULT", name, type(mf).__name__, mf.xc, mf.mol.basis if isinstance(mf.mol.basis, str) else "", "functions", mf.mol.nao, "core potentials", bool(mf.mol.has_ecp()), "E", e, mf.converged, flush=True)
    r = mf.stability(internal=False, external=True, return_status=True)
    print("RESULT", name, "external stable", r[3], round(time.time()-t), "s", flush=True)
