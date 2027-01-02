"""What the orbitals of a periodic SCF give: the band edges, the Fermi level, the density of
states with its share per element, and the Mulliken charges. The functions that take arrays need
no engine, so the unit tests check them."""

from collections.abc import Mapping, Sequence

import numpy as np

from ...core.periodic_result import BandEdges, BandPath, Dos, SpinDos
from ...core.units import HARTREE_TO_EV
from ..engine import to_numpy
from ..errors import CalculationFailed
from .magnetism import is_unrestricted
from .scf import DROPPED_ORBITAL_HARTREE, Levels, overlap_threshold, overlaps, spin_levels

# Two k-points hold the same band edge when their energies differ by less than this, so a gap
# counts as direct when any of the equivalent k-points holds both edges.
SAME_EDGE_EV = 1e-4
DOS_STEP_EV = 0.01
# The density of states covers every occupied level and this much above the valence-band maximum.
DOS_ABOVE_VBM_EV = 15.0
DOS_TAIL_WIDTHS = 5.0


def edges_from_levels(*spins: Levels) -> BandEdges:
    """The band edges on the mesh, of one set of levels or of both spins together. A level counts
    as occupied when it is more than half full, which also places the edges of a smeared cell."""
    kpoints = spins[0].kpoints
    top = np.array([max((s.filled(k).max() for s in spins if s.filled(k).size), default=-np.inf)
                    for k in range(len(kpoints))])
    bottom = np.array([min((s.empty(k).min() for s in spins if s.empty(k).size), default=np.inf)
                       for k in range(len(kpoints))])
    if not np.isfinite(bottom).any() or not np.isfinite(top).any():
        raise CalculationFailed(
            "engine_error", "The basis set has no empty band in this cell, so there is no band "
            "gap to report.", suggestions=["Choose a larger basis set."])
    top, bottom = top * HARTREE_TO_EV, bottom * HARTREE_TO_EV
    vbm, cbm = float(top.max()), float(bottom.min())
    both = (top > vbm - SAME_EDGE_EV) & (bottom < cbm + SAME_EDGE_EV)
    direct = bool(both.any())
    kv = int(np.argmax(both)) if direct else int(np.argmax(top))
    kc = kv if direct else int(np.argmin(bottom))

    def kpoint(k: int) -> tuple[float, float, float]:
        return tuple(round(float(x), 9) + 0.0 for x in kpoints[k])

    return BandEdges(vbm_ev=vbm, vbm_kpoint=kpoint(kv), cbm_ev=cbm, cbm_kpoint=kpoint(kc),
                     gap_ev=cbm - vbm, direct=direct)


def band_edges(mf) -> BandEdges:
    return edges_from_levels(*spin_levels(mf))


def spin_edges(found: Levels) -> BandEdges | None:
    """The band edges of one spin, or None when its bands are all filled or all empty."""
    try:
        return edges_from_levels(found)
    except CalculationFailed:
        return None


def fermi_level(energies: Sequence[np.ndarray], electrons: float, width: float) -> float:
    """The Fermi level at which Fermi-Dirac occupations of width `width`, averaged over the
    k-points, hold `electrons` electrons per cell, in the unit of the energies."""
    e = np.concatenate([np.asarray(x) for x in energies])

    def held(mu: float) -> float:
        occupations = 2 / (1 + np.exp(np.clip((e - mu) / width, -500, 500)))
        return float(occupations.sum()) / len(energies)

    low, high = float(e.min()) - 50 * width, float(e.max()) + 50 * width
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if held(middle) < electrons else (low, middle)
    return (low + high) / 2


def density_of_states(energies_ev: np.ndarray, weights: np.ndarray,
                      projections: Mapping[str, np.ndarray], broadening_ev: float = 0.1,
                      step_ev: float = DOS_STEP_EV, top_ev: float | None = None) -> Dos:
    """The density of states of these levels, each broadened to a Gaussian of standard deviation
    `broadening_ev` whose area is its weight. projections: each element's share of every level
    (they add up to 1 for each level). top_ev: the highest energy of the curve."""
    energies_ev, weights = np.asarray(energies_ev, float), np.asarray(weights, float)
    tail = DOS_TAIL_WIDTHS * broadening_ev
    top = float(energies_ev.max()) if top_ev is None else top_ev
    kept = energies_ev <= top + tail
    e, w = energies_ev[kept], weights[kept]
    start = float(np.floor((e.min() - tail) / step_ev)) * step_ev
    grid = start + step_ev * np.arange(int(np.ceil((top + tail - start) / step_ev)) + 1)
    curves = np.zeros((1 + len(projections), len(grid)))
    shares = np.vstack([w] + [np.asarray(p, float)[kept] * w for p in projections.values()])
    # In blocks, so that a large cell never holds every level times every energy at once.
    for first in range(0, len(e), 256):
        block = slice(first, first + 256)
        x = (grid[None, :] - e[block, None]) / broadening_ev
        curves += shares[:, block] @ np.exp(-x * x / 2)
    curves /= broadening_ev * np.sqrt(2 * np.pi)

    def curve(values) -> tuple[float, ...]:
        return tuple(round(float(v), 6) for v in values)

    return Dos(energies_ev=tuple(round(float(x), 6) for x in grid), total=curve(curves[0]),
               per_element={name: curve(c) for name, c in
                            zip(projections, curves[1:], strict=True)},
               broadening_ev=broadening_ev)


