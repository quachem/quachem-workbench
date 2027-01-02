"""The spin-polarised SCF of a magnetic crystal: the electrons of each spin, the starting density
that holds each atom's moment, and the moments of the converged density.

Both engines' unrestricted k-point objects count their electrons over the whole k-mesh. Without
smearing they keep the number of each spin, so the total moment stays at the sum of the starting
moments. With smearing they give both spins one Fermi level (fix_spin is False), so the total
moment follows from it.
"""

from collections.abc import Sequence
from typing import Any, NamedTuple

import numpy as np

from ...core.periodic import ResolvedPeriodic
from ..engine import to_numpy
from ..errors import CalculationFailed


def is_unrestricted(mf) -> bool:
    return mf.istype("KUHF")


def spin_electrons(electrons: int, total_moment: float, kpoints: int) -> tuple[int, int]:
    """The electrons of each spin in all k-points together, for a cell of `electrons`
    electrons."""
    everything = electrons * kpoints
    up = round((everything + total_moment * kpoints) / 2)
    return up, everything - up


def without_moments(mf):
    """mf kept non-magnetic: the spin-down orbitals are copies of the spin-up ones in every
    cycle, so that rounding errors cannot grow into a moment. The electrons of both spins must be
    equal or share one Fermi level."""
    class NonMagnetic(type(mf)):
        def eig(self, h, s, *args, **kwargs):
            energies, orbitals = super().eig(h, s, *args, **kwargs)
            energies[1], orbitals[1] = energies[0], orbitals[0]
            return energies, orbitals

    mf.__class__ = NonMagnetic
    return mf


class Shell(NamedTuple):
    """A shell of a neutral atom outside the pseudopotential: its angular momentum and the
    electrons (0 to 2) in each of its 2l + 1 orbitals."""

    angular: int
    occupation: float

    @property
    def electrons(self) -> float:
        return (2 * self.angular + 1) * self.occupation


def shell_spins(shells: Sequence[Shell], moment: float) -> list[float]:
    """The moment in each orbital of each shell for an atom with this moment. The partly filled
    shells and the outermost d or f shell carry it, in proportion to their electrons, and the
    other shells take what those cannot hold."""
    highest = max(s.angular for s in shells)
    first = {i for i, s in enumerate(shells)
             if s.occupation < 2 or (s.angular == highest and highest >= 2)}
    left, found = abs(moment), [0.0] * len(shells)
    for group in (first, set(range(len(shells))) - first):
        held = sum(shells[i].electrons for i in group)
        if not held:
            continue
        share = min(left / held, 1.0)
        for i in group:
            found[i] = float(np.sign(moment)) * share * shells[i].occupation
        left -= share * held
    return found


def _shells(symbol: str, core_electrons: int) -> list[Shell]:
    """The occupied shells of PySCF's minao guess (init_guess_by_minao in pyscf/scf/hf.py), in
    its order."""
    from pyscf import gto
    from pyscf.scf import atom_hf

    core = gto.ecp.core_configuration(core_electrons, atom_symbol=symbol)
    found = []
    for angular in range(4):
        filled, rest = atom_hf.frac_occ(symbol, angular)
        if filled < core[angular]:
            continue
        found += [Shell(angular, 2.0)] * (filled - core[angular])
        if rest > 0:
            found.append(Shell(angular, float(rest)))
    return found


def starting_density(mf, moments: Sequence[float]) -> np.ndarray:
    """PySCF's minao density with each atom's moment in its magnetic shells, as an array (spin,
    k-point, function, function) in which each spin holds the electrons of mf.nelec."""
    from pyscf.scf import hf

    from .scf import overlaps

    cell = mf.cell
    guess = hf.init_guess_by_minao(cell)
    orbitals, occupations = np.asarray(guess.mo_coeff), np.asarray(guess.mo_occ)
    expected, spins = [], []
    for atom, moment in enumerate(moments):
        shells = _shells(cell.atom_pure_symbol(atom), cell.atom_nelec_core(atom))
        for shell, spin in zip(shells, shell_spins(shells, moment), strict=True):
            size = 2 * shell.angular + 1
            expected += [shell.occupation] * size
            spins += [spin] * size
    held = occupations > 0
    if not np.allclose(occupations[held], expected):
        raise CalculationFailed(
            "engine_error", "The engine's starting density has other atomic shells than the "
            "workbench expects, so the starting moments cannot be put into it.")
    c = orbitals[:, held]
    density = [(c * ((np.array(expected) + sign * np.array(spins)) / 2)) @ c.conj().T
               for sign in (1, -1)]
    matrices = overlaps(cell, to_numpy(mf.kpts))
    for s, electrons in enumerate(mf.nelec):
        found = sum(np.einsum("ij,ji->", density[s], m).real for m in matrices)
        density[s] = density[s] * (electrons / found if electrons else 0.0)
    return np.repeat(np.array(density)[:, None], len(matrices), axis=1)


def first_density(mf, resolved: ResolvedPeriodic) -> Any:
    """The density that a job's SCF starts from when it has no earlier one: None, the engine's
    own guess, without starting moments."""
    if resolved.magnetism is None:
        return None
    density = starting_density(mf, resolved.magnetism.atom_moments)
    return on_device(mf, density)


def on_device(mf, density) -> Any:
    """A density matrix where mf keeps its arrays."""
    if not any(c.__module__.startswith("gpu4pyscf") for c in type(mf).__mro__):
        return density
    import cupy

    return cupy.asarray(density)


def total_moment(mf) -> float:
    """The moment of the cell, from the occupations."""
    up, down = (sum(float(to_numpy(o).sum()) for o in spin) for spin in mf.mo_occ)
    return (up - down) / len(mf.kpts)
