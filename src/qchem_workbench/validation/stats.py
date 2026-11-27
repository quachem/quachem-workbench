"""Deviation statistics and frequency scale-factor fits."""

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class DeviationStats:
    """Statistics of deviations (calculated minus reference)."""

    n: int
    md: float  # mean signed deviation
    mad: float  # mean absolute deviation
    rmsd: float  # root-mean-square deviation
    max_abs: float  # largest absolute deviation


def deviation_stats(deviations: Sequence[float]) -> DeviationStats:
    """Summarise deviations (calculated minus reference).

    Empty input raises ValueError, because every statistic is undefined without a value. A single
    deviation is valid: md is that value and mad, rmsd and max_abs are its magnitude.
    """
    if not deviations:
        raise ValueError("no deviations to summarise")
    n = len(deviations)
    return DeviationStats(
        n=n,
        md=sum(deviations) / n,
        mad=sum(abs(d) for d in deviations) / n,
        rmsd=math.sqrt(sum(d * d for d in deviations) / n),
        max_abs=max(abs(d) for d in deviations),
    )


@dataclass(frozen=True)
class ScaleFactorFit:
    """A least-squares scale factor for harmonic frequencies against fundamentals.

    ``factor`` minimises the sum of (s * harmonic - fundamental)^2 (Scott and Radom, J. Phys.
    Chem. 1996, 100, 16502; equation 4 of Tikhonov et al., ChemPhysChem 2024, 25, e202400547).
    ``relative_factor`` minimises the sum of (s * harmonic / fundamental - 1)^2 (their
    equation 5).
    """

    n: int
    factor: float
    relative_factor: float
    rms_residual_cm1: float  # RMS of factor * harmonic - fundamental
    ratio_spread: float  # sqrt(sum of residuals^2 / sum of harmonic^2)
    standard_error: float  # standard error of factor from the fit, with n - 1 degrees of freedom


def fit_scale_factor(pairs: Sequence[tuple[float, float]]) -> ScaleFactorFit:
    """Fit from (harmonic, fundamental) pairs in cm-1.

    Fewer than two pairs raise ValueError, because the standard error needs n - 1 degrees of
    freedom (this also covers empty input). A zero or negative frequency raises ValueError, which
    keeps every denominator (the sum of squared harmonics and the fundamentals in the ratios)
    positive.
    """
    if len(pairs) < 2:
        raise ValueError("a scale factor needs at least two frequencies")
    if any(w <= 0 or v <= 0 for w, v in pairs):
        raise ValueError("every harmonic and fundamental frequency must be positive")
    sum_ww = sum(w * w for w, _ in pairs)
    factor = sum(w * v for w, v in pairs) / sum_ww
    ratios = [w / v for w, v in pairs]
    relative = sum(ratios) / sum(r * r for r in ratios)
    residual_sq = sum((factor * w - v) ** 2 for w, v in pairs)
    n = len(pairs)
    return ScaleFactorFit(
        n=n,
        factor=factor,
        relative_factor=relative,
        rms_residual_cm1=math.sqrt(residual_sq / n),
        ratio_spread=math.sqrt(residual_sq / sum_ww),
        standard_error=math.sqrt(residual_sq / ((n - 1) * sum_ww)),
    )
