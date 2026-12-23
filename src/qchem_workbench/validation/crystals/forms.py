"""Tables and error statistics the tiers share."""

from ..stats import deviation_stats


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
            *("| " + " | ".join(row) + " |" for row in rows), ""]


def mean_statistics(deviations: list[float]) -> dict | None:
    """The number, mean, mean absolute and largest absolute deviation, or None without any."""
    if not deviations:
        return None
    s = deviation_stats(deviations)
    return {"n": s.n, "mean": s.md, "mean_absolute": s.mad, "largest": s.max_abs}


def statistics_rows(found: dict[str, dict | None], spec: str) -> list[list[str]]:
    return [[name, str(s["n"]), format(s["mean"], spec),
             format(s["mean_absolute"], spec.lstrip("+")), format(s["largest"], spec.lstrip("+"))]
            for name, s in found.items() if s is not None]
