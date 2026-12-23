import warnings
warnings.filterwarnings("ignore")
from gpu4pyscf.dft import rks
from pyscf import gto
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
for tol in (1e-12, 1e-11, 1e-10):
    for cycles in (50, 100):
        mol = gto.M(atom=ACETONE, basis="pcsseg-1", verbose=0)
        mf = rks.RKS(mol, xc="b3lyp"); mf.grids.level = 3; mf.conv_tol = tol; mf.max_cycle = cycles
        e = []
        mf.callback = lambda env: e.append(float(env["e_tot"]))
        mf.kernel()
        tail = " ".join(f"{x - e[-1]:.1e}" for x in e[-6:])
        print(f"tol {tol:g} max_cycle {cycles}: converged={mf.converged} cycles={len(e)} last dE: {tail}", flush=True)
