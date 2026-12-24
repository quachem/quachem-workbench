"""Benzene B3LYP/def2-SVP full TDDFT, 8 roots, CPU (PySCF) against GPU (GPU4PySCF).
Usage: python repro.py cpu|gpu [nstates] [xc] [tda]"""
import sys
import numpy as np
from pyscf import gto

device = sys.argv[1]
nstates = int(sys.argv[2]) if len(sys.argv) > 2 else 8
xc = sys.argv[3] if len(sys.argv) > 3 else "b3lyp"
tda = len(sys.argv) > 4 and sys.argv[4] == "tda"
lines = open("./benzene.xyz").read().splitlines()[2:]
atom = [(l.split()[0], tuple(float(v) for v in l.split()[1:4])) for l in lines if l.strip()]
mol = gto.M(atom=atom, basis="def2-svp", verbose=0)
if device == "cpu":
    from pyscf import dft
    mf = dft.RKS(mol, xc=xc)
else:
    from gpu4pyscf.dft import rks
    mf = rks.RKS(mol, xc=xc)
mf.conv_tol = 1e-9
mf.grids.level = 3
mf.kernel()
import os
if os.environ.get("SPACE_INC"):
    v = os.environ["SPACE_INC"]; v = None if v == "none" else int(v)
    if device == "cpu":
        from pyscf.tdscf import _lr_eig
    else:
        from gpu4pyscf.tdscf import _lr_eig
    _lr_eig.MAX_SPACE_INC = v
    print("MAX_SPACE_INC =", v)
td = mf.TDA() if tda else mf.TDDFT()
td.nstates = nstates
td.conv_tol = 1e-5
td.max_cycle = 100
if os.environ.get("TDVERBOSE"): td.verbose = int(os.environ["TDVERBOSE"])
td.kernel()
e = np.asarray(td.e.get() if hasattr(td.e, "get") else td.e) * 27.211386245988
f = td.oscillator_strength(gauge="length")
f = np.asarray(f.get() if hasattr(f, "get") else f)
conv = np.asarray(td.converged.get() if hasattr(td.converged, "get") else td.converged)
print(f"{device} {xc} {'tda' if tda else 'tddft'} nstates={nstates} E_scf={mf.e_tot:.10f}")
for k, (ek, fk, ck) in enumerate(zip(e, f, conv), 1):
    print(f"  {k:2d} {ek:10.5f} eV  f={fk:8.5f}  conv={bool(ck)}")
