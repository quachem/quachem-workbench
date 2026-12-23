import numpy as np
import pytest
from pyscf import dft, gto

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.nmr import nmr_shieldings

METHANE = Molecule.from_xyz(
    "C 0 0 0\nH 0.629118 0.629118 0.629118\nH -0.629118 -0.629118 0.629118\n"
    "H -0.629118 0.629118 -0.629118\nH 0.629118 -0.629118 -0.629118",
    name="methane",
)
ACETONE = Molecule.from_xyz(
    "C 0.000 0.000 0.180\nO 0.000 0.000 1.395\nC 0.000 1.285 -0.610\n"
    "C 0.000 -1.285 -0.610\nH 0.000 2.135 0.070\nH 0.880 1.335 -1.260\n"
    "H -0.880 1.335 -1.260\nH 0.000 -2.135 0.070\nH 0.880 -1.335 -1.260\n"
    "H -0.880 -1.335 -1.260",
    name="acetone",
)  # the NMR probe's geometry


def step(**kw):
    return resolve(
        CalculationRequest(task=Task.SINGLE_POINT, device="cpu", nmr={"basis": "def2-svp", **kw})
    ).nmr


def iso(block):
    return [a.isotropic_ppm for a in block.atoms]


@pytest.mark.parametrize(
    "method,carbon,hydrogen",
    [
        ("b3lyp", 195.561, 31.432),
        ("pbe0", 199.165, 31.391),
        ("cam-b3lyp", 198.546, 31.351),
        ("hf", 201.291, 31.602),
    ],
)
def test_methane_shieldings_in_def2_svp_match_the_probe(method, carbon, hydrogen):
    b = nmr_shieldings(METHANE, step(method=method), "cpu", "cpu", None, None, None)
    assert iso(b)[0] == pytest.approx(carbon, abs=2e-3)
    assert iso(b)[1:] == pytest.approx([hydrogen] * 4, abs=2e-3)


def test_acetone_b3lyp_shieldings_match_a_direct_pyscf_properties_call():
    from pyscf.prop import nmr

    mol = gto.M(
        atom=[(e, c) for e, c in zip(ACETONE.elements, ACETONE.coordinates_angstrom, strict=True)],
        basis="def2-svp",
        verbose=0,
    )
    mf = dft.RKS(mol, xc="b3lyp")
    mf.grids.level = 3
    mf.conv_tol = 1e-10
    mf.conv_tol_grad = 1e-6
    mf.kernel()
    direct = np.trace(np.asarray(nmr.RKS(mf).kernel()), axis1=1, axis2=2) / 3
    b = nmr_shieldings(ACETONE, step(), "cpu", "cpu", None, None, None)
    assert iso(b) == pytest.approx(list(direct), abs=1e-4)


def test_each_atom_records_a_tensor_whose_trace_is_three_times_its_isotropic_value():
    b = nmr_shieldings(ACETONE, step(), "cpu", "cpu", None, None, None)
    for a in b.atoms:
        assert sum(a.tensor_ppm[i][i] for i in range(3)) / 3 == pytest.approx(
            a.isotropic_ppm, abs=1e-9
        )


def test_the_two_methyl_carbons_of_acetone_have_equal_shieldings_by_symmetry():
    b = nmr_shieldings(ACETONE, step(), "cpu", "cpu", None, None, None)
    assert iso(b)[2] == pytest.approx(iso(b)[3], abs=1e-4)


def test_the_step_records_the_cphf_settings_the_engine_used():
    b = nmr_shieldings(METHANE, step(), "cpu", "cpu", None, None, None)
    assert b.cphf_settings and b.device == "cpu" and b.gauge == "giao"
