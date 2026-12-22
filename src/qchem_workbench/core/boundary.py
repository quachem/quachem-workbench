"""The boundary between the quantum and classical regions: hydrogen link atoms and the classical
charges near a cut bond, with the chain rules that carry their gradients back to real atoms.

A cut bond joins a quantum atom Q1 to a classical atom M1. A hydrogen link atom caps Q1 on the
Q1-M1 line. The charge of M1 is handled by one of two schemes:

- Z1 removes the charge of M1.
- RCD, the redistributed charge and dipole scheme (Lin and Truhlar, J. Phys. Chem. A 2005, 109,
  3991), removes the charge q0 of M1, places 2 q0 / n at the midpoint of each of the n bonds from
  M1 to its classical neighbours M2, and subtracts q0 / n from each M2, which keeps the total
  charge and the M1-M2 bond dipoles.

Before either scheme, the fractional charge of each residue that the boundary cuts is added to
its M1 atoms, so the classical part of the residue carries an integer charge (Wang and Truhlar,
J. Chem. Theory Comput. 2010, 6, 359, balanced schemes). Pure NumPy, coordinates in any length
unit.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np


def link_position(q1: np.ndarray, m1: np.ndarray, ratio: float) -> np.ndarray:
    """The link atom on the Q1-M1 line at `ratio` of the Q1-M1 distance from Q1."""
    return q1 + ratio * (m1 - q1)


def distribute_link_gradient(gradient: np.ndarray, ratio: float
                             ) -> tuple[np.ndarray, np.ndarray]:
    """The chain rule of link_position: the link atom's gradient split onto Q1 and M1."""
    return (1 - ratio) * gradient, ratio * gradient


def link_positions(coords: np.ndarray, boundary: Sequence[tuple[int, int]], ratio: float
                   ) -> np.ndarray:
    return np.array([link_position(coords[q], coords[m], ratio) for q, m in boundary]
                    ).reshape(-1, 3)


def add_link_gradients(gradient: np.ndarray, link_gradient: np.ndarray,
                       boundary: Sequence[tuple[int, int]], ratio: float) -> None:
    """Add each link atom's gradient onto its Q1 and M1 in `gradient` (one row per atom)."""
    for (q, m), g in zip(boundary, link_gradient, strict=True):
        g_q, g_m = distribute_link_gradient(g, ratio)
        gradient[q] += g_q
        gradient[m] += g_m


def balance_cut_residues(charges: np.ndarray, quantum: set[int],
                         boundary: Sequence[tuple[int, int]], residue_of: Sequence[int],
                         formal: Sequence[int]) -> np.ndarray:
    """The classical charges with each cut residue's fractional charge added to its M1 atoms
    (shared equally when the residue has several), so the classical atoms of the residue add up
    to the sum of their formal charges. Quantum atoms keep their charges here; the caller leaves
    them out of the embedding."""
    out = np.array(charges, dtype=float)
    by_residue: dict[int, list[int]] = {}
    for _, m in boundary:
        by_residue.setdefault(residue_of[m], [])
        if m not in by_residue[residue_of[m]]:
            by_residue[residue_of[m]].append(m)
    for residue, m1s in by_residue.items():
        members = [i for i, r in enumerate(residue_of) if r == residue and i not in quantum]
        target = sum(formal[i] for i in members)
        delta = target - float(out[members].sum())
        for m in m1s:
            out[m] += delta / len(m1s)
    return out


@dataclass(frozen=True)
class EmbeddingCharges:
    """The point charges the quantum region feels: their positions, their values, and for each
    one the atoms its position depends on with their weights (1 for an atom's own charge, 0.5
    and 0.5 for an RCD midpoint)."""

    positions: np.ndarray
    charges: np.ndarray
    sources: tuple[tuple[tuple[int, float], ...], ...]


def boundary_charges(charges: np.ndarray, coords: np.ndarray, quantum: set[int],
                     boundary: Sequence[tuple[int, int]],
                     neighbours: Sequence[Sequence[int]],
                     scheme: Literal["rcd", "z1"]) -> EmbeddingCharges:
    """The embedding charges for `charges` (already balanced) of every classical atom, with
    the M1 atoms treated by `scheme`. Classical atoms keep system order; the RCD midpoint
    charges follow them, in the order of the boundary."""
    values = np.array(charges, dtype=float)
    m1s = list(dict.fromkeys(m for _, m in boundary))
    midpoints: list[tuple[np.ndarray, float, tuple[tuple[int, float], ...]]] = []
    for m in m1s:
        q0 = values[m]
        values[m] = 0.0
        if scheme == "z1":
            continue
        m2s = [j for j in neighbours[m] if j not in quantum]
        if not m2s:
            continue
        share = q0 / len(m2s)
        for j in m2s:
            values[j] -= share
            midpoints.append((0.5 * (coords[m] + coords[j]), 2 * share, ((m, 0.5), (j, 0.5))))
    classical = [i for i in range(len(values)) if i not in quantum]
    positions = [coords[i] for i in classical] + [p for p, _, _ in midpoints]
    out = [values[i] for i in classical] + [q for _, q, _ in midpoints]
    sources = tuple(((i, 1.0),) for i in classical) + tuple(s for _, _, s in midpoints)
    return EmbeddingCharges(positions=np.array(positions, dtype=float).reshape(-1, 3),
                            charges=np.array(out, dtype=float), sources=sources)


def distribute_charge_gradient(gradient: np.ndarray, embedding: EmbeddingCharges,
                               atom_count: int) -> np.ndarray:
    """The gradient on the embedding charges' positions carried onto the atoms they depend on,
    one row per atom of the system."""
    out = np.zeros((atom_count, 3))
    for g, source in zip(gradient, embedding.sources, strict=True):
        for atom, weight in source:
            out[atom] += weight * g
    return out