def _orbital_elements(cell) -> np.ndarray:
    """The element of each atomic orbital."""
    found = np.empty(cell.nao, dtype=object)
    for atom, (_, _, start, stop) in enumerate(cell.aoslice_by_atom()):
        found[start:stop] = cell.atom_pure_symbol(atom)
    return found


def scf_dos(mf, broadening_ev: float, vbm_ev: float) -> Dos:
    """The density of states on the SCF's mesh, in states per eV and cell with both spins, and
    each element's share by Mulliken projection: Re(C* (S C)) summed over the element's
    orbitals. An unrestricted SCF gives each spin's part too."""
    owner = _orbital_elements(mf.cell)
    names = list(dict.fromkeys(owner))
    matrices = overlaps(mf.cell, to_numpy(mf.kpts))
    unrestricted = is_unrestricted(mf)
    energies, spins, shares = [], [], {name: [] for name in names}
    for spin, (mo_energy, mo_coeff) in enumerate(
            zip(mf.mo_energy, mf.mo_coeff, strict=True) if unrestricted
            else [(mf.mo_energy, mf.mo_coeff)]):
        for e, c, s in zip(mo_energy, mo_coeff, matrices, strict=True):
            e, c = to_numpy(e), to_numpy(c)
            kept = e < DROPPED_ORBITAL_HARTREE
            e, c = e[kept], c[:, kept]
            population = (c.conj() * (s @ c)).real
            energies.append(e * HARTREE_TO_EV)
            spins.append(np.full(len(e), spin))
            for name in names:
                shares[name].append(population[owner == name].sum(axis=0))
    levels_ev = np.concatenate(energies)
    whole = {n: np.concatenate(v) for n, v in shares.items()}
    # A level holds 2 electrons, or 1 in an unrestricted SCF, which has twice as many.
    weights = np.full(len(levels_ev), 2 / len(energies))
    top = vbm_ev + DOS_ABOVE_VBM_EV
    if not unrestricted:
        return density_of_states(levels_ev, weights, whole, broadening_ev, top_ev=top)
    return spin_resolved_dos(levels_ev, weights, np.concatenate(spins), whole, broadening_ev,
                             top_ev=top)


def spin_resolved_dos(energies_ev: np.ndarray, weights: np.ndarray, spins: np.ndarray,
                      projections: Mapping[str, np.ndarray], broadening_ev: float = 0.1,
                      top_ev: float | None = None) -> Dos:
    """The density of states of the levels of both spins, and of each spin on the same energies.
    spins: 0 for a spin-up level and 1 for a spin-down one."""
    parts: dict[str, np.ndarray] = dict(projections)
    for spin in (0, 1):
        mask = (spins == spin).astype(float)
        parts[f"{spin}"] = mask
        parts |= {f"{spin} {name}": mask * share for name, share in projections.items()}
    both = density_of_states(energies_ev, weights, parts, broadening_ev, top_ev=top_ev)
    up, down = (SpinDos(total=both.per_element[f"{spin}"], per_element={
        name: both.per_element[f"{spin} {name}"] for name in projections}) for spin in (0, 1))
    return both.model_copy(update={
        "per_element": {name: both.per_element[name] for name in projections},
        "spin_up": up, "spin_down": down})


# Equivalent atoms differ by up to about 3e-5 e at the default settings, through the plane-wave
# mesh and the SCF threshold (docs/evidence/2026-12-23-periodic-differences), so a result records
# no more digits than this.
CHARGE_DECIMALS = 4


