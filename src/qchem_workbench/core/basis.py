"""Basis-set names PySCF accepts, and the elements each covers, checked on the host.

The host has no PySCF, so scripts/basis_coverage.py records PySCF's own answer inside the
engine image in basis_coverage.json, and tests/engine/test_engine_basis.py checks that the
file and the key functions below agree with the pinned PySCF and basis-set-exchange.

The file also records, for each basis set whose definition carries effective core potentials,
the elements that need one ("needed", from PySCF's bse_predefined_ecp, the lookup that the
runner uses) and the elements whose potential PySCF can load ("loadable").
"""

import difflib
import json
import re
from collections.abc import Iterable
from functools import cache
from importlib import resources

from .errors import SettingError

# PySCF 2.15.1, pyscf/gto/basis/__init__.py, _is_pople_basis (read 2026-11-24).
_POPLE = re.compile(r"(?:6311?|321|431)\+{0,2}g(?:\*{1,2}|s{1,2})?(?:\([a-z0-9,]+\))?")


# Auxiliary (fitting) basis sets are not orbital bases: a calculation cannot run in them. The
# coverage data carries no role for a basis set, so they are recognised by name: FIT anywhere in
# the name (basis-set-exchange's and PySCF's JFIT, JKFIT, XFIT, MP2FIT and RIFIT, and PySCF's own
# CFIT and FIT sets such as weigendcfit and ccpvdzfit), a trailing RI or RIJ, OPTRI and CABS.
# Provisional, for the chemist collaborator's review (docs/decisions.md, "Auxiliary basis sets
# are left out of the basis set list").
_AUXILIARY = re.compile(r"(?:fit|optri|cabs)|(?:ri|rij)$")


class UnknownBasisError(SettingError):
    """No basis set of this name is known to PySCF or basis-set-exchange."""

    def __init__(self, message: str, suggestions: Iterable[str] = ()):
        super().__init__(message)
        self.suggestions = list(suggestions)


@cache
def _shipped() -> dict:
    text = resources.files(__package__).joinpath("basis_coverage.json").read_text("utf-8")
    return json.loads(text)


def pyscf_key(name: str) -> str:
    """PySCF 2.15.1, pyscf/gto/basis/__init__.py, _format_basis_name."""
    return name.lower().replace("-", "").replace("_", "").replace(" ", "")


def bse_key(name: str) -> str:
    """basis-set-exchange 0.12, basis_set_exchange/misc.py, transform_basis_name."""
    return name.lower().replace("/", "_sl_").replace("*", "_st_")


def is_auxiliary(name: str) -> bool:
    """True for a density-fitting or other auxiliary basis set, which is no orbital basis."""
    return _AUXILIARY.search(pyscf_key(name)) is not None


def is_pople(key: str) -> bool:
    return _POPLE.fullmatch(key) is not None


def basis_elements(name: str, coverage: dict | None = None) -> frozenset[str] | None:
    data = coverage if coverage is not None else _shipped()
    key = pyscf_key(name)
    if key in data["pyscf"]:
        return frozenset(data["pyscf"][key].split())
    if is_pople(key):
        return None
    entry = data["bse"].get(bse_key(name))
    if entry is not None:
        return frozenset(entry["elements"].split())
    # Suggestions are shown under their display names and matched without regard to case,
    # hyphens, underscores or spaces, so "DEF2-TZVPP" finds "def2-TZVP".
    shown = {key_: key_ for key_ in data["pyscf"]}
    shown.update({pyscf_key(v["display"]): v["display"] for v in data["bse"].values()})
    close = difflib.get_close_matches(key, list(shown), n=3, cutoff=0.75)
    hint = f"; close matches: {', '.join(shown[c] for c in close)}" if close else ""
    raise UnknownBasisError(f"unknown basis set {name!r}{hint}", [shown[c] for c in close])


def display_name(name: str, coverage: dict | None = None) -> str:
    """The spelling basis-set-exchange gives ``name`` (for example LANL2DZ), or ``name`` itself."""
    data = coverage if coverage is not None else _shipped()
    key = pyscf_key(name)
    for entry in data["bse"].values():
        if pyscf_key(entry["display"]) == key:
            return entry["display"]
    return name


