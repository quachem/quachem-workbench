"""Effective core potentials, assigned the way PySCF recommends.

A basis set that basis-set-exchange defines together with an ECP for an element (def2 beyond
Kr, LANL2DZ, the cc-pVnZ-PP sets) is built for that ECP: with the all-electron treatment of
that element it gives wrong energies, and PySCF only logs a warning (pyscf/gto/mole.py,
Mole.check_sanity: "ECP not specified"). PySCF's lookup of which elements need one is
gto.mole.bse_predefined_ecp(basis, elements), which scripts/basis_coverage.py also uses to
record what the engine can load.
"""
from ..core.elements import ATOMIC_NUMBER, normalise_symbol

# Composite methods whose dft3c setup leaves heavy elements without the ECP that their basis is
# built for: PySCF's _DFT3C_METHODS gives r2SCAN-3c ecp=None and _apply_dft3c then sets
# mol.ecp = {}, while its def2-mTZVPP orbital basis for Rb to Rn is a def2 ECP valence basis
# (docs/decisions.md). The value is the def2 ECP assigned after the dft3c setup; basis-set-exchange
# holds no ECP record under the name def2-mTZVPP, and all def2 sets share one ECP.
METHOD_ECP: dict[str, str] = {"r2scan-3c": "def2-tzvpp"}


def pyscf_ecp(basis: str, symbol: str):
    """PySCF's own ECP of ``symbol`` for ``basis`` (gto.basis.load_ecp), or None when it has
    none. load_ecp opens a .dat file for an alias name, so an alias that is not a single .dat
    file (a tuple of files, or a Python module of orbital basis data) has no ECP to load here;
    it fails there with a TypeError or FileNotFoundError."""
    from pyscf.gto import basis as pbasis
    from pyscf.gto.basis import BasisNotFoundError

    alias = pbasis.ALIAS.get(pbasis._format_basis_name(basis))
    if alias is not None and not (isinstance(alias, str) and "dat" in alias):
        return None
    try:
        return pbasis.load_ecp(basis, symbol) or None
    except BasisNotFoundError:
        return None


_PERIOD_ENDS = (2, 10, 18, 36, 54, 86)  # atomic numbers of He, Ne, Ar, Kr, Xe, Rn


def occupied_s_shells(symbol: str) -> int:
    """The number of occupied s shells of an element: its period number (5 for I, 6 for Cs)."""
    z = ATOMIC_NUMBER[normalise_symbol(symbol)]
    return 1 + sum(z > end for end in _PERIOD_ENDS[:-1])


def contracted_s_count(shells) -> int:
    """The number of contracted s functions in a basis in PySCF's format: the columns of each
    s shell."""
    total = 0
    for shell in shells:
        if shell[0] == 0:
            rows = [row for row in shell[1:] if isinstance(row, (list, tuple))]
            total += len(rows[0]) - 1
    return total


_SPELLINGS: dict[str, str] = {}


def engine_basis_name(basis: str) -> str:
    """The spelling basis-set-exchange gives ``basis`` (aug-cc-pVDZ-PP for augccpvdzpp), or
    ``basis`` itself. PySCF's alias table lacks the aug-cc-pVnZ-PP orbital data for some
    elements and then falls back to basis-set-exchange under the name as typed, which finds the
    set only in its own spelling; every name that PySCF's alias table knows loads the same
    data in either spelling."""
    from pyscf.gto import basis as pbasis

    if not _SPELLINGS:
        import basis_set_exchange as bse

        _SPELLINGS.update({pbasis._format_basis_name(v["display_name"]): v["display_name"]
                           for v in bse.get_metadata().values()})
    return _SPELLINGS.get(pbasis._format_basis_name(basis), basis)


def lacks_valence_s(basis: str, symbol: str) -> bool:
    """Whether the PySCF alias ``basis`` has fewer contracted s functions for ``symbol`` than the
    element has occupied s shells. Such a basis is a valence basis built for an ECP that replaces
    the inner shells (def2 for I has 4 s functions, minao for I has 4)."""
    from pyscf.gto import basis as pbasis
    from pyscf.gto.basis import BasisNotFoundError

    try:
        shells = pbasis.load(engine_basis_name(basis), symbol)
    except BasisNotFoundError:
        return False  # no orbital basis at all: the coverage check reports that
    return bool(shells) and contracted_s_count(shells) < occupied_s_shells(symbol)


def pbasis_alias(basis: str) -> bool:
    from pyscf.gto import basis as pbasis

    return pbasis._format_basis_name(basis) in pbasis.ALIAS


def needed_elements(basis: str, elements) -> tuple[str | None, set[str]]:
    """The standard basis-set-exchange name of ``basis`` (None when it lists none) and the
    elements among ``elements`` that need an ECP.

    An element needs one when basis-set-exchange's definition of the basis gives it one
    (gto.mole.bse_predefined_ecp) or when PySCF's own file for the basis does (gto.basis.load_ecp):
    names such as ma-def2-SVP, SBKJC and ccECP carry the ECP in PySCF's file and have no
    basis-set-exchange entry."""
    from pyscf.gto.mole import bse_predefined_ecp

    unique = sorted(set(elements))
    name, charges = bse_predefined_ecp(basis, unique)
    needed = {e for e in unique if charges and ATOMIC_NUMBER[normalise_symbol(e)] in charges}
    needed |= {symbol for symbol in set(unique) - needed if pyscf_ecp(basis, symbol)}
    if pbasis_alias(basis):
        # An alias basis with too few s functions for an element is a valence basis, whatever
        # ECP data is known for it (names such as minao, bfdvdz and ccecpccpvdz).
        needed |= {symbol for symbol in set(unique) - needed if lacks_valence_s(basis, symbol)}
    return name, needed


