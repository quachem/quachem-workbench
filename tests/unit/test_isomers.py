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
    assert group.sentence == ("Acetaldehyde is lowest in G; vinyl alcohol is 42.0 kJ/mol higher "
                              "and oxirane is 112.9 kJ/mol higher.")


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
    assert (group.sentence, group.sentence_e) == (
        "Vinyl alcohol is lowest in G; acetaldehyde is 26.3 kJ/mol higher.",
        "Acetaldehyde is lowest in E; vinyl alcohol is 26.3 kJ/mol higher.")


def test_a_saddle_point_lowest_in_e_is_ranked_with_a_warning():
    [group] = _groups("a saddle point lowest")
    assert group.warnings == ["The lowest structure, planar ammonia, is not a minimum, so this "
                              "ranking may be wrong; re-optimise it before you rely on the order."]
    assert group.rows[0].minimum_check == "not a minimum (1 imaginary frequency, 845i cm⁻¹)"


def test_a_job_without_a_result_leaves_the_populations_out():
    [group] = _groups("one job without a result")
    assert ([r.population for r in group.rows], group.population_note) == ([None, None, None], None)


def test_different_formulas_give_no_ranking():
    [group] = _groups("different formulas")
    assert (group.lowest, group.sentence, [r.delta_e_kj for r in group.rows]) == (
        None, None, [None, None])
