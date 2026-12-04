"""Running several validation jobs at once (``run --parallel N``).

The tiers ask for one job at a time and read each outcome at once, and some jobs need an earlier
job's result (a tier C UV-Vis job starts from its optimised structure). The suite therefore runs
a profile in waves. A planning pass runs the tiers with a stand-in runner: a job whose saved
outcome can be used gets it, and every other job is noted and gets a placeholder outcome that
reads as a failed job without a result. The noted jobs then run, N at a time, through the
workbench service. A job that needs another job's result is noted in a later pass, once that
result exists. When a pass notes no job, the tiers run once more with the real runner, which
reuses every job, so the results are written by the same code as a sequential run.

The workbench service decides how the jobs share the computer (docs/decisions.md, "Several
jobs on one GPU"): the suite sets its local target to N jobs at once with N jobs per GPU, and
each job gets the engine's CPU threads divided by N.
"""

import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from .jobs import JobOutcome, JobRunError, JobSpec, QcwRunner

# How often the main thread wakes while it waits for jobs, so Ctrl-C is noticed at once on
# Windows too, where waiting on a lock without a timeout cannot be interrupted.
POLL_S = 0.5


class _PlanningRunner:
    """Stands in for QcwRunner during a planning pass: reuses what can be reused and notes
    every other job. It counts nothing and reports nothing."""

    def __init__(self, runner: QcwRunner):
        self.runner = runner
        self.image_digest = runner.image_digest
        self.environment: dict = {}
        self.job_times: dict = {}
        self.jobs_run = self.jobs_reused = 0
        self.pending: dict[str, JobSpec] = {}

    def run(self, spec: JobSpec) -> JobOutcome:
        outcome = self.runner.reusable(spec)
        if outcome is not None:
            return outcome
        self.pending.setdefault(spec.key(self.image_digest), spec)
        return JobOutcome(spec, "failed", self.runner.folder(spec), None,
                          {"reason": "pending", "message": "not run yet"})


def run_batch(runner: QcwRunner, specs: list[JobSpec], parallel: int) -> None:
    """Run the jobs, at most ``parallel`` at once, in the order given.

    A job that ends as failed is an outcome like any other and the others go on. A JobRunError
    (the service or the engine cannot be used) starts no further job, lets the running ones
    finish so their results are saved, and is then raised. Ctrl-C interrupts every running
    ``qcw run`` as Ctrl-C would, which cancels its job, and is raised once they have stopped.
    """
    pool = ThreadPoolExecutor(max_workers=parallel, thread_name_prefix="validation-job")
    queue = list(reversed(specs))
    running: set[Future] = set()
    error: BaseException | None = None
    try:
        while queue or running:
            while queue and len(running) < parallel and error is None:
                running.add(pool.submit(runner.execute, queue.pop()))
            if not running:
                break
            done, running = wait(running, timeout=POLL_S, return_when=FIRST_COMPLETED)
            for future in done:
                exc = future.exception()
                if exc is not None and error is None:
                    error = exc
            if error is not None:
                queue.clear()
    except KeyboardInterrupt:
        queue.clear()
        runner.children.stop_all()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if error is not None:
        raise error


def run_in_waves[T](compute: Callable[[object], T], runner: QcwRunner, parallel: int,
                 log: Callable[[str], None] = print) -> T:
    """``compute(runner)`` with its jobs run ``parallel`` at a time. With ``parallel`` 1 it is
    exactly a sequential run."""
    if parallel < 1:
        raise ValueError(f"parallel must be at least 1, not {parallel}")
    if parallel == 1:
        return compute(runner)
    wave = 0
    while True:
        planner = _PlanningRunner(runner)
        compute(planner)
        if not planner.pending:
            break
        wave += 1
        specs = list(planner.pending.values())
        again = [s.label for s in specs if runner.ran(s)]
        if again:  # a job this session ran cannot be read back: stop rather than loop
            raise JobRunError(f"the jobs {again} ran in this session but their saved outcome "
                              "cannot be used")
        log(f"wave {wave}: running {len(specs)} jobs, {parallel} at a time")
        started = time.monotonic()
        run_batch(runner, specs, parallel)
        log(f"wave {wave}: finished in {time.monotonic() - started:.0f} s")
    return compute(runner)
