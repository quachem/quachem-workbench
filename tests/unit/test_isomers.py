"""The job-set comparison against the fixture the mock API's copy also reads
(web/app/src/api/mock/isomers.test.ts), so the two cannot drift."""

import json
import math
from pathlib import Path

import pytest

from qchem_workbench.core.isomers import GAS_CONSTANT_J_PER_MOL_K, IsomerInput, compare

FIXTURE = Path(__file__).parents[1] / "fixtures" / "isomer-comparison.json"
CASES = json.loads(FIXTURE.read_text("utf-8"))["cases"]


def _close(got, want, path="") -> None:
    """Walk dicts and lists, comparing floats to a relative 1e-6 and everything else exactly."""
    if isinstance(want, dict):
        assert isinstance(got, dict) and got.keys() == want.keys(), path
        for key in want:
            _close(got[key], want[key], f"{path}.{key}")
    elif isinstance(want, list):
        assert isinstance(got, list) and len(got) == len(want), path
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            _close(g, w, f"{path}[{i}]")
    elif isinstance(want, float) and not isinstance(want, bool):
        assert isinstance(got, float) and math.isclose(got, want, rel_tol=1e-6, abs_tol=1e-9), \
            f"{path}: {got} != {want}"
    else:
        assert got == want, f"{path}: {got!r} != {want!r}"


def _groups(name: str):
    case = next(c for c in CASES if c["name"] == name)
    return compare([IsomerInput(**i) for i in case["inputs"]])


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_comparison_matches_the_shared_fixture(case):
    got = [g.model_dump(mode="json") for g in compare([IsomerInput(**i) for i in case["inputs"]])]
    _close(got, case["expected"])


def test_the_ranking_sentence_names_the_lowest_and_the_gaps():
    [group] = _groups("three C2H4O isomers")
    assert group.sentences["kJ/mol"] == (
        "Acetaldehyde is lowest in G; vinyl alcohol is 42.01 kJ/mol higher and oxirane is 112.90 "
        "kJ/mol higher.")


def test_the_ranking_sentence_follows_the_unit_with_two_decimals():
    [group] = _groups("three C2H4O isomers")
    assert (group.sentences["kcal/mol"], group.sentences["eV"]) == (
        "Acetaldehyde is lowest in G; vinyl alcohol is 10.04 kcal/mol higher and oxirane is "
        "26.98 kcal/mol higher.",
        "Acetaldehyde is lowest in G; vinyl alcohol is 0.44 eV higher and oxirane is 1.17 eV "
        "higher.")


def test_three_isomers_are_ranked_by_g_lowest_first():
    [group] = _groups("three C2H4O isomers")
    assert (group.rank_by, [r.name for r in group.rows]) == (
        "dG", ["acetaldehyde", "vinyl alcohol", "oxirane"])


def test_vinyl_alcohol_is_42_008_kj_per_mol_above_acetaldehyde_in_g():
    [group] = _groups("three C2H4O isomers")
    assert group.rows[1].delta_g_kj == pytest.approx(0.016 * 2625.499639479)


def test_populations_follow_boltzmann_at_298_15_k():
    [group] = _groups("three C2H4O isomers")
    rt = GAS_CONSTANT_J_PER_MOL_K * 298.15 / 1000
    weights = [math.exp(-0.0), math.exp(-0.016 * 2625.499639479 / rt),
               math.exp(-0.043 * 2625.499639479 / rt)]
    assert [r.population for r in group.rows] == pytest.approx(
        [w / sum(weights) for w in weights], rel=1e-9)


def test_the_e_sentence_names_a_different_lowest_when_e_and_g_disagree():
    [group] = _groups("E and G disagree")
    assert (group.sentences["kJ/mol"], group.sentences_e["kJ/mol"]) == (
        "Vinyl alcohol is lowest in G; acetaldehyde is 26.25 kJ/mol higher.",
        "Acetaldehyde is lowest in E; vinyl alcohol is 26.25 kJ/mol higher.")


def test_a_saddle_point_lowest_in_e_is_ranked_with_a_warning():
    [group] = _groups("a saddle point lowest")
    assert group.warnings == ["The lowest structure, planar ammonia, is not a minimum, so this "
                              "ranking may be wrong; re-optimise it before you rely on the order."]
    assert group.rows[0].minimum_check == "not a minimum (1 imaginary frequency, 845i cm⁻¹)"


def test_an_unfinished_job_holds_the_populations_back_and_is_named():
    [group] = _groups("one job without a result")
    assert ([r.population for r in group.rows], group.population_note) == (
        [None, None, None],
        "Populations appear when every structure has a Gibbs energy; oxirane has none yet.")


def test_a_job_that_ended_without_a_result_is_left_out_of_the_populations_and_named():
    [group] = _groups("a failed job left out of the populations")
    assert group.rows[0].population == pytest.approx(0.999999956)
    assert group.population_note.endswith("They leave out oxirane, which ended without a result.")


def test_unchecked_structures_ranked_first_carry_the_caution():
    [group] = _groups("single points without frequencies")
    assert group.warnings == [
        "These structures were not checked with a frequency calculation, so the workbench "
        "cannot tell whether each is a minimum; the ranking assumes they are."]


def test_structures_of_different_charge_are_not_compared():
    [group] = _groups("different charges")
    assert ([r.formula for r in group.rows], group.lowest) == (["C2H4O", "C2H4O+"], None)


def test_structures_of_different_spin_are_ranked_with_each_spin_state_named():
    [group] = _groups("different spin states")
    assert [r.spin_state for r in group.rows] == ["singlet", "triplet"]
    assert group.warnings[0].startswith("These structures have different spin states (singlet, "
                                        "triplet)")


def test_different_integration_grids_carry_a_warning():
    [group] = _groups("different integration grids")
    assert group.warnings == [
        "These jobs used different integration grids (levels 3 and 5), so part of each energy "
        "difference may come from the grids rather than the structures."]


def test_different_effective_core_potentials_carry_a_warning():
    [group] = _groups("different effective core potentials")
    assert group.warnings == [
        "These jobs assigned effective core potentials differently (I: def2-svp; none), so their "
        "energies may not be comparable."]


def test_a_level_with_one_result_says_there_is_nothing_to_compare():
    first, _ = _groups("different levels of theory")
    assert (first.lowest, first.rows[0].rank, first.summary_note) == (
        None, None, "Only acetaldehyde has a result at r2scan-3c/def2-mtzvpp, so there is "
        "nothing to compare at this level.")


def test_a_ranking_by_e_states_why_g_was_withheld():
    [group] = _groups("a saddle point lowest")
    assert group.rank_by_reason == ("This group is ranked by E because a Gibbs energy needs a "
                                    "frequency calculation at a minimum, and planar ammonia is "
                                    "not a minimum.")


def test_a_stand_in_row_is_marked_beside_a_real_one():
    [group] = _groups("a stand-in result beside a real one")
    assert [r.stand_in for r in group.rows] == [False, True]


def test_different_formulas_give_no_ranking():
    [group] = _groups("different formulas")
    assert (group.lowest, group.sentences, [r.delta_e_kj for r in group.rows]) == (
        None, None, [None, None])
