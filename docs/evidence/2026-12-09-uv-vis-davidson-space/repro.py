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
