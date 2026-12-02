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


WATER = "O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692"


def test_lambda_is_the_same_to_1e_12_with_many_grid_blocks_as_with_one():
    mf, td = tddft(WATER, nstates=3)
    one = overlap_lambda(mf, td.xy, "tddft")
    del mf._qcw_overlap_matrix
    many = overlap_lambda(mf, td.xy, "tddft", block_size=1000)
    assert many == pytest.approx(one, abs=1e-12)


def test_tda_lambda_uses_x_alone_whether_y_is_zero_none_or_absent():
    mf = dft.RKS(gto.M(atom=WATER, basis="def2-svp", verbose=0), xc="b3lyp")
    mf.grids.level = 3
    mf.kernel()
    td = mf.TDA()
    td.nstates = 3
    td.kernel()
    nocc = int((mf.mo_occ > 0).sum())
    lam = overlap_lambda(mf, td.xy, "tda")
    assert lam == pytest.approx(overlap_lambda(mf, [(x, None) for x, _ in td.xy], "tda"),
                                abs=1e-14)
    # Independent value: X² weighted by the grid overlap matrix, built from a level-3 grid
    grids = dft.gen_grid.Grids(mf.mol)
    grids.level = 3
    grids.build()
    phi = np.abs(numint.eval_ao(mf.mol, grids.coords) @ mf.mo_coeff)
    o = (phi[:, :nocc] * grids.weights[:, None]).T @ phi[:, nocc:]
    ref = [float(((x.reshape(o.shape)) ** 2 * o).sum() / (x ** 2).sum()) for x, _ in td.xy]
    assert lam == pytest.approx(ref, abs=1e-10)
    assert all(0 < v < 1 for v in lam)


def test_hartree_fock_cis_lambda_uses_a_level_3_grid_when_the_scf_has_no_grid():
    from pyscf import scf

    mf = scf.RHF(gto.M(atom=WATER, basis="def2-svp", verbose=0))
    mf.kernel()
    assert not hasattr(mf, "grids")
    td = mf.TDA()
    td.nstates = 3
    td.kernel()
    lam = overlap_lambda(mf, td.xy, "tda")
    grids = dft.gen_grid.Grids(mf.mol)
    grids.level = 3
    grids.build()
    nocc = int((mf.mo_occ > 0).sum())
    phi = np.abs(numint.eval_ao(mf.mol, grids.coords) @ mf.mo_coeff)
    o = (phi[:, :nocc] * grids.weights[:, None]).T @ phi[:, nocc:]
    ref = [float(((x.reshape(o.shape)) ** 2 * o).sum() / (x ** 2).sum()) for x, _ in td.xy]
    assert lam == pytest.approx(ref, abs=1e-10)


def test_triplet_lambda_of_water_lies_between_0_and_1():
    mf = dft.RKS(gto.M(atom=WATER, basis="def2-svp", verbose=0), xc="b3lyp")
    mf.grids.level = 3
    mf.kernel()
    td = mf.TDDFT()
    td.singlet = False
    td.nstates = 3
    td.kernel()
    lam = overlap_lambda(mf, td.xy, "tddft")
    assert len(lam) == 3 and all(0 < v < 1 for v in lam)


def test_an_empty_state_list_gives_an_empty_lambda_list():
    assert overlap_lambda(object(), [], "tddft") == []
