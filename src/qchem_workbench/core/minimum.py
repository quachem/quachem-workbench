"""The words for a structure that is not a minimum, shared by the command line's result text
and the service's summary; the interface's labels.ts (notMinimumCause, notMinimumLabel) writes
the same sentences."""

import math
from collections.abc import Sequence

GRADIENT_ABOVE = "the residual gradient is above the optimiser's thresholds"


def _wavenumber(frequency_cm1: float) -> str:
    # Half away from zero, as JavaScript's Math.round does for these positive values.
    return f"{math.floor(abs(frequency_cm1) + 0.5)}i"


def _joined(parts: Sequence[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def not_minimum_cause(imaginary_cm1: Sequence[float], gradient_above: bool) -> str:
    """What makes a structure not a minimum: "1 imaginary frequency (845i cm⁻¹)", "2 imaginary
    frequencies (845i and 120i cm⁻¹)", the residual gradient, or both joined with "and"."""
    parts = []
    if imaginary_cm1:
        n = len(imaginary_cm1)
        values = _joined([_wavenumber(f) for f in imaginary_cm1])
        parts.append(f"{n} imaginary frequenc{'y' if n == 1 else 'ies'} ({values} cm⁻¹)")
    if gradient_above:
        parts.append(GRADIENT_ABOVE)
    return " and ".join(parts)


def not_minimum_label(imaginary_count: int | None) -> str:
    """The short marking in job lists, which know only how many imaginary frequencies a result
    has: "NOT A MINIMUM: 1 imaginary frequency", or "NOT A MINIMUM" when it has none."""
    if not imaginary_count:
        return "NOT A MINIMUM"
    return (f"NOT A MINIMUM: {imaginary_count} imaginary "
            f"frequenc{'y' if imaginary_count == 1 else 'ies'}")
