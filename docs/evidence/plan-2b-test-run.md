# Plan 2b test run

Date: 2026-11-25, on the development machine (Windows 11, Docker Desktop 29.5.2 with the WSL2 backend, Python 3.13.3 in the host virtual environment). Branch `plan-2b`, code as of 2026-11-25; the working tree held the Task 15 tests and documents, which the close-out commit adds.

## Images

| Image | Image ID |
|---|---|
| `qcw-engine:0.1.0.dev0` (from `qcw engine build --json`, 4.5 s: every layer before `COPY src` was cached, and the last four layers were rebuilt from this branch's source) | `sha256:a8bdf028dbcd68200418338e832d6725009a738ad19470afeb46fd6937ac762e` |
| `qcw-engine-test:plan-2a` (the engine-test image of the Plan 2a run, not rebuilt) | `sha256:760f4f6728ad43a5b8ef69f21bcbeafe60cbc124207d1254db52821d28eee6f0` |

## Suites

| Suite | Command | Result |
|---|---|---|
| Host unit and invariants | `.venv/Scripts/python.exe -m pytest tests/unit tests/invariants -q -p no:cacheprovider` | 1054 passed, 5 skipped in 94.20 s. The skips are four POSIX permission-bit tests and one symbolic-link test that this account cannot create links for. The slowest test, the demonstration service process end to end, took 23 s. |
| Lint | `.venv/Scripts/python.exe -m ruff check .` | All checks passed. |
| Docker integration | `QCW_DOCKER_TESTS=1 .venv/Scripts/python.exe -m pytest tests/docker -v -p no:cacheprovider` | 7 passed in 66.99 s: Plan 1's executor test, Plan 2a's five manager tests, and `test_qcw_run_through_the_real_service_and_docker_completes_a_job`, which ran a Hartree-Fock/def2-SVP water single point on the CPU through a real service, the command line and the engine container. |
| Engine (GPU) | `QCW_ENGINE_TEST_TAG=qcw-engine-test:plan-2b bash scripts/engine-tests.sh -q -p no:cacheprovider`, on the branch as of 2026-11-25, on the RTX 3070, image `sha256:4a5629525b4409415e8a44021126e109f3a2422d98fe9a4e794feccb0f52d433` | 174 passed, 1 failed in 1914 s. The failure was `test_wb97x_3c_water_frequencies_and_intensities_on_the_cpu`: PySCF's CPHF Krylov solver raised `numpy.linalg.LinAlgError: Singular matrix` in `lib.linalg_helper._per_rhs_refine`. The same test, run five more times in the same image with the same command, passed each time (13 to 20 s), so the failure is intermittent. Plan 2b changes no runner code. The engine follow-up is to make the runner recover from a singular step in the CPHF solve and to report a reproducer to PySCF. |

No test failed in these runs, so none was rerun.

## Python 3.12 on Linux (after the final review)

A Python 3.12 run on Linux found that `Ticker` set `self._stop`, a name that Python 3.12's `Thread.join()` calls, so six host tests failed there while they passed under Python 3.13 on Windows. The attribute is renamed, an invariant now checks every Thread subclass, and `.python-version` pins the development environment to 3.12.

| Run | Command | Result |
|---|---|---|
| Windows, Python 3.12.13 venv | `.venv/Scripts/python.exe -m pytest tests/unit tests/invariants -q -p no:cacheprovider` | 1103 passed, 7 skipped in 102 s |
| Windows, Docker integration | `QCW_DOCKER_TESTS=1 .venv/Scripts/python.exe -m pytest tests/docker -q -p no:cacheprovider` | 7 passed in 66 s |
| `python:3.12-slim` (Python 3.12.16), as a non-root user | `uv sync --frozen --extra app`, `uv run pytest tests/unit tests/invariants -q -p no:cacheprovider`, `uv run ruff check .` | 1108 passed, 2 skipped (a Windows access-list test and a POSIX umask test) in 147.5 s; ruff clean |

## End to end without Docker

`tests/unit/test_service_end_to_end.py` starts `python -m qchem_workbench.service run --home <temporary folder> --demo` as a separate process and drives it with the command line. It checks that:

- `qcw run examples/water-opt-freq.toml --target stub` completes, and the result is gas-phase with `stand_in: true` and the stub methods paragraph;
- a wait follows the event stream, with one listing and then events only;
- a queued job is cancelled;
- `qcw service stop` ends the process with exit code 0, removes `service.json` and leaves the index marked clean.

## Throughput of 300 stub jobs

`docs/evidence/2026-11-25-stub-throughput/measure.py` submits 300 jobs in one submission to a stub target that takes 64 at once, through a real service in the same process. The stub engine finishes each job during its submit, so the time measured is the workbench's own work. The command line's `wait_for` follows the event stream, and the storage writers are wrapped to count calls and time. The full output is `result.json` beside the script.

| Scheduler pass | Submission (300 jobs) | Submit to all finished | Event-log appends | All `os.fsync` calls | Status and record files | New record files | SQLite index rows |
|---|---|---|---|---|---|---|---|
| every 5 s (the service's setting) | 1.62 s | 44.82 s | 1200 calls, 5.87 s | 2107 calls, 1.58 s | 301 calls, 0.55 s | 302 calls, 0.50 s | 1200 calls, 0.44 s |
| every 0.05 s | 2.29 s | 18.18 s | 1200 calls, 6.01 s | 2107 calls, 1.72 s | 301 calls, 0.57 s | 302 calls, 0.60 s | 1200 calls, 0.47 s |

How the time divides, from these numbers:

- **Scheduler cadence.** With the service's 5-second pass, 300 jobs at 64 at a time need about five rounds. Each round takes a pass to start its jobs and a later pass to settle them. The 26.6 s between the two runs is that cadence.
- **Event-log appends.** Each job writes four events (created, submitted, running, finished), and each append takes about 5 ms. That makes about 6 s, or a third of the 18.2 s run.
- **fsync.** The `os.fsync` calls inside those appends and the other writes add up to only about 1.6 s for 2107 calls, under 1 ms each. Most of an append's cost on this Windows machine is therefore opening the event log, reading its last byte to check for a torn line, and writing, rather than the sync itself. This was not measured further.
- **The rest.** The status files, new records and index rows add about 1.6 s. The remainder of the 18.2 s, about 8 s, is the scheduler reading job rows from the index, the bundle and result reads, and building the job documents for the event stream; it was not broken down further.

Both runs finished every job (`outcome: done`).

## Index rebuild after an unclean stop (final-review fix M4)

`docs/evidence/2026-11-25-index-rebuild/measure.py` creates finished stub jobs through the job manager, marks the index unclean as a crash leaves it, and times `FolderStorage.rebuild_index()`.

- With nothing else running (`result-idle.json`), 1000 jobs took 14.63 s and 14.61 s in two runs.
- While the host test suite ran at the same time (`result.json`), 1000 jobs took 16.0 s and 5000 jobs took 75.0 s.

A few thousand jobs therefore exceed the command line's 30-second start wait, so the service now listens first and rebuilds on the scheduler thread (docs/decisions.md, "The index is rebuilt on the scheduler thread").

## Checks by hand

The checks a script could do ran on 2026-11-25. The checks that need a person (a sign-out, a reboot, sleep, an administrator terminal and seeing a notification) are listed for the project lead in docs/evidence/plan-2b-manual-checks.md.
