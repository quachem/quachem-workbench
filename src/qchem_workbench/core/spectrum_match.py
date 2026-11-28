"""How well a predicted IR spectrum matches a measured one: a score from 0 to 1 that suggests which
candidate of a job set fits a measured spectrum best (spec section 2, job 1, for a set).

The method is a workbench choice, provisional until the chemist collaborator's review
(docs/decisions.md, "Spectrum match score (provisional)"):
- A measured trace is compared on a 2 cm-1 grid from 400 to 4000 cm-1, over the part of that
  range the trace covers. The predicted spectrum is broadened with Lorentzians of the job page's
  line width (web/app/src/chem/spectrum.ts, broadened). Both are scaled to 0..1 over the
  compared range, a transmittance trace turned over (1 - T) as the job page does, and the score
  is their cosine similarity.
- A measured peak list is paired one-to-one with the scaled modes of at least 1 km/mol: the
  closest pair first, each peak and mode used once, and only within 60 cm-1. The score is the
  fraction of measured peaks paired times exp(-mean |difference| / 30 cm-1).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

GRID_FROM_CM1 = 400.0
GRID_TO_CM1 = 4000.0
GRID_STEP_CM1 = 2.0
PAIR_WINDOW_CM1 = 60.0
PAIR_SCALE_CM1 = 30.0
MIN_INTENSITY_KM_MOL = 1.0  # as the job page's pairing (spectrum.ts, matchPeaks)


@dataclass(frozen=True)
class Trace:
    """A measured spectrum as two columns: wavenumbers in cm-1 and absorbance or
    transmittance in any units."""

    x: Sequence[float]
    y: Sequence[float]
    kind: Literal["absorbance", "transmittance"]


@dataclass(frozen=True)
class Peaks:
    """Measured peak positions in cm-1."""

    wavenumbers: Sequence[float]


def predicted_curve(modes: Sequence[tuple[float, float]], factor: float, fwhm: float,
                    x: Sequence[float]) -> list[float]:
    """The broadened spectrum at each x: a Lorentzian of full width `fwhm` and height equal to
    the intensity at each scaled real mode (harmonic frequency times `factor`). Imaginary modes,
    stored as negative frequencies, are left out."""
    if not fwhm > 0:
        raise ValueError("the line width must be a positive number")
    half2 = (fwhm / 2) ** 2
    real = [(f * factor, i) for f, i in modes if f > 0]
    return [sum(i * half2 / ((v - c) ** 2 + half2) for c, i in real) for v in x]


def _grid() -> list[float]:
    count = round((GRID_TO_CM1 - GRID_FROM_CM1) / GRID_STEP_CM1) + 1
    return [GRID_FROM_CM1 + GRID_STEP_CM1 * i for i in range(count)]


def _interpolate(xs: list[float], ys: list[float], points: list[float]) -> list[float]:
    out, j = [], 0
    for p in points:
        while j < len(xs) - 2 and xs[j + 1] < p:
            j += 1
        x0, x1, y0, y1 = xs[j], xs[j + 1], ys[j], ys[j + 1]
        out.append(y0 if x1 == x0 else y0 + (y1 - y0) * (p - x0) / (x1 - x0))
    return out


def _unit_range(values: list[float]) -> list[float]:
    lo, hi = min(values), max(values)
    span = hi - lo
    return [0.0] * len(values) if span == 0 else [(v - lo) / span for v in values]


def _trace_score(modes, factor: float, fwhm: float, trace: Trace) -> float:
    if len(trace.x) != len(trace.y):
        raise ValueError(f"the measured spectrum has {len(trace.x)} wavenumbers but "
                         f"{len(trace.y)} values")
    rows = sorted((float(a), float(b)) for a, b in zip(trace.x, trace.y, strict=True)
                  if math.isfinite(a) and math.isfinite(b))
    if len(rows) < 2:
        raise ValueError("the measured spectrum has fewer than two points")
    xs, ys = [r[0] for r in rows], [r[1] for r in rows]
    points = [p for p in _grid() if xs[0] <= p <= xs[-1]]
    if len(points) < 2:
        raise ValueError(f"the measured spectrum ({xs[0]:g} to {xs[-1]:g} cm-1) does not "
                         f"cover the compared range of {GRID_FROM_CM1:g} to {GRID_TO_CM1:g} "
                         "cm-1")
    measured = _unit_range(_interpolate(xs, ys, points))
    if trace.kind == "transmittance":
        measured = [1 - v for v in measured]
    predicted = _unit_range(predicted_curve(modes, factor, fwhm, points))
    dot = sum(a * b for a, b in zip(measured, predicted, strict=True))
    norms = math.sqrt(sum(a * a for a in measured)) * math.sqrt(sum(b * b for b in predicted))
    return 0.0 if norms == 0 else min(1.0, max(0.0, dot / norms))


def pair_peaks(modes: Sequence[tuple[float, float]], factor: float,
               peaks: Sequence[float]) -> list[tuple[int, int, float]]:
    """(peak index, mode index, scaled mode minus peak) for each pairing, one-to-one, closest
    first, within PAIR_WINDOW_CM1."""
    candidates = sorted(
        (abs(f * factor - p), k, m, f * factor - p)
        for k, p in enumerate(peaks) for m, (f, i) in enumerate(modes)
        if f > 0 and i >= MIN_INTENSITY_KM_MOL and abs(f * factor - p) <= PAIR_WINDOW_CM1)
    used_peaks: set[int] = set()
    used_modes: set[int] = set()
    pairs = []
    for _, k, m, diff in candidates:
        if k in used_peaks or m in used_modes:
            continue
        used_peaks.add(k)
        used_modes.add(m)
        pairs.append((k, m, diff))
    return pairs


def _peak_score(modes, factor: float, peaks: Peaks) -> float:
    if not peaks.wavenumbers:
        raise ValueError("the measured peak list is empty")
    pairs = pair_peaks(modes, factor, peaks.wavenumbers)
    if not pairs:
        return 0.0
    mean = sum(abs(d) for _, _, d in pairs) / len(pairs)
    return len(pairs) / len(peaks.wavenumbers) * math.exp(-mean / PAIR_SCALE_CM1)


def match_score(modes: Sequence[tuple[float, float]], factor: float, fwhm: float,
                measured: Trace | Peaks) -> float:
    """The score, 0 to 1, of the predicted modes ((harmonic frequency in cm-1, intensity in
    km/mol), negative frequencies for imaginary modes) against a measured trace or peak list."""
    if not factor > 0:
        raise ValueError("the scale factor must be a positive number")
    if isinstance(measured, Trace):
        return _trace_score(modes, factor, fwhm, measured)
    return _peak_score(modes, factor, measured)
