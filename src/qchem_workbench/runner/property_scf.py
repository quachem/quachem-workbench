"""The SCF of a property step (the UV-Vis and NMR steps): Hartree-Fock or RKS on the step's
device, with the step's own SCF settings and grid."""

from ..core.molecule import Molecule
from ..core.setting import ResolvedSetting
from .engine import _mole


def build_property_scf(
    molecule: Molecule,
    *,
    kind: str,
    pyscf_xc: str | None,
    basis: str,
    step: dict[str, ResolvedSetting],
    device: str,
    symmetry: bool = False,
):
    """Restricted Hartree-Fock (kind "hf") or RKS with pyscf_xc, in basis, on the device, with
    the step's scf_conv_tol, scf_max_cycle and grid_level. With symmetry, the molecule is built
    with point-group symmetry, which only a UV-Vis validation job asks for."""
    mol = _mole(molecule, basis, symmetry)
    if kind == "hf":
        if device == "cpu":
            from pyscf import scf

            mf = scf.RHF(mol)
        else:
            from gpu4pyscf import scf as gscf

            mf = gscf.RHF(mol)
    elif device == "cpu":
        from pyscf import dft

        mf = dft.RKS(mol, xc=pyscf_xc)
    else:
        from gpu4pyscf.dft import rks

        mf = rks.RKS(mol, xc=pyscf_xc)
    apply_step_scf_settings(mf, step)
    return mf


def apply_step_scf_settings(mf, step: dict[str, ResolvedSetting]) -> None:
    mf.conv_tol = step["scf_conv_tol"].value
    if "scf_conv_tol_grad" in step:  # the NMR step sets the orbital-gradient tolerance too
        mf.conv_tol_grad = step["scf_conv_tol_grad"].value
    mf.max_cycle = step["scf_max_cycle"].value
    if hasattr(mf, "grids"):
        mf.grids.level = step["grid_level"].value
