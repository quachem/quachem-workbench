import json
import re
from pathlib import Path

import pytest

from qchem_workbench.core.basis import (
    UnknownBasisError,
    basis_elements,
    bse_key,
    check_basis_covers,
    check_basis_name,
    check_method_basis_covers,
    is_pople,
    pyscf_key,
)
from qchem_workbench.core.errors import SettingError
from qchem_workbench.core.methods import METHODS

ROOT = Path(__file__).parents[2]

COVERAGE = {
    "pyscf": {"def2svp": "H He C N O", "sto3g": "H C", "def2tzvp": "H C I Xe", "lanl": "H I"},
    "bse": {"pcseg-1": {"display": "pcseg-1", "elements": "H C N O F"},
            "6-31g_st_": {"display": "6-31G*", "elements": "H C O"},
            "def2-tzvp": {"display": "def2-TZVP", "elements": "H C O"}},
    "ecp": {"def2tzvp": {"needed": "I Xe", "loadable": "I Xe"},
            "lanl": {"needed": "I", "loadable": ""}},
    "methods": {
        "heavy-3c": {"basis": "Heavy vDZ", "elements": "H C I Xe", "ecp": "I",
                     "ecp_required": "I Xe"},
    },
}


def test_pyscf_keys_drop_case_hyphens_underscores_and_spaces():
    assert pyscf_key("Def2-SVP") == "def2svp"
    assert pyscf_key("cc_pV DZ") == "ccpvdz"


def test_basis_set_exchange_keys_lower_case_and_spell_out_slashes_and_stars():
    assert bse_key("6-31G*") == "6-31g_st_"
    assert bse_key("Def2/J") == "def2_sl_j"


def test_composed_pople_names_are_recognised_by_pyscfs_pattern():
    assert is_pople("631+g(d,p)") is True
    assert is_pople("6311++g**") is True
    assert is_pople("def2svp") is False


def test_a_pyscf_basis_reports_the_elements_it_covers():
    assert basis_elements("def2-SVP", COVERAGE) == frozenset({"H", "He", "C", "N", "O"})


def test_a_basis_known_only_to_basis_set_exchange_is_accepted():
    assert basis_elements("PCSEG-1", COVERAGE) == frozenset({"H", "C", "N", "O", "F"})


def test_a_composed_pople_name_is_accepted_and_its_coverage_left_to_the_engine():
    assert basis_elements("6-31+G(d,p)", COVERAGE) is None


def test_an_unknown_basis_name_is_rejected_with_close_matches():
    with pytest.raises(UnknownBasisError, match=r"unknown basis set 'def2-svpp'.*def2svp"):
        check_basis_name("def2-svpp", COVERAGE)


def test_a_basis_that_lacks_an_element_of_the_molecule_names_that_element():
    with pytest.raises(SettingError, match=r"sto-3g does not cover F, N"):
        check_basis_covers("sto-3g", ["C", "N", "H", "F"], COVERAGE)


def test_close_matches_are_shown_by_display_name_and_found_whatever_the_case():
    with pytest.raises(UnknownBasisError, match=r"close matches: .*def2-TZVP"):
        check_basis_name("DEF2-TZVPP", COVERAGE)


def test_a_method_basis_that_lacks_an_element_of_the_molecule_names_method_and_element():
    with pytest.raises(SettingError, match=r"heavy-3c \(Heavy vDZ\) does not cover F, Li"):
        check_method_basis_covers("heavy-3c", ["C", "Li", "F"], COVERAGE)


def test_a_method_basis_that_needs_an_ecp_the_engine_does_not_assign_names_the_element():
    with pytest.raises(SettingError, match=r"heavy-3c needs an effective core potential "
                                           r"for Xe that the engine does not assign"):
        check_method_basis_covers("heavy-3c", ["C", "Xe"], COVERAGE)


def test_a_method_basis_covering_every_element_with_its_ecp_passes():
    check_method_basis_covers("heavy-3c", ["C", "H", "I"], COVERAGE)


def test_every_method_with_a_fixed_basis_has_shipped_coverage_for_its_default_basis():
    shipped = json.loads((ROOT / "src/qchem_workbench/core/basis_coverage.json")
                         .read_text(encoding="utf-8"))
    fixed = {name for name, spec in METHODS.items() if spec.basis_fixed}
    assert fixed == {"r2scan-3c", "wb97x-3c"}
    assert set(shipped["methods"]) == fixed
    for name in fixed:
        assert basis_elements(METHODS[name].default_basis) is not None
        assert {"H", "C", "O"} <= set(shipped["methods"][name]["elements"].split())


def test_every_method_default_basis_is_a_name_the_shipped_coverage_knows():
    for spec in METHODS.values():
        check_basis_name(spec.default_basis)


def test_the_coverage_file_records_the_engine_versions_pinned_in_the_lock_file():
    lock = (ROOT / "container/engine/requirements.lock").read_text(encoding="utf-8")
    shipped = json.loads((ROOT / "src/qchem_workbench/core/basis_coverage.json")
                         .read_text(encoding="utf-8"))

    def pinned(package):
        return re.search(rf"^{re.escape(package)}==(\S+)", lock, re.MULTILINE).group(1)

    assert shipped["pyscf_version"] == pinned("pyscf")
    assert shipped["bse_version"] == pinned("basis-set-exchange")


