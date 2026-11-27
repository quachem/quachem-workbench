"""Progress of a real job (core/progress.py, runner/optimise.py step_callback) with PySCF and
geomeTRIC: the steps recorded, their agreement with the engine log, and a result that is the
same with and without progress."""

import json
import re
import sys

import pytest

from qchem_workbench.core.bundle import LOG_FILE, OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.progress import PROGRESS_FILE, ProgressWriter, read_progress_file
from qchem_workbench.core.result import read_result
from qchem_workbench.runner import run
from qchem_workbench.runner.run import run_bundle

from .conftest import write_bundle

# Water with one long O-H bond and an open angle, so the optimisation takes several steps.
DISTORTED_WATER = Molecule.from_xyz(
    "O 0 0 0.1173\nH 0 0.86 -0.52\nH 0 -0.7572 -0.4692", name="distorted water")
# PySCF 2.15.1 writes "cycle %d: E = %.12g  dE = %g  norm(grad) = %g" to the engine log after
# each optimisation step (pyscf/geomopt/geometric_solver.py, PySCFEngine.calc_new).
CYCLE_LINE = re.compile(r"^cycle (\d+): E = (\S+)\s+dE", re.MULTILINE)


# HF/def2-SVP on DISTORTED_WATER with this engine (2026-11-26): each step's energy and largest
# per-atom gradient norm.
STEPS = [(1, -75.94753455859674, 0.10000402996150483),
         (2, -75.96080164430266, 0.023053618577125),
         (3, -75.96126374206453, 0.00950607523388986),
         (4, -75.96133808921414, 3.881039692615774e-4),
         (5, -75.96133848014327, 9.840447040614409e-05)]


def _run(parent, device="cpu", method="hf", basis="def2-svp", task="opt-freq", code=0,
         **request):
    directory = write_bundle(parent, DISTORTED_WATER, task=task, method=method,
                             basis=basis, device=device, **request)
    assert run_bundle(directory) == code
    out = directory / OUTPUT_DIR
    return out, read_result(out / RESULT_FILE)


class _CurrentStdout:
    """Writes to whatever sys.stdout is at the time of the write."""

    def write(self, text):
        return sys.stdout.write(text)

    def flush(self):
        sys.stdout.flush()


@pytest.fixture(scope="module")
def recorded(tmp_path_factory):
    # PySCF binds its log stream to sys.stdout when it is imported (pyscf/lib/misc.py,
    # StreamObject.stdout). Under pytest that is the capture buffer, so its log lines would miss
    # the engine log that run_bundle redirects sys.stdout to; the runner itself has no capture.
    from pyscf.lib.misc import StreamObject

    saved = StreamObject.stdout
    StreamObject.stdout = _CurrentStdout()
    try:
        out, result = _run(tmp_path_factory.mktemp("progress"))
    finally:
        StreamObject.stdout = saved
    records, _ = read_progress_file(out / PROGRESS_FILE, 0)
    return out, result, records


def test_an_opt_freq_job_records_its_stages_in_order_with_several_optimisation_steps(recorded):
    _, result, records = recorded
    stages = [r.stage for r in records]
    steps = [r.step for r in records if r.step is not None]
    assert stages[0] == "optimisation" and records[0].step is None
    assert stages[-3:] == ["final_scf", "hessian", "ir_intensities"]
    assert len(steps) >= 3 and steps == list(range(1, len(steps) + 1))


def test_a_completed_optimisation_records_its_trajectory_in_the_result(recorded):
    _, result, records = recorded
    assert result.optimisation_steps == 5
    assert [(s.step, s.energy_hartree, s.max_gradient_hartree_per_bohr)
            for s in result.optimisation_trajectory] == [
        (n, pytest.approx(e, abs=1e-8), pytest.approx(g, rel=1e-5)) for n, e, g in STEPS]
    # The result's trajectory and the progress file hold the same steps.
    assert [s.energy_hartree for s in result.optimisation_trajectory] == [
        r.energy_hartree for r in records if r.step is not None]


def test_an_optimisation_that_runs_out_of_steps_keeps_its_trajectory_in_the_failed_result(
        tmp_path):
    _, result = _run(tmp_path, task="opt", code=2, opt_max_steps=2)
    assert result.failure.reason == "optimisation_not_converged"
    # geomeTRIC's maxiter of 2 allows the starting structure and two steps: 3 evaluations.
    assert result.optimisation_steps == 3
    assert [(s.step, s.energy_hartree) for s in result.optimisation_trajectory] == [
        (n, pytest.approx(e, abs=1e-8)) for n, e, _ in STEPS[:3]]


def test_each_recorded_step_energy_matches_the_engine_logs_trajectory(recorded):
    out, _, records = recorded
    logged = {int(n): float(e) for n, e in
              CYCLE_LINE.findall((out / LOG_FILE).read_text(encoding="utf-8"))}
    steps = {r.step: r.energy_hartree for r in records if r.step is not None}
    assert sorted(steps) == sorted(logged)
    for n, energy in steps.items():
        # The log prints 12 significant figures.
        assert energy == pytest.approx(logged[n], abs=1e-9), n


def test_the_last_step_is_converged_and_its_energy_is_the_results_energy(recorded):
    _, result, records = recorded
    last = [r for r in records if r.step is not None][-1]
    assert last.max_gradient_hartree_per_bohr < last.thresholds.max_gradient_hartree_per_bohr
    assert last.rms_gradient_hartree_per_bohr < last.thresholds.rms_gradient_hartree_per_bohr
    assert last.energy_hartree == pytest.approx(result.energy_hartree, abs=1e-8)
    changes = [r.energy_change_hartree for r in records if r.step is not None]
    assert changes[0] is None and all(c is not None for c in changes[1:])


def _comparable(out):
    """The result file as JSON, without what differs between any two runs: the IDs and the
    times."""
    data = json.loads((out / RESULT_FILE).read_text(encoding="utf-8"))
    for key in ("result_id", "job_id"):
        data.pop(key)
    for key in ("started_at", "finished_at"):
        data["provenance"].pop(key)
    return data


def test_a_job_whose_progress_is_not_written_writes_the_same_result_file_apart_from_ids_and_times(
        tmp_path, monkeypatch):
    class Silent(ProgressWriter):
        def _write(self, build):
            return None

    # One OpenMP thread: with several, the order of parallel sums varies from run to run and
    # moves the last digits (about 1e-10 hartree here, 2026-11-26), with or without progress.
    from pyscf import lib

    threads = lib.num_threads()
    lib.num_threads(1)
    try:
        with_progress, _ = _run(tmp_path / "with")
        # No progress record is written; the callback still records the trajectory.
        monkeypatch.setattr(run, "ProgressWriter", Silent)
        without, result = _run(tmp_path / "without")
    finally:
        lib.num_threads(threads)
    assert not (without / PROGRESS_FILE).exists() and result.optimisation_steps == 5
    assert _comparable(without) == _comparable(with_progress)


@pytest.mark.gpu
def test_a_gpu_optimisation_records_its_steps_through_the_same_callback(tmp_path):
    out, result = _run(tmp_path, device="gpu", method="b3lyp-d3bj")
    records, _ = read_progress_file(out / PROGRESS_FILE, 0)
    steps = [r for r in records if r.step is not None]
    assert result.provenance.device == "gpu"
    assert len(steps) >= 3
    assert steps[-1].energy_hartree == pytest.approx(result.energy_hartree, abs=1e-8)