def search_basis_names(query: str, limit: int = 20,
                       coverage: dict | None = None) -> list[tuple[str, str]]:
    """Basis sets whose name contains ``query``, as (name, display) pairs, best match first.

    The search ignores case, hyphens, underscores and spaces, so "DEF2 tzvpp" finds def2-TZVPP.
    A name that is exactly the query comes first, then names that start with it, then the rest
    by length and alphabet. A blank query finds nothing.
    """
    data = coverage if coverage is not None else _shipped()
    wanted = pyscf_key(query)
    if not wanted:
        return []
    names = searchable_names(data)
    hits = [(k, v) for k, v in names.items() if wanted in k]
    hits.sort(key=lambda kv: (kv[0] != wanted, not kv[0].startswith(wanted), len(kv[0]), kv[0]))
    return [v for _, v in hits[:limit]]


def searchable_names(data: dict) -> dict[str, tuple[str, str]]:
    """The orbital basis sets a search offers: loose key -> (name, display name)."""
    names: dict[str, tuple[str, str]] = {}
    for entry in data["bse"].values():
        names[pyscf_key(entry["display"])] = (entry["display"].lower(), entry["display"])
    for key in data["pyscf"]:
        if pyscf_key(key) != key:
            continue  # PySCF's own table has a name with an underscore that no spelling reaches
        # PySCF spells 6-31G* as 631gs; the basis-set-exchange spelling is the one shown.
        starred = re.sub(r"g(s{1,2})$", lambda m: "g" + "*" * len(m.group(1)), key)
        if starred != key and starred in names:
            continue
        names.setdefault(key, (key, key))
    return {k: v for k, v in names.items() if not is_auxiliary(k)}


def check_basis_name(name: str, coverage: dict | None = None) -> None:
    basis_elements(name, coverage)


def check_basis_covers(name: str, elements: Iterable[str], coverage: dict | None = None) -> None:
    covered = basis_elements(name, coverage)
    shown = display_name(name, coverage)
    if is_auxiliary(name):
        raise SettingError(f"{shown} is an auxiliary (fitting) basis set; choose an orbital "
                           "basis set such as def2-TZVPP")
    if covered is None:
        return
    wanted = set(elements)
    missing = sorted(wanted - covered)
    if missing:
        raise SettingError(f"{shown} does not cover {', '.join(missing)}; choose a basis set "
                           "that defines every element in the molecule")
    data = coverage if coverage is not None else _shipped()
    ecp = data.get("ecp", {}).get(pyscf_key(name))
    if ecp is not None:
        no_ecp = sorted((wanted & set(ecp["needed"].split())) - set(ecp["loadable"].split()))
        if no_ecp:
            raise SettingError(f"{shown} needs an effective core potential for "
                               f"{', '.join(no_ecp)} that the engine cannot load; choose a "
                               "basis set that defines these elements all-electron or with a "
                               "loadable core potential")


def check_method_basis_covers(method: str, elements: Iterable[str],
                              coverage: dict | None = None) -> None:
    """Check the basis a method defines for itself, as the engine's dft3c setup builds it.

    The generator loads that basis the way PySCF does and records which elements get an
    effective core potential, so an element whose basis needs one that the engine does not
    assign is refused instead of being run without it.
    """
    data = coverage if coverage is not None else _shipped()
    entry = data["methods"][method]
    wanted = set(elements)
    missing = sorted(wanted - set(entry["elements"].split()))
    if missing:
        raise SettingError(f"{method} ({entry['basis']}) does not cover {', '.join(missing)}; "
                           "choose a method whose basis set defines every element in the "
                           "molecule")
    no_ecp = sorted((wanted & set(entry["ecp_required"].split())) - set(entry["ecp"].split()))
    if no_ecp:
        raise SettingError(f"{method} needs an effective core potential for {', '.join(no_ecp)} "
                           "that the engine does not assign; choose a method with a basis set "
                           "that is all-electron for these elements")
