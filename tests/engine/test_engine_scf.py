import pytest
from pyscf import dft, gto

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import build_scf, run_scf, scf_properties
from qchem_workbench.runner.errors import CalculationFailed

WATER_ATOM = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"


def calc(**request):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, **request))


def test_r2scan3c_single_point_equals_a_direct_pyscf_call(water):
    mf = build_scf(water, calc(), "cpu")
    energy = run_scf(mf)

    direct = dft.RKS(gto.M(atom=WATER_ATOM, verbose=0)).dft3c("r2scan-3c").density_fit()
    direct.conv_tol, direct.max_cycle, direct.grids.level = 1e-9, 100, 3
    assert abs(energy - direct.kernel()) < 1e-10


def test_r2scan3c_water_energy_matches_the_engine_probe(water):
    # Probe value, docs/evidence/2026-11-23-engine-probe/probe-result-2.json
    assert run_scf(build_scf(water, calc(), "cpu")) == pytest.approx(-76.41888582246563,
                                                                      abs=1e-7)


def test_r2scan3c_uses_the_def2_mtzvpp_basis(water):
    mf = build_scf(water, calc(), "cpu")
    assert "mtzvpp" in str(mf.mol.basis).lower().replace("-", "")


def test_b3lyp_d3bj_def2_svp_energy_matches_the_engine_probe(water):
    # Probe value, docs/evidence/2026-11-23-engine-probe/probe2-result.json
    mf = build_scf(water, calc(method="b3lyp-d3bj", basis="def2-svp"), "cpu")
    assert run_scf(mf) == pytest.approx(-76.35871570664847, abs=1e-7)


def test_water_dipole_points_along_z_with_1_85_debye(water):
    mf = build_scf(water, calc(), "cpu")
    run_scf(mf)
    dipole, orbitals = scf_properties(mf)
    assert dipole[2] == pytest.approx(-1.8533805707326236, abs=1e-4)
    assert orbitals.homo_hartree < 0 < orbitals.lumo_hartree


def test_scf_that_cannot_converge_reports_scf_not_converged_with_last_energy(water):
    mf = build_scf(water, calc(scf_max_cycle=1), "cpu")
    with pytest.raises(CalculationFailed) as info:
        run_scf(mf)
    assert info.value.reason == "scf_not_converged"
    assert info.value.last_energy_hartree is not None


# Ammonium, a Td cation with N-H 1.02 Å, moved so that its centre of mass is at (1, 2, 3) Å. By
# symmetry its dipole about the centre of mass is zero, while about the coordinate origin it is
# the charge times the displacement: 1 e x (1, 2, 3) Å = (4.8032, 9.6064, 14.4096) debye.
SHIFTED_AMMONIUM = Molecule.from_xyz(
    "N 1.000000 2.000000 3.000000\n"
    "H 1.588897 2.588897 3.588897\n"
    "H 0.411103 1.411103 3.588897\n"
    "H 0.411103 2.588897 2.411103\n"
    "H 1.588897 1.411103 2.411103",
    charge=1, name="ammonium",
)


def test_the_dipole_of_an_ion_is_reported_about_its_centre_of_mass():
    mf = build_scf(SHIFTED_AMMONIUM, calc(method="hf", basis="def2-svp"), "cpu")
    run_scf(mf)
    dipole, _ = scf_properties(mf)
    assert dipole == pytest.approx((0.0, 0.0, 0.0), abs=1e-6)
    about_origin = mf.dip_moment(unit="Debye", verbose=0)
    assert list(about_origin) == pytest.approx([4.8032, 9.6064, 14.4096], abs=1e-3)


def test_the_dipole_of_neutral_water_is_1_853_debye_along_z(water):
    mf = build_scf(water, calc(), "cpu")
    run_scf(mf)
    dipole, _ = scf_properties(mf)
    # The completed_result fixture records the same r2SCAN-3c probe value.
    assert dipole == pytest.approx((0.0, 0.0, -1.8533805707326236), abs=1e-6)
