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


def is_expected_saddle(task: str | None, imaginary_count: int | None) -> bool:
    """Whether a structure that is not a minimum has what its job looked for: a
    transition-state search ends at a structure with exactly one imaginary frequency."""
    return task == "ts" and imaginary_count == 1


def not_minimum_label(imaginary_count: int | None, task: str | None = None,
                      cause: str | None = None) -> str:
    """The marking of a structure that is not a minimum: "NOT A MINIMUM: 1 imaginary frequency",
    or "NOT A MINIMUM" when it has none. Job lists know only the count; `cause` is
    not_minimum_cause's sentence where the result is at hand. For a transition-state search (task
    "ts") one imaginary frequency is the expected result, and any other count is marked
    "NOT A TRANSITION STATE"."""
    if cause is None and imaginary_count:
        cause = (f"{imaginary_count} imaginary "
                 f"frequenc{'y' if imaginary_count == 1 else 'ies'}")
    if is_expected_saddle(task, imaginary_count) and GRADIENT_ABOVE not in (cause or ""):
        return f"{cause}, as a transition state has"
    head = "NOT A TRANSITION STATE" if task == "ts" else "NOT A MINIMUM"
    return f"{head}: {cause}" if cause else head
