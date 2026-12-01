import numpy as np
import pytest
from pyscf import dft, gto
from pyscf.dft import numint

from qchem_workbench.runner.overlap import overlap_lambda

# Ethylene above tetrafluoroethylene at 5 Å: a standard intermolecular charge-transfer case
# (Dreuw, Weisman and Head-Gordon, J. Chem. Phys. 2003, 119, 2943).
C2H4_C2F4 = """C 0 0.667 0
C 0 -0.667 0
H 0.923 1.237 0
H -0.923 1.237 0
H 0.923 -1.237 0
H -0.923 -1.237 0
C 0 0.665 5.0
C 0 -0.665 5.0
F 1.08 1.38 5.0
F -1.08 1.38 5.0
F 1.08 -1.38 5.0
F -1.08 -1.38 5.0"""


def tddft(atom, xc="b3lyp", nstates=6):
    mf = dft.RKS(gto.M(atom=atom, basis="def2-svp", verbose=0), xc=xc)
    mf.grids.level = 3
    mf.kernel()
    td = mf.TDDFT()
    td.nstates = nstates
    td.kernel()
    return mf, td


def test_lambda_matches_a_direct_evaluation_on_a_finer_grid_for_formaldehyde():
    formaldehyde = ("C 0 0 -0.5285\nO 0 0 0.6775\n"
                    "H 0 0.9344 -1.1115\nH 0 -0.9344 -1.1115")
    mf, td = tddft(formaldehyde, nstates=3)
    fast = overlap_lambda(mf, td.xy, "tddft")
    grids = dft.gen_grid.Grids(mf.mol)
    grids.level = 5
    grids.build()
    phi = np.abs(numint.eval_ao(mf.mol, grids.coords) @ mf.mo_coeff)
    occ, vir = mf.mo_occ > 0, mf.mo_occ == 0
    o = (phi[:, occ] * grids.weights[:, None]).T @ phi[:, vir]
    ref = []
    for x, y in td.xy:
        k2 = (x + y) ** 2
        ref.append(float((k2 * o).sum() / k2.sum()))
    assert fast == pytest.approx(ref, abs=2e-3)


def test_the_charge_transfer_state_of_the_ethylene_tetrafluoroethylene_pair_has_lambda_below_0_3():
    mf, td = tddft(C2H4_C2F4)
    lam = overlap_lambda(mf, td.xy, "tddft")
    assert min(lam) < 0.3 and max(lam) > 0.5
