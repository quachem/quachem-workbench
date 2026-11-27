"""Write every basis-set name PySCF accepts and the elements each one covers.

Runs inside the engine-test image (scripts/basis-coverage.sh). PySCF's gto.basis.load accepts a
name from its ALIAS table, a Pople name matching _is_pople_basis, or any name basis-set-exchange
knows (pyscf/gto/basis/__init__.py, load). For ALIAS names the coverage comes from loading each
version-1 element; load falls back to basis-set-exchange for an element that the PySCF file
lacks, so the coverage includes that fallback. For basis-set-exchange names it comes from the
library's metadata. For each method whose basis is fixed, the "methods" section records what
pyscf/dft/dft3c.py would build: the orbital basis it names, the elements that basis loads, the
elements for which dft3c assigns an ECP, and the elements for which the basis-set-exchange
record of the basis carries an ECP, which the engine needs. The "ecp" section records, for every
other basis name whose definition carries ECPs, the elements that need one and the elements whose
ECP PySCF can load. Element lists are stored as
space-separated symbols to keep the file small.
"""
import json
import sys
import warnings

import basis_set_exchange as bse
import pyscf
from basis_set_exchange import lut
from pyscf.dft.dft3c import _DFT3C_METHODS
from pyscf.gto import basis as pbasis
from pyscf.gto.basis import BasisNotFoundError
from pyscf.gto.basis import bse as pyscf_bse

from qchem_workbench.core.basis import pyscf_key
from qchem_workbench.core.elements import ELEMENTS, EXCLUDED_IN_V1
from qchem_workbench.core.methods import METHODS
from qchem_workbench.runner.ecp import (
    METHOD_ECP,
    ecp_value,
    engine_basis_name,
    needed_elements,
)

ALLOWED = [e for e in ELEMENTS if e not in EXCLUDED_IN_V1]


def covered(name: str) -> str:
    symbols = []
    name = engine_basis_name(name)  # the spelling the runner passes to PySCF
    for symbol in ALLOWED:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                if pbasis.load(name, symbol):
                    symbols.append(symbol)
        except BasisNotFoundError:
            continue
    return " ".join(symbols)


def ecp_elements(name: str) -> set[str]:
    """Elements for which basis-set-exchange holds an ECP under this name (dft3c's lookup)."""
    found = set()
    for symbol in ALLOWED:
        record = bse.api.get_basis(name, elements=symbol)
        if symbol in pyscf_bse._ecp_basis(record):
            found.add(symbol)
    return found


def ecp_coverage(alias_keys: set[str], exchange_names: dict[str, str]) -> dict:
    """For each basis name PySCF accepts whose definition carries ECPs, the elements that need
    one and the elements whose ECP PySCF can load.

    The runner (qchem_workbench/runner/ecp.py) asks pyscf.gto.mole.bse_predefined_ecp which
    elements need an ECP and assigns it, so this calls the same functions and then loads the
    ECP the way gto.format_ecp does (pyscf.gto.basis.load_ecp). A PySCF alias name loads from
    its file; any other name goes to basis-set-exchange under its own name.
    """
    records = {}
    for key in sorted(alias_keys | set(exchange_names)):
        load_name = key if key in alias_keys else exchange_names[key]
        standard_name, symbols = needed_elements(load_name, ALLOWED)
        needed = [s for s in ALLOWED if s in symbols]
        if not needed:
            continue
        loadable = []
        for symbol in needed:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    if ecp_value(load_name, symbol, standard_name):
                        loadable.append(symbol)
            except BasisNotFoundError:
                continue
        records[key] = {"needed": " ".join(needed), "loadable": " ".join(loadable)}
    return records


def fixed_basis_methods() -> dict:
    """Coverage of the basis that dft3c sets for each method with a fixed basis."""
    methods = {}
    for name, spec in sorted(METHODS.items()):
        if not spec.basis_fixed:
            continue
        basis, _xc, ecp, _aux = _DFT3C_METHODS[spec.pyscf_xc]
        if pyscf_key(basis) != pyscf_key(spec.default_basis):
            raise SystemExit(f"{name}: METHODS names {spec.default_basis!r} but dft3c sets "
                             f"{basis!r}")
        # The ECP the engine assigns: dft3c's (ωB97X-3c) or the one the runner adds afterwards
        # (runner/ecp.py, METHOD_ECP: r2SCAN-3c).
        if ecp:
            ecp_name, assigned = ecp, ecp_elements(ecp)
        elif name in METHOD_ECP:
            ecp_name, assigned = METHOD_ECP[name], needed_elements(METHOD_ECP[name], ALLOWED)[1]
        else:
            ecp_name, assigned = "", set()
        methods[name] = {
            "basis": basis,
            "elements": covered(basis),
            "ecp_name": ecp_name,
            "ecp": " ".join(s for s in ALLOWED if s in assigned),
            "ecp_required": " ".join(s for s in ALLOWED if s in assigned
                                     or s in ecp_elements(spec.default_basis)),
        }
    return methods


def main() -> None:
    names = {key: covered(key) for key in sorted(pbasis.ALIAS)}
    exchange = {}
    for key, info in sorted(bse.get_metadata().items()):
        latest = info["versions"][info["latest_version"]]
        symbols = [lut.element_sym_from_Z(int(z), normalize=True) for z in latest["elements"]]
        exchange[key] = {"display": info["display_name"],
                         "elements": " ".join(s for s in symbols if s in ALLOWED)}
    # Keyed by PySCF's own spelling of the name, which is what bse_predefined_ecp looks up.
    exchange_names = {pyscf_key(v["display"]): key for key, v in exchange.items()}
    ecp = ecp_coverage(set(pbasis.ALIAS), exchange_names)
    json.dump({"pyscf_version": pyscf.__version__, "bse_version": bse.version(),
               "pyscf": names, "bse": exchange, "ecp": ecp,
               "methods": fixed_basis_methods()}, sys.stdout, sort_keys=True,
              separators=(",", ":"))
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
