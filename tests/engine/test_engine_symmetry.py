import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import _mole, build_scf, run_scf
from qchem_workbench.runner.frequencies import (
    molecular_symmetry,
    rrho_thermochemistry,
    vibrational_analysis,
)
from qchem_workbench.runner.symmetry import Symmetry

# Methane with C-H 1.087 Å (H at ±0.627580 Å) and each coordinate moved by up to 4.5e-5 Å,
# the size of the rounding noise in a file written with four decimals. PySCF's own detection
# (1e-5 bohr) finds C1 here.
NOISY_METHANE = Molecule.from_xyz(
    "C 0.000000 0.000000 0.000000\n"
    "H 0.627603 0.627561 0.627589\n"
    "H -0.627571 -0.627612 0.627566\n"
    "H -0.627595 0.627574 -0.627551\n"
    "H 0.627560 -0.627598 -0.627625",
    name="noisy methane",
)
# The same methane with exact coordinates except one C-H bond 0.01 Å longer (1.097 Å). It is
# a genuinely C3v structure whose distortion is about twice the 0.01 bohr (5.3e-3 Å) tolerance.
STRETCHED_METHANE = Molecule.from_xyz(
    "C 0.000000 0.000000 0.000000\n"
    "H 0.633354 0.633354 0.633354\n"
    "H -0.627580 -0.627580 0.627580\n"
    "H -0.627580 0.627580 -0.627580\n"
    "H 0.627580 -0.627580 -0.627580",
    name="methane with one C-H bond 0.01 Å longer",
)
# Bromochlorofluoromethane: four different substituents, so no symmetry operation but the
# identity.
CHFCLBR = Molecule.from_xyz(
    "C 0.000000 0.000000 0.000000\n"
    "H 0.630000 0.630000 0.630000\n"
    "F -0.780000 -0.780000 0.780000\n"
    "Cl -1.020000 1.020000 -1.020000\n"
    "Br 1.110000 -1.110000 -1.110000",
    name="bromochlorofluoromethane",
)


def symmetry_of(molecule: Molecule) -> Symmetry:
    calc = resolve(CalculationRequest(task=Task.FREQ, method="hf", basis="sto-3g"))
    return molecular_symmetry(_mole(molecule, "sto-3g"), calc)


def test_pyscf_alone_finds_no_symmetry_in_the_noisy_methane_fixture():
    from pyscf import symm
    from pyscf.hessian.thermo import rotational_symmetry_number

    mol = _mole(NOISY_METHANE, "sto-3g")
    assert symm.detect_symm(mol._atom)[0] == "C1"
    assert rotational_symmetry_number(mol) == 1


def test_noisy_methane_is_td_with_symmetry_number_12():
    sym = symmetry_of(NOISY_METHANE)
    assert (sym.point_group, sym.symmetry_number) == ("Td", 12)


def test_water_is_c2v_with_symmetry_number_2(water):
    sym = symmetry_of(water)
    assert (sym.point_group, sym.symmetry_number) == ("C2v", 2)


def test_bromochlorofluoromethane_is_c1_with_symmetry_number_1():
    sym = symmetry_of(CHFCLBR)
    assert (sym.point_group, sym.symmetry_number) == ("C1", 1)


def test_methane_with_one_bond_0_01_angstrom_longer_stays_c3v_with_symmetry_number_3():
    sym = symmetry_of(STRETCHED_METHANE)
    assert (sym.point_group, sym.symmetry_number) == ("C3v", 3)


def test_the_symmetry_tolerance_is_0_01_bohr_by_default():
    calc = resolve(CalculationRequest(task=Task.FREQ))
    setting = calc.settings["symmetry_tolerance_bohr"]
    assert (setting.value, setting.provisional) == (0.01, True)
    assert symmetry_of(NOISY_METHANE).tolerance_angstrom == pytest.approx(5.2917721e-3)


@pytest.fixture(scope="module")
def noisy_methane_frequencies():
    calc = resolve(CalculationRequest(task=Task.FREQ, method="hf", basis="def2-svp"))
    mf = build_scf(NOISY_METHANE, calc, "cpu")
    run_scf(mf)
    vib, freq_au = vibrational_analysis(mf, calc, "cpu")
    return mf, calc, vib, freq_au


def test_rrho_entropy_of_noisy_methane_uses_symmetry_number_12(noisy_methane_frequencies):
    from .test_engine_frequencies import rrho_hand_check

    mf, calc, vib, freq_au = noisy_methane_frequencies
    thermo = rrho_thermochemistry(mf, freq_au, calc)
    assert (thermo.point_group, thermo.symmetry_number) == ("Td", 12)
    zpe, h_minus_e, g_minus_e, s = rrho_hand_check(
        vib.frequencies_cm1, mf.mol.atom_mass_list(isotope_avg=True),
        mf.mol.atom_coords(unit="Angstrom"), sigma=12, t=298.15, p=101325,
    )
    assert thermo.entropy_hartree_per_k == pytest.approx(s, abs=1e-10)
    assert thermo.gibbs_hartree - mf.e_tot == pytest.approx(g_minus_e, abs=1e-7)


