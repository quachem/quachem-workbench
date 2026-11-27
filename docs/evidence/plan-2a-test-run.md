# Plan 2a test run

Date: 2026-11-25, on the development machine (Windows 11, Docker Desktop with the WSL2 backend). Branch `plan-2a`, code as of 2026-11-25 (the working tree then held only this file and the Task 12 edits).

## Images

| Image | Image ID |
|---|---|
| `qcw-engine:0.1.0.dev0` (from `qcw engine build --json`, which found every layer cached) | `sha256:4eb4c84b0386cca6480d2a084a03a026979c1eea0537c065fff806ae610fe7ce` |
| `qcw-engine-test:dev` (from `docker image inspect`, left by the earlier engine test run) | `sha256:622ed2ad6a580f0b618d5bfdf1e7d31eeae4810738ce40e58c050571e67be495` |

## Suites

| Suite | Command | Result |
|---|---|---|
| Host unit and invariants | `.venv/Scripts/python.exe -m pytest tests/unit tests/invariants -q -p no:cacheprovider` | 515 passed, 1 skipped in 19.53 s (the POSIX permission-bit test). |
| Lint | `.venv/Scripts/python.exe -m ruff check .` | All checks passed. |
| Docker integration | `QCW_DOCKER_TESTS=1 .venv/Scripts/python.exe -m pytest tests/docker -v -p no:cacheprovider` | 5 passed in 55.98 s. |
| Engine (GPU) | `QCW_ENGINE_TEST_TAG=qcw-engine-test:plan-2a bash scripts/engine-tests.sh -q -p no:cacheprovider`, on the branch as of 2026-11-25, on the RTX 3070 | 175 passed in 1888.48 s (31 min 28 s). The image `qcw-engine-test:plan-2a` was built by the script as `sha256:760f4f6728ad43a5b8ef69f21bcbeafe60cbc124207d1254db52821d28eee6f0`. |

No test failed, so none was rerun.

## Fixes found after the plan was written

- Docker 29.5.2 reports an unreachable daemon with "failed to connect to the docker API at npipe:////./pipe/...". `_DAEMON_UNREACHABLE` now includes that text, and the daemon and name-conflict patterns match in any letter case. Unit tests use the literal captured text for submit, status and image reference.
- `reconcile_at_startup()` takes its own lock and runs at most once, so a direct call made while a scheduler pass reconciles waits and then returns.

## First continuous integration run

Not yet pushed. After the push, the run's URL and result, including `test_ethanol_embedding_matches_the_locked_rdkit_version` on `ubuntu-24.04`, are added here.
