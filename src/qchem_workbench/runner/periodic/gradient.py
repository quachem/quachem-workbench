"""The gradient and the stress of a semilocal k-point SCF on the CPU, restricted or unrestricted,
on half of the k-points (time_reversal.py), with the gradient in blocks of the plane-wave mesh.

PySCF 2.15.1 computes the same gradient (pyscf/pbc/grad/krks.py) with the basis functions and their
derivatives on the whole mesh at once, once more for every atom, and with one more copy of each
block than it plans for, so a cell with a hard element runs out of memory in its forces. Here one
pass over the mesh gives the density, and a second pass gives every atom's force from the total
local potential. The terms that do not use the mesh are PySCF's own. In an unrestricted SCF only
the exchange-correlation potential differs between the spins; the other terms use the density of
both (pyscf/pbc/grad/kuks.py and kuks_stress.py).
"""

import numpy as np

from ...core.units import BOHR_IN_ANGSTROM
from .magnetism import is_unrestricted
from .time_reversal import HalfMesh, half_mesh_of

# At most this share of the engine's memory goes to one block of basis functions.
BLOCK_SHARE = 0.4
MIN_BLOCK_MB = 500


def _blocks(mf, cell, grids, kpts, derivative: int):
    """Blocks of the mesh: a slice and each k-point's basis functions with their derivatives, as
    arrays (component, point, function)."""
    from pyscf import lib
    from pyscf.pbc.dft.numint import KNumInt

    free = mf.max_memory - lib.current_memory()[0]
    start = 0
    for orbitals, _, _, weight, _ in KNumInt(kpts).block_loop(
            cell, grids, cell.nao, derivative, kpts,
            max_memory=max(MIN_BLOCK_MB, BLOCK_SHARE * free)):
        yield slice(start, start + len(weight)), orbitals
        start += len(weight)


def _density(mf, cell, grids, kpts, spins) -> np.ndarray:
    """The electron density of each set of occupied orbitals and its gradient on the mesh, as
    (spin, 4, points)."""
    found = np.zeros((len(spins), 4, int(np.prod(cell.mesh))))
    for block, orbitals in _blocks(mf, cell, grids, kpts, 1):
        for rho, occupied in zip(found, spins, strict=True):
            for ao, c in zip(orbitals, occupied, strict=True):
                psi = np.asarray(ao) @ c
                rho[0, block] += (abs(psi[0]) ** 2).sum(axis=1)
                for x in (1, 2, 3):
                    rho[x, block] += 2 * np.einsum("gi,gi->g", psi[0].conj(), psi[x]).real
    return found / len(kpts)


def _matrices(mf, half: HalfMesh) -> tuple[np.ndarray, np.ndarray]:
    """The density matrices and the energy-weighted ones at the kept k-points, times their
    weights, with a first axis for the spin in an unrestricted SCF."""
    return tuple(np.asarray(m)[..., list(half.kept), :, :] * half.weights[:, None, None]
                 for m in (mf.make_rdm1(), mf.Gradients().make_rdm1e()))


def _occupied(mf, half: HalfMesh) -> list[list[np.ndarray]]:
    """For each spin, or once for a restricted SCF, the occupied orbitals at each kept k-point,
    times the square root of their occupation and weight."""
    spins = (list(zip(mf.mo_coeff, mf.mo_occ, strict=True)) if is_unrestricted(mf)
             else [(mf.mo_coeff, mf.mo_occ)])
    found = []
    for orbitals, occupations in spins:
        kept = []
        for i, w in zip(half.kept, half.weights, strict=True):
            c, o = np.asarray(orbitals[i]), np.asarray(occupations[i])
            kept.append(c[:, o > 1e-12] * np.sqrt(w * o[o > 1e-12]))
        found.append(kept)
    return found


def _on_mesh(cell, mesh, shift_bohr):
    """The cell with another plane-wave mesh, and with every atom moved by shift_bohr. A rigid
    shift moves the basis functions with the atoms, so the orbital coefficients stay valid."""
    from pyscf.pbc.dft.gen_grid import UniformGrids

    mesh = list(cell.mesh if mesh is None else mesh)
    if shift_bohr is not None:
        # In ångström, the unit build_cell gives the cell's lattice too.
        cell = cell.set_geom_((cell.atom_coords() + np.asarray(shift_bohr)) * BOHR_IN_ANGSTROM,
                              inplace=False)
    else:
        cell = cell.copy()
    cell.mesh = mesh
    grids = UniformGrids(cell)
    grids.build(with_non0tab=True)
    return cell, grids


