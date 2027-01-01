import json
from pathlib import Path

import numpy as np
import pytest
from pyscf import dft, gto, scf

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.elements import ELEMENTS
from qchem_workbench.core.methods_text import citations_for, methods_paragraph
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.ecp import assign_ecp, check_ecp_applied, composite_basis
from qchem_workbench.runner.engine import QmAtoms, build_scf, ecp_names, run_scf
from qchem_workbench.runner.frequencies import harmonic_analysis_with_ir
from qchem_workbench.saved_script.ground import COMPOSITE_BASIS

from .test_engine_run_bundle import run_new_bundle

# These checks cover the main-group elements: the d-block elements (groups 3 to 12) and the
# lanthanides, which version 1 refused until metals were accepted, are left out of them.
D_BLOCK_AND_LANTHANIDES = frozenset(ELEMENTS[20:30] + ELEMENTS[38:48] + ELEMENTS[56:80])

COVERAGE = json.loads((Path(__file__).parents[2] / "src" / "qchem_workbench" / "core"
                       / "basis_coverage.json").read_text(encoding="utf-8"))
HI = Molecule.from_xyz("H 0 0 0\nI 0 0 1.609", name="hydrogen iodide")
HI_ATOMS = "H 0 0 0; I 0 0 1.609"
R2SCAN_HBR = -2574.73599295
R2SCAN_HI = -298.33057570


def calc(task=Task.SINGLE_POINT, **request):
    return resolve(CalculationRequest(task=task, **request))


def test_hydrogen_iodide_in_def2_svp_has_26_electrons_because_the_ecp_replaces_28_of_iodine():
    mf = build_scf(HI, calc(method="hf", basis="def2-svp"), "cpu")
    assert mf.mol.nelectron == 26  # H 1 + I 53 - 28
    assert mf.mol.ecp == {"I": "def2-svp"}


def test_hartree_fock_energy_of_hydrogen_iodide_equals_pyscf_with_basis_and_ecp_def2_svp():
    energy = run_scf(build_scf(HI, calc(method="hf", basis="def2-svp"), "cpu"))
    mol = gto.M(atom=HI_ATOMS, basis="def2-svp", ecp="def2-svp", verbose=0)
    reference = scf.RHF(mol)
    reference.conv_tol, reference.max_cycle = 1e-9, 100
    assert abs(energy - reference.kernel()) < 1e-8
    assert energy == pytest.approx(-297.23153166, abs=1e-6)


def test_an_all_electron_calculation_of_the_same_molecule_gives_a_different_energy():
    mol = gto.M(atom=HI_ATOMS, basis="def2-svp", verbose=0)
    without = scf.RHF(mol)
    without.conv_tol = 1e-9
    energy = run_scf(build_scf(HI, calc(method="hf", basis="def2-svp"), "cpu"))
    assert abs(energy - without.kernel()) > 1.0


def test_water_in_def2_svp_gets_no_ecp(water):
    mf = build_scf(water, calc(method="hf", basis="def2-svp"), "cpu")
    assert not mf.mol.ecp
    assert mf.mol.nelectron == 10


IODINE = Molecule.from_xyz("I 0 0 0\nI 0 0 2.67", name="diiodine")


def test_an_ecp_is_assigned_for_aug_cc_pvdz_pp_which_pyscf_cannot_resolve_by_name():
    mf = build_scf(IODINE, calc(method="hf", basis="aug-cc-pvdz-pp"), "cpu")
    assert mf.mol.nelectron == 50  # 2 x (I 53 - 28)
    reference = scf.RHF(gto.M(atom="I 0 0 0; I 0 0 2.67", basis="aug-cc-pvdz-pp",
                              ecp="cc-pvdz-pp", verbose=0))
    reference.conv_tol = 1e-11
    assert abs(run_scf(mf) - reference.kernel()) < 1e-10


@pytest.mark.parametrize("basis", ["cc-pwcvdz-pp", "pob-tzvp"])
def test_an_ecp_is_assigned_when_pyscfs_own_ecp_lookup_for_the_name_gives_none(basis):
    mf = build_scf(IODINE, calc(method="hf", basis=basis), "cpu")
    assert mf.mol.nelectron == 50
    assert set(mf.mol.ecp) == {"I"}


def test_a_molecule_whose_ecp_did_not_take_effect_is_an_engine_error():
    all_electron = gto.M(atom="I 0 0 0; I 0 0 2.67", basis="def2-svp", verbose=0)
    with pytest.raises(RuntimeError, match=r"no core electrons.*I"):
        check_ecp_applied(all_electron, {"I"})


def test_r2scan_3c_hydrogen_iodide_has_26_electrons_with_the_def2_ecp_on_iodine():
    mf = build_scf(HI, calc(), "cpu")
    assert mf.mol.nelectron == 26
    assert mf.mol.ecp == {"I": "def2-tzvpp"}


