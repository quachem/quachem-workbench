"""run --parallel N: jobs run N at a time in waves, with the same results as one at a time."""

import json
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import write_result
from qchem_workbench.validation import parallel
from qchem_workbench.validation.jobs import Children, JobRunError, JobSpec, QcwRunner, run_command
from qchem_workbench.validation.parallel import run_batch, run_in_waves

DIGEST = "sha256:" + "a" * 64


def _spec(label):
    return JobSpec.make("a0", label, "O", task="single-point", method="hf", device="cpu")


class ThreadSafeQcw:
    """Stands in for `qcw run --json` called from several threads: each job gets a folder of its
    own and a result whose energy is minus the length of its label. ``codes`` gives a label
    another exit code, ``hooks`` a function to call before the job finishes."""

    def __init__(self, make_result, codes=None, hooks=None):
        self.make_result, self.codes, self.hooks = make_result, codes or {}, hooks or {}
        self.calls: list[str] = []
        self.lock = threading.Lock()

    def __call__(self, args):
        if args[3:5] == ["jobs", "list"]:  # no job of an earlier session to follow
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(
                {"schema": "qcw.jobs.v1", "jobs": []}), stderr="")
        source = Path(args[args.index("run") + 1])
        label = tomllib.loads(source.read_text(encoding="utf-8"))["molecule"][0]["name"]
        with self.lock:
            self.calls.append(label)
        if label in self.hooks:
            self.hooks[label]()
        code = self.codes.get(label, 0)
        directory = Path(args[args.index("--out") + 1]) / source.parent.name
        directory.mkdir(parents=True, exist_ok=True)
        if code == 0:
            (directory / OUTPUT_DIR).mkdir(exist_ok=True)
            write_result(directory / OUTPUT_DIR / RESULT_FILE,
                         self.make_result(-float(len(label))))
        document = {"schema": "qcw.run.v1", "jobs": [{
            "directory": str(directory), "status": "completed" if code == 0 else "failed",
            "failure": None if code == 0 else {"reason": "scf_not_converged",
                                               "message": "The SCF did not converge."}}]}
        stdout = json.dumps(document) if code in (0, 3) else '{"error": "engine"}'
        return subprocess.CompletedProcess(args, code, stdout=stdout, stderr="")


def _runner(folder, qcw, **kw):
    return QcwRunner(folder, "img", DIGEST, command=qcw, log=lambda m: None, **kw)


def _dependent(runner):
    """Two independent jobs and a third that starts from the first one's result."""
    first = runner.run(_spec("first"))
    second = runner.run(_spec("second job"))
    outcomes = {"first": first, "second": second}
    if first.status == "completed":
        outcomes["third"] = runner.run(_spec(f"third from {first.result.energy_hartree}"))
    return {name: (o.status, o.result.energy_hartree if o.result else None)
            for name, o in outcomes.items()}


def test_with_parallel_1_the_tiers_run_once_with_the_runner_itself(tmp_path, make_result):
    qcw = ThreadSafeQcw(make_result)
    runner = _runner(tmp_path, qcw)
    seen = []
    run_in_waves(lambda r: seen.append(r), runner, 1, log=lambda m: None)
    assert seen == [runner]


def test_parallel_results_equal_the_sequential_results_and_each_job_runs_once(
        tmp_path, make_result):
    sequential = run_in_waves(_dependent, _runner(tmp_path / "one", ThreadSafeQcw(make_result)),
                              1, log=lambda m: None)
    qcw = ThreadSafeQcw(make_result)
    runner = _runner(tmp_path / "three", qcw)
    assert run_in_waves(_dependent, runner, 3, log=lambda m: None) == sequential == {
        "first": ("completed", -5.0), "second": ("completed", -10.0),
        "third": ("completed", -15.0)}
    assert sorted(qcw.calls) == ["first", "second job", "third from -5.0"]
    assert qcw.calls[-1] == "third from -5.0"  # it waited for the first job's result
    assert (runner.jobs_run, runner.jobs_reused) == (3, 0)


def test_a_wave_runs_its_jobs_at_the_same_time(tmp_path, make_result):
    both_started = threading.Barrier(2, timeout=10)
    qcw = ThreadSafeQcw(make_result, hooks={"first": both_started.wait,
                                            "second job": both_started.wait})
    run_in_waves(_dependent, _runner(tmp_path, qcw), 2, log=lambda m: None)
    assert not both_started.broken


