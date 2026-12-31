"""Every case of the crystal tiers. A tier module has cases(cache), section(values) and
render(section). cache is the folder of the downloaded structures, or None."""

from pathlib import Path

from . import tier_a0, tier_a1, tier_b, tier_c
from .cases import Case

TIERS = {"a0": tier_a0, "a1": tier_a1, "b": tier_b, "c": tier_c}


def all_cases(cache: Path | None = None) -> list[Case]:
    return [case for tier in TIERS.values() for case in tier.cases(cache)]


def matches(case: Case, name: str) -> bool:
    """name: a case's id, or with a trailing slash the start of the ids of a group of cases."""
    return case.id == name or (name.endswith("/") and case.id.startswith(name))


def select(names, cache: Path | None = None) -> list[Case]:
    """The cases that the names match, in the order of the suite; all of them without a name."""
    return [case for case in all_cases(cache)
            if not names or any(matches(case, name) for name in names)]
