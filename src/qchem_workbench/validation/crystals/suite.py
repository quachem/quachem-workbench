"""Every case of the crystal tiers. A tier module has cases(), section(values) and
render(section)."""

from . import tier_a0
from .cases import Case

TIERS = {"a0": tier_a0}


def all_cases() -> list[Case]:
    return [case for tier in TIERS.values() for case in tier.cases()]


def select(prefixes) -> list[Case]:
    """The cases whose id starts with one of the prefixes; all of them without a prefix."""
    return [case for case in all_cases()
            if not prefixes or any(case.id.startswith(p) for p in prefixes)]
