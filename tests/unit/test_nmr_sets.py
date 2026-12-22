from types import SimpleNamespace

import pytest
from helpers import nmr_block, nmr_result_for

from qchem_workbench.chem.nmr_equivalence import equivalence_groups
from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.nmr import MeasuredShift
from qchem_workbench.core.nmr_sets import (
    CandidateAverage,
    average_candidate,
    rank_candidates,
)
from qchem_workbench.core.nmr_shifts import GroupShift, NmrShifts, TmsConversion
from qchem_workbench.storage.records import NmrMember

HARTREE_KJ = 2625.499639479
BUTANOL = molecule_from_smiles("CCCCO", name="butanol")  # C0 C1 C2 C3 O4 H5..H14
GROUPS = equivalence_groups(BUTANOL).groups
TMS = TmsConversion(job_id="J-TMS", result_id="R-TMS",
                    level="B3LYP/pcSseg-2 at r2SCAN-3c structures", sigma_h_ppm=31.8,
                    sigma_c_ppm=184.0)
TMS_BOTH = {"H": TMS, "C": TMS}


def _result(molecule, isos, energy, gibbs, minimum=True):
    r = nmr_result_for(molecule, nmr_block(molecule, isos))
    thermo = SimpleNamespace(gibbs_hartree=gibbs, temperature_k=298.15) if gibbs else None
    return r.model_copy(update={"energy_hartree": energy, "thermochemistry": thermo,
                                "vibrations": SimpleNamespace(is_minimum=minimum)})


def two_conformers(dg_kj, atom5=(31.0, 30.0), second_minimum=True, same_structure=False,
                   second_failed=False):
    """Two conformers of 1-butanol whose Gibbs (and electronic) energies differ by dg_kj."""
    n = len(BUTANOL.elements)
    moved = BUTANOL if same_structure else BUTANOL.with_coordinates(
        [(x, y, z + (0.4 if i == 0 else 0.0))
         for i, (x, y, z) in enumerate(BUTANOL.coordinates_angstrom)])
    isos1 = [30.0] * n
    isos2 = [30.0] * n
    isos1[5], isos2[5] = atom5
    e1, e2 = -233.0, -233.0 + dg_kj / HARTREE_KJ
    first = _result(BUTANOL, isos1, e1, e1 + 0.1)
    second = _result(moved, isos2, e2, e2 + 0.1 if second_minimum else None,
                     minimum=second_minimum)
    m1 = NmrMember(job_id="J1", candidate="butanol", conformer=1, source="conformer-search")
    m2 = NmrMember(job_id="J2", candidate="butanol", conformer=2, source="conformer-search")
    if second_failed:
        return [(m1, first, "finished"), (m2, None, "failed")]
    return [(m1, first, "finished"), (m2, second, "finished")]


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