def mulliken_charges(mf) -> tuple[float, ...]:
    """Each atom's Mulliken charge, as the result records it."""
    return tuple(round(float(q), CHARGE_DECIMALS) + 0.0 for q in mulliken_populations(mf))


def mulliken_populations(mf) -> np.ndarray:
    """Each atom's valence charge in the pseudopotential minus the population of its orbitals,
    averaged over the k-points."""
    density = to_numpy(mf.make_rdm1())
    if is_unrestricted(mf):
        density = density.sum(axis=0)
    return np.array([float(z) - held for z, held in zip(
        mf.cell.atom_charges(), _atom_populations(mf, density), strict=True)])


def _atom_populations(mf, density: np.ndarray) -> list[float]:
    """The Mulliken population of each atom's orbitals in a density matrix for each k-point."""
    cell = mf.cell
    population = np.zeros(cell.nao)
    for dm, s in zip(density, overlaps(cell, to_numpy(mf.kpts)), strict=True):
        population += np.einsum("ij,ji->i", dm, s).real / len(density)
    return [float(population[start:stop].sum())
            for _, _, start, stop in cell.aoslice_by_atom()]


def atom_moments(mf) -> tuple[float, ...]:
    """Each atom's moment in Bohr magnetons: its Mulliken population of spin up less that of spin
    down."""
    up, down = to_numpy(mf.make_rdm1())
    return tuple(round(m, CHARGE_DECIMALS) + 0.0 for m in _atom_populations(mf, up - down))


# How many k-points of a band path are computed together, which bounds the memory.
BAND_BLOCK = 16


def band_energies(mf, scaled_kpoints, overlap_limit: float) -> list[np.ndarray]:
    """The band energies in eV, lowest first, at any k-points in fractional coordinates, from
    the density of a converged restricted SCF. Only for a semilocal functional: neither
    device's Gaussian density fitting gives a hybrid's bands away from its mesh reliably."""
    [found] = spin_band_energies(mf, scaled_kpoints, overlap_limit)
    return found


def spin_band_energies(mf, scaled_kpoints,
                       overlap_limit: float) -> tuple[list[np.ndarray], ...]:
    """The same for each spin of an unrestricted SCF, or for the one set of bands of a restricted
    one."""
    kpts = mf.cell.get_abs_kpts(np.asarray(scaled_kpoints, float).reshape(-1, 3))
    unrestricted = is_unrestricted(mf)
    found = ([], []) if unrestricted else ([],)
    with overlap_threshold(overlap_limit):
        for first in range(0, len(kpts), BAND_BLOCK):
            energies, _ = mf.get_bands(kpts[first:first + BAND_BLOCK])
            for rows, spin in zip(found, energies if unrestricted else [energies], strict=True):
                for e in spin:
                    e = np.sort(to_numpy(e))
                    rows.append(e[e < DROPPED_ORBITAL_HARTREE] * HARTREE_TO_EV)
    return found


def standard_path(structure, points_per_inverse_angstrom: float):
    """The k-points of the standard path of the lattice in fractional coordinates, their
    distances along it, and the special points' labels and distances, from ASE (Setyawan and
    Curtarolo 2010). A slab's path stays in the plane."""
    from ase.cell import Cell

    path = Cell(np.array(structure.lattice_vectors_angstrom)).bandpath(
        density=points_per_inverse_angstrom, pbc=structure.periodic)
    distances, positions, labels = path.get_linear_kpoint_axis()
    return path.kpts, distances, labels, positions


def band_path(mf, structure, points_per_inverse_angstrom: float, overlap_limit: float,
              vbm_ev: float) -> BandPath:
    """The bands along the standard path, up to DOS_ABOVE_VBM_EV above the valence-band maximum
    of the mesh."""
    kpoints, distances, labels, positions = standard_path(structure,
                                                          points_per_inverse_angstrom)
    bands, *down = (_shown(rows, vbm_ev) for rows in spin_band_energies(mf, kpoints,
                                                                        overlap_limit))
    return BandPath(labels=tuple(labels), label_positions=tuple(float(x) for x in positions),
                    distances=tuple(float(x) for x in distances),
                    energies_ev=bands, energies_down_ev=down[0] if down else None)


def _shown(rows: list[np.ndarray], vbm_ev: float) -> tuple[tuple[float, ...], ...]:
    """The bands that a result keeps, the same number at every k-point."""
    shown = min(max(int((row <= vbm_ev + DOS_ABOVE_VBM_EV).sum()) for row in rows),
                min(len(row) for row in rows))
    return tuple(tuple(round(float(e), 6) for e in row[:shown]) for row in rows)
