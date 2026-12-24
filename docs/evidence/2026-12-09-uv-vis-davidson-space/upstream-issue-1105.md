Posted as [pyscf/gpu4pyscf#1105](https://github.com/pyscf/gpu4pyscf/issues/1105) on 12 December 2026, with the developer's approval. It was open with no comments on 23 December 2026. The draft it was posted from:

Title: TDDFT on GPU misses benzene's bright E1u pair since MAX_SPACE_INC = None

GPU4PySCF 1.9.2 (and master) sets `MAX_SPACE_INC = None` in `gpu4pyscf/tdscf/_lr_eig.py` (PR #704). With that, `real_eig` and `eigh` follow only `nroots` Ritz vectors, and a root whose Ritz value starts above them is never expanded. For benzene with B3LYP/def2-SVP and `nstates=8`, the GPU result has no E1u pair at 7.33 eV (f = 0.59 each) and converges to higher states instead. PySCF 2.15.1 on the CPU finds the pair, and loses it too when its `MAX_SPACE_INC` is set to None. Setting `MAX_SPACE_INC = 20` on the GPU gives the CPU result.

The initial guess has 10 vectors here (the 8 lowest orbital gaps plus their degenerate partners, `deg_eia_thresh`), but only 8 Ritz vectors are kept after the first iteration, so the degenerate set is cut.

Reproduction (PySCF 2.15.1, GPU4PySCF 1.9.2, CUDA 12):

```python
"""Benzene B3LYP/def2-SVP full TDDFT with 8 roots: GPU4PySCF misses the bright E1u pair that
PySCF finds, and finds it with MAX_SPACE_INC = 20 (PySCF's value).
Run in an image with PySCF 2.15.1 and GPU4PySCF 1.9.2: python repro.py"""
import numpy as np
import pyscf
from pyscf import gto, dft
import gpu4pyscf
from gpu4pyscf.dft import rks
from gpu4pyscf.tdscf import _lr_eig

# QUESTDB benzene.xyz (CC3(Full)/aug-cc-pVTZ), commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f
ATOM = """C 0.00000000 1.39250263 0.00000000
C -1.20594266 0.69625132 0.00000000
C -1.20594266 -0.69625132 0.00000000
C 0.00000000 -1.39250263 0.00000000
C 1.20594266 -0.69625132 0.00000000
C 1.20594266 0.69625132 0.00000000
H -2.14171592 1.23652026 0.00000000
H -2.14171592 -1.23652026 0.00000000
H 0.00000000 -2.47304053 0.00000000
H 2.14171592 -1.23652026 0.00000000
H 2.14171592 1.23652026 0.00000000
H 0.00000000 2.47304053 0.00000000"""
H2EV = 27.211386245988


def show(label, td):
    e = np.asarray(td.e.get() if hasattr(td.e, "get") else td.e) * H2EV
    f = td.oscillator_strength(gauge="length")
    f = np.asarray(f.get() if hasattr(f, "get") else f)
    print(label, " ".join(f"{x:.4f}({y:.3f})" for x, y in zip(e, f)))


print("pyscf", pyscf.__version__, "gpu4pyscf", gpu4pyscf.__version__)
mol = gto.M(atom=ATOM, basis="def2-svp", verbose=0)
cpu = dft.RKS(mol, xc="b3lyp").run(conv_tol=1e-9)
gpu = rks.RKS(mol, xc="b3lyp").run(conv_tol=1e-9)
show("CPU                    ", cpu.TDDFT().run(nstates=8))
print("GPU MAX_SPACE_INC =", _lr_eig.MAX_SPACE_INC)
show("GPU default            ", gpu.TDDFT().run(nstates=8))
_lr_eig.MAX_SPACE_INC = 20
show("GPU MAX_SPACE_INC = 20 ", gpu.TDDFT().run(nstates=8))
```

Output:

```
pyscf 2.15.1 gpu4pyscf 1.9.2
CPU                     5.5247(0.000) 6.2697(0.000) 7.3325(0.593) 7.3325(0.593) 7.5857(0.000) 7.5857(0.000) 7.7669(0.000) 7.8707(0.000)
GPU MAX_SPACE_INC = None
GPU default             5.5247(0.000) 6.2697(0.000) 7.5857(0.000) 7.5857(0.000) 7.7669(0.000) 7.8707(0.000) 7.8707(0.000) 7.8815(0.008)
GPU MAX_SPACE_INC = 20  5.5247(0.000) 6.2697(0.000) 7.3325(0.593) 7.3325(0.593) 7.5857(0.000) 7.5857(0.000) 7.7669(0.000) 7.8707(0.000)
```

A full diagonalisation of `td.get_ab()` gives 5.5247, 6.2697, 7.3325, 7.3325, 7.5857 eV for the lowest five roots.

Would you consider restoring a default above `nroots`, or always keeping at least the initial-guess vectors in the tracked set?