def test_r2scan_3c_energy_of_hydrogen_iodide_equals_dft3c_with_the_def2_ecp_set_by_hand():
    energy = run_scf(build_scf(HI, calc(), "cpu"))
    direct = dft.RKS(gto.M(atom=HI_ATOMS, verbose=0)).dft3c("r2scan-3c")
    direct.mol.ecp = {"I": "def2-tzvpp"}
    direct.mol.build(False, False)
    direct = direct.density_fit()
    direct.with_df.auxbasis = {"H": "def2-mTZVPP-RIJ", "I": "def2-universal-jfit"}
    direct.conv_tol, direct.max_cycle, direct.grids.level = 1e-9, 100, 3
    assert abs(energy - direct.kernel()) < 1e-8
    assert energy == pytest.approx(R2SCAN_HI, abs=1e-6)


@pytest.mark.parametrize("method", ["r2scan-3c", "wb97x-3c"])
def test_a_3c_method_builds_every_element_from_hydrogen_to_radon(method):
    # PySCF's default STO-3G, which the engine started from before, ends at xenon.
    for number, symbol in enumerate(ELEMENTS[:86], 1):
        atom = QmAtoms((symbol,), ((0.0, 0.0, 0.0),), multiplicity=1 + number % 2)
        assert build_scf(atom, calc(method=method), "cpu").mol.nao > 0, symbol


@pytest.mark.parametrize(("method", "electrons", "ecp"), [
    ("r2scan-3c", 26, {"Bi": "def2-tzvpp"}), ("wb97x-3c", 8, {"Bi": "Grimme vDZP"})])
def test_bismuthine_gets_the_potential_of_its_3c_method(method, electrons, ecp):
    bih3 = Molecule.from_xyz("Bi 0 0 0\nH 1.28 0 -1.24\nH -0.64 1.11 -1.24\n"
                             "H -0.64 -1.11 -1.24", name="bismuthine")
    mol = build_scf(bih3, calc(method=method), "cpu").mol
    assert (mol.nelectron, mol.ecp) == (electrons, ecp)


def test_a_saved_script_names_the_basis_that_dft3c_sets_for_each_3c_method():
    assert {m: composite_basis(m) for m in COMPOSITE_BASIS} == COMPOSITE_BASIS


def test_ecp_names_records_the_potential_of_a_plain_basis_and_of_wb97x_3c(water):
    assert ecp_names(HI, calc(method="b3lyp-d3bj", basis="def2-tzvp")) == {"I": "def2-tzvp"}
    assert ecp_names(water, calc(method="b3lyp-d3bj", basis="def2-tzvp")) == {}
    assert ecp_names(HI, calc(method="wb97x-3c")) == {"I": "Grimme vDZP"}
    assert ecp_names(HI, calc(method="r2scan-3c")) == {"I": "def2-tzvpp"}
    assert ecp_names(water, calc(method="r2scan-3c")) == {}


def test_r2scan_3c_runs_bromine_whose_def2_mtzvpp_rij_fitting_basis_does_not_exist():
    hbr = Molecule.from_xyz("H 0 0 0\nBr 0 0 1.414", name="hydrogen bromide")
    energy = run_scf(build_scf(hbr, calc(), "cpu"))
    assert energy == pytest.approx(R2SCAN_HBR, abs=1e-6)


@pytest.mark.parametrize("basis", ["def2svp", "def2tzvp", "lanl2dz", "ccpwcvdzpp", "pobtzvp",
                                   "augccpvdzpp"])
def test_every_element_recorded_as_needing_an_ecp_gets_core_electrons_removed(basis):
    for symbol in COVERAGE["ecp"][basis]["needed"].split():
        mol = gto.M(atom=f"{symbol} 0 0 0", basis="def2-svp", ecp=assign_ecp(basis, [symbol]),
                    spin=None, verbose=0)
        assert mol.atom_nelec_core(0) > 0, (basis, symbol)


def test_hydrogen_iodide_frequency_on_the_cpu_with_an_ecp_is_this_literal_value():
    calculation = calc(Task.FREQ, method="b3lyp-d3bj", basis="def2-svp")
    mf = build_scf(HI, calculation, "cpu")
    run_scf(mf)
    vib, _ = harmonic_analysis_with_ir(mf, calculation, "cpu")[:2]
    assert len(vib.frequencies_cm1) == 1
    assert vib.frequencies_cm1[0] == pytest.approx(2372.87, abs=0.1)


