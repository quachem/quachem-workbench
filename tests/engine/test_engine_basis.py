import json
import warnings
from pathlib import Path

import basis_set_exchange as bse
import pytest
from basis_set_exchange import misc as bse_misc
from pyscf.gto import basis as pbasis

from qchem_workbench.core.basis import bse_key, is_pople, pyscf_key

COVERAGE = json.loads((Path(__file__).parents[2] / "src" / "qchem_workbench" / "core"
                       / "basis_coverage.json").read_text(encoding="utf-8"))
SPELLINGS = ["def2-SVP", "Def2_TZVP", "cc-pVDZ", "aug-cc-pVTZ", "6-31G*", "6-311++G(2d,p)",
             "STO-3G", "pcseg-1", "def2-mTZVPP"]


def test_the_coverage_file_was_made_with_the_pinned_engine():
    import pyscf

    assert COVERAGE["pyscf_version"] == pyscf.__version__
    assert COVERAGE["bse_version"] == bse.version()


def test_the_coverage_file_lists_every_pyscf_alias_and_every_exchange_basis():
    assert set(COVERAGE["pyscf"]) == set(pbasis.ALIAS)
    assert set(COVERAGE["bse"]) == set(bse.get_metadata())


@pytest.mark.parametrize("name", SPELLINGS)
def test_the_host_keys_match_pyscf_and_basis_set_exchange(name):
    assert pyscf_key(name) == pbasis._format_basis_name(name)
    assert bse_key(name) == bse_misc.transform_basis_name(name)
    assert is_pople(pyscf_key(name)) == pbasis._is_pople_basis(pyscf_key(name))


@pytest.mark.parametrize("key", ["def2svp", "def2tzvp", "sto3g", "ccpvdz"])
def test_the_recorded_coverage_of_common_basis_sets_matches_what_pyscf_loads(key):
    recorded = set(COVERAGE["pyscf"][key].split())
    for symbol in ("H", "C", "N", "O", "F", "Si", "P", "S", "Cl", "Br", "I", "Rn"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                loads = bool(pbasis.load(key, symbol))
            except Exception:
                loads = False
        assert loads == (symbol in recorded), (key, symbol)


def test_the_recorded_method_bases_match_what_pyscfs_dft3c_sets():
    from pyscf.dft.dft3c import _DFT3C_METHODS

    from qchem_workbench.core.methods import METHODS

    fixed = {name: spec for name, spec in METHODS.items() if spec.basis_fixed}
    assert set(COVERAGE["methods"]) == set(fixed)
    for name, spec in fixed.items():
        basis, _xc, ecp, _aux = _DFT3C_METHODS[spec.pyscf_xc]
        assert COVERAGE["methods"][name]["basis"] == basis
        assert pyscf_key(spec.default_basis) == pyscf_key(basis)
        from qchem_workbench.runner.ecp import METHOD_ECP

        assert COVERAGE["methods"][name]["ecp_name"] == (ecp or METHOD_ECP.get(name, ""))