def test_rrho_entropy_differs_by_r_ln_12_between_symmetry_numbers_12_and_1(
    noisy_methane_frequencies,
):
    from scipy import constants as c

    mf, calc, _, freq_au = noisy_methane_frequencies
    td = rrho_thermochemistry(mf, freq_au, calc, Symmetry("Td", 12, 5.29e-3, 0.0))
    c1 = rrho_thermochemistry(mf, freq_au, calc, Symmetry("C1", 1, 5.29e-3, 0.0))
    r = c.k / c.physical_constants["Hartree energy"][0]
    assert c1.entropy_hartree_per_k - td.entropy_hartree_per_k == pytest.approx(
        r * np.log(12), rel=1e-6)
    # T R ln 12 is 2.3462e-3 hartree (1.47 kcal/mol) at 298.15 K; sigma = 12 raises G by it.
    assert td.gibbs_hartree - c1.gibbs_hartree == pytest.approx(2.3462e-3, abs=1e-6)
    assert c1.enthalpy_hartree == td.enthalpy_hartree


# Linear and planar structures, which take the other branches of runner/symmetry.py.
CO2 = Molecule.from_xyz("O 0 0 -1.16\nC 0 0 0\nO 0 0 1.16", name="carbon dioxide")
HCN = Molecule.from_xyz("H 0 0 -1.066\nC 0 0 0\nN 0 0 1.153", name="hydrogen cyanide")
BENZENE = Molecule.from_xyz(
    "C 1.390000 0.000000 0.000000\n"
    "C 0.695000 1.203775 0.000000\n"
    "C -0.695000 1.203775 0.000000\n"
    "C -1.390000 0.000000 0.000000\n"
    "C -0.695000 -1.203775 0.000000\n"
    "C 0.695000 -1.203775 0.000000\n"
    "H 2.480000 0.000000 0.000000\n"
    "H 1.240000 2.147743 0.000000\n"
    "H -1.240000 2.147743 0.000000\n"
    "H -2.480000 0.000000 0.000000\n"
    "H -1.240000 -2.147743 0.000000\n"
    "H 1.240000 -2.147743 0.000000",
    name="benzene",
)
# Carbonyl sulfide with the carbon atom moved 0.008 Å off the O-S axis. Every atom lies within
# twice the 5.29e-3 Å tolerance of the line through the centre of mass and the sulfur atom, but
# not every atom lies within the tolerance of a line, so the structure is neither linear nor
# clearly nonlinear at this tolerance. (Carbon dioxide bent the same way is found to be C2v,
# because its reference atom is the carbon atom, which is off the axis.)
NEARLY_LINEAR_OCS = Molecule.from_xyz("O 0 0 -1.16\nC 0.008 0 0\nS 0 0 1.56",
                                      name="nearly linear carbonyl sulfide")


def test_carbon_dioxide_is_dooh_with_symmetry_number_2():
    sym = symmetry_of(CO2)
    assert (sym.point_group, sym.symmetry_number) == ("Dooh", 2)


def test_hydrogen_cyanide_is_coov_with_symmetry_number_1():
    sym = symmetry_of(HCN)
    assert (sym.point_group, sym.symmetry_number) == ("Coov", 1)


def test_benzene_is_d6h_with_symmetry_number_12():
    sym = symmetry_of(BENZENE)
    assert (sym.point_group, sym.symmetry_number) == ("D6h", 12)


def test_a_nearly_linear_structure_raises_symmetry_undetermined_and_not_stop_iteration():
    from qchem_workbench.runner.symmetry import SymmetryUndetermined

    with pytest.raises(SymmetryUndetermined, match="nearly linear"):
        symmetry_of(NEARLY_LINEAR_OCS)


@pytest.fixture(scope="module")
def water_minimum_analysis(water):
    """The HF/def2-SVP water fixture's SCF and frequencies, with its residual gradient
    replaced by a stationary one, so that harmonic_analysis_with_ir treats it as a minimum."""
    from qchem_workbench.core.result import ResidualGradient

    calc = resolve(CalculationRequest(task=Task.FREQ, method="hf", basis="def2-svp"))
    mf = build_scf(water, calc, "cpu")
    run_scf(mf)
    vib, freq_au = vibrational_analysis(mf, calc, "cpu")
    stationary = ResidualGradient(
        gradient_hartree_per_bohr=((0.0, 0.0, -2e-5), (0.0, 0.0, 1e-5), (0.0, 0.0, 1e-5)),
        rms_threshold_hartree_per_bohr=3e-4, max_threshold_hartree_per_bohr=4.5e-4,
        grid_level=None)
    return mf, calc, vib.model_copy(update={"residual_gradient": stationary}), freq_au


@pytest.mark.parametrize("failure", ["cross-check", "nearly linear"])
def test_an_undetermined_symmetry_number_withholds_only_the_thermochemistry(
    water_minimum_analysis, monkeypatch, failure,
):
    from qchem_workbench.runner import frequencies, symmetry

    mf, calc, vib, freq_au = water_minimum_analysis
    assert vib.is_minimum
    monkeypatch.setattr(frequencies, "vibrational_analysis",
                        lambda *args, **kwargs: (vib, freq_au, None))
    if failure == "cross-check":
        def fails(*args):
            raise symmetry.SymmetryUndetermined("PySCF names the symmetrised structure C2v "
                                                "(symmetry number 2), but 1 proper rotations "
                                                "map it onto itself")
        monkeypatch.setattr(frequencies, "point_group_of", fails)
    else:
        # The real symmetry search on a nearly linear structure; the analysis is patched, so
        # only the molecule is read.
        from types import SimpleNamespace

        mf = SimpleNamespace(mol=_mole(NEARLY_LINEAR_OCS, "sto-3g"))
    vibrations, thermo, warning = frequencies.harmonic_analysis_with_ir(mf, calc, "cpu")
    assert vibrations == vib  # frequencies and intensities are kept
    assert thermo is None
    assert warning.startswith("The rotational symmetry number of this structure could not be "
                              "determined within the symmetry tolerance of 0.01 bohr")
    assert "Set symmetry_tolerance_bohr in the [calculation] section" in warning
