# IRC with a custom engine fails at optimize.py:1291 because the molecule has no topology

**Versions:** geomeTRIC 1.1.1, PySCF 2.15.1, Python 3.12.3, in a Linux container.

Running an IRC through PySCF's geomeTRIC interface fails before the first step:

```python
from pyscf import gto, scf
from pyscf.geomopt import geometric_solver

# HF/def2-SVP saddle point of HCN <-> HNC
TS = "C -0.0198 0.1311 0\nN 1.1066 -0.1692 0\nH 0.4931 1.1684 0"
mf = scf.RHF(gto.M(atom=TS, basis="def2-svp", verbose=0))
geometric_solver.kernel(mf, irc=True, hessian=True, maxsteps=50)
```

```
Traceback (most recent call last):
  File "/r/repro.py", line 8, in <module>
    geometric_solver.kernel(mf, irc=True, hessian=True, maxsteps=50)
  File "/opt/venv/lib/python3.12/site-packages/pyscf/geomopt/geometric_solver.py", line 162, in kernel
    geometric.optimize.run_optimizer(customengine=engine, input=tmpf,
  File "/opt/venv/lib/python3.12/site-packages/geometric/optimize.py", line 1291, in run_optimizer
    if params.irc and len(M.molecules) == 1 and coordsys == 'tric':
                          ^^^^^^^^^^^
  File "/opt/venv/lib/python3.12/site-packages/geometric/molecule.py", line 1322, in __getattr__
    return getattr(super(Molecule, self), key)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AttributeError: 'super' object has no attribute 'molecules'
```

The molecule that `get_molecule_engine` returns for a custom engine has no topology built, so `M.molecules` falls through to `Molecule.__getattr__` at `molecule.py` line 1322 and raises.

As a workaround we call `M.build_topology()` on that molecule before `run_optimizer` continues (we wrap `get_molecule_engine`). With it, the IRC runs in both directions and ends at HCN and HNC.

Would you prefer building the topology for custom engines in `get_molecule_engine`, or guarding the check at line 1291? We are happy to test a fix.
