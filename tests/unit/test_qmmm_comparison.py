"""Comparing QM/MM energies in a job set (core/qmmm_compare.py)."""

import pytest
from test_qmmm_result import ENERGIES, result

from qchem_workbench.core.qmmm_compare import DIFFERENT_PARTITIONS, compare_qmmm
from qchem_workbench.core.qmmm_result import QmmmEnergies

SAME = "sha256:" + "1" * 64
OTHER = "sha256:" + "2" * 64


def with_total(total: float, partition: str = SAME, **changes):
    quantum = total - ENERGIES["classical_hartree"]
    energies = QmmmEnergies(**{**ENERGIES, "total_hartree": total,
                               "embedded_quantum_hartree": quantum})
    return result(energies=energies, partition_hash=partition, **changes)


def test_set_comparison_gives_kj_per_mol_between_qmmm_jobs_with_same_partition():
    comparison = compare_qmmm([("reactant", with_total(-1000.0)),
                               ("product", with_total(-1000.01))])
    group = comparison.groups[0]
    assert [r.name for r in group.rows] == ["product", "reactant"]
    assert group.rows[1].relative_kj_per_mol == pytest.approx(26.255, abs=1e-3)
    assert comparison.note is None


def test_set_comparison_refuses_jobs_with_different_partitions_and_says_why():
    comparison = compare_qmmm([("rcd", with_total(-1000.0)),
                               ("z1", with_total(-1000.01, OTHER))])
    assert len(comparison.groups) == 2
    assert all(len(g.rows) == 1 and g.rows[0].relative_kj_per_mol == 0 for g in
               comparison.groups)
    assert comparison.note == DIFFERENT_PARTITIONS
    assert comparison.note.startswith("different environments")


def test_set_comparison_never_mixes_qmmm_and_gas_phase_results():
    gas_phase = object()  # a preset calculation's result
    comparison = compare_qmmm([("protein", with_total(-1000.0)), ("gas", gas_phase)])
    assert [r.name for g in comparison.groups for r in g.rows] == ["protein"]
    assert comparison.left_out == ("gas",)


def test_qmmm_difference_is_labelled_one_structure_each():
    comparison = compare_qmmm([("a", with_total(-1000.0)), ("b", with_total(-999.0))])
    assert comparison.groups[0].label == "one structure each, no sampling of the environment"
