from dataclasses import dataclass

import numpy as np

from ..core.calculation import ResolvedCalculation
from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.result import Orbitals
from .ecp import (
    apply_method_ecp,
    assign_ecp,
    check_ecp_applied,
    composite_basis,
    composite_ecp_name,
    engine_basis_name,
    needed_elements,
    r2scan_3c_auxbasis,
)
from .errors import CalculationFailed
from .memory import job_engine_memory

# The Coulomb-fitting basis of r2SCAN-3c (Grimme et al., J. Chem. Phys. 2021, 154, 064103), which
# PySCF's dft3c sets on the CPU (pyscf/dft/dft3c.py).
R2SCAN_3C_RIJ = "def2-mTZVPP-RIJ"


@dataclass(frozen=True)
class QmAtoms:
    """Atoms for the quantum chemistry engine that need not be a version 1 Molecule: the
    quantum region of a QM/MM job with its link atoms, which may be open-shell or hold a metal.
    It has the fields of Molecule that build_scf reads."""

    elements: tuple[str, ...]
    coordinates_angstrom: tuple[tuple[float, float, float], ...]
    charge: int = 0
    multiplicity: int = 1


def to_numpy(x) -> np.ndarray:
    """Return a NumPy array for NumPy or CuPy input."""
    return np.asarray(x.get() if hasattr(x, "get") else x)


def _mole_arguments(molecule: "Molecule | QmAtoms", symmetry: bool) -> dict:
    """What every gto.M call of the engine has in common."""
    arguments = dict(
        atom=[(s, xyz) for s, xyz in zip(molecule.elements, molecule.coordinates_angstrom,
                                          strict=True)],
        unit="Angstrom", charge=molecule.charge, spin=molecule.multiplicity - 1, verbose=4,
    )
    if symmetry:
        arguments["symmetry"] = True
    # PySCF plans for 4000 MB unless told the job's own memory (runner/memory.py).
    if (memory := job_engine_memory()) is not None:
        arguments["max_memory"] = memory.max_memory_mb
    return arguments


def _mole(molecule: "Molecule | QmAtoms", basis: str, symmetry: bool = False):
    """The PySCF molecule in the input coordinates. With ``symmetry``, PySCF 2.15.1 also finds
    the point group and builds symmetry-adapted orbitals in the same coordinates
    (gto/mole.py, _build_symmetry); only a validation job asks for it
    (validation/symmetry_labels.py)."""
    from pyscf import gto

    # A basis set defined together with an ECP for an element is built for that ECP
    # (docs/decisions.md, "Effective core potentials are assigned from the basis set's
    # own definition"). Elements without one stay all-electron.
    kwargs = _mole_arguments(molecule, symmetry) | {"basis": engine_basis_name(basis)}
    ecp = assign_ecp(basis, molecule.elements)
    if ecp:
        kwargs["ecp"] = ecp
    mol = gto.M(**kwargs)
    # What the basis needs is worked out again here, so an element that was never assigned
    # an ECP is caught instead of being taken as not needing one.
    check_ecp_applied(mol, needed_elements(basis, molecule.elements)[1])
    return mol


def _composite_mole(molecule: "Molecule | QmAtoms", method: str, symmetry: bool):
    """The PySCF molecule that dft3c starts from. It is built in the method's own basis, one of
    the starting bases dft3c accepts, because PySCF's default STO-3G has no data beyond xenon.
    It has no ECP yet, which dft3c requires."""
    from pyscf import gto

    return gto.M(**_mole_arguments(molecule, symmetry), basis=composite_basis(method))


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


def composite_3c_scf(molecule: "Molecule | QmAtoms", xc: str, method: str, device: str,
                     symmetry: bool = False):
    """The Kohn-Sham object of a composite 3c method, restricted for a singlet and unrestricted
    otherwise. On the CPU it is PySCF's dft3c
    object, with the method's corrections. GPU4PySCF selects the 3c corrections from the xc
    name but not the basis, so on the GPU the molecule (basis and, for ωB97X-3c, effective core
    potentials) comes from PySCF's dft3c setup."""
    from pyscf import dft

    open_shell = molecule.multiplicity != 1
    base = (dft.UKS if open_shell else dft.RKS)(
        _composite_mole(molecule, method, symmetry)).dft3c(xc)
    _finish_composite_ecp(base.mol, method)
    if device == "cpu":
        return base
    from gpu4pyscf.dft import rks, uks

    return (uks.UKS if open_shell else rks.RKS)(base.mol, xc=xc)


def build_scf(molecule: "Molecule | QmAtoms", calc: ResolvedCalculation, device: str):
    """The SCF object of the calculation: restricted for a singlet, unrestricted for any other
    multiplicity (which only QmAtoms can have)."""
    spec = METHODS[calc.value("method")]
    open_shell = molecule.multiplicity != 1
    if spec.kind == "composite-3c":
        mf = composite_3c_scf(molecule, spec.pyscf_xc, spec.name, device)
    elif spec.kind == "dft":
        mol = _mole(molecule, calc.value("basis"))
        if device == "cpu":
            from pyscf import dft

            mf = (dft.UKS if open_shell else dft.RKS)(mol, xc=spec.pyscf_xc)
        else:
            from gpu4pyscf.dft import rks, uks

            mf = (uks.UKS if open_shell else rks.RKS)(mol, xc=spec.pyscf_xc)
    else:
        mol = _mole(molecule, calc.value("basis"))
        if device == "cpu":
            from pyscf import scf

            mf = (scf.UHF if open_shell else scf.RHF)(mol)
        else:
            from gpu4pyscf import scf as gscf

            mf = (gscf.UHF if open_shell else gscf.RHF)(mol)
    if calc.value("density_fitting"):
        mf = mf.density_fit()
        if spec.name == "r2scan-3c":
            # PySCF's dft3c object fits with def2-mTZVPP-RIJ, but GPU4PySCF's density_fit picks
            # its own default, so the fitting basis is set on both devices.
            mf.with_df.auxbasis = r2scan_3c_auxbasis(mf.mol) or R2SCAN_3C_RIJ
    mf.conv_tol = calc.value("scf_conv_tol")
    mf.max_cycle = calc.value("scf_max_cycle")
    if hasattr(mf, "grids"):
        mf.grids.level = calc.value("grid_level")
    return mf


def run_scf(mf, dm0=None) -> float:
    """Run the SCF, from the density dm0 when given (an optimisation passes the previous
    step's), and return its energy; raise CalculationFailed when it does not converge."""
    energy = float(mf.kernel() if dm0 is None else mf.kernel(dm0=dm0))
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