def test_a_second_session_reuses_every_job_of_a_parallel_run(tmp_path, make_result):
    run_in_waves(_dependent, _runner(tmp_path, ThreadSafeQcw(make_result)), 2,
                 log=lambda m: None)
    qcw = ThreadSafeQcw(make_result)
    again = _runner(tmp_path, qcw)
    run_in_waves(_dependent, again, 2, log=lambda m: None)
    assert qcw.calls == []
    assert (again.jobs_run, again.jobs_reused) == (0, 3)


def test_a_failed_job_does_not_stop_the_other_jobs_of_its_wave(tmp_path, make_result):
    qcw = ThreadSafeQcw(make_result, codes={"first": 3})
    outcome = run_in_waves(_dependent, _runner(tmp_path, qcw), 2, log=lambda m: None)
    assert outcome == {"first": ("failed", None), "second": ("completed", -10.0)}


def test_with_retry_failed_a_failed_job_runs_once_per_session(tmp_path, make_result):
    _runner(tmp_path, ThreadSafeQcw(make_result, codes={"first": 3})).run(_spec("first"))
    qcw = ThreadSafeQcw(make_result, codes={"first": 3})
    runner = _runner(tmp_path, qcw, retry_failed=True)
    run_in_waves(_dependent, runner, 2, log=lambda m: None)
    assert sorted(qcw.calls) == ["first", "second job"]


def test_a_run_error_starts_no_further_job_and_lets_the_running_ones_finish(
        tmp_path, make_result):
    qcw = ThreadSafeQcw(make_result, codes={"broken": 4},
                        hooks={"slow": lambda: time.sleep(0.5)})
    runner = _runner(tmp_path, qcw)
    with pytest.raises(JobRunError, match="exited with code 4"):
        run_batch(runner, [_spec("slow"), _spec("broken"), _spec("never")], 2)
    assert sorted(qcw.calls) == ["broken", "slow"]
    assert runner.reusable(_spec("slow")).status == "completed"


def test_ctrl_c_stops_every_running_job_and_starts_no_other(tmp_path, make_result, monkeypatch):
    stopped = threading.Event()

    class SpyChildren(Children):
        def stop_all(self, grace_s=0):
            stopped.set()

    qcw = ThreadSafeQcw(make_result, hooks={"a": stopped.wait, "b": stopped.wait})
    runner = _runner(tmp_path, qcw)
    runner.children = SpyChildren()
    real_wait = parallel.wait

    def interrupted_wait(*args, **kwargs):
        real_wait(*args, **kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr(parallel, "wait", interrupted_wait)
    with pytest.raises(KeyboardInterrupt):
        run_batch(runner, [_spec("a"), _spec("b"), _spec("c")], 2)
    assert stopped.is_set()
    assert sorted(qcw.calls) == ["a", "b"]


def test_stopping_the_children_interrupts_every_running_qcw_run(tmp_path):
    script = tmp_path / "child.py"
    script.write_text("import signal, sys, time\n"
                      "def stop(*a):\n    sys.exit(130)\n"
                      "signal.signal(signal.SIGINT, stop)\n"
                      "if hasattr(signal, 'SIGBREAK'):\n"
                      "    signal.signal(signal.SIGBREAK, stop)\n"
                      "print('up', flush=True)\n"
                      "for _ in range(600):\n    time.sleep(0.1)\n", encoding="utf-8")
    children = Children()
    codes = []

    def child():
        codes.append(run_command([sys.executable, str(script)], timeout_s=60,
                                 children=children).returncode)

    threads = [threading.Thread(target=child) for _ in range(2)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + 20
    while len(children._procs) < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(1.0)  # let both children install their handlers
    started = time.monotonic()
    children.stop_all(grace_s=10)
    for thread in threads:
        thread.join(timeout=15)
    assert codes == [130, 130]
    assert time.monotonic() - started < 10


def test_waves_run_only_the_jobs_for_the_chosen_devices_and_end(tmp_path, make_result):
    qcw = ThreadSafeQcw(make_result)
    runner = _runner(tmp_path, qcw, devices=frozenset({"cpu"}))
    specs = [JobSpec.make("a0", f"m{i} {d}", "O", task="single-point", method="hf", device=d)
             for i in range(3) for d in ("cpu", "gpu")]

    def compute(r):
        return {s.label: r.run(s).status for s in specs}

    statuses = run_in_waves(compute, runner, parallel=3, log=lambda m: None)
    assert sorted(qcw.calls) == ["m0 cpu", "m1 cpu", "m2 cpu"]
    assert statuses == {"m0 cpu": "completed", "m0 gpu": "failed", "m1 cpu": "completed",
                        "m1 gpu": "failed", "m2 cpu": "completed", "m2 gpu": "failed"}
    assert runner.not_run == {"a0 m0 gpu", "a0 m1 gpu", "a0 m2 gpu"}