def ecp_value(basis: str, symbol: str, standard_name: str):
    """What to put in ``mol.ecp[symbol]``: the basis name when PySCF's own load_ecp finds an ECP
    for it (``ecp=<basis name>``), otherwise the ECP read from basis-set-exchange under its
    standard name. PySCF gives no ECP for some names (an empty list for cc-pwCVnZ-PP and
    pob-TZVP) and raises a TypeError for the aliases that name several files (aug-cc-pVnZ-PP)."""
    from pyscf.gto.basis import BasisNotFoundError
    from pyscf.gto.basis import bse as pyscf_bse

    if pyscf_ecp(basis, symbol):
        return basis
    if standard_name is None:
        raise BasisNotFoundError(f"No ECP defined for {symbol} in {basis}")
    try:
        record = pyscf_bse.basis_set_exchange.api.get_basis(standard_name, elements=symbol)
    except KeyError as exc:
        raise BasisNotFoundError(f"No ECP defined for {symbol} in {standard_name}") from exc
    ecp = pyscf_bse._ecp_basis(record)
    if symbol not in ecp:
        raise BasisNotFoundError(f"No ECP defined for {symbol} in {standard_name}")
    return ecp[symbol]


def assign_ecp(basis: str, elements) -> dict:
    """``mol.ecp`` for ``elements`` in ``basis``: an entry for each element whose basis
    definition carries an ECP, and none for the others, which stay all-electron."""
    from pyscf.gto.basis import BasisNotFoundError

    standard_name, symbols = needed_elements(basis, elements)
    assigned = {}
    for symbol in sorted(symbols):
        try:
            assigned[symbol] = ecp_value(basis, symbol, standard_name)
        except BasisNotFoundError:
            continue  # no ECP is known: check_ecp_applied then refuses the molecule
    return assigned


def composite_basis(method: str) -> str:
    """The orbital basis that PySCF's dft3c sets for a composite method, in PySCF's spelling."""
    from pyscf.dft.dft3c import _DFT3C_METHODS

    return _DFT3C_METHODS[method][0]


def composite_ecp_name(method: str) -> str | None:
    """The ECP that a composite method's molecule gets: the one PySCF's dft3c sets, else the one
    METHOD_ECP adds."""
    from pyscf.dft.dft3c import _DFT3C_METHODS

    return METHOD_ECP.get(method) or _DFT3C_METHODS[method][2]


def apply_method_ecp(mol, method: str) -> set[str]:
    """Give the elements of ``mol`` the ECP that METHOD_ECP names for ``method``, rebuilding
    the molecule in place. Returns the elements that got one."""
    name = METHOD_ECP.get(method)
    if name is None:
        return set()
    elements = [mol.atom_symbol(i) for i in range(mol.natm)]
    ecp = assign_ecp(name, elements)
    if ecp:
        mol.ecp = ecp
        mol.build(False, False)
    return set(ecp)


def check_ecp_applied(mol, expected: set[str]) -> None:
    """Fail when an element that needs an ECP has no core electrons removed in ``mol``."""
    bare = sorted({mol.atom_symbol(i) for i in range(mol.natm)
                   if mol.atom_symbol(i) in expected and mol.atom_nelec_core(i) <= 0})
    if bare:
        raise RuntimeError(
            f"the effective core potential for {', '.join(bare)} was not applied: the molecule "
            f"has no core electrons removed from {', '.join(bare)}, so its energy would be "
            "meaningless")


def r2scan_3c_auxbasis(mol) -> dict[str, str] | None:
    """The Coulomb-fitting basis of r2SCAN-3c for each element of ``mol``, or None when its own
    def2-mTZVPP-RIJ covers them all.

    PySCF's dft3c fits with def2-mTZVPP-RIJ, which basis-set-exchange 0.12 defines only for H to Ar
    and Fe; for any other element the first Coulomb-fitted SCF fails with a BasisNotFoundError.
    Elements outside it use def2-universal-jfit (Weigend, Phys. Chem. Chem. Phys. 2006, 8, 1057,
    the def2/J fitting basis of the def2 family), which covers H to Rn."""
    import basis_set_exchange as bse
    from basis_set_exchange import lut

    covered = {lut.element_sym_from_Z(int(z), normalize=True)
               for z in bse.get_basis("def2-mTZVPP-RIJ")["elements"]}
    symbols = sorted({mol.atom_symbol(i) for i in range(mol.natm)})
    if all(s in covered for s in symbols):
        return None
    return {s: "def2-mTZVPP-RIJ" if s in covered else "def2-universal-jfit" for s in symbols}
