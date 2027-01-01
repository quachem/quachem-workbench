"""The transition-state search tier (validation/ts_search.py)."""

from dataclasses import replace
from pathlib import Path

import pytest
from helpers import HCN_COORDS, HNC_COORDS, TS_HCN_COORDS, ts_result

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.batch import read_spec, write_job
from qchem_workbench.validation.gmtkn55 import Reaction
from qchem_workbench.validation.jobs import JobOutcome, JobSpec
from qchem_workbench.validation.profiles import PROFILES, TsSearchPlan
from qchem_workbench.validation.report import render_report, report_problems
from qchem_workbench.validation.tier_gmtkn import SubsetData
from qchem_workbench.validation.ts_search import (
    load_rules,
    perturb_mode,
    perturb_noise,
    run_ts_search,
)

HYDROGEN = Molecule(name="h2", elements=("H", "H"),
                    coordinates_angstrom=((0.0, 0.0, 0.0), (0.0, 0.0, 0.74)))
PLAN = TsSearchPlan("r2scan-3c", ("ROT",), max_atoms=12)
NAMES = ["noise-0.05", "noise-0.10", "mode-plus", "mode-minus"]


def _hcn(name, coordinates):
    return Molecule(name=name, elements=("C", "N", "H"), coordinates_angstrom=coordinates)


def _subsets(reactant=HCN_COORDS):
    return {"ROT": SubsetData("ROT", [Reaction(1, ("hcn", "ts"), (-1, 1), 47.0)],
                              {"hcn": _hcn("hcn", reactant), "ts": _hcn("ts", TS_HCN_COORDS)},
                              {})}


def _run(perturbed=lambda spec: ts_result(), subsets=None):
    """The tier with a baseline that succeeds. ``perturbed(spec)`` answers the other jobs with a
    result, or with a failure's reason."""
    specs = []

    def run(spec):
        specs.append(spec)
        answer = ts_result(irc=True) if "baseline" in spec.label else perturbed(spec)
        if isinstance(answer, str):
            return JobOutcome(spec, "failed", Path("job"), None,
                              {"reason": answer, "message": "It stopped."})
        return JobOutcome(spec, "completed", Path("job"), answer, None)

    return run_ts_search(run, (PLAN,), subsets or _subsets()), specs


def _results(section):
    return {"profile": "ts-search", "image_digest": "batch", "datasets": {}, "environment": {},
            "started_at": "2026-12-31T00:00:00+00:00", "finished_at": "2026-12-31T00:00:00+00:00",
            "tiers": {"ts-search": section}}


def test_noise_has_the_stated_rms_and_does_not_move_the_centroid():
    start = _hcn("ts", TS_HCN_COORDS)
    moved = perturb_noise(start, 0.05, 20261128)
    d = [[b - a for a, b in zip(x, y, strict=True)]
         for x, y in zip(start.coordinates_angstrom, moved.coordinates_angstrom, strict=True)]
    assert (sum(x * x for row in d for x in row) / 9) ** 0.5 == pytest.approx(0.05)
    assert [sum(row[k] for row in d) for k in range(3)] == pytest.approx([0, 0, 0], abs=1e-12)


def test_the_same_seed_gives_the_same_noise_and_another_seed_gives_other_noise():
    start = _hcn("ts", TS_HCN_COORDS)
    assert perturb_noise(start, 0.05, 1) == perturb_noise(start, 0.05, 1)
    assert perturb_noise(start, 0.05, 1) != perturb_noise(start, 0.05, 2)


def test_a_mode_step_moves_the_largest_atom_by_the_stated_distance_either_way():
    mode = ((0.0, 0.0, 0.5), (0.0, 0.0, -0.25))
    assert perturb_mode(HYDROGEN, mode, 0.15, 1).coordinates_angstrom == (
        (0.0, 0.0, 0.15), (0.0, 0.0, pytest.approx(0.665)))
    assert perturb_mode(HYDROGEN, mode, 0.15, -1).coordinates_angstrom == (
        (0.0, 0.0, -0.15), (0.0, 0.0, pytest.approx(0.815)))


