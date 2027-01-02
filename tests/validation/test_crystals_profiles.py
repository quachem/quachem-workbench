"""The small profile of the crystal tiers, its cost and its list of jobs, without an engine."""

import pytest

from qchem_workbench.validation.crystals.__main__ import main
from qchem_workbench.validation.crystals.cases import Case, estimate
from qchem_workbench.validation.crystals.structures import from_prototype
from qchem_workbench.validation.crystals.suite import SMALL, matches, select

SILICON = from_prototype("silicon", "diamond", ["Si"], 5.422)


def test_every_name_of_the_small_profile_that_needs_no_download_matches_a_case():
    cases = select(())
    missing = [name for name in SMALL if not any(matches(c, name) for c in cases)]
    assert missing == ["c-x23-cell/ammonia", "c-x23-cell-molecule/ammonia"]


def test_the_small_profile_has_no_gpu_case_and_none_longer_than_two_hours():
    cases = select((), profile="small")
    assert {c.device for c in cases} == {"cpu"}
    rows = [estimate(c) for c in cases]
    assert max(r["hours_on_8_threads"] or 0 for r in rows) < 2
    assert max(r["memory_gb"] for r in rows) < 8


def test_the_estimate_of_a_cell_relaxation_counts_the_stress_and_that_of_the_atoms_does_not():
    def hours(task):
        return estimate(Case("x", "relax", SILICON, {"task": task, "method": "pbe"}))["core_hours"]
    assert hours("relax-cell") == pytest.approx(7.3, abs=0.05)
    assert hours("relax-atoms") == pytest.approx(2.2, abs=0.05)


def test_a_hybrid_case_has_no_estimated_time():
    case = Case("x", "gap", SILICON, {"method": "pbe", "band_gap": {"method": "hse06"}})
    assert estimate(case)["core_hours"] is None


def test_plan_lists_the_cpu_and_the_gpu_cases_in_their_own_files(tmp_path, capsys):
    assert main(["plan", "a0/silicon/", "--results", str(tmp_path)]) == 0
    assert (tmp_path / "todo-cpu.txt").read_text(encoding="utf-8").split() == [
        "a0/silicon/kmesh-25", "a0/silicon/kmesh-40", "a0/silicon/direct",
        "a0/silicon/differences", "a0/silicon/cpu"]
    assert (tmp_path / "todo-gpu.txt").read_text(encoding="utf-8").split() == ["a0/silicon/gpu"]
    assert "a0: 5 CPU cases, 2 core-hours" in capsys.readouterr().out


@pytest.fixture
def ran(monkeypatch):
    """The ids of the cases that the run command starts, without an engine."""
    from qchem_workbench.validation.crystals import compute

    ids = []

    def run_case(case, folder):
        ids.append(case.id)
        return {"status": "completed", "seconds": 1.0}

    monkeypatch.setattr(compute, "run_case", run_case)
    return ids


def test_an_array_task_runs_only_its_own_lines_of_the_list(tmp_path, ran):
    main(["plan", "a0/silicon/", "--results", str(tmp_path)])
    todo = str(tmp_path / "todo-cpu.txt")
    run = ["run", "--results", str(tmp_path), "--list", todo]
    assert main([*run, "--index", "1", "--per-task", "2"]) == 0
    assert ran == ["a0/silicon/direct", "a0/silicon/differences"]


def test_a_task_past_the_end_of_the_list_is_an_input_error(tmp_path, ran):
    main(["plan", "a0/silicon/", "--results", str(tmp_path)])
    assert main(["run", "--results", str(tmp_path), "--list", str(tmp_path / "todo-cpu.txt"),
                 "--index", "9"]) == 2
    assert ran == []


def test_run_without_a_name_or_a_list_is_an_input_error(tmp_path, ran):
    assert main(["run", "--results", str(tmp_path)]) == 2
    assert ran == []
