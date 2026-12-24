"""Comparing the QM/MM energies of a job set (QM/MM design, "Results").

Two QM/MM energies are comparable only when the jobs share a partition: the same atoms and
parameters, the same quantum atoms, the same boundary scheme and the same fixed atoms
(core/qmmm_result.py, partition_hash). The comparison groups the completed results by partition
hash, gives each job's energy relative to the lowest of its group in kJ/mol, and labels every
difference "one structure each, no sampling of the environment". It never takes a gas-phase
result, and jobs of different partitions are listed apart with the reason.
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from .qmmm_result import SAMPLING_LABEL, QmmmResult
from .units import HARTREE_TO_KJ_PER_MOL

DIFFERENT_PARTITIONS = (
    "different environments: these jobs differ in their atoms, force field, quantum region, "
    "boundary scheme or fixed atoms, so their energies are not compared")


class QmmmRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    total_hartree: float
    relative_kj_per_mol: float


class QmmmGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    partition_hash: str
    label: str
    rows: tuple[QmmmRow, ...]


class QmmmComparison(BaseModel):
    model_config = ConfigDict(frozen=True)

    groups: tuple[QmmmGroup, ...]
    # Set when the jobs fall into more than one partition.
    note: str | None = None
    # The jobs whose results are not QM/MM results, which never enter the comparison.
    left_out: tuple[str, ...] = ()


def compare_qmmm(results: Sequence[tuple[str, object]]) -> QmmmComparison:
    """The comparison of (job name, result) pairs. Only completed QmmmResults enter it; the
    names of the other results are listed in left_out."""
    groups: dict[str, list[tuple[str, float]]] = {}
    left_out = []
    for name, result in results:
        if not isinstance(result, QmmmResult) or result.status != "completed":
            left_out.append(name)
            continue
        groups.setdefault(result.partition_hash, []).append(
            (name, result.energies.total_hartree))
    out = []
    for key, members in groups.items():
        lowest = min(e for _, e in members)
        rows = tuple(QmmmRow(name=n, total_hartree=e,
                             relative_kj_per_mol=(e - lowest) * HARTREE_TO_KJ_PER_MOL)
                     for n, e in sorted(members, key=lambda m: m[1]))
        out.append(QmmmGroup(partition_hash=key, label=SAMPLING_LABEL, rows=rows))
    return QmmmComparison(groups=tuple(out),
                          note=DIFFERENT_PARTITIONS if len(out) > 1 else None,
                          left_out=tuple(left_out))