def test_the_baseline_follows_the_path_and_the_four_perturbed_searches_do_not():
    _, specs = _run()
    assert [s.label for s in specs] == [f"ROT/ts {n} r2scan-3c" for n in ["baseline", *NAMES]]
    assert [dict(s.ts) for s in specs] == [{"irc": True}] + [{"irc": False}] * 4
    assert specs[0].molecule.coordinates_angstrom == TS_HCN_COORDS


def test_searches_that_return_to_the_baseline_saddle_point_succeed():
    section, _ = _run()
    [plan] = section["plans"]
    assert plan["rates"] == [{"perturbation": n, "searches": 1, "successes": 1,
                              "recovered_by_restart": 0} for n in NAMES]
    assert plan["systems"][0]["ends_match_reactants"] == {"1": True}


def test_a_path_that_misses_the_published_reactant_is_reported():
    far = ((0.0, 0.0, 0.0), (0.0, 0.0, 5.0), (0.0, 5.0, 0.0))
    section, _ = _run(subsets=_subsets(reactant=far))
    assert section["plans"][0]["systems"][0]["ends_match_reactants"] == {"1": False}


def test_a_failed_search_runs_once_more_with_one_hessian_restart():
    section, specs = _run(lambda spec: "optimisation_not_converged"
                          if spec.label == "ROT/ts noise-0.10 r2scan-3c" else ts_result())
    assert [dict(s.ts) for s in specs if "restart" in s.label] == [
        {"irc": False, "hessian_restarts": 1}]
    assert section["plans"][0]["rates"][1] == {
        "perturbation": "noise-0.10", "searches": 1, "successes": 0, "recovered_by_restart": 1}


def test_a_search_that_ends_at_another_saddle_point_is_not_a_success():
    # 0.001 hartree is 0.63 kcal/mol, above the 0.1 kcal/mol limit.
    section, _ = _run(lambda spec: ts_result(energy=-92.72040066))
    [search, *_] = section["plans"][0]["systems"][0]["searches"]
    assert search["problem"] == "the search ended at another saddle point"
    assert search["energy_difference_kcal_mol"] == pytest.approx(0.6275, abs=1e-4)


def test_a_search_that_ends_at_a_minimum_is_not_a_success():
    section, _ = _run(lambda spec: ts_result(frequencies=(700.0, 2267.3, 2902.4)))
    [search, *_] = section["plans"][0]["systems"][0]["searches"]
    assert search["problem"] == "the search ended at: minimum"


def test_no_restart_is_planned_for_a_search_that_has_not_run():
    section, specs = _run(lambda spec: "not_run")
    assert len(specs) == 5
    errors, findings = report_problems(_results(section))
    assert len(errors) == 4 and findings == []


def test_a_failed_search_is_neither_an_error_nor_a_finding():
    section, _ = _run(lambda spec: "optimisation_not_converged")
    assert report_problems(_results(section)) == ([], [])


def test_a_structure_above_the_atom_limit_is_left_out():
    section = run_ts_search(None, (replace(PLAN, max_atoms=2),), _subsets())
    assert section["plans"][0]["systems"] == []


def test_the_report_gives_the_rate_for_each_perturbation():
    section, _ = _run(lambda spec: "optimisation_not_converged"
                      if spec.label == "ROT/ts noise-0.10 r2scan-3c" else ts_result())
    text = render_report(_results(section))
    assert "| noise-0.05 | 1 | 1 | 100% | 0 |" in text
    assert "| noise-0.10 | 1 | 0 | 0% | 1 |" in text
    assert "| ROT/ts | 3 | -1200 | reaction 1: yes | yes | with a restart | yes | yes |" in text


def test_a_planned_search_keeps_its_ts_settings(tmp_path):
    spec = JobSpec.make("ts-search", "x", _hcn("x", HNC_COORDS), task="ts", method="hf",
                        ts={"irc": False, "hessian_restarts": 1})
    write_job(tmp_path, spec)
    assert read_spec(tmp_path).ts == (("hessian_restarts", 1), ("irc", False))


def test_the_profile_and_the_rules_hold_the_four_perturbations():
    assert [p.name for p in load_rules().perturbations] == NAMES
    assert PROFILES["ts-search"].ts_search[0].max_atoms == 12
