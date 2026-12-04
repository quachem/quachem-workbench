import numpy as np

from ..core.calculation import ResolvedCalculation
from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.result import Orbitals
from .ecp import (
    apply_method_ecp,
    assign_ecp,
    check_ecp_applied,
    composite_ecp_name,
    engine_basis_name,
    needed_elements,
    r2scan_3c_auxbasis,
)
from .errors import CalculationFailed
from .memory import job_engine_memory


def to_numpy(x) -> np.ndarray:
    """Return a NumPy array for NumPy or CuPy input."""
    return np.asarray(x.get() if hasattr(x, "get") else x)


def _mole(molecule: Molecule, basis: str | None, symmetry: bool = False):
    """The PySCF molecule in the input coordinates. With ``symmetry``, PySCF 2.15.1 also finds
    the point group and builds symmetry-adapted orbitals in the same coordinates
    (gto/mole.py, _build_symmetry); only a validation job asks for it
    (validation/symmetry_labels.py)."""
    from pyscf import gto

    kwargs = dict(
        atom=[(s, xyz) for s, xyz in zip(molecule.elements, molecule.coordinates_angstrom,
                                          strict=True)],
        unit="Angstrom", charge=molecule.charge, spin=molecule.multiplicity - 1, verbose=4,
    )
    if symmetry:
        kwargs["symmetry"] = True
    # PySCF plans for 4000 MB unless told the job's own memory (runner/memory.py).
    if (memory := job_engine_memory()) is not None:
        kwargs["max_memory"] = memory.max_memory_mb
    if basis is not None:
        kwargs["basis"] = engine_basis_name(basis)
        # A basis set defined together with an ECP for an element is built for that ECP
        # (docs/decisions.md, "Effective core potentials are assigned from the basis set's
        # own definition"). Elements without one stay all-electron.
        ecp = assign_ecp(basis, molecule.elements)
        if ecp:
            kwargs["ecp"] = ecp
        mol = gto.M(**kwargs)
        # What the basis needs is worked out again here, so an element that was never assigned
        # an ECP is caught instead of being taken as not needing one.
        check_ecp_applied(mol, needed_elements(basis, molecule.elements)[1])
        return mol
    return gto.M(**kwargs)


def ecp_names(molecule: Molecule, calc: ResolvedCalculation) -> dict[str, str]:
    """Element -> name of the ECP the engine assigns it for this calculation, for the
    provenance. The composite methods take theirs from PySCF's dft3c setup; a plain basis set
    uses the ECP of its own name."""
    if METHODS[calc.value("method")].kind == "composite-3c":
        mol = build_scf(molecule, calc, "cpu").mol
        return dict(mol.ecp) if isinstance(mol.ecp, dict) else {}
    basis = calc.value("basis")
    return {symbol: basis for symbol in sorted(assign_ecp(basis, molecule.elements))}


def _finish_composite_ecp(mol, method: str) -> None:
    """Add the ECP that dft3c leaves out for the method (ecp.METHOD_ECP), then check that every
    element with an ECP lost its core electrons."""
    apply_method_ecp(mol, method)
    name = composite_ecp_name(method)
    elements = [mol.atom_symbol(i) for i in range(mol.natm)]
    check_ecp_applied(mol, needed_elements(name, elements)[1] if name else set())


def composite_3c_scf(molecule: Molecule, xc: str, method: str, device: str,
                     symmetry: bool = False):
    """The restricted Kohn-Sham object of a composite 3c method. On the CPU it is PySCF's dft3c
    object, with the method's corrections. GPU4PySCF selects the 3c corrections from the xc
    name but not the basis, so on the GPU the molecule (basis and, for ωB97X-3c, effective core
    potentials) comes from PySCF's dft3c setup."""
    from pyscf import dft

    base = dft.RKS(_mole(molecule, None, symmetry)).dft3c(xc)
    _finish_composite_ecp(base.mol, method)
    if device == "cpu":
        return base
    from gpu4pyscf.dft import rks

    return rks.RKS(base.mol, xc=xc)


def build_scf(molecule: Molecule, calc: ResolvedCalculation, device: str):
    spec = METHODS[calc.value("method")]
    if spec.kind == "composite-3c":
        mf = composite_3c_scf(molecule, spec.pyscf_xc, spec.name, device)
    elif spec.kind == "dft":
        mol = _mole(molecule, calc.value("basis"))
        if device == "cpu":
            from pyscf import dft

            mf = dft.RKS(mol, xc=spec.pyscf_xc)
        else:
            from gpu4pyscf.dft import rks

            mf = rks.RKS(mol, xc=spec.pyscf_xc)
    else:
        mol = _mole(molecule, calc.value("basis"))
        if device == "cpu":
            from pyscf import scf

            mf = scf.RHF(mol)
        else:
            from gpu4pyscf import scf as gscf

            mf = gscf.RHF(mol)
    if calc.value("density_fitting"):
        mf = mf.density_fit()
        if spec.name == "r2scan-3c":
            auxbasis = r2scan_3c_auxbasis(mf.mol)
            if auxbasis is not None:
                mf.with_df.auxbasis = auxbasis
    mf.conv_tol = calc.value("scf_conv_tol")
    mf.max_cycle = calc.value("scf_max_cycle")
    if hasattr(mf, "grids"):
        mf.grids.level = calc.value("grid_level")
    return mf


def run_scf(mf) -> float:
    energy = float(mf.kernel())
    if not mf.converged:
        raise CalculationFailed(
            "scf_not_converged",
            f"The SCF did not converge in {mf.max_cycle} cycles.",
            suggestions=[
                "Increase scf_max_cycle in the [calculation] section.",
                "Check the structure for overlapping atoms or a wrong charge.",
            ],
            last_energy_hartree=energy,
        )
    return energy


def centre_of_mass_bohr(mol) -> np.ndarray:
    """The centre of mass with PySCF's average atomic masses, as its thermochemistry uses."""
    masses = mol.atom_mass_list(isotope_avg=True)
    return masses @ mol.atom_coords() / masses.sum()


def scf_properties(mf) -> tuple[tuple[float, float, float], Orbitals]:
    """The dipole moment in debye about the centre of mass, and the frontier orbitals.

    The dipole of a neutral molecule is the same about any origin, while that of an ion
    depends on it, so the workbench reports every dipole about the centre of mass, the usual
    reference point (Result.dipole_origin).
    """
    dipole = tuple(float(v) for v in to_numpy(
        mf.dip_moment(unit="Debye", origin=centre_of_mass_bohr(mf.mol), verbose=0)))
    energies = to_numpy(mf.mo_energy)
    occupations = to_numpy(mf.mo_occ)
    virtual = energies[occupations == 0]
    orbitals = Orbitals(
        homo_hartree=float(energies[occupations > 0].max()),
        lumo_hartree=float(virtual.min()) if virtual.size else None,
    )
    return dipole, orbitals


def energy_terms(mf) -> tuple[float, float | None]:
    """The nuclear-repulsion energy and the empirical dispersion energy of a converged SCF.

    PySCF 2.15.1 and GPU4PySCF 1.9.2 add the dispersion term to the total energy in
    ``energy_tot`` and record it in ``scf_summary["dispersion"]`` (pyscf/scf/hf.py and
    gpu4pyscf/scf/hf.py); a method without one leaves the key unset.
    """
    dispersion = mf.scf_summary.get("dispersion")
    return (float(to_numpy(mf.energy_nuc())),
            None if dispersion is None else float(to_numpy(dispersion)))
