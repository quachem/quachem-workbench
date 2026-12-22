"""NMR arithmetic: tensors, the conversion of shieldings to shifts, Boltzmann weights, averages,
the pairing of measured with computed shifts, and the regression fit of validation tier C.

web/app/src/chem/nmr.ts implements match_shifts and group_mean for the interface, and both are
tested against tests/fixtures/nmr-shifts.json.

Sources: the anisotropy convention is sigma33 - (sigma11 + sigma22) / 2 with ordered eigenvalues
of the symmetric part; R is the constant of core/isomers.py (CODATA, 8.314462618 J/(mol K)). The
pairing of unassigned shifts (an order-preserving minimum-cost matching) and the Boltzmann
weighting are workbench choices, provisional (docs/decisions.md, "NMR shifts, groups and
conformers").
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from .isomers import GAS_CONSTANT_J_PER_MOL_K

R_KJ_PER_MOL_K = GAS_CONSTANT_J_PER_MOL_K / 1000


def _symmetric_eigenvalues(t) -> np.ndarray:
    a = np.asarray(t, dtype=float)
    return np.linalg.eigvalsh((a + a.T) / 2)  # ascending


def isotropic(t) -> float:
    return float(np.trace(np.asarray(t, dtype=float)) / 3)


def anisotropy(t) -> float:
    s11, s22, s33 = _symmetric_eigenvalues(t)
    return float(s33 - (s11 + s22) / 2)


def span(t) -> float:
    s = _symmetric_eigenvalues(t)
    return float(s[2] - s[0])


def shift_from_tms(sigma: float, sigma_tms: float) -> float:
    return sigma_tms - sigma


def shift_from_regression(sigma: float, slope: float, intercept: float) -> float:
    return (sigma - intercept) / slope


def boltzmann_weights(
    relative_energies_kj_mol: Sequence[float], temperature_k: float
) -> list[float]:
    if not relative_energies_kj_mol:
        return []
    low = min(relative_energies_kj_mol)
    terms = [
        math.exp(-(e - low) / (R_KJ_PER_MOL_K * temperature_k)) for e in relative_energies_kj_mol
    ]
    total = sum(terms)
    return [t / total for t in terms]


def weighted_mean(values: Sequence[float], weights: Sequence[float]) -> float:
    return sum(v * w for v, w in zip(values, weights, strict=True)) / sum(weights)


def group_mean(values_by_atom: Mapping[int, float], atoms: Sequence[int]) -> float:
    return sum(values_by_atom[a] for a in atoms) / len(atoms)


@dataclass(frozen=True)
class MeasuredShift:
    value_ppm: float
    atoms: tuple[int, ...] = ()
    label: str = ""


@dataclass(frozen=True)
class ComputedGroup:
    key: str
    atoms: tuple[int, ...]
    shift_ppm: float


@dataclass(frozen=True)
class ShiftPair:
    measured: MeasuredShift
    group_key: str | None
    computed_ppm: float | None
    difference_ppm: float | None
    how: Literal["assigned", "ordered", "unpaired"]


@dataclass(frozen=True)
class MatchResult:
    pairs: list[ShiftPair]
    unpaired_groups: list[str] = field(default_factory=list)
    mae_ppm: float | None = None
    max_abs_ppm: float | None = None


def _ordered_matching(c: list[float], m: list[float]) -> list[tuple[int, int]]:
    """Pairs (i, j) of sorted computed c and sorted measured m: every item of the shorter list
    pairs with one of the longer, in order, with the smallest sum of |c_i - m_j|. Ties prefer
    pairing earlier items."""
    swap = len(m) > len(c)
    a, b = (m, c) if swap else (c, m)  # b is the shorter list, every b_j is paired
    n, k = len(a), len(b)
    inf = float("inf")
    f = [[inf] * (k + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        f[i][0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, min(i, k) + 1):
            take = f[i - 1][j - 1] + abs(a[i - 1] - b[j - 1])
            skip = f[i - 1][j]
            f[i][j] = take if take <= skip else skip
    pairs, i, j = [], n, k
    while j > 0:
        if f[i][j] == f[i - 1][j - 1] + abs(a[i - 1] - b[j - 1]):
            pairs.append((i - 1, j - 1))
            i -= 1
            j -= 1
        else:
            i -= 1
    pairs.reverse()
    return [(q, p) for p, q in pairs] if swap else pairs


def match_shifts(measured: Sequence[MeasuredShift], groups: Sequence[ComputedGroup]) -> MatchResult:
    by_atom = {a: g for g in groups for a in g.atoms}
    out: list[ShiftPair | None] = [None] * len(measured)
    used: set[str] = set()
    for idx, ms in enumerate(measured):
        if not ms.atoms:
            continue
        missing = [a for a in ms.atoms if a not in by_atom]
        if missing:
            raise ValueError(
                f"measured shift {ms.value_ppm:g} ppm names atom {missing[0] + 1}, "
                "which has no computed shift of this nucleus"
            )
        named = [by_atom[a] for a in ms.atoms]
        value = sum(g.shift_ppm for g in named) / len(named)
        keys = sorted({g.key for g in named})
        used.update(keys)
        out[idx] = ShiftPair(ms, "+".join(keys), value, value - ms.value_ppm, "assigned")
    free = sorted((g for g in groups if g.key not in used), key=lambda g: g.shift_ppm)
    loose = sorted(
        (i for i, ms in enumerate(measured) if not ms.atoms), key=lambda i: measured[i].value_ppm
    )
    for gi, mi in _ordered_matching(
        [g.shift_ppm for g in free], [measured[i].value_ppm for i in loose]
    ):
        g, idx = free[gi], loose[mi]
        out[idx] = ShiftPair(
            measured[idx], g.key, g.shift_ppm, g.shift_ppm - measured[idx].value_ppm, "ordered"
        )
        used.add(g.key)
    pairs = [p or ShiftPair(measured[i], None, None, None, "unpaired") for i, p in enumerate(out)]
    diffs = [abs(p.difference_ppm) for p in pairs if p.difference_ppm is not None]
    return MatchResult(
        pairs,
        [g.key for g in groups if g.key not in used],
        sum(diffs) / len(diffs) if diffs else None,
        max(diffs) if diffs else None,
    )


@dataclass(frozen=True)
class LinearFit:
    slope: float
    intercept: float
    rmsd_ppm: float
    loo_rmsd_ppm: float
    n: int


def _ols(pairs):
    n = len(pairs)
    md = sum(d for d, _ in pairs) / n
    ms = sum(s for _, s in pairs) / n
    slope = sum((d - md) * (s - ms) for d, s in pairs) / sum((d - md) ** 2 for d, _ in pairs)
    return slope, ms - slope * md


def fit_shielding_regression(pairs: Sequence[tuple[float, float]]) -> LinearFit:
    if len(pairs) < 3:
        raise ValueError("a regression needs at least three (measured shift, shielding) pairs")
    m, b = _ols(pairs)
    rmsd = math.sqrt(sum(((s - b) / m - d) ** 2 for d, s in pairs) / len(pairs))
    loo = []
    for i, (d, s) in enumerate(pairs):
        mi, bi = _ols([p for j, p in enumerate(pairs) if j != i])
        loo.append((s - bi) / mi - d)
    return LinearFit(m, b, rmsd, math.sqrt(sum(x * x for x in loo) / len(loo)), len(pairs))
