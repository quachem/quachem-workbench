import pytest
from nmr_set_cases import GROUPS, TMS_BOTH, two_conformers

from qchem_workbench.core.nmr import MeasuredShift
from qchem_workbench.core.nmr_sets import (
    CandidateAverage,
    average_candidate,
    rank_candidates,
)
from qchem_workbench.core.nmr_shifts import GroupShift, NmrShifts


def test_two_conformers_2_kj_mol_apart_are_weighted_0_691_and_0_309_at_298_15_k():
    avg = average_candidate("butanol", two_conformers(2.0), TMS_BOTH, GROUPS)
    assert [r.weight for r in avg.conformers] == pytest.approx(
        [0.6914252456146682, 0.3085747543853317], rel=1e-9)
    assert avg.weights_from == "gibbs"


def test_the_averaged_shielding_of_an_atom_is_the_weighted_mean_of_its_conformers():
    avg = average_candidate("butanol", two_conformers(2.0, atom5=(31.0, 30.0)), TMS_BOTH, GROUPS)
    [a5] = [a for a in avg.shifts.atoms if a.atom == 5]
    assert a5.shielding_ppm == pytest.approx(30.691425245614667, rel=1e-9)


def test_a_conformer_that_is_not_a_minimum_makes_the_weights_use_electronic_energies():
    avg = average_candidate("butanol", two_conformers(2.0, second_minimum=False), TMS_BOTH,
                            GROUPS)
    assert avg.weights_from == "electronic"
    assert "Conformer 2 is not a minimum, so the weights use electronic energies." in avg.warnings


def test_a_conformer_that_optimised_to_the_same_structure_as_a_lower_one_gets_no_weight():
    avg = average_candidate("butanol", two_conformers(0.1, same_structure=True), TMS_BOTH,
                            GROUPS)
    assert [(r.weight, r.duplicate_of) for r in avg.conformers] == [(1.0, None), (None, 1)]


def test_a_failed_conformer_is_left_out_and_named():
    avg = average_candidate("butanol", two_conformers(2.0, second_failed=True), TMS_BOTH,
                            GROUPS)
    assert avg.conformers[1].excluded_reason == "the job failed"
    assert avg.conformers[0].weight == 1.0


def test_an_unfinished_conformer_makes_the_average_say_it_will_change():
    rows = two_conformers(2.0)
    rows[1] = (rows[1][0], None, "running")
    avg = average_candidate("butanol", rows, TMS_BOTH, GROUPS)
    assert "1 of 2 conformers have finished; the average will change." in avg.warnings


def candidate(name, c=(), h=()):
    groups = tuple(GroupShift(key=f"C{i + 1}", element="C", atoms=(i,), count=1,
                              shielding_ppm=0.0, shift_ppm=v, reason="single")
                   for i, v in enumerate(c))
    groups += tuple(GroupShift(key=f"H{i + 10}", element="H", atoms=(i + 9,), count=1,
                               shielding_ppm=0.0, shift_ppm=v, reason="single")
                    for i, v in enumerate(h))
    shifts = NmrShifts(job_id="", level="", conversions={}, atoms=(), groups=groups,
                       grouping_source="", rdkit_version="")
    return CandidateAverage(name=name, conformers=(), weights_from="gibbs", temperature_k=298.15,
                            shifts=shifts, warnings=())


def test_candidates_are_ranked_by_carbon_mae_when_carbon_shifts_were_measured():
    ranking, by = rank_candidates([candidate("B", c=[12.0, 49.0]), candidate("A", c=[10.0, 50.0])],
                                  {"C": [MeasuredShift(10.5), MeasuredShift(50.0)]})
    assert by == "C" and [s.name for s in ranking if s.nucleus == "C"] == ["A", "B"]
    assert [s.mae_ppm for s in ranking if s.nucleus == "C"] == pytest.approx([0.25, 1.25])


def test_without_carbon_shifts_the_candidates_are_ranked_by_hydrogen():
    _, by = rank_candidates([candidate("A", h=[1.0])], {"H": [MeasuredShift(1.1)], "C": []})
    assert by == "H"
