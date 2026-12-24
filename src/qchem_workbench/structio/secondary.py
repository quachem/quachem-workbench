"""Helices and strands of a protein from its backbone, for files that give no secondary-structure
records: the hydrogen-bond definition of Kabsch and Sander (DSSP; W. Kabsch and C. Sander,
Biopolymers 1983, 22, 2577-2637), written for the workbench from the paper's rules.

- Each backbone N-H gets its hydrogen 1.0 Å from N, opposite the previous residue's C=O, as the
  paper places it; a file's own hydrogens are not used, so the result does not depend on them.
- A hydrogen bond from the C=O of residue i to the N-H of residue j has the electrostatic energy
  E = 0.084 * 332 * (1/r_ON + 1/r_CH - 1/r_OH - 1/r_CN) kcal/mol, and counts when E < -0.5.
- An n-turn at i is a bond from i to i+n. Two 4-turns at i-1 and i make residues i to i+3 an
  alpha-helix (DSSP's H).
- A bridge between i and j is parallel when the bonds (i-1 -> j and j -> i+1) or (j-1 -> i and
  i -> j+1) exist, and antiparallel when (i -> j and j -> i) or (i-1 -> j+1 and j-1 -> i+1) exist.
  Residues in a ladder of two or more consecutive bridges are strand (DSSP's E).

The editor keeps two of DSSP's eight classes: H as helix and E as strand. 3-10 and pi helices,
isolated bridges, turns and bends count as neither, and ladders are not joined across bulges, so
a strand interrupted by a bulge shows as two strands. Records in the file always take precedence.
"""

from collections.abc import Sequence

import numpy as np

from ..core.annotations import Residue
from .templates import AMINO_ACIDS

ASSIGNED_NOTE = ("the file has no helix or strand records (HELIX and SHEET, or _struct_conf), so "
                 "the editor assigned them from the backbone hydrogen bonds by Kabsch and "
                 "Sander's DSSP definition (alpha-helices and beta-ladders only)")
# Kabsch and Sander's constants: partial charges 0.42 e and 0.20 e and f = 332, and the cutoff.
ENERGY_FACTOR = 0.084 * 332
HBOND_CUTOFF_KCAL = -0.5
NH_LENGTH = 1.0
# The most an N may lie from the previous residue's C for the two to be one chain.
MAX_PEPTIDE_BOND = 2.5
# Pairs farther apart than this (CA to CA) cannot form a backbone hydrogen bond.
MAX_CA_DISTANCE = 9.0


def _backbone(atom_names, residue_index, residues, coordinates):
    """For each amino-acid residue, in order: (residue index, N, CA, C, O) positions, or None
    for a residue missing one of them."""
    atoms: dict[int, dict[str, np.ndarray]] = {}
    for i, r in enumerate(residue_index):
        if residues[r].name.upper() not in AMINO_ACIDS:
            continue
        name = atom_names[i]
        if name in ("N", "CA", "C", "O"):
            atoms.setdefault(r, {}).setdefault(name, np.asarray(coordinates[i], dtype=float))
    out = []
    for r in sorted(atoms):
        a = atoms[r]
        if all(k in a for k in ("N", "CA", "C", "O")):
            out.append((r, a["N"], a["CA"], a["C"], a["O"]))
    return out


def assign_secondary(atom_names: Sequence[str], residue_index: Sequence[int],
                     residues: Sequence[Residue], coordinates) -> list[str]:
    """The secondary structure of every residue: "helix", "strand" or "none"."""
    result = ["none"] * len(residues)
    chain = _backbone(atom_names, residue_index, residues, coordinates)
    n = len(chain)
    if n < 3:
        return result
    N = np.array([c[1] for c in chain])
    CA = np.array([c[2] for c in chain])
    C = np.array([c[3] for c in chain])
    O = np.array([c[4] for c in chain])  # noqa: E741
    # Residue k follows k-1 in the chain when the peptide bond is there.
    linked = np.zeros(n, dtype=bool)
    linked[1:] = np.linalg.norm(N[1:] - C[:-1], axis=1) < MAX_PEPTIDE_BOND
    same_chain = [residues[chain[k][0]].chain for k in range(n)]
    for k in range(1, n):
        linked[k] &= same_chain[k] == same_chain[k - 1]
    H = N.copy()
    for k in range(1, n):
        if linked[k]:
            d = C[k - 1] - O[k - 1]
            H[k] = N[k] + NH_LENGTH * d / np.linalg.norm(d)
    donor = linked & np.array([residues[c[0]].name.upper() != "PRO" for c in chain])
    # hbond[i, j]: the C=O of i bonds the N-H of j.
    hbond = np.zeros((n, n), dtype=bool)
    close = np.linalg.norm(CA[:, None, :] - CA[None, :, :], axis=2) < MAX_CA_DISTANCE
    for i in range(n):
        for j in np.nonzero(close[i])[0]:
            if j == i or abs(int(j) - i) < 2 or not donor[j]:
                continue
            r_on = np.linalg.norm(O[i] - N[j])
            r_ch = np.linalg.norm(C[i] - H[j])
            r_oh = np.linalg.norm(O[i] - H[j])
            r_cn = np.linalg.norm(C[i] - N[j])
            energy = ENERGY_FACTOR * (1 / r_on + 1 / r_ch - 1 / r_oh - 1 / r_cn)
            hbond[i, j] = energy < HBOND_CUTOFF_KCAL

    def bond(i: int, j: int) -> bool:
        return 0 <= i < n and 0 <= j < n and bool(hbond[i, j])

    def continuous(a: int, b: int) -> bool:
        """Residues a to b (a <= b) form one unbroken chain."""
        return 0 <= a and b < n and bool(np.all(linked[a + 1:b + 1]))

    secondary = ["none"] * n
    turn4 = [bond(i, i + 4) and continuous(i, i + 4) for i in range(n)]
    for i in range(1, n):
        if turn4[i - 1] and turn4[i]:
            for k in range(i, min(i + 4, n)):
                secondary[k] = "helix"
    # Bridges, by the pairs they join and their direction.
    bridges: dict[tuple[int, int], str] = {}
    for i in range(1, n - 1):
        if not continuous(i - 1, i + 1):
            continue
        for j in range(1, n - 1):
            if abs(i - j) < 3 or not continuous(j - 1, j + 1):
                continue
            if (bond(i - 1, j) and bond(j, i + 1)) or (bond(j - 1, i) and bond(i, j + 1)):
                bridges[(i, j)] = "parallel"
            elif (bond(i, j) and bond(j, i)) or (bond(i - 1, j + 1) and bond(j - 1, i + 1)):
                bridges[(i, j)] = "antiparallel"
    for (i, j), kind in bridges.items():
        # A ladder: the next residue along i bridges the next (parallel) or previous
        # (antiparallel) residue along j, or the one before does.
        step = 1 if kind == "parallel" else -1
        if bridges.get((i + 1, j + step)) == kind or bridges.get((i - 1, j - step)) == kind:
            for k in (i, j):
                if secondary[k] != "helix":
                    secondary[k] = "strand"
    for k, (r, *_rest) in enumerate(chain):
        result[r] = secondary[k]
    return result
