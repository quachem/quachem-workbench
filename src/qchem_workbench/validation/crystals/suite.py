"""Every case of the crystal tiers. A tier module has cases(cache), section(values) and
render(section). cache is the folder of the downloaded structures, or None."""

from pathlib import Path

from . import tier_a0, tier_a1, tier_b, tier_c
from .cases import Case

TIERS = {"a0": tier_a0, "a1": tier_a1, "b": tier_b, "c": tier_c}
# The profiles: names of cases and groups (matches), or None for every case. "small" holds light
# crystals for a first run on CPU nodes, and no case that needs a GPU. Provisional choices, made by
# the estimates of cases.py.
SMALL = (
    *(f"a0/{solid}/{check}" for solid in ("silicon", "diamond", "hbn")
      for check in ("kmesh-25", "kmesh-40", "direct", "differences")),
    *(f"a1/{crystal}/dzvp-molopt-sr/" for crystal in (
        "C-diamond", "Si-diamond", "Li2O", "BeO", "MgO", "CaO", "SiO2")),
    "a1/Si-diamond/tzv2p-molopt/",
    *(f"b/{solid}/pbe" for solid in ("Si", "C", "SiC-3C", "BN-cubic", "AlP", "LiF", "MgO")),
    "b/Si/hse06", "b/AlP/hse06",
    "c-lattice/Si/",  # the relaxation beside the equation of state
    *(f"c-eos/{solid}/" for solid in ("C", "Si", "SiC", "AlP", "LiF")),
    "c-x23-cell/ammonia", "c-x23-cell-molecule/ammonia",
)
PROFILES: dict[str, tuple[str, ...] | None] = {"small": SMALL, "full": None}


def all_cases(cache: Path | None = None) -> list[Case]:
    return [case for tier in TIERS.values() for case in tier.cases(cache)]


def matches(case: Case, name: str) -> bool:
    """name: a case's id, or with a trailing slash the start of the ids of a group of cases."""
    return case.id == name or (name.endswith("/") and case.id.startswith(name))


def select(names, cache: Path | None = None, profile: str = "full") -> list[Case]:
    """The profile's cases that the names match, in the order of the suite; all of them without a
    name."""
    wanted = PROFILES[profile]
    return [case for case in all_cases(cache)
            if (wanted is None or any(matches(case, name) for name in wanted))
            and (not names or any(matches(case, name) for name in names))]
