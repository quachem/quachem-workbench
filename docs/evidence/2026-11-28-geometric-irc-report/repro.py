"""Minimal reproduction: geomeTRIC 1.1.1 IRC through a custom engine (PySCF 2.15.1)."""
from pyscf import gto, scf
from pyscf.geomopt import geometric_solver

# HF/def2-SVP saddle point of HCN <-> HNC from the workbench's probe of 2026-11-27 (TRIC search).
TS = "C -0.0198 0.1311 0\nN 1.1066 -0.1692 0\nH 0.4931 1.1684 0"
mf = scf.RHF(gto.M(atom=TS, basis="def2-svp", verbose=0))
geometric_solver.kernel(mf, irc=True, hessian=True, maxsteps=50)
