"""QUESTDB's excited states and their pairing with computed states (UV-Vis tier B).

QUESTDB (Véril et al., WIREs Comput. Mol. Sci. 2021, 11, e1517; CC BY-SA 4.0) lists, for each
molecule in a JSON file, every excited state with its symmetry label, spin, nature (valence,
Rydberg or mixed), type, special features, theoretical best estimate in aug-cc-pVTZ and whether
that estimate is within about 50 meV. The column names are those of ``data/README.md`` at the
pinned commit (sources.toml, dataset ``quest``).
"""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from ..core.result import ExcitedState
from .symmetry_labels import normalise_label

SPIN_NAMES = {1: "singlet", 3: "triplet"}


@dataclass(frozen=True)
class QuestState:
    molecule: str
    label: str  # as QUESTDB writes it, for example "^1B_{1u}"
    spin: int  # 1 singlet, 3 triplet
    nature: Literal["V", "R", "M"]
    type: str
    flags: frozenset[str]  # QUESTDB's special features: FL, PD, GD, wCT, sCT
    tbe_ev: float  # TBE/AVTZ
    safe: bool
    t1_percent: float | None

    @property
    def irrep(self) -> str:
        """The label's irreducible representation in PySCF's spelling."""
        return normalise_label(self.label)

    @property
    def spin_name(self) -> str:
        return SPIN_NAMES.get(self.spin, f"multiplicity {self.spin}")

    @property
    def label_multiplicity(self) -> int | None:
        """The multiplicity the label's superscript states, which a few records give
        differently from their ``Spin`` field."""
        match = re.match(r"\s*\^\s*(\d)", self.label)
        return int(match.group(1)) if match else None


def read_quest(json_text: str) -> list[QuestState]:
    """The states of one QUESTDB JSON file, in the file's order."""
    states = []
    for record in json.loads(json_text):
        special = record.get("Special ?")
        t1 = record.get("%T1 [CC3/AVTZ]")
        states.append(QuestState(
            molecule=record["Molecule"].strip(),
            label=record["State"].strip(),
            spin=int(record["Spin"]),
            nature=record["V/R"].strip(),
            type=record["Type"].strip(),
            flags=frozenset(re.findall(r"\w+", special)) if special else frozenset(),
            tbe_ev=float(record["TBE/AVTZ"]),
            safe=record["Safe ? (~50 meV)"].strip() == "Y",
            t1_percent=None if t1 is None else float(t1)))
    return states


@dataclass(frozen=True)
class Match:
    """A reference state and the computed state paired with it, or None with the reason."""

    reference: QuestState
    computed: ExcitedState | None
    reason: str | None = None
    # True when the reference has no partner because too few states of its spin and
    # representation were computed (as against an unlabelled state below the partner).
    shortfall: bool = False


def match_quest(computed: list[ExcitedState], reference: list[QuestState]) -> list[Match]:
    """Pair states within each spin and irreducible representation: the n-th reference state in
    energy order with the n-th computed state in energy order. Every reference state gets a
    Match, in the order given; one without a partner has ``computed`` None and a reason.

    A computed state without a label could belong to any representation, so a pair is made only
    when no unlabelled computed state of the same spin lies at or below the computed partner;
    otherwise the reference state is reported unmatched."""
    by_group: dict[tuple[str, str], list[ExcitedState]] = defaultdict(list)
    unlabelled: dict[str, list[float]] = defaultdict(list)
    for state in sorted(computed, key=lambda s: s.energy_ev):
        if state.symmetry is None:
            unlabelled[state.spin].append(state.energy_ev)
        else:
            by_group[(state.spin, state.symmetry)].append(state)
    rank: dict[int, int] = {}
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for position, ref in sorted(enumerate(reference), key=lambda p: p[1].tbe_ev):
        group = (ref.spin_name, ref.irrep)
        rank[position] = counts[group]
        counts[group] += 1
    matches = []
    for position, ref in enumerate(reference):
        group = (ref.spin_name, ref.irrep)
        n = rank[position]
        candidates = by_group.get(group, [])
        if n >= len(candidates):
            matches.append(Match(ref, None, f"no computed {ref.spin_name} {ref.irrep} state "
                                            f"number {n + 1}: {len(candidates)} were computed",
                                 shortfall=True))
            continue
        partner = candidates[n]
        if any(e <= partner.energy_ev for e in unlabelled.get(ref.spin_name, [])):
            matches.append(Match(ref, None, f"a computed {ref.spin_name} state without a label "
                                            f"lies at or below {partner.energy_ev:.3f} eV"))
            continue
        matches.append(Match(ref, partner))
    return matches