def test_a_basis_whose_ecp_the_engine_can_load_passes_for_a_heavy_element():
    check_basis_covers("def2-TZVP", ["C", "I"], COVERAGE)


def test_a_basis_that_needs_an_ecp_the_engine_cannot_load_names_the_element():
    with pytest.raises(SettingError, match=r"lanl needs an effective core potential for I "
                                           r"that the engine cannot load"):
        check_basis_covers("lanl", ["H", "I"], COVERAGE)


def test_an_ecp_the_engine_cannot_load_does_not_matter_for_a_molecule_without_that_element():
    check_basis_covers("lanl", ["H"], COVERAGE)


def test_the_shipped_coverage_gives_def2_svp_an_ecp_for_iodine_and_none_for_carbon():
    ecp = json.loads((ROOT / "src/qchem_workbench/core/basis_coverage.json")
                     .read_text(encoding="utf-8"))["ecp"]["def2svp"]
    needed = set(ecp["needed"].split())
    assert {"Rb", "I", "Xe", "Pb", "Rn"} <= needed and "C" not in needed
    assert needed == set(ecp["loadable"].split())


def test_the_shipped_coverage_lists_def2_svp_for_water_and_methane_elements():
    assert {"H", "C", "O"} <= basis_elements("def2-svp")


def test_the_shipped_coverage_gives_r2scan_3c_the_def2_core_potential_for_iodine():
    entry = json.loads((ROOT / "src/qchem_workbench/core/basis_coverage.json")
                       .read_text(encoding="utf-8"))["methods"]["r2scan-3c"]
    assert {"Rb", "I", "Xe", "Pb", "Rn"} <= set(entry["ecp"].split())
    assert set(entry["ecp"].split()) == set(entry["ecp_required"].split())
    assert entry["ecp_name"] == "def2-tzvpp"
    assert "C" not in entry["ecp"].split()


def test_the_shipped_coverage_loads_the_core_potentials_of_the_pp_and_pob_basis_sets():
    ecp = json.loads((ROOT / "src/qchem_workbench/core/basis_coverage.json")
                     .read_text(encoding="utf-8"))["ecp"]
    for key in ("ccpwcvdzpp", "pobtzvp", "augccpvdzpp"):
        assert set(ecp[key]["needed"].split()) == set(ecp[key]["loadable"].split()), key


def test_a_basis_display_name_is_the_spelling_basis_set_exchange_gives():
    from qchem_workbench.core.basis import display_name

    assert display_name("lanl2dz") == "LANL2DZ"
    assert display_name("not-a-basis") == "not-a-basis"


def test_a_minimal_guess_basis_without_the_s_shells_of_iodine_is_refused_for_iodine():
    with pytest.raises(SettingError, match=r"minao needs an effective core potential for I "
                                           r"that the engine cannot load"):
        check_basis_covers("minao", ["H", "I"])
    check_basis_covers("minao", ["H", "Br"])


def test_cc_pvtz_is_refused_for_iodine_because_it_does_not_define_it():
    with pytest.raises(SettingError, match=r"cc-pVTZ does not cover I"):
        check_basis_covers("cc-pVTZ", ["H", "I"])


def test_def2_svp_is_accepted_for_hydrogen_iodide():
    check_basis_covers("def2-SVP", ["H", "I"])


def test_every_aug_cc_pvnz_pp_set_covers_iodine_in_the_shipped_coverage():
    for n in "dtq5":
        check_basis_covers(f"aug-cc-pV{n}Z-PP", ["I"])


def test_auxiliary_fitting_sets_are_recognised_by_name():
    from qchem_workbench.core.basis import is_auxiliary
    named = ["def2-TZVPP-JKFIT", "def2tzvppjfit", "cc-pVTZ-RIFIT", "def2-SVP-RI",
             "cc-pVDZ-F12-OPTRI",
             "def2-universal-jkfit", "def2-mTZVPP-RIJ"]
    assert all(is_auxiliary(n) for n in named)
    pyscf_own = ["ahlrichscfit", "ccpvdzfit", "ccpvtzfit", "demoncfit", "dgaussa1cfit", "dgaussa2cfit",
                 "weigendcfit"]
    assert [n for n in pyscf_own if not is_auxiliary(n)] == []
    orbital = ["def2-TZVPP", "cc-pVDZ", "6-31G*", "def2-mTZVPP", "vDZP"]
    assert not any(is_auxiliary(n) for n in orbital)


def test_the_basis_search_leaves_out_auxiliary_sets_and_names_6_31g_star_once():
    from qchem_workbench.core.basis import search_basis_names
    found = search_basis_names("def2 tzvpp", 50)
    assert ("def2-tzvpp", "def2-TZVPP") in found
    assert not [d for _, d in found if "fit" in d.lower() or d.lower().endswith("ri")]
    star = [d for q in ("631g*", "631gs") for _, d in search_basis_names(q, 50)]
    assert "6-31G*" in star and "631gs" not in star


def test_an_auxiliary_set_is_refused_as_an_orbital_basis_with_a_plain_message():
    message = (r"^def2-tzvpp-jkfit is an auxiliary \(fitting\) basis set; "
               r"choose an orbital basis set such as def2-TZVPP$")
    with pytest.raises(SettingError, match=message):
        check_basis_covers("def2-tzvpp-jkfit", ["C", "H"])