def periodic_gradient(mf, mesh=None, shift_bohr=None) -> np.ndarray:
    """The energy's derivatives with respect to the atoms' positions, in hartree/bohr, for a
    converged KRKS or KUKS object with a GGA functional and uniform grids. mesh: another
    plane-wave mesh for the density, whose error the forces carry, or None for the SCF's.
    shift_bohr: compute them with the crystal moved against the mesh, which changes them
    only by that error."""
    from pyscf.pbc import tools
    from pyscf.pbc.gto.pseudo import pp_int
    from pyscf.pbc.gto.pseudo.pp import get_alphas, get_vlocG

    cell, grids = _on_mesh(mf.cell, mesh, shift_bohr)
    mesh = cell.mesh
    half = half_mesh_of(mf)
    kpts = np.asarray(mf.kpts)[list(half.kept)]
    points, weight = int(np.prod(mesh)), cell.vol / int(np.prod(mesh))
    owner = np.empty(cell.nao, dtype=int)
    for atom, (_, _, first, last) in enumerate(cell.aoslice_by_atom()):
        owner[first:last] = atom
    spins = _occupied(mf, half)
    polarised = len(spins) == 2

    rho = _density(mf, cell, grids, kpts, spins)
    vxc = np.asarray(mf._numint.eval_xc_eff(mf.xc, rho if polarised else rho[0], deriv=1,
                                            xctype="GGA", spin=int(polarised))[1])
    vxc = vxc.reshape(rho.shape)
    rho_g = tools.fft(rho[:, 0].sum(axis=0), mesh)
    hartree = tools.ifft(rho_g * tools.get_coulG(cell, mesh=mesh), mesh).real
    # Of each spin: the local potential, then the potential of the density's gradient.
    potential = weight * (vxc[:, 0] + hartree)
    phases, local = cell.get_SI(mesh=mesh), get_vlocG(cell)
    gradient = np.zeros((cell.natm, 3))
    vectors = cell.get_Gv(mesh)
    total = np.zeros(points, dtype=complex)
    for atom in range(cell.natm):
        # The derivative of the atom's own potential against the density, over plane waves.
        own = phases[atom] * local[atom]
        total -= own
        gradient[atom] = ((rho_g.conj() * own * 1j) @ vectors).real / points
    total[0] = np.sum(get_alphas(cell))
    potential += tools.ifft(total, mesh).real
    del phases, local, rho, rho_g, total, vectors, hartree

    slope = weight * vxc[:, 1:]
    # d/dx of each first derivative among the second derivatives xx, xy, xz, yy, yz, zz.
    second = ((4, 5, 6), (5, 7, 8), (6, 8, 9))
    per_function = np.zeros((3, cell.nao))
    for block, orbitals in _blocks(mf, cell, grids, kpts, 2):
        for spin, occupied in enumerate(spins):
            v, w = potential[spin, block, None], slope[spin][:, block, None]
            for ao, c in zip(orbitals, occupied, strict=True):
                ao = np.asarray(ao)
                # The density matrix on the ket, with derivatives.
                density = (ao[:4] @ c) @ c.conj().T
                on_first = v * density[0] + sum(w[a] * density[a + 1] for a in range(3))
                for x in range(3):
                    per_function[x] += np.einsum("gi,gi->i", ao[x + 1].conj(), on_first).real
                    for a in range(3):
                        per_function[x] += np.einsum("gi,gi->i", ao[second[x][a]].conj(),
                                                     w[a] * density[0]).real

    dm, weighted = _both_spins(mf, _matrices(mf, half))
    for one, matrices, sign in (("int1e_ipkin", dm, 1), ("int1e_ipovlp", weighted, -1)):
        for integral, matrix in zip(cell.pbc_intor(one, kpts=kpts), matrices, strict=True):
            per_function += sign * np.einsum("xij,ji->xi", np.asarray(integral), matrix).real
    for x in range(3):
        gradient[:, x] -= 2 / len(kpts) * np.bincount(owner, per_function[x], cell.natm)
    gradient += np.asarray(pp_int.vppnl_nuc_grad(cell, dm, kpts)).real / len(kpts)
    return gradient + mf.Gradients().grad_nuc()


def _both_spins(mf, matrices) -> tuple[np.ndarray, ...]:
    """Matrices for each k-point, summed over the spins of an unrestricted SCF."""
    return tuple(m.sum(axis=0) for m in matrices) if is_unrestricted(mf) else matrices


STRAIN_STEP = 1e-5  # PySCF's


def periodic_stress(mf) -> np.ndarray:
    """(1/V) dE/dε in hartree/bohr³, (3, 3), for the same objects as periodic_gradient. It is
    PySCF's krks_stress.kernel, or kuks_stress.kernel, on the kept k-points."""
    from pyscf.pbc.grad import krks_stress, kuks_stress
    from pyscf.pbc.grad.rks_stress import _finite_diff_cells, ewald

    cell, half = mf.cell, half_mesh_of(mf)
    kpts = np.asarray(mf.kpts)[list(half.kept)]
    scaled = kpts @ cell.lattice_vectors().T
    matrices = _matrices(mf, half)
    dm, weighted = _both_spins(mf, matrices)
    stress = np.array(ewald(cell))
    for x in range(3):
        for y in range(3):
            for strained, sign in zip(_finite_diff_cells(cell, x, y, STRAIN_STEP), (1, -1),
                                      strict=True):
                moved = scaled @ strained.reciprocal_vectors(norm_to=1)
                kinetic = strained.pbc_intor("int1e_kin", kpts=moved)
                overlap = strained.pbc_intor("int1e_ovlp", kpts=moved)
                value = (sum(np.einsum("ij,ji->", a, d).real
                             for a, d in zip(kinetic, dm, strict=True))
                         - sum(np.einsum("ij,ji->", a, d).real
                               for a, d in zip(overlap, weighted, strict=True)))
                stress[x, y] += sign * value / (2 * STRAIN_STEP * len(kpts))
    vxc = (kuks_stress if is_unrestricted(mf) else krks_stress).get_vxc
    stress += vxc(mf.Gradients(), cell, matrices[0], kpts=kpts, with_j=True, with_nuc=True)
    return stress / cell.vol
