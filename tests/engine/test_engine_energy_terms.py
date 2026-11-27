import pytest
from pyscf import dft, gto

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.engine import build_scf, energy_terms, run_scf
from qchem_workbench.runner.run import run_bundle

from .conftest import write_bundle

# The geometry of Psi4's scf1 test: boron and hydrogen 1 angstrom apart.
BH = Molecule.from_xyz("2\nBH\nB 0.0 0.0 0.0\nH 0.0 0.0 1.0\n", name="BH")


def _single_point(**request):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, **request))


def test_the_nuclear_repulsion_of_bh_at_one_angstrom_is_5_times_bohr_in_hartree():
    mf = build_scf(BH, _single_point(method="hf", basis="def2-svp"), "cpu")
    run_scf(mf)
    nuclear, dispersion = energy_terms(mf)
    # Z_B Z_H / r = 5 / (1 angstrom / 0.52917721092 angstrom per bohr), PySCF's BOHR constant.
    assert nuclear == pytest.approx(2.6458860546, abs=1e-10)
    assert dispersion is None


def test_b3lyp_d3bj_energy_minus_its_recorded_dispersion_equals_plain_b3lyp(water):
    mf = build_scf(water, _single_point(method="b3lyp-d3bj", basis="def2-svp"), "cpu")
    energy = run_scf(mf)
    _, dispersion = energy_terms(mf)
    mol = gto.M(atom=list(zip(water.elements, water.coordinates_angstrom, strict=True)),
                basis="def2-svp", unit="Angstrom", verbose=0)
    plain = dft.RKS(mol, xc="b3lyp")
    plain.conv_tol, plain.grids.level = 1e-9, 3
    assert dispersion < 0
    assert energy - dispersion == pytest.approx(plain.kernel(), abs=1e-8)


def test_a_single_point_result_records_nuclear_repulsion_and_dispersion(tmp_path, water):
    directory = write_bundle(tmp_path, water, task="single-point", method="b3lyp-d3bj",
                             basis="def2-svp", device="cpu")
    assert run_bundle(directory) == 0
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    # 8/r(O-H) twice plus 1/r(H-H) for the water fixture, in bohr with PySCF's BOHR constant.
    assert result.nuclear_repulsion_hartree == pytest.approx(9.1895337629, abs=1e-9)
    assert result.dispersion_hartree < 0


@pytest.mark.gpu
def test_the_gpu_records_the_same_nuclear_repulsion_and_dispersion_as_the_cpu(water):
    calc = _single_point(method="b3lyp-d3bj", basis="def2-svp")
    terms = {}
    for device in ("cpu", "gpu"):
        mf = build_scf(water, calc, device)
        run_scf(mf)
        terms[device] = energy_terms(mf)
    assert terms["gpu"][0] == pytest.approx(terms["cpu"][0], abs=1e-10)
    assert terms["gpu"][1] == pytest.approx(terms["cpu"][1], abs=1e-10)


# The method metadata (MethodSpec.has_dispersion) says which methods have a dispersion term.
DISPERSION_METHODS = tuple(m for m, spec in METHODS.items() if spec.has_dispersion)
NO_DISPERSION_METHODS = tuple(m for m, spec in METHODS.items() if not spec.has_dispersion)


def _dispersion(water, method, device):
    mf = build_scf(water, _single_point(method=method), device)
    run_scf(mf)
    return energy_terms(mf)[1]


@pytest.mark.parametrize("method", DISPERSION_METHODS)
def test_a_cpu_single_point_records_a_non_zero_dispersion_term_for_each_dispersion_method(
        water, method):
    dispersion = _dispersion(water, method, "cpu")
    assert isinstance(dispersion, float) and dispersion != 0.0


@pytest.mark.gpu
@pytest.mark.parametrize("method", [m for m in DISPERSION_METHODS if METHODS[m].gpu_enabled])
def test_a_gpu_single_point_records_a_non_zero_dispersion_term_for_each_gpu_dispersion_method(
        water, method):
    dispersion = _dispersion(water, method, "gpu")
    assert isinstance(dispersion, float) and dispersion != 0.0


@pytest.mark.parametrize("method", NO_DISPERSION_METHODS)
def test_a_cpu_single_point_records_no_dispersion_term_for_hf_and_wb97x_v(water, method):
    assert _dispersion(water, method, "cpu") is None
