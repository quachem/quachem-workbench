"""Exact full-TDDFT roots of benzene B3LYP/def2-SVP from the full A and B matrices (CPU), against
the Davidson solver with several MAX_SPACE_INC values. Usage: python exact.py nstates inc1,inc2,..."""
import sys
import numpy as np
from pyscf import gto, dft
from pyscf.tdscf import _lr_eig

H2EV = 27.211386245988
nstates = int(sys.argv[1])
incs = sys.argv[2].split(",")
xc = sys.argv[3] if len(sys.argv) > 3 else "b3lyp"
lines = open("./benzene.xyz").read().splitlines()[2:]
atom = [(l.split()[0], tuple(float(v) for v in l.split()[1:4])) for l in lines if l.strip()]
mol = gto.M(atom=atom, basis="def2-svp", verbose=0)
mf = dft.RKS(mol, xc=xc)
mf.conv_tol = 1e-9
mf.kernel()
td = mf.TDDFT()
a, b = td.get_ab()
nocc, nvir = a.shape[:2]
a = a.reshape(nocc * nvir, -1)
b = b.reshape(nocc * nvir, -1)
# omega^2 are the eigenvalues of (A-B)^(1/2) (A+B) (A-B)^(1/2)
w, u = np.linalg.eigh(a - b)
s = u @ np.diag(np.sqrt(w)) @ u.T
exact = np.sqrt(np.linalg.eigvalsh(s @ (a + b) @ s))[: nstates + 4] * H2EV
print("exact:", np.round(exact, 5).tolist())
for inc in incs:
    _lr_eig.MAX_SPACE_INC = None if inc == "none" else int(inc)
    t = mf.TDDFT()
    t.nstates = nstates
    t.conv_tol = 1e-5
    t.max_cycle = 100
    t.kernel()
    e = np.asarray(t.e) * H2EV
    missing = [round(x, 4) for x in exact[:nstates] if np.min(np.abs(e - x)) > 1e-3]
    print(f"MAX_SPACE_INC={inc}: max|dE| over matched = "
          f"{np.max(np.abs(np.sort(e) - exact[:nstates])):.2e}  missing={missing}")
