"""Classify a stationary point from its harmonic frequencies and residual gradient.

A negative frequency stands for an imaginary one. Every imaginary frequency counts toward the
classification; the noise threshold changes only the message (provisional; docs/decisions.md,
"Transition-state searches").
"""

from collections.abc import Sequence
from typing import Literal

StationaryPoint = Literal["minimum", "first-order saddle", "higher-order saddle", "not stationary"]

# Workbench choice, provisional; design 2026-11-28 section 4.3 and chemist question 9.
NOISE_THRESHOLD_CM1 = 50.0


def _imaginary(frequencies_cm1: Sequence[float]) -> list[float]:
    """The sizes of the imaginary frequencies, largest first."""
    return sorted((-f for f in frequencies_cm1 if f < 0), reverse=True)


def _listed(sizes: Sequence[float]) -> str:
    return ", ".join(f"{s:.1f}i" for s in sizes) + " cm⁻¹"


def classify_stationary_point(
    frequencies_cm1: Sequence[float], is_stationary: bool
) -> StationaryPoint:
    if not is_stationary:
        return "not stationary"
    n = len(_imaginary(frequencies_cm1))
    if n == 0:
        return "minimum"
    return "first-order saddle" if n == 1 else "higher-order saddle"


def stationary_message(frequencies_cm1: Sequence[float], is_stationary: bool) -> str | None:
    """The message for a higher-order saddle point, or None for any other structure (a
    structure that is not stationary has the residual-gradient warning instead)."""
    if classify_stationary_point(frequencies_cm1, is_stationary) != "higher-order saddle":
        return None
    sizes = _imaginary(frequencies_cm1)
    message = (
        f"This structure has {len(sizes)} imaginary frequencies ({_listed(sizes)}), so it is "
        "a higher-order saddle point and not a transition state. Displace it along the "
        "second imaginary mode and search again."
    )
    smaller = sizes[1:]
    if all(s < NOISE_THRESHOLD_CM1 for s in smaller):
        message += (
            f" The smaller ones ({_listed(smaller)}) may come from integration-grid noise, "
            "and a finer grid (a higher grid_level) may remove them."
        )
    return message
