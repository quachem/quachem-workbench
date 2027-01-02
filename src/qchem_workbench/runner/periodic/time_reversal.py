"""Half of the k-points are enough for a cell without spin-orbit coupling. The orbitals at -k are
the complex conjugates of those at k, in each spin of a magnetic crystal too, so the two give the
same density, forces and stress.

PySCF can reduce its k-points by time reversal too, but it evaluates the basis functions at all of
them again to build the density, which is most of the work
(docs/evidence/2026-12-23-periodic-meshes). Here one k-point of each pair stands for both: its
density matrix is multiplied by a weight, and PySCF's own routines, which divide by the number of
k-points they are given, then return the sums over the whole mesh. That holds for every quantity
that is linear in the density matrices or depends on the density alone. Exact exchange couples
pairs of k-points, so a hybrid uses them all, and so does smearing, whose Fermi level counts them.
"""

from dataclasses import dataclass

import numpy as np

from ..engine import to_numpy


@dataclass(frozen=True)
class HalfMesh:
    """kept: the index of one k-point of each pair, in order. weights: what its density matrix is
    multiplied by; they add up to the number of kept k-points. source: for every k-point of the
    mesh, the position in `kept` of the one that stands for it, and whether it is its
    conjugate."""

    kept: tuple[int, ...]
    weights: np.ndarray
    source: tuple[tuple[int, bool], ...]


def half_mesh(scaled_kpoints) -> HalfMesh:
    """The pairs k and -k of a mesh of fractional k-points, which are equal when they differ by
    whole reciprocal vectors. Raises ValueError when the mesh lacks the partner of a point."""
    points = np.asarray(scaled_kpoints, float).reshape(-1, 3)

    def key(k) -> tuple[float, ...]:
        return tuple(float(x) % 1.0 for x in np.round(k - np.floor(k + 1e-7), 6))

    where = {key(k): i for i, k in enumerate(points)}
    kept: list[int] = []
    source: list[tuple[int, bool] | None] = [None] * len(points)
    counts: list[int] = []
    for i, k in enumerate(points):
        if source[i] is not None:
            continue
        partner = where.get(key(-k))
        if partner is None:
            raise ValueError(f"the k-mesh has no partner for the point {k.tolist()}")
        source[i] = (len(kept), False)
        if partner != i:
            source[partner] = (len(kept), True)
        kept.append(i)
        counts.append(1 if partner == i else 2)
    return HalfMesh(tuple(kept), np.array(counts) * len(kept) / len(points), tuple(source))


def half_mesh_of(mf) -> HalfMesh:
    return half_mesh(mf.cell.get_scaled_kpts(to_numpy(mf.kpts)))


def _half_object(mf, half: HalfMesh):
    """An object like mf on the kept k-points."""
    from .magnetism import is_unrestricted

    unrestricted = is_unrestricted(mf)

    class HalfMeshSCF(type(mf)):
        def make_rdm1(self, mo_coeff_kpts=None, mo_occ_kpts=None, **kwargs):
            occupations = self.mo_occ if mo_occ_kpts is None else mo_occ_kpts
            weighted = (np.asarray(occupations) * half.weights[:, None] if unrestricted else
                        [w * np.asarray(o) for w, o in zip(half.weights, occupations,
                                                           strict=True)])
            return super().make_rdm1(mo_coeff_kpts, weighted, **kwargs)

    small = HalfMeshSCF(mf.cell, np.asarray(mf.kpts)[list(half.kept)], xc=mf.xc)
    if unrestricted:
        # The engine counts the electrons of each spin over the k-points of the object.
        small.nelec = tuple(n * len(half.kept) // len(mf.kpts) for n in mf.nelec)
    small.conv_tol, small.max_cycle = mf.conv_tol, mf.max_cycle
    return small


def solve_on_half(mf, dm0=None) -> float:
    """Converge the CPU KRKS or KUKS object mf on half of its k-points, and leave it as its own
    kernel would, with the orbitals of the whole mesh. dm0: a density matrix for each k-point of
    the whole mesh, and for each spin of an unrestricted object."""
    from .magnetism import is_unrestricted

    half = half_mesh_of(mf)
    small = _half_object(mf, half)
    if dm0 is not None:
        dm0 = np.asarray(dm0)[..., list(half.kept), :, :] * half.weights[:, None, None]
    energy = float(small.kernel(dm0=dm0))
    mf.converged, mf.e_tot, mf.cycles = small.converged, small.e_tot, small.cycles
    mf.scf_summary = small.scf_summary
    if is_unrestricted(mf):
        kept = [s for s, _ in half.source]
        mf.mo_energy, mf.mo_occ = (np.asarray(a)[:, kept] for a in (small.mo_energy, small.mo_occ))
        orbitals = np.asarray(small.mo_coeff)[:, kept].astype(complex)
        conjugate = [c for _, c in half.source]
        orbitals[:, conjugate] = orbitals[:, conjugate].conj()
        mf.mo_coeff = orbitals
        return energy
    mf.mo_energy = [np.array(small.mo_energy[s]) for s, _ in half.source]
    mf.mo_occ = [np.array(small.mo_occ[s]) for s, _ in half.source]
    mf.mo_coeff = [np.conj(small.mo_coeff[s]) if conjugate else np.array(small.mo_coeff[s])
                   for s, conjugate in half.source]
    return energy
