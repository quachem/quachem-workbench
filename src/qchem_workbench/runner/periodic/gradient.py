"""The gradient of a semilocal k-point SCF on the CPU, in blocks of the plane-wave mesh.

PySCF 2.15.1 computes the same gradient (pyscf/pbc/grad/krks.py) with the basis functions and their
derivatives on the whole mesh at once, once more for every atom, and with one more copy of each
block than it plans for, so a cell with a hard element runs out of memory in its forces. Here one
pass over the mesh gives the density, and a second pass gives every atom's force from the total
local potential. The terms that do not use the mesh are PySCF's own.
"""

import numpy as np

# At most this share of the engine's memory goes to one block of basis functions.
BLOCK_SHARE = 0.4
MIN_BLOCK_MB = 500


def _blocks(mf, derivative: int):
    """Blocks of the mesh: a slice and each k-point's basis functions with their derivatives, as
    arrays (component, point, function)."""
    from pyscf import lib
    from pyscf.pbc.dft.numint import KNumInt

    cell = mf.cell
    free = mf.max_memory - lib.current_memory()[0]
    start = 0
    for orbitals, _, _, weight, _ in KNumInt(mf.kpts).block_loop(
            cell, mf.grids, cell.nao, derivative, mf.kpts,
            max_memory=max(MIN_BLOCK_MB, BLOCK_SHARE * free)):
        yield slice(start, start + len(weight)), orbitals
        start += len(weight)


def _density(mf, occupied) -> np.ndarray:
    """The electron density and its gradient on the mesh, as (4, points)."""
    rho = np.zeros((4, int(np.prod(mf.cell.mesh))))
    for block, orbitals in _blocks(mf, 1):
        for ao, c in zip(orbitals, occupied, strict=True):
            psi = np.asarray(ao) @ c
            rho[0, block] += (abs(psi[0]) ** 2).sum(axis=1)
            for x in (1, 2, 3):
                rho[x, block] += 2 * np.einsum("gi,gi->g", psi[0].conj(), psi[x]).real
    return rho / len(occupied)


def periodic_gradient(mf) -> np.ndarray:
    """The energy's derivatives with respect to the atoms' positions, in hartree/bohr, for a
    converged KRKS object with a GGA functional and uniform grids."""
    from pyscf.pbc import tools
    from pyscf.pbc.gto.pseudo import pp_int
    from pyscf.pbc.gto.pseudo.pp import get_alphas, get_vlocG

    cell, kpts, mesh = mf.cell, mf.kpts, mf.cell.mesh
    if mf.grids.coords is None:
        mf.grids.build(with_non0tab=True)
    points, weight = int(np.prod(mesh)), cell.vol / int(np.prod(mesh))
    owner = np.empty(cell.nao, dtype=int)
    for atom, (_, _, first, last) in enumerate(cell.aoslice_by_atom()):
        owner[first:last] = atom
    occupied = [np.asarray(c)[:, o > 1e-12] * np.sqrt(o[o > 1e-12])
                for c, o in zip(mf.mo_coeff, map(np.asarray, mf.mo_occ), strict=True)]

    rho = _density(mf, occupied)
    vxc = np.asarray(mf._numint.eval_xc_eff(mf.xc, rho, deriv=1, xctype="GGA", spin=0)[1])
    rho_g = tools.fft(rho[0], mesh)
    potential = weight * (vxc[0] + tools.ifft(rho_g * tools.get_coulG(cell, mesh=mesh),
                                              mesh).real)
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
    del phases, local, rho, rho_g, total, vectors

    slope = weight * vxc[1:]
    # d/dx of each first derivative among the second derivatives xx, xy, xz, yy, yz, zz.
    second = ((4, 5, 6), (5, 7, 8), (6, 8, 9))
    per_function = np.zeros((3, cell.nao))
    for block, orbitals in _blocks(mf, 2):
        v, w = potential[block, None], slope[:, block, None]
        for ao, c in zip(orbitals, occupied, strict=True):
            ao = np.asarray(ao)
            density = (ao[:4] @ c) @ c.conj().T  # the density matrix on the ket, with derivatives
            on_first = v * density[0] + sum(w[a] * density[a + 1] for a in range(3))
            for x in range(3):
                per_function[x] += np.einsum("gi,gi->i", ao[x + 1].conj(), on_first).real
                for a in range(3):
                    per_function[x] += np.einsum("gi,gi->i", ao[second[x][a]].conj(),
                                                 w[a] * density[0]).real

    dm, weighted = mf.make_rdm1(), mf.Gradients().make_rdm1e()
    for one, matrices, sign in (("int1e_ipkin", dm, 1), ("int1e_ipovlp", weighted, -1)):
        for integral, matrix in zip(cell.pbc_intor(one, kpts=kpts), matrices, strict=True):
            per_function += sign * np.einsum("xij,ji->xi", np.asarray(integral), matrix).real
    for x in range(3):
        gradient[:, x] -= 2 / len(kpts) * np.bincount(owner, per_function[x], cell.natm)
    gradient += np.asarray(pp_int.vppnl_nuc_grad(cell, dm, kpts)).real / len(kpts)
    return gradient + mf.Gradients().grad_nuc()