def test_a_bundle_for_hydrogen_iodide_records_the_ecp_in_provenance_and_the_methods_paragraph(
        tmp_path):
    code, _, result = run_new_bundle(tmp_path, HI, task="single-point", method="b3lyp-d3bj",
                                     basis="def2-svp", device="cpu")
    assert code == 0
    assert result.provenance.ecp == {"I": "def2-svp"}
    assert ("The def2 effective core potentials replaced the core electrons of I "
            "(Peterson et al., 2003).") in methods_paragraph(result)
    assert "peterson2003b" in [c.key for c in citations_for(result)]


@pytest.mark.gpu
def test_gpu_energy_frequency_and_intensity_with_an_ecp_agree_with_the_cpu():
    calculation = calc(Task.FREQ, method="b3lyp-d3bj", basis="def2-svp")
    results = {}
    for device in ("cpu", "gpu"):
        mf = build_scf(HI, calculation, device)
        energy = run_scf(mf)
        vib, _ = harmonic_analysis_with_ir(mf, calculation, device)[:2]
        results[device] = (energy, np.array(vib.frequencies_cm1),
                           np.array(vib.ir_intensities_km_mol))
    assert results["gpu"][0] == pytest.approx(results["cpu"][0], abs=1e-7)
    assert results["gpu"][1] == pytest.approx(results["cpu"][1], abs=0.5)
    assert results["gpu"][2] == pytest.approx(results["cpu"][2], abs=0.5)


def _alias_names_with_an_ecp_in_their_file():
    """(alias name, element) for each PySCF alias whose file gives an element both an orbital
    basis and an ECP; the first such element of the allowed ones."""
    from pyscf.gto import basis as pbasis
    from pyscf.gto.basis import BasisNotFoundError

    from qchem_workbench.core.elements import ELEMENTS

    found = []
    for key, module in sorted(pbasis.ALIAS.items()):
        if not (isinstance(module, str) and "dat" in module):
            continue  # load_ecp reads only single .dat files
        for symbol in (e for e in ELEMENTS if e not in D_BLOCK_AND_LANTHANIDES):
            try:
                if pbasis.load_ecp(key, symbol) and pbasis.load(key, symbol):
                    found.append((key, symbol))
                    break
            except BasisNotFoundError:
                continue
    return found


@pytest.mark.parametrize("key,symbol", _alias_names_with_an_ecp_in_their_file())
def test_every_pyscf_alias_whose_file_has_an_ecp_gets_core_electrons_removed(key, symbol):
    mol = gto.M(atom=f"{symbol} 0 0 0", basis=key, ecp=assign_ecp(key, [symbol]), spin=None,
                verbose=0)
    assert mol.atom_nelec_core(0) > 0


def test_hydrogen_iodide_in_ma_def2_svp_has_26_electrons():
    mf = build_scf(HI, calc(method="hf", basis="ma-def2-svp"), "cpu")
    assert mf.mol.nelectron == 26  # H 1 + I 53 - 28
    assert mf.mol.ecp == {"I": "ma-def2-svp"}


@pytest.mark.parametrize("basis", ["ma-def2-tzvp", "sbkjc"])
def test_hydrogen_iodide_gets_an_ecp_from_basis_names_that_basis_set_exchange_does_not_list(
        basis):
    from pyscf.gto.mole import bse_predefined_ecp

    assert not bse_predefined_ecp(basis, ["I"])[1]
    assert build_scf(HI, calc(method="hf", basis=basis), "cpu").mol.nelectron < 54


def test_the_ecp_guard_expects_what_the_basis_needs_not_what_was_assigned(monkeypatch):
    from qchem_workbench.runner import engine

    monkeypatch.setattr(engine, "assign_ecp", lambda basis, elements: {})
    with pytest.raises(RuntimeError, match=r"no core electrons.*I"):
        build_scf(HI, calc(method="hf", basis="def2-svp"), "cpu")


def test_minao_needs_an_ecp_by_the_s_shell_count_for_exactly_the_period_5_and_6_p_block():
    from qchem_workbench.core.elements import ELEMENTS
    from qchem_workbench.runner.ecp import needed_elements

    allowed = [e for e in ELEMENTS if e not in D_BLOCK_AND_LANTHANIDES]
    needed = needed_elements("minao", allowed)[1]
    assert needed == {"In", "Sn", "Sb", "Te", "I", "Xe", "Tl", "Pb", "Bi", "Po", "At", "Rn"}


def test_a_minao_calculation_of_hydrogen_iodide_is_an_engine_error_not_an_all_electron_run():
    with pytest.raises(RuntimeError, match=r"no core electrons.*I"):
        build_scf(HI, calc(method="hf", basis="minao"), "cpu")


def test_the_unhyphenated_spelling_of_aug_cc_pvdz_pp_builds_with_the_ecp():
    mf = build_scf(IODINE, calc(method="hf", basis="augccpvdzpp"), "cpu")
    assert mf.mol.nelectron == 50
    assert set(mf.mol.ecp) == {"I"}
