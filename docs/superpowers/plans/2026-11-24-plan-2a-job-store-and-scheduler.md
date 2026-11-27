# Plan 2a: Job store and scheduler implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The workbench keeps every job in a project folder on disk, indexes it in a SQLite database that it can rebuild from the folders, moves each job through a forward-only state machine, and starts jobs through a scheduler that honours concurrency limits, priorities, reordering, delayed starts, run windows, dependencies and approvals. A job manager polls running jobs, settles each one from its result file, keeps cancellations across restarts and reconciles every job after a restart.

**Architecture:** Three new packages sit between the Plan 1 engine core and the Plan 2b service. `storage` owns the project folders (immutable `job.json`, an append-only `events.jsonl` per job) and the rebuildable SQLite index behind one `FolderStorage` interface. `jobs` holds the job model and state machine, run windows and target settings, a pure scheduling function, and the `JobManager`, which is synchronous, thread-safe and driven by explicit `tick()` calls so that tests control time. The local executor gains the states and operations the manager needs (`GONE`, `UNKNOWN`, `find_submission`, per-job allocations, a job label). Plan 2b wraps the manager in the background service, the HTTP API and the command line.

**Tech Stack:** Python 3.12+, pydantic 2, the standard-library `sqlite3`, pytest, ruff, uv, Docker, GitHub Actions (host tests on Windows, macOS and Linux), and `tzdata` as a development dependency for time-zone tests on Windows.

**Roadmap position:** plan 2a of the roadmap's plan 2; see [2026-11-23-roadmap.md](2026-11-23-roadmap.md). Plan 2 exceeded 16 tasks, so it is split. Plan 2a delivers the tested job store, scheduler and manager as a library with a Docker integration test. Plan 2b ([2026-11-24-plan-2b-service-api-and-cli.md](2026-11-24-plan-2b-service-api-and-cli.md)) delivers the background service, the HTTP API, notifications, approvals and the full command line on top of it. `qcw run` keeps its Plan 1 behaviour until Plan 2b routes it through the service.

## Global Constraints

- Python `>=3.12` on the host and Python 3.12 in the container.
- The engine container is based on `nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a`.
- Engine pins stay as in spec section 9: `pyscf==2.15.1`, `gpu4pyscf-cuda12x==1.9.2`, `gpu4pyscf-libxc-cuda12x==0.9.0`, `cupy-cuda12x==13.4.1`, `cutensor-cu12==2.2.0`, `pyscf-dispersion==1.7.0`, `basis-set-exchange==0.12`, `geometric==1.1.1`, and `pyscf-properties` at commit `4eee5a430fb47eca5962f36fdcaf75c2b87e7ede`.
- Licence Apache-2.0. A new dependency's licence is read from its repository and recorded in `docs/decisions.md` with the source before the dependency is added.
- The runner makes no network calls, and the local executor always starts the container with `--network none`.
- Results are immutable once written. `job.json` and `project.json` are written once and never changed. A job's history is an append-only event log, and its state is folded from that log.
- A job's state only moves forward: queued, submitted, running, then finished, failed or cancelled (spec section 3, following PSI/J). FINISHED means the runner finished and wrote a readable result; the job's outcome is the result's own `status`.
- A dropped connection or an unreachable engine never marks a job as failed (spec section 7, invariants).
- Every job and every edit records the route that made it (`cli`, `interface`, or `service` for the workbench's own transitions) and the caller's actor label when one is given (spec section 4, "Use by local agents").
- The SQLite database is only a search index. Deleting it loses no data, because the app rebuilds it from the project folders (spec section 4, Storage).
- All stored times carry a time zone and are stored in UTC. Run windows use the computer's local wall-clock time.
- Host code runs on Windows, macOS and Linux. Host tests run in continuous integration on all three.
- The existing `qcw` JSON contract stays as it is in Plan 2a: one JSON document per command, schemas named `qcw.<thing>.v1`, exit codes 0, 1, 2, 3, 4 and 130.
- Tests are named for one behaviour and its outcome, and use visible fixtures with literal expected values. Invariant tests state each guarantee in plain English.
- Commits carry the project lead's identity only, with no co-author trailer and no generated-by footer, and happen only with the project lead's go-ahead (CLAUDE.md and the standing go-ahead to commit at milestones).
- READMEs keep each paragraph and list item on one line.
- The host has no C compiler. Engine code and engine tests run inside the container. Host tests pass without PySCF installed.

## Decisions this plan makes

The spec leaves these technical choices open. Each is recorded in `docs/decisions.md` by the task named.

| Decision | Reason | Task |
|---|---|---|
| The engine image installs Ubuntu packages from a dated Ubuntu snapshot with pinned versions, installs every Python package from hashed locks with `--require-hashes --no-deps`, builds the workbench with a hashed hatchling and `--no-build-isolation`, and takes pip from the pinned Ubuntu package. pyscf-properties is installed from its commit archive with a hash, which removes git from the image. | A rebuild then installs the same bytes, and no build step downloads an unpinned tool. Pip cannot hash a git checkout, but it can hash a commit archive. | 1 |
| The engine runs as the unprivileged user `qcw` (UID 10001) with `HOME=/home/qcw`. On Linux the executor passes `--user <host UID>:<host GID>` so files in the bind-mounted bundle belong to the researcher; Docker Desktop on Windows and macOS maps bind-mount ownership itself. | A non-root container limits what a compromised engine can do, and the host user must be able to delete their own project folders. | 1, 4 |
| The CuPy kernel cache is kept in the named Docker volume `qcw-cupy-cache`, mounted at `/cache`. | The first GPU job compiles kernels (22.6 s for water, spec section 9); a volume keeps them across containers. | 1, 4 |
| Basis-set names and their element coverage are generated from PySCF and basis-set-exchange inside the engine image into `core/basis_coverage.json`, and the host checks both before a bundle is written. | The host has no PySCF, and PySCF itself accepts every name that basis-set-exchange knows, so a list taken from PySCF's `ALIAS` table alone would reject valid names. | 3 |
| A job's state is folded from an append-only `events.jsonl` that is flushed and synced after each line; a torn last line is dropped on read and repaired before the next append. | Appending one line is the smallest durable write, and a crash mid-write leaves at most one unacknowledged event. | 6 |
| The index is rebuilt at start-up whenever the previous run did not stop cleanly, when its schema version differs, or when its file is corrupt. | Rebuilding is cheap at the scale of one researcher's projects, and it removes every way the index can disagree with the folders. | 7 |
| The default concurrency limit for the local target is one job, with every CPU that Docker reports (`docker info` NCPU) and every GPU that `nvidia-smi` lists. A job that wants the GPU waits for a free GPU and is never moved to the CPU because the GPU is busy. | One DFT job uses all cores well; moving a job between devices would mix numerical paths within a batch. | 4, 9 |
| Run windows gate when a job starts. A running job is not stopped at the end of its window. | Version 1 has no checkpoints, so stopping a job discards its work. | 8, 9 |
| A job whose dependency failed, finished with a failed calculation or was cancelled moves to FAILED with the reason `dependency_failed` and the dependency's ID. A dependency on a job set becomes a dependency on every job in the set, and the set must succeed in full. | The job can then never start, the researcher sees which dependency failed, and its own dependents fail in turn. | 9, 10 |
| The scheduler lets a later job start when an earlier one is held for its own reason (backfill). Priority, then queue position, then creation time orders each target's queue. | One job waiting for its start time or a dependency should not idle the target. | 9 |
| A target can own delayed starts (`owns_delayed_start`). Such a target receives the job as soon as its other conditions hold, with `begin_at` set to the start time; the local target does not. | Plan 3's Slurm executor passes the time to `sbatch --begin`, so the cluster starts the job while the researcher's computer is off. | 4, 9 |
| A job that starts more than two minutes after its start time records a `late_start` event whose reason names the cause: the service was not running, a gap in scheduler activity (the computer was asleep), or the holds it waited on. | Spec section 3 requires the interface to state why a job started late. | 10 |
| The manager holds new starts while the project's disk has less than `min_free_disk_mb` (default 1024 MB) free, and it fails a job that stopped without a result on a nearly full disk with the reason `disk_full`. | Real deployments meet full disks, and a held job is better than a crashed one. | 10 |
| Host tests run in GitHub Actions on Ubuntu 24.04, Windows Server 2025 and macOS 15. | The service code in Plan 2b differs by operating system, and the RDKit ethanol hash needs a Linux run (roadmap carried item). | 12 |

## Carried items from the Plan 1 final review

| Carried item | Where it is handled |
|---|---|
| `Executor.status()` maps "No such container" to FAILED; it needs GONE or UNKNOWN, or reconciliation against `output/result.json`. | Task 4 (GONE and UNKNOWN), Task 10 (settling from the result file) |
| COMPLETED means the runner finished; the outcome comes from `result.status`. | Task 5 (FINISHED with `outcome`), Task 10 |
| `_cancelled` is held per executor instance; cancellation needs to be persistent. | Task 4 (removed), Task 10 (`cancel_requested` event, retried by later passes and after a restart) |
| Containers should carry a `qcw.job_id` label. | Task 4 |
| `OMP_NUM_THREADS` from the per-job allocation, based on `docker info` NCPU, with GPU allocation under concurrency. | Task 4 (allocation), Task 9 (GPU slots), Task 10 (CPUs per job) |
| The container should run as a non-root user with a writable HOME. | Task 1, Task 4 |
| The CuPy kernel cache should be kept between jobs. | Task 1, Task 4 |
| The DFT basis name should be validated before submission. | Task 3 |
| Narrow the broad `Conflict` match in `LocalDockerExecutor.submit`. | Task 4 |
| Lock apt packages, pip, hatchling and pytest, and add hashes to the lock. | Task 1 |
| `test_engine_image` should check the lock and the pyscf-properties commit. | Task 1 |
| Check the ethanol hash on the first Linux CI run. | Task 12 |
| Add a GPU test for a structure that is not a minimum. | Task 2 |
| Test the OSError and invalid-JSON paths of the GPU probe. | Task 2 |
| Construct `Provenance` inside the try block of `runner/run.py`. | Task 2 |
| Bump `schema_version` from the first release. | Plan 2b Task 12 (schema snapshots and the versioning rule) |
| Confirm the `Provenance.route` values for the HTTP API. | Plan 2b Task 4 |
| Unidecode (GPL-2.0-or-later) through basis-set-exchange. | Resolved on 2026-11-24 (docs/decisions.md, "Update 2026-11-24"); Task 12 updates the roadmap line. |

## File structure

```
.github/workflows/host-tests.yml         host tests and lint on Windows, macOS and Linux
container/engine/Dockerfile              snapshot apt, hashed locks, non-root user, cache directory
container/engine/apt-packages.txt        pinned Ubuntu packages (name=version per line)
container/engine/requirements.lock       engine packages with hashes (regenerated)
container/engine/build.lock              hatchling and setuptools with hashes
container/engine/test.lock               pytest with hashes (engine-test image only)
scripts/apt-versions.sh                  prints the snapshot's versions of the pinned packages
scripts/basis-coverage.sh                regenerates core/basis_coverage.json in the engine-test image
scripts/basis_coverage.py                the generator that runs inside the image
src/qchem_workbench/
  core/basis.py                          basis-name keys, coverage lookup, check_basis_name(), check_basis_covers()
  core/basis_coverage.json               generated: PySCF and basis-set-exchange names with element coverage
  core/calculation.py                    resolve() validates a chosen basis name
  core/gpu.py                            calculation_wants_gpu() (moved from executors/local.py)
  executors/base.py                      ExecutionState GONE/UNKNOWN, Allocation, Capacity, protocol additions
  executors/local.py                     labels, allocation, run-as user, cache volume, find_submission, GONE/UNKNOWN
  runner/run.py                          Provenance built inside the try block
  storage/__init__.py
  storage/base.py                        StorageError, StorageFull, NotFound, ProjectExists, RebuildReport
  storage/records.py                     ProjectRecord, JobSetRecord, ProjectInfo
  storage/layout.py                      project-folder names and paths
  storage/files.py                       write_new_text(), replace_text()
  storage/eventlog.py                    append_event(), read_events()
  storage/index.py                       the SQLite index
  storage/folders.py                     FolderStorage: the one storage interface
  jobs/__init__.py
  jobs/model.py                          JobState, JobSpec, JobEvent, JobStatus, JobFailure
  jobs/statemachine.py                   check_transition(), initial_status(), apply_event(), fold()
  jobs/windows.py                        RunWindow, parse_window(), window_open(), next_opening()
  jobs/targets.py                        TargetConfig, load_targets(), save_targets()
  jobs/scheduler.py                      Candidate, TargetView, Hold, Start, Plan, plan()
  jobs/manager.py                        JobManager, SubmissionRequest, JobView, Notice
  cli/main.py                            `qcw run` checks basis coverage before writing bundles
tests/
  conftest.py                            adds job_spec, FakeExecutor, FakeClock and manager fixtures
  unit/test_basis.py  test_job_state.py  test_eventlog.py  test_storage.py
  unit/test_windows.py  test_targets.py  test_scheduler.py  test_manager_edits.py  test_manager_tick.py
  unit/test_local_executor.py            updated for the new executor behaviour
  unit/test_device.py  test_runner_run.py   probe and Provenance tests
  engine/test_engine_image.py            Ubuntu pins, hashed lock, pyscf-properties commit, user and cache
  engine/test_engine_basis.py            the coverage file agrees with PySCF and basis-set-exchange
  engine/test_engine_run_bundle.py       GPU run of a structure that is not a minimum
  docker/test_job_manager_docker.py      the manager against real Docker: finish, restart, vanished container
  invariants/test_invariants.py          job-state, scheduling, storage and route guarantees
```

---

### Task 1: Engine image: pinned packages, hashed locks, non-root user and kernel cache

**Files:**
- Create: `container/engine/apt-packages.txt`, `container/engine/build.in`, `container/engine/build.lock`, `container/engine/test.in`, `container/engine/test.lock`, `scripts/apt-versions.sh`
- Modify: `container/engine/Dockerfile`, `container/engine/requirements.txt`, `container/engine/requirements.lock`, `src/qchem_workbench/core/result.py:236-240` (comment only), `tests/engine/test_engine_image.py`, `docs/decisions.md`

**Interfaces:**
- Produces: the engine image runs as UID 10001 with `HOME=/home/qcw` and `CUPY_CACHE_DIR=/cache/cupy`, where `/cache` has mode 1777. Task 4 mounts the volume `qcw-cupy-cache` at `/cache` and passes `--user` on Linux.

- [ ] **Step 1: Write the failing engine-image tests**

Replace `tests/engine/test_engine_image.py` with:

```python
import json
import os
import subprocess
from importlib.metadata import distribution, version
from pathlib import Path

ENGINE = Path(__file__).parents[2] / "container" / "engine"
PINS = ENGINE / "requirements.txt"
LOCK = ENGINE / "requirements.lock"
APT = ENGINE / "apt-packages.txt"
PROPERTIES_COMMIT = "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"


def _locked(path: Path) -> dict[str, str]:
    """name -> version for every `name==version` requirement in a hashed lock."""
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().rstrip("\\").strip()
        if line and not line.startswith(("#", "--")) and "==" in line:
            name, pinned = line.split("==")
            pins[name.strip()] = pinned.split(";")[0].strip()
    return pins


def test_installed_engine_packages_match_the_pinned_versions():
    for line in PINS.read_text().splitlines():
        if "==" in line:
            name, pinned = line.split("==")
            assert version(name) == pinned, name


def test_installed_engine_packages_match_the_hashed_lock():
    pins = _locked(LOCK)
    assert len(pins) >= 25
    for name, locked in pins.items():
        assert version(name) == locked, name


def test_every_requirement_in_the_engine_lock_carries_a_sha256_hash():
    joined = LOCK.read_text(encoding="utf-8").replace("\\\n", " ")
    requirements = [line.strip() for line in joined.splitlines()
                    if line.strip() and not line.strip().startswith("#")]
    assert len(requirements) >= 25
    for line in requirements:
        assert "--hash=sha256:" in line, line


def test_pyscf_properties_is_installed_from_the_pinned_commit_archive():
    direct = json.loads(distribution("pyscf-properties").read_text("direct_url.json"))
    assert direct["url"] == (
        f"https://github.com/pyscf/properties/archive/{PROPERTIES_COMMIT}.tar.gz"
    )
    assert direct["archive_info"]["hashes"]["sha256"]


def test_installed_ubuntu_packages_match_the_pinned_versions():
    for line in APT.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, pinned = line.strip().split("=", 1)
        installed = subprocess.run(["dpkg-query", "-W", "-f=${Version}", name],
                                   capture_output=True, text=True, check=True).stdout
        assert installed == pinned, name


def test_pip_is_the_version_from_the_pinned_ubuntu_wheel_package():
    assert version("pip") == "24.0"


def test_git_is_not_installed_in_the_engine_image():
    found = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True)
    assert found.returncode != 0


def test_the_engine_runs_as_the_unprivileged_qcw_user():
    assert os.getuid() == 10001


def test_home_and_the_cupy_cache_directory_are_writable():
    assert os.environ["HOME"] == "/home/qcw"
    assert os.environ["CUPY_CACHE_DIR"] == "/cache/cupy"
    for directory in (Path("/home/qcw"), Path("/cache/cupy")):
        probe = directory / f"probe-{os.getpid()}"
        probe.write_text("x")
        probe.unlink()
```

- [ ] **Step 2: Run them to see them fail**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_image.py -v`
Expected: FAIL. The current image runs as root, has git, has no `apt-packages.txt`, and its lock carries no hashes.

- [ ] **Step 3: Write the snapshot version probe** `scripts/apt-versions.sh`

```bash
#!/usr/bin/env bash
# Print name=version for the Ubuntu packages the engine image installs, as the Ubuntu snapshot
# service holds them at the given time. Output goes to container/engine/apt-packages.txt.
# Usage: bash scripts/apt-versions.sh 20261124T000000Z > container/engine/apt-packages.txt
set -euo pipefail
snapshot="$1"
base="nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a"
MSYS_NO_PATHCONV=1 docker run --rm -e SNAPSHOT="$snapshot" "$base" bash -c '
  rm -f /etc/apt/sources.list.d/cuda*.list
  printf "Types: deb\nURIs: http://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" "$SNAPSHOT" > /etc/apt/sources.list.d/ubuntu.sources
  apt-get update -qq >/dev/null
  echo "# Ubuntu packages of the engine image, from snapshot $SNAPSHOT (scripts/apt-versions.sh)."
  for p in python3 python3-venv ca-certificates; do
    echo "$p=$(apt-cache policy "$p" | awk "/Candidate:/ {print \$2}")"
  done'
```

Run: `bash scripts/apt-versions.sh 20261124T000000Z > container/engine/apt-packages.txt` and then `cat container/engine/apt-packages.txt`
Expected: a comment line and three lines of the form `python3=3.12.3-0ubuntu2.1`, one each for `python3`, `python3-venv` and `ca-certificates`, with the snapshot's versions. No line may read `name=` or `name=(none)`; if one does, the snapshot time is wrong, so use a time at least one day in the past.

- [ ] **Step 4: Write the build and test inputs and generate the hashed locks**

`container/engine/build.in`:

```
# Build tools for the engine image (Dockerfile, --no-build-isolation).
hatchling==1.33.0
setuptools==84.2.1
```

`container/engine/test.in`:

```
# Test runner of the engine-test image only.
pytest==9.2.0
```

In `container/engine/requirements.txt`, replace the pyscf-properties line with the commit archive:

```
pyscf-properties @ https://github.com/pyscf/properties/archive/4eee5a430fb47eca5962f36fdcaf75c2b87e7ede.tar.gz
```

Make the same replacement in `container/engine/requirements.lock`, so that it still lists exactly the versions the Plan 1 image installed. Then generate hashes for the three locks from those exact versions:

Run:
```bash
python -m uv pip compile container/engine/requirements.lock --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_39 --no-header --no-strip-markers -o container/engine/requirements.lock
python -m uv pip compile container/engine/build.in --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_39 --no-header -o container/engine/build.lock
python -m uv pip compile container/engine/test.in --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_39 --no-header -o container/engine/test.lock
git diff --stat container/engine/requirements.lock
```
Expected: each lock lists `name==version \` followed by `--hash=sha256:` lines. In `git diff container/engine/requirements.lock`, every version stays the same as before; the only changes are the added hashes, the pyscf-properties archive line and comment lines. If uv adds or changes a version, stop: the Plan 1 lock was incomplete, and the added package must be checked and recorded in `docs/decisions.md` before the image changes.

- [ ] **Step 5: Rewrite the Dockerfile**

`container/engine/Dockerfile`:

```dockerfile
# syntax=docker/dockerfile:1
# Base image pinned by digest (spec section 9). The devel variant is required because
# CuPy 13 compiles kernels at run time and needs the CUDA headers.
FROM nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a AS engine

# Ubuntu packages come from the Ubuntu snapshot service at a fixed time, so a rebuild installs
# the same versions (https://snapshot.ubuntu.com). The CUDA apt source is removed because the
# image installs no CUDA packages beyond the base. apt-packages.txt pins the versions, and
# tests/engine/test_engine_image.py checks them. pip comes from the pinned python3-venv.
ARG UBUNTU_SNAPSHOT=20261124T000000Z
COPY container/engine/apt-packages.txt /tmp/apt-packages.txt
RUN rm -f /etc/apt/sources.list.d/cuda*.list \
 && printf 'Types: deb\nURIs: http://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' "${UBUNTU_SNAPSHOT}" > /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get update \
 && grep -v '^#' /tmp/apt-packages.txt | xargs apt-get install -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Every Python package is installed from a hashed lock without dependency resolution, so pip
# installs exactly the listed files and nothing else. pip check confirms the set is complete.
COPY container/engine/build.lock container/engine/requirements.lock /tmp/locks/
RUN pip install --no-cache-dir --require-hashes --no-deps -r /tmp/locks/build.lock \
 && pip install --no-cache-dir --require-hashes --no-deps --no-build-isolation \
      -r /tmp/locks/requirements.lock \
 && pip check

COPY pyproject.toml README.md LICENSE NOTICE /src/
COPY src /src/src
RUN pip install --no-cache-dir --no-deps --no-build-isolation /src

# The engine runs as an unprivileged user. HOME and the CuPy kernel cache are writable by any
# UID, because on Linux the executor runs the container as the researcher's own UID so that
# the files it writes into the bundle belong to them. The executor mounts the named volume
# qcw-cupy-cache at /cache, which Docker fills from this directory on first use.
RUN useradd --uid 10001 --user-group --create-home --home-dir /home/qcw qcw \
 && chmod 1777 /home/qcw \
 && mkdir -p /cache/cupy && chmod 1777 /cache /cache/cupy
ENV HOME=/home/qcw \
    CUPY_CACHE_DIR=/cache/cupy
USER 10001:10001

WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

FROM engine AS engine-test
USER root
COPY container/engine/test.lock /tmp/locks/test.lock
RUN pip install --no-cache-dir --require-hashes --no-deps -r /tmp/locks/test.lock
USER 10001:10001
ENTRYPOINT []
CMD ["python", "-m", "pytest", "--version"]
```

In `src/qchem_workbench/core/result.py`, replace the two comment lines above `os.chmod(tmp, 0o644)` with:

```python
            # NamedTemporaryFile creates the file as 0600. The engine container runs as a
            # different UID from the host user on Docker Desktop, so the result needs the group
            # and other read bits for the host user to open it.
```

- [ ] **Step 6: Run the engine-image tests**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_image.py -v`
Expected: 9 passed.

- [ ] **Step 7: Run the whole engine suite on the new image**

Run: `bash scripts/engine-tests.sh -v`
Expected: every engine test passes (88 in Plan 1, plus the 7 new image tests), with GPU tests running on the RTX 3070. A failure here means the non-root user or the cache directory changed engine behaviour; fix that before continuing.

- [ ] **Step 8: Record the decision in `docs/decisions.md`**

Append:

```markdown
## The engine image installs pinned, hashed packages and runs as an unprivileged user

Decided 2026-11-24 by Claude for the project lead, from the Plan 1 final review.

- Ubuntu packages come from the Ubuntu snapshot service at a fixed time (`UBUNTU_SNAPSHOT` in `container/engine/Dockerfile`, read by apt from `http://snapshot.ubuntu.com/ubuntu/<time>`), and `container/engine/apt-packages.txt` pins `python3`, `python3-venv` and `ca-certificates`. apt verifies the snapshot with the Ubuntu archive keyring, so plain HTTP is safe. The CUDA apt source is removed, because the image installs no CUDA packages beyond the base. git is no longer installed.
- Every Python package is installed with `pip install --require-hashes --no-deps` from `requirements.lock`, `build.lock` (hatchling 1.33.0 and setuptools 84.2.1) and, in the engine-test image only, `test.lock` (pytest 9.2.0), and the workbench itself is built with `--no-build-isolation`, so no step downloads an unpinned build tool. `pip check` confirms the set is complete. pip 24.0 comes from the pinned `python3-venv` package. pyscf-properties is installed from the archive of commit `4eee5a43`, because pip can hash an archive but not a git checkout.
- The engine runs as user `qcw` (UID 10001) with `HOME=/home/qcw`. HOME and the CuPy kernel cache directory have mode 1777, because on Linux the local executor runs the container as the researcher's UID so that files written into the bundle belong to them. Docker Desktop on Windows and macOS maps bind-mount ownership to the host user itself.
- The CuPy kernel cache (`CUPY_CACHE_DIR=/cache/cupy`) is kept in the named Docker volume `qcw-cupy-cache`, so kernels compiled by one GPU job are reused by the next.
- `tests/engine/test_engine_image.py` checks the Ubuntu pins, the hashes, the pyscf-properties archive, the absence of git, the user and the writable directories.
```

- [ ] **Step 9: Commit**

```bash
git add container/engine scripts/apt-versions.sh src/qchem_workbench/core/result.py tests/engine/test_engine_image.py docs/decisions.md
git commit -m "Pin the engine image's Ubuntu packages to a snapshot, install hashed locks, and run the engine as an unprivileged user with a kept kernel cache"
```

---

### Task 2: Runner and GPU probe fixes from the Plan 1 review

**Files:**
- Modify: `src/qchem_workbench/runner/run.py` (the end of `_run`), `tests/unit/test_runner_run.py`, `tests/unit/test_device.py`, `tests/engine/test_engine_run_bundle.py`

**Interfaces:**
- Produces: `run_bundle` returns 1 and logs the traceback when `Provenance` cannot be built, as it already does for `Result`.

- [ ] **Step 1: Write the failing unit tests**

Append to `tests/unit/test_runner_run.py`:

```python
def test_a_provenance_that_cannot_be_built_returns_1_and_logs_the_traceback(
    bundle_dir, monkeypatch
):
    monkeypatch.setattr(run, "probe_gpu_detailed", lambda: GpuProbe(None, "no GPU in test"))

    def broken(**kwargs):
        raise ValueError("provenance model rejected the fields")
    monkeypatch.setattr(run, "Provenance", broken)
    assert run.run_bundle(bundle_dir) == 1
    assert not (bundle_dir / OUTPUT_DIR / RESULT_FILE).exists()
    log = (bundle_dir / OUTPUT_DIR / LOG_FILE).read_text(encoding="utf-8")
    assert "provenance model rejected the fields" in log and "Traceback" in log
```

Append to `tests/unit/test_device.py`:

```python
def test_probe_reports_a_child_that_cannot_start_as_no_gpu_with_the_os_error(monkeypatch):
    result = _probe(monkeypatch, exc=FileNotFoundError(2, "No such file or directory"))
    assert result.gpu is None
    assert result.reason == ("the GPU probe could not start: FileNotFoundError: [Errno 2] "
                             "No such file or directory")


def test_probe_reports_a_last_line_that_is_not_json_as_no_gpu_with_that_line(monkeypatch):
    result = _probe(monkeypatch, stdout="Segmentation fault (core dumped)\n")
    assert result.gpu is None
    assert result.reason == ("the GPU probe's last line was not valid JSON: "
                             "Segmentation fault (core dumped)")
```

- [ ] **Step 2: Run them**

Run: `python -m uv run --extra app pytest tests/unit/test_runner_run.py tests/unit/test_device.py -v`
Expected: the Provenance test FAILS with `ValueError: provenance model rejected the fields` raised out of `run_bundle`; the two probe tests PASS, because `probe_gpu_detailed` already handles both cases and only lacked tests.

- [ ] **Step 3: Build Provenance inside the try block**

In `src/qchem_workbench/runner/run.py`, replace everything from `provenance = Provenance(` to the end of `_run` with:

```python
    if failure is not None:
        # A failed result keeps the structure reached and the energy of a finished SCF, not
        # properties or frequencies from a calculation that did not finish.
        fields = {k: v for k, v in fields.items()
                  if k in ("energy_hartree", "final_molecule", "optimisation_converged",
                           "scf_converged")}
    try:
        provenance = Provenance(
            workbench_version=__version__, engine_versions=_engine_versions(), image=image,
            task=bundle.calculation.task, settings=bundle.calculation.settings,
            device=choice.device if choice else None, gpu=choice.gpu if choice else None,
            gpu_mode=choice.gpu_mode if choice else None,
            molecule_hash=bundle.molecule.content_hash, target=bundle.target,
            route=bundle.route, actor=bundle.actor, started_at=started,
            finished_at=datetime.now(UTC),
        )
        result = Result(
            result_id=new_id(), job_id=bundle.job_id,
            status="failed" if failure else "completed", failure=failure,
            provenance=provenance, **fields,
        )
        write_result(out / RESULT_FILE, result)
    except Exception:
        traceback.print_exc()
        return 1
    return 2 if failure else 0
```

- [ ] **Step 4: Run the unit tests**

Run: `python -m uv run --extra app pytest tests/unit/test_runner_run.py tests/unit/test_device.py -v`
Expected: all pass.

- [ ] **Step 5: Write the GPU test for a structure that is not a minimum**

Append to `tests/engine/test_engine_run_bundle.py`:

```python
@pytest.mark.gpu
def test_gpu_frequency_job_on_planar_ammonia_is_not_a_minimum_and_has_no_thermochemistry(
    make_bundle,
):
    directory = make_bundle(PLANAR_NH3, task="freq", method="b3lyp-d3bj", basis="def2-svp",
                            device="gpu")
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.provenance.device == "gpu"
    assert result.vibrations.imaginary_count == 1
    assert result.vibrations.is_minimum is False
    assert result.thermochemistry is None
```

- [ ] **Step 6: Run it on the GPU**

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_run_bundle.py -v -k planar_ammonia`
Expected: PASS on the RTX 3070. Without a usable GPU it is skipped.

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/runner/run.py tests/unit/test_runner_run.py tests/unit/test_device.py tests/engine/test_engine_run_bundle.py
git commit -m "Build the provenance inside the runner's error handling, test the GPU probe's start and JSON failures, and run a structure that is not a minimum on the GPU"
```

---

### Task 3: Basis-set names and element coverage checked before submission

**Files:**
- Create: `scripts/basis_coverage.py`, `scripts/basis-coverage.sh`, `src/qchem_workbench/core/basis.py`, `src/qchem_workbench/core/basis_coverage.json` (generated), `tests/unit/test_basis.py`, `tests/engine/test_engine_basis.py`
- Modify: `src/qchem_workbench/core/calculation.py` (the basis branch of `resolve`), `src/qchem_workbench/cli/main.py` (`run`), `tests/unit/test_cli.py`, `pyproject.toml` (package data), `docs/decisions.md`

**Interfaces:**
- Produces:
  - `UnknownBasisError(SettingError)`.
  - `pyscf_key(name: str) -> str`, `bse_key(name: str) -> str`, `is_pople(key: str) -> bool`.
  - `basis_elements(name: str, coverage: dict | None = None) -> frozenset[str] | None`: the elements PySCF can load for `name`, `None` for a composed Pople name whose coverage is checked by the engine; raises `UnknownBasisError`.
  - `check_basis_name(name: str, coverage: dict | None = None) -> None`.
  - `check_basis_covers(name: str, elements: Iterable[str], coverage: dict | None = None, *, strict: bool = True) -> None`: raises `SettingError` naming the missing elements; with `strict=False` an unknown name passes, which serves method-defined bases.

- [ ] **Step 1: Write the generator** `scripts/basis_coverage.py`

```python
"""Write every basis-set name PySCF accepts and the elements each one covers.

Runs inside the engine-test image (scripts/basis-coverage.sh). PySCF's gto.basis.load accepts a
name from its ALIAS table, a Pople name matching _is_pople_basis, or any name basis-set-exchange
knows (pyscf/gto/basis/__init__.py, load). For ALIAS names the coverage comes from loading each
version-1 element; load falls back to basis-set-exchange for an element that the PySCF file
lacks, so the coverage includes that fallback. For basis-set-exchange names it comes from the
library's metadata. Element lists are stored as space-separated symbols to keep the file small.
"""
import json
import sys
import warnings

import basis_set_exchange as bse
import pyscf
from basis_set_exchange import lut
from pyscf.gto import basis as pbasis

from qchem_workbench.core.elements import ELEMENTS, EXCLUDED_IN_V1

ALLOWED = [e for e in ELEMENTS if e not in EXCLUDED_IN_V1]


def covered(name: str) -> str:
    symbols = []
    for symbol in ALLOWED:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                if pbasis.load(name, symbol):
                    symbols.append(symbol)
        except Exception:
            continue
    return " ".join(symbols)


def main() -> None:
    names = {key: covered(key) for key in sorted(pbasis.ALIAS)}
    exchange = {}
    for key, info in sorted(bse.get_metadata().items()):
        latest = info["versions"][info["latest_version"]]
        symbols = [lut.element_sym_from_Z(int(z), normalize=True) for z in latest["elements"]]
        exchange[key] = {"display": info["display_name"],
                         "elements": " ".join(s for s in symbols if s in ALLOWED)}
    json.dump({"pyscf_version": pyscf.__version__, "bse_version": bse.version(),
               "pyscf": names, "bse": exchange}, sys.stdout, sort_keys=True,
              separators=(",", ":"))
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
```

`scripts/basis-coverage.sh`:

```bash
#!/usr/bin/env bash
# Regenerate src/qchem_workbench/core/basis_coverage.json from the engine-test image. Run it
# after any change to the engine pins; tests/engine/test_engine_basis.py fails until it is run.
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -f container/engine/Dockerfile --target engine-test -t qcw-engine-test:dev .
repo="$PWD"
if command -v cygpath >/dev/null 2>&1; then repo="$(cygpath -w "$PWD")"; fi
MSYS_NO_PATHCONV=1 docker run --rm --network none -v "$repo":/repo -w /repo \
  qcw-engine-test:dev python scripts/basis_coverage.py > src/qchem_workbench/core/basis_coverage.json
```

Run: `bash scripts/basis-coverage.sh` and then `python -c "import json; d=json.load(open('src/qchem_workbench/core/basis_coverage.json')); print(d['pyscf_version'], d['bse_version'], len(d['pyscf']), len(d['bse']), d['pyscf']['def2svp'][:20])"`
Expected: `2.15.1 0.12 <a few hundred> <several hundred> H He Li Be B C N O`. The run takes several minutes, because it loads every PySCF basis for every allowed element.

- [ ] **Step 2: Write the failing unit tests** `tests/unit/test_basis.py`

```python
import pytest

from qchem_workbench.core.basis import (
    UnknownBasisError,
    basis_elements,
    bse_key,
    check_basis_covers,
    check_basis_name,
    is_pople,
    pyscf_key,
)
from qchem_workbench.core.errors import SettingError

COVERAGE = {
    "pyscf": {"def2svp": "H He C N O", "sto3g": "H C"},
    "bse": {"pcseg-1": {"display": "pcseg-1", "elements": "H C N O F"},
            "6-31g_st_": {"display": "6-31G*", "elements": "H C O"}},
}


def test_pyscf_keys_drop_case_hyphens_underscores_and_spaces():
    assert pyscf_key("Def2-SVP") == "def2svp"
    assert pyscf_key("cc_pV DZ") == "ccpvdz"


def test_basis_set_exchange_keys_lower_case_and_spell_out_slashes_and_stars():
    assert bse_key("6-31G*") == "6-31g_st_"
    assert bse_key("Def2/J") == "def2_sl_j"


def test_composed_pople_names_are_recognised_by_pyscfs_pattern():
    assert is_pople("631+g(d,p)") is True
    assert is_pople("6311++g**") is True
    assert is_pople("def2svp") is False


def test_a_pyscf_basis_reports_the_elements_it_covers():
    assert basis_elements("def2-SVP", COVERAGE) == frozenset({"H", "He", "C", "N", "O"})


def test_a_basis_known_only_to_basis_set_exchange_is_accepted():
    assert basis_elements("PCSEG-1", COVERAGE) == frozenset({"H", "C", "N", "O", "F"})


def test_a_composed_pople_name_is_accepted_and_its_coverage_left_to_the_engine():
    assert basis_elements("6-31+G(d,p)", COVERAGE) is None


def test_an_unknown_basis_name_is_rejected_with_close_matches():
    with pytest.raises(UnknownBasisError, match=r"unknown basis set 'def2-svpp'.*def2svp"):
        check_basis_name("def2-svpp", COVERAGE)


def test_a_basis_that_lacks_an_element_of_the_molecule_names_that_element():
    with pytest.raises(SettingError, match=r"sto-3g does not cover F, N"):
        check_basis_covers("sto-3g", ["C", "N", "H", "F"], COVERAGE)


def test_an_unknown_method_defined_basis_passes_when_not_strict():
    check_basis_covers("grimme vdzp", ["C", "H"], COVERAGE, strict=False)


def test_the_shipped_coverage_lists_def2_svp_for_water_and_methane_elements():
    assert {"H", "C", "O"} <= basis_elements("def2-svp")
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_basis.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.core.basis'`.

- [ ] **Step 4: Write** `src/qchem_workbench/core/basis.py`

```python
"""Basis-set names PySCF accepts, and the elements each covers, checked on the host.

The host has no PySCF, so scripts/basis_coverage.py records PySCF's own answer inside the
engine image in basis_coverage.json, and tests/engine/test_engine_basis.py checks that the
file and the key functions below agree with the pinned PySCF and basis-set-exchange.
"""

import difflib
import json
import re
from collections.abc import Iterable
from functools import cache
from importlib import resources

from .errors import SettingError

# PySCF 2.15.1, pyscf/gto/basis/__init__.py, _is_pople_basis (read 2026-11-24).
_POPLE = re.compile(r"(?:6311?|321|431)\+{0,2}g(?:\*{1,2}|s{1,2})?(?:\([a-z0-9,]+\))?")


class UnknownBasisError(SettingError):
    """No basis set of this name is known to PySCF or basis-set-exchange."""


@cache
def _shipped() -> dict:
    text = resources.files(__package__).joinpath("basis_coverage.json").read_text("utf-8")
    return json.loads(text)


def pyscf_key(name: str) -> str:
    """PySCF 2.15.1, pyscf/gto/basis/__init__.py, _format_basis_name."""
    return name.lower().replace("-", "").replace("_", "").replace(" ", "")


def bse_key(name: str) -> str:
    """basis-set-exchange 0.12, basis_set_exchange/misc.py, transform_basis_name."""
    return name.lower().replace("/", "_sl_").replace("*", "_st_")


def is_pople(key: str) -> bool:
    return _POPLE.fullmatch(key) is not None


def basis_elements(name: str, coverage: dict | None = None) -> frozenset[str] | None:
    data = coverage if coverage is not None else _shipped()
    key = pyscf_key(name)
    if key in data["pyscf"]:
        return frozenset(data["pyscf"][key].split())
    if is_pople(key):
        return None
    entry = data["bse"].get(bse_key(name))
    if entry is not None:
        return frozenset(entry["elements"].split())
    known = list(data["pyscf"]) + [v["display"] for v in data["bse"].values()]
    close = difflib.get_close_matches(key, known, n=3, cutoff=0.75)
    hint = f"; close matches: {', '.join(close)}" if close else ""
    raise UnknownBasisError(f"unknown basis set {name!r}{hint}")


def check_basis_name(name: str, coverage: dict | None = None) -> None:
    basis_elements(name, coverage)


def check_basis_covers(name: str, elements: Iterable[str], coverage: dict | None = None, *,
                       strict: bool = True) -> None:
    try:
        covered = basis_elements(name, coverage)
    except UnknownBasisError:
        if strict:
            raise
        return
    if covered is None:
        return
    missing = sorted(set(elements) - covered)
    if missing:
        raise SettingError(f"{name} does not cover {', '.join(missing)}; choose a basis set "
                           "that defines every element in the molecule")
```

In `pyproject.toml`, add after `[tool.hatch.build.targets.wheel]`'s `packages` line:

```toml
artifacts = ["src/qchem_workbench/core/basis_coverage.json"]
```

- [ ] **Step 5: Run the unit tests**

Run: `python -m uv run --extra app pytest tests/unit/test_basis.py -v`
Expected: 10 passed.

- [ ] **Step 6: Validate the chosen basis in `resolve` and the coverage in `qcw run`**

In `src/qchem_workbench/core/calculation.py`, add `from .basis import check_basis_name` to the imports and replace the `else:` branch of `if spec.basis_fixed:` with:

```python
    else:
        take("basis", request.basis.lower() if request.basis is not None else None)
        check_basis_name(settings["basis"].value)
```

In `src/qchem_workbench/cli/main.py`, add `from ..core.basis import check_basis_covers` to the imports, and in `run` replace `        molecules = build_molecules(job)` with:

```python
        molecules = build_molecules(job)
        fixed = METHODS[calc.value("method")].basis_fixed
        for molecule in molecules:
            try:
                check_basis_covers(calc.value("basis"), molecule.elements, strict=not fixed)
            except SettingError as exc:
                raise SettingError(f"molecule {molecule.name!r}: {exc}") from exc
```

Append to `tests/unit/test_cli.py`:

```python
def test_an_unknown_basis_set_exits_2_and_names_the_basis(tmp_path, fake):
    path = _write_input(tmp_path, 'task = "single-point"\nmethod = "b3lyp-d3bj"\n'
                                  'basis = "def2-svpp"')
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 2
    assert "unknown basis set 'def2-svpp'" in json.loads(result.output)["error"]
    assert fake.bundles == []
```

Append to `tests/unit/test_calculation.py`:

```python
def test_a_misspelled_basis_set_is_rejected_when_the_calculation_is_resolved():
    from qchem_workbench.core.basis import UnknownBasisError

    with pytest.raises(UnknownBasisError, match="def2-svvp"):
        resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj",
                                   basis="def2-svvp"))
```

- [ ] **Step 7: Run the host suite**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass.

- [ ] **Step 8: Write the engine test** `tests/engine/test_engine_basis.py`

```python
import json
import warnings
from pathlib import Path

import basis_set_exchange as bse
import pytest
from basis_set_exchange import misc as bse_misc
from pyscf.gto import basis as pbasis

from qchem_workbench.core.basis import bse_key, is_pople, pyscf_key

COVERAGE = json.loads((Path(__file__).parents[2] / "src" / "qchem_workbench" / "core"
                       / "basis_coverage.json").read_text(encoding="utf-8"))
SPELLINGS = ["def2-SVP", "Def2_TZVP", "cc-pVDZ", "aug-cc-pVTZ", "6-31G*", "6-311++G(2d,p)",
             "STO-3G", "pcseg-1", "def2-mTZVPP"]


def test_the_coverage_file_was_made_with_the_pinned_engine():
    import pyscf

    assert COVERAGE["pyscf_version"] == pyscf.__version__
    assert COVERAGE["bse_version"] == bse.version()


def test_the_coverage_file_lists_every_pyscf_alias_and_every_exchange_basis():
    assert set(COVERAGE["pyscf"]) == set(pbasis.ALIAS)
    assert set(COVERAGE["bse"]) == set(bse.get_metadata())


@pytest.mark.parametrize("name", SPELLINGS)
def test_the_host_keys_match_pyscf_and_basis_set_exchange(name):
    assert pyscf_key(name) == pbasis._format_basis_name(name)
    assert bse_key(name) == bse_misc.transform_basis_name(name)
    assert is_pople(pyscf_key(name)) == pbasis._is_pople_basis(pyscf_key(name))


@pytest.mark.parametrize("key", ["def2svp", "def2tzvp", "sto3g", "ccpvdz"])
def test_the_recorded_coverage_of_common_basis_sets_matches_what_pyscf_loads(key):
    recorded = set(COVERAGE["pyscf"][key].split())
    for symbol in ("H", "C", "N", "O", "F", "Si", "P", "S", "Cl", "Br", "I", "Rn"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                loads = bool(pbasis.load(key, symbol))
            except Exception:
                loads = False
        assert loads == (symbol in recorded), (key, symbol)
```

Run: `bash scripts/engine-tests.sh tests/engine/test_engine_basis.py -v`
Expected: 15 passed.

- [ ] **Step 9: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Basis-set names and element coverage are checked on the host before a job is written

Decided 2026-11-24 by Claude for the project lead, from the Plan 1 final review.

PySCF 2.15.1 accepts a basis name in three ways (`pyscf/gto/basis/__init__.py`, `load`): a name in its `ALIAS` table after `_format_basis_name` (lower case, without hyphens, underscores or spaces), a Pople name matching `_is_pople_basis`, or any name that basis-set-exchange knows, which PySCF asks when the first two fail. It also falls back to basis-set-exchange for an element that a PySCF basis file lacks. The host has no PySCF, so `scripts/basis_coverage.py` records PySCF's answer inside the engine image in `src/qchem_workbench/core/basis_coverage.json`: every `ALIAS` name with the version-1 elements that `load` returns, and every basis-set-exchange name with the elements in its metadata. `resolve()` rejects an unknown name with close matches, and `qcw run` rejects a basis that lacks an element of a molecule, before any bundle is written. `tests/engine/test_engine_basis.py` checks that the file was made with the pinned engine and that the host's key functions match PySCF and basis-set-exchange. Composed Pople names such as `6-31+G(2df,p)` are accepted by pattern, and the engine checks their element coverage, which is a documented limit. The auxiliary basis for density fitting is not checked on the host.
```

- [ ] **Step 10: Commit**

```bash
git add scripts/basis_coverage.py scripts/basis-coverage.sh src/qchem_workbench/core/basis.py src/qchem_workbench/core/basis_coverage.json src/qchem_workbench/core/calculation.py src/qchem_workbench/cli/main.py pyproject.toml tests/unit/test_basis.py tests/unit/test_cli.py tests/unit/test_calculation.py tests/engine/test_engine_basis.py docs/decisions.md
git commit -m "Check basis-set names and their element coverage on the host, from a coverage file generated in the engine image"
```

---

### Task 4: Local executor: GONE and UNKNOWN, job labels, allocations, run-as user and kernel cache

**Files:**
- Modify: `src/qchem_workbench/executors/base.py`, `src/qchem_workbench/executors/local.py`, `src/qchem_workbench/core/gpu.py`, `tests/unit/test_local_executor.py`, `tests/invariants/test_invariants.py`, `docs/decisions.md`

**Interfaces:**
- Consumes: the image layout from Task 1 (`/cache`, UID 10001).
- Produces:
  - `ExecutionState` gains `GONE` (the target has no record of the submission) and `UNKNOWN` (the target could not be asked; `Executor.last_error` says why).
  - `Allocation(cpus: int, gpu_device: str | None = None)`, where `gpu_device` is `"all"`, a device index such as `"0"`, or `None` for no GPU.
  - `Capacity(cpus: int, gpu_devices: tuple[str, ...])`.
  - The `Executor` protocol adds `owns_delayed_start: bool`, `min_poll_seconds: float`, `last_error: str | None`, `capacity() -> Capacity`, `find_submission(job_id) -> Submission | None`, and `submit(bundle_dir, allocation=None, begin_at=None)`.
  - `LocalDockerExecutor(image, docker="docker", gpus=None, cpus=None, command_runner=None, run_as=<host default>, cache_volume="qcw-cupy-cache")`, with `owns_delayed_start = False` and `min_poll_seconds = 2.0`.
  - `default_run_as(platform: str = sys.platform) -> str | None`, `handle_for(job_id) -> str` (`"qcw-<job_id>"`), `JOB_LABEL = "qcw.job_id"`, `CACHE_VOLUME = "qcw-cupy-cache"`.
  - `calculation_wants_gpu(calc: ResolvedCalculation) -> bool` in `core/gpu.py`; `executors.local.wants_gpu(bundle)` calls it.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_local_executor.py`, change the imports to:

```python
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.executors.base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    Submission,
    SubmissionFailed,
)
from qchem_workbench.executors.local import LocalDockerExecutor, default_run_as
```

Replace `test_run_command_is_exactly_the_documented_docker_invocation_with_gpus` with:

```python
def test_run_command_is_exactly_the_documented_docker_invocation_with_gpus(tmp_path):
    ex = LocalDockerExecutor("qcw-engine:0.1.0.dev0", gpus=True, cpus=8, run_as=None,
                             command_runner=_inspect_ok())
    assert ex.build_run_command(tmp_path, "qcw-job", gpus=True, job_id="job-1") == [
        "docker", "run", "-d", "--name", "qcw-job", "--network", "none",
        "--label", "qcw.job_id=job-1",
        "-v", f"{tmp_path.resolve()}:/bundle",
        "-v", "qcw-cupy-cache:/cache",
        "--cpus", "8",
        "-e", "OMP_NUM_THREADS=8",
        "-e", "QCW_IMAGE_REFERENCE=qcw-engine:0.1.0.dev0",
        "-e", f"QCW_IMAGE_DIGEST={DIGEST}",
        "--gpus", "all",
        DIGEST, "/bundle",
    ]


def test_run_command_runs_as_the_given_user(tmp_path):
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as="1000:1000",
                             command_runner=_inspect_ok())
    cmd = ex.build_run_command(tmp_path, "n", gpus=False)
    assert cmd[cmd.index("--user") + 1] == "1000:1000"


def test_the_container_runs_as_the_host_user_only_on_linux(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(os, "getgid", lambda: 1001, raising=False)
    assert default_run_as("linux") == "1000:1001"
    assert default_run_as("win32") is None
    assert default_run_as("darwin") is None
```

In `_gpu_executor`, pass `run_as=None` so that the commands are the same on every operating system:

```python
def _gpu_executor(responses):
    fake = FakeDocker({"image": (DIGEST, 0), **responses})
    return LocalDockerExecutor("img", gpus=True, cpus=1, run_as=None, command_runner=fake), fake
```

In `test_an_auto_r2scan3c_job_starts_without_the_gpu_flag`, replace the expected command with:

```python
    assert fake.ran("run")[0] == [
        "docker", "run", "-d", "--name", "qcw-j1", "--network", "none",
        "--label", "qcw.job_id=j1",
        "-v", f"{(tmp_path / 'job').resolve()}:/bundle",
        "-v", "qcw-cupy-cache:/cache",
        "--cpus", "1",
        "-e", "OMP_NUM_THREADS=1",
        "-e", "QCW_IMAGE_REFERENCE=img",
        "-e", f"QCW_IMAGE_DIGEST={DIGEST}",
        DIGEST, "/bundle",
    ]
```

Delete `test_vanished_container_is_failed`, `test_transient_inspect_error_raises_engine_unavailable`, `test_malformed_inspect_output_raises_engine_unavailable` and `test_cancelled_job_reports_cancelled`, and append:

```python
def test_submit_passes_the_allocated_cpus_gpu_device_and_job_label(tmp_path):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp"),
              allocation=Allocation(cpus=4, gpu_device="1"))
    cmd = fake.ran("run")[0]
    assert cmd[cmd.index("--cpus") + 1] == "4"
    assert "OMP_NUM_THREADS=4" in cmd
    assert cmd[cmd.index("--gpus") + 1] == "device=1"
    assert cmd[cmd.index("--label") + 1] == "qcw.job_id=j1"


def test_without_an_allocation_a_job_gets_every_cpu_that_docker_reports(tmp_path):
    fake = FakeDocker({"image": (DIGEST, 0), "info": ("6\n", 0), "run": ("cid", 0)})
    ex = LocalDockerExecutor("img", gpus=False, command_runner=fake)
    ex.submit(_write_bundle(tmp_path))
    assert "OMP_NUM_THREADS=6" in fake.ran("run")[0]
    assert ["docker", "info", "--format", "{{.NCPU}}"] in fake.calls


def test_capacity_lists_the_gpu_indices_that_nvidia_smi_reports():
    fake = FakeDocker({"--query-gpu=index": ("0\n1\n", 0)})
    ex = LocalDockerExecutor("img", gpus=True, cpus=8, command_runner=fake)
    assert ex.capacity() == Capacity(cpus=8, gpu_devices=("0", "1"))


def test_capacity_lists_no_gpu_on_a_host_without_nvidia_smi():
    ex = LocalDockerExecutor("img", gpus=False, cpus=8, command_runner=FakeDocker({}))
    assert ex.capacity() == Capacity(cpus=8, gpu_devices=())


def test_a_failed_docker_info_raises_engine_unavailable():
    fake = FakeDocker({"info": ("", 1, "Cannot connect to the Docker daemon")})
    with pytest.raises(EngineUnavailable, match="docker info failed"):
        LocalDockerExecutor("img", gpus=False, command_runner=fake).capacity()


def test_a_vanished_container_reports_gone():
    ex, _ = _executor({"inspect": ("", 1, "Error: No such object: qcw-j")})
    assert ex.status(HANDLE) == ExecutionState.GONE


def test_an_unreachable_docker_daemon_reports_unknown_with_the_error():
    ex, _ = _executor({"inspect": ("", 1, "Cannot connect to the Docker daemon")})
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN
    assert ex.last_error == "docker inspect failed: Cannot connect to the Docker daemon"


@pytest.mark.parametrize("out", ["running", "running 0 extra", "exited abc"])
def test_malformed_inspect_output_reports_unknown(out):
    ex, _ = _executor({"inspect": (out, 0)})
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN
    assert ex.last_error.startswith("unexpected docker inspect output")


def test_a_cancelled_container_reports_gone_because_the_executor_keeps_no_cancel_memory():
    ex, fake = _executor({"rm": ("", 0), "inspect": ("", 1, "Error: No such object: qcw-j")})
    ex.cancel(HANDLE)
    assert ["docker", "rm", "-f", "qcw-j"] in fake.calls
    assert ex.status(HANDLE) == ExecutionState.GONE
    assert not hasattr(ex, "_cancelled")


def test_cancelling_a_container_that_no_longer_exists_succeeds():
    ex, _ = _executor({"rm": ("", 1, "Error response from daemon: No such container: qcw-j")})
    ex.cancel(HANDLE)


def test_cancelling_while_the_daemon_is_unreachable_raises_engine_unavailable():
    ex, _ = _executor({"rm": ("", 1, "Cannot connect to the Docker daemon")})
    with pytest.raises(EngineUnavailable, match="docker rm failed"):
        ex.cancel(HANDLE)


def test_find_submission_returns_the_container_labelled_with_the_job_id():
    ex, fake = _executor({"ps": ("qcw-j1\n", 0)})
    assert ex.find_submission("j1") == Submission(job_id="j1", handle="qcw-j1")
    assert fake.ran("ps")[0] == ["docker", "ps", "-a", "--filter", "label=qcw.job_id=j1",
                                 "--format", "{{.Names}}"]


def test_find_submission_returns_none_when_no_container_carries_the_label():
    ex, _ = _executor({"ps": ("", 0)})
    assert ex.find_submission("j1") is None


def test_a_conflict_about_something_other_than_the_name_is_a_plain_refusal(tmp_path):
    ex, fake = _executor({"run": ("", 125, "Conflict. The volume is in use"),
                          "inspect": ("created\n", 0)})
    with pytest.raises(SubmissionFailed, match="docker run failed: Conflict. The volume"):
        ex.submit(_write_bundle(tmp_path))
    assert ["docker", "rm", "-f", "qcw-j1"] in fake.calls


def test_run_to_completion_settles_a_vanished_container_from_its_result_file(tmp_path):
    job = _write_bundle(tmp_path)
    (job / "output").mkdir()
    (job / "output" / "result.json").write_text("{}", encoding="utf-8")
    ex, _ = _executor({"run": ("cid", 0), "inspect": ("", 1, "Error: No such object: qcw-j1")})
    assert ex.run_to_completion(job, poll_seconds=0) == ExecutionState.COMPLETED


def test_run_to_completion_reports_a_vanished_container_without_a_result_as_failed(tmp_path):
    ex, _ = _executor({"run": ("cid", 0), "inspect": ("", 1, "Error: No such object: qcw-j1")})
    assert ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0) == ExecutionState.FAILED


def test_submit_refuses_a_delayed_start_because_the_local_target_does_not_own_them(tmp_path):
    ex, _ = _executor({})
    with pytest.raises(ValueError, match="does not own delayed starts"):
        ex.submit(_write_bundle(tmp_path), begin_at=datetime(2026, 11, 25, tzinfo=UTC))
```

Append to `tests/invariants/test_invariants.py`:

```python
def test_every_engine_container_is_labelled_with_its_job_id(tmp_path):
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import EngineImage, JobBundle
    from qchem_workbench.core.molecule import Molecule

    calls = []

    def runner(args):
        calls.append(args)
        out = "sha256:" + "b" * 64 if args[1] == "image" else "cid"
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

    for job_id in ("a1", "b2"):
        directory = tmp_path / job_id
        JobBundle(job_id=job_id, created_at=datetime.now(UTC),
                  molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
                  calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
                  image=EngineImage(reference="img", digest="sha256:" + "b" * 64)
                  ).write(directory)
        LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner).submit(directory)
    runs = [c for c in calls if c[1] == "run"]
    assert [c[c.index("--label") + 1] for c in runs] == ["qcw.job_id=a1", "qcw.job_id=b2"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_local_executor.py tests/invariants -v`
Expected: FAIL, first with `ImportError: cannot import name 'Allocation'`.

- [ ] **Step 3: Rewrite** `src/qchem_workbench/executors/base.py`

```python
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from ..core.bundle import EngineImage


class ExecutionState(StrEnum):
    """What a target reports about one submission.

    COMPLETED means the runner finished and wrote its result, whether the calculation completed
    or failed; the job manager takes the outcome from result.json. GONE means the target has no
    record of the submission, for example a container that was removed. UNKNOWN means the target
    could not be asked, for example while Docker Desktop is stopped; Executor.last_error says why.
    """

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    GONE = "gone"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Submission:
    job_id: str
    handle: str


@dataclass(frozen=True)
class Allocation:
    """One job's share of a target: CPU threads, and a GPU ("all", a device index, or None)."""

    cpus: int
    gpu_device: str | None = None


@dataclass(frozen=True)
class Capacity:
    cpus: int
    gpu_devices: tuple[str, ...]


class EngineUnavailable(Exception):
    """The engine cannot be started on this target (no Docker, or no engine image)."""


class SubmissionFailed(Exception):
    """The target refused to start this job (for example a name conflict or a GPU runtime error)."""


class Executor(Protocol):
    name: str
    # True when submit() accepts begin_at and the target itself starts the job at that time
    # (Slurm's sbatch --begin in Plan 3). The scheduler then hands the job over early.
    owns_delayed_start: bool
    min_poll_seconds: float
    last_error: str | None

    def image_reference(self) -> EngineImage: ...
    def capacity(self) -> Capacity: ...
    def stage_in(self, bundle_dir: Path) -> None: ...
    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission: ...
    def status(self, submission: Submission) -> ExecutionState: ...
    def find_submission(self, job_id: str) -> Submission | None: ...
    def cancel(self, submission: Submission) -> None: ...
    def stage_out(self, submission: Submission, bundle_dir: Path) -> None: ...
    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 2.0
                          ) -> ExecutionState: ...
```

- [ ] **Step 4: Move the GPU rule into `core/gpu.py`**

Add to the imports of `src/qchem_workbench/core/gpu.py`:

```python
from .calculation import ResolvedCalculation, Task
from .methods import METHODS
```

and append:

```python
def calculation_wants_gpu(calc: ResolvedCalculation) -> bool:
    """True when the runner probes or uses the GPU for this calculation, the same rule as the
    runner's _needs_probe (runner/run.py): the GPU was requested (the probe explains a refusal),
    the device is auto and the method is enabled on the GPU, or the method has no CPU gradients
    for the task (the probe explains the refusal)."""
    device, spec = calc.value("device"), METHODS[calc.value("method")]
    return (device == "gpu" or (device == "auto" and spec.gpu_enabled)
            or (calc.task != Task.SINGLE_POINT and not spec.cpu_gradients))
```

- [ ] **Step 5: Rewrite** `src/qchem_workbench/executors/local.py`

```python
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from ..core.bundle import DIGEST_PATTERN, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from ..core.calculation import Task
from ..core.gpu import GpuProbe, calculation_wants_gpu, parse_probe_output
from ..core.methods import METHODS
from .base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    Submission,
    SubmissionFailed,
)

CommandRunner = Callable[[list[str]], subprocess.CompletedProcess]
# Runner exit codes: 0 completed result, 2 failed result (both mean the runner finished).
_RUNNER_FINISHED = {0, 2}
_MAX_TRANSIENT_ERRORS = 3  # consecutive UNKNOWN states tolerated by run_to_completion
# The Docker daemon's error when it has no runtime for a --gpus request (moby
# daemon/errors.go, incompatibleDeviceRequest: "could not select device driver %q with
# capabilities: %v"). The daemon raises it when the container starts, so a created container
# remains and is removed.
NO_GPU_RUNTIME = "could not select device driver"
# The daemon's error when another container holds the name (moby daemon/names.go: "Conflict.
# The container name %q is already in use by container %q").
_NAME_CONFLICT = re.compile(r'The container name "/?[^"]+" is already in use')
JOB_LABEL = "qcw.job_id"
CACHE_VOLUME = "qcw-cupy-cache"
_HOST_DEFAULT = object()


def _default_runner(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def _report(message: str) -> None:
    """Write a note to stderr, which never holds --json output."""
    print(f"qcw: {message}", file=sys.stderr)


def default_run_as(platform: str = sys.platform) -> str | None:
    """The --user value for the engine container. On Linux, files the container writes into the
    bind-mounted bundle keep the container's UID, so the container runs as the host user. Docker
    Desktop on Windows and macOS maps bind-mount ownership to the host user itself, so the
    image's own unprivileged user runs there."""
    if platform.startswith("linux"):
        return f"{os.getuid()}:{os.getgid()}"
    return None


def handle_for(job_id: str) -> str:
    return f"qcw-{job_id}"


def wants_gpu(bundle: JobBundle) -> bool:
    return calculation_wants_gpu(bundle.calculation)


def can_fall_back_to_cpu(bundle: JobBundle) -> bool:
    """True for an auto job whose method also runs its task on the CPU."""
    calc = bundle.calculation
    return calc.value("device") == "auto" and (
        calc.task == Task.SINGLE_POINT or METHODS[calc.value("method")].cpu_gradients)


class LocalDockerExecutor:
    name = "local"
    owns_delayed_start = False
    min_poll_seconds = 2.0

    def __init__(self, image: str, docker: str = "docker", gpus: bool | None = None,
                 cpus: int | None = None, command_runner: CommandRunner | None = None,
                 run_as: str | None | object = _HOST_DEFAULT, cache_volume: str = CACHE_VOLUME):
        self.image = image
        self.docker = docker
        self.gpus = shutil.which("nvidia-smi") is not None if gpus is None else gpus
        self._cpus = cpus  # None: Docker's own CPU count (docker info NCPU), read on first use
        self._gpu_devices: tuple[str, ...] | None = None
        self._run = command_runner or _default_runner
        self.run_as = default_run_as() if run_as is _HOST_DEFAULT else run_as
        self.cache_volume = cache_volume
        self.last_error: str | None = None
        # Set when docker run reports that it has no GPU runtime, so that later auto jobs
        # start without --gpus.
        self.gpu_runtime_missing = False

    def _docker(self, *args: str) -> subprocess.CompletedProcess:
        try:
            return self._run([self.docker, *args])
        except FileNotFoundError as exc:
            raise EngineUnavailable(
                f"Docker was not found ({self.docker}). Install Docker Desktop and retry."
            ) from exc

    def image_reference(self) -> EngineImage:
        proc = self._docker("image", "inspect", "--format", "{{.Id}}", self.image)
        if proc.returncode != 0:
            raise EngineUnavailable(
                f"The engine image {self.image} was not found. Build it with: qcw engine build"
            )
        digest = proc.stdout.strip()
        if not DIGEST_PATTERN.fullmatch(digest):
            raise EngineUnavailable(
                f"Docker did not report an image ID for {self.image} (got {digest!r}). "
                "Build the image with: qcw engine build"
            )
        return EngineImage(reference=self.image, digest=digest)

    def _cpu_count(self) -> int:
        """The CPUs Docker can use. Under Docker Desktop this is the virtual machine's count,
        which can be lower than the host's."""
        if self._cpus is None:
            proc = self._docker("info", "--format", "{{.NCPU}}")
            text = proc.stdout.strip()
            if proc.returncode != 0 or not text.isdigit() or int(text) < 1:
                raise EngineUnavailable(f"docker info failed: {proc.stderr.strip() or text!r}")
            self._cpus = int(text)
        return self._cpus

    def _gpu_list(self) -> tuple[str, ...]:
        if not self.gpus:
            return ()
        if self._gpu_devices is None:
            try:
                proc = self._run(["nvidia-smi", "--query-gpu=index", "--format=csv,noheader"])
            except FileNotFoundError:
                self._gpu_devices = ()
            else:
                self._gpu_devices = tuple(
                    line.strip() for line in proc.stdout.splitlines()
                    if line.strip().isdigit()) if proc.returncode == 0 else ()
        return self._gpu_devices

    def capacity(self) -> Capacity:
        return Capacity(cpus=self._cpu_count(), gpu_devices=self._gpu_list())

    def build_run_command(self, bundle_dir: Path, name: str, *, gpus: bool,
                          cpus: int | None = None, gpu_device: str = "all",
                          job_id: str | None = None) -> list[str]:
        # The runner records the tag and the image ID in the result, and docker runs the image
        # by that ID, so the image that runs is the one recorded even if the tag moves. The ID
        # comes from the local daemon, so a missing image raises EngineUnavailable before any
        # container is created.
        image = self.image_reference()
        threads = cpus if cpus is not None else self._cpu_count()
        cmd = [self.docker, "run", "-d", "--name", name, "--network", "none"]
        if job_id is not None:
            cmd += ["--label", f"{JOB_LABEL}={job_id}"]
        if self.run_as is not None:
            cmd += ["--user", self.run_as]
        cmd += ["-v", f"{Path(bundle_dir).resolve()}:/bundle",
                "-v", f"{self.cache_volume}:/cache",
                "--cpus", str(threads),
                "-e", f"OMP_NUM_THREADS={threads}",
                "-e", f"QCW_IMAGE_REFERENCE={image.reference}",
                "-e", f"QCW_IMAGE_DIGEST={image.digest}"]
        if gpus:
            cmd += ["--gpus", "all" if gpu_device == "all" else f"device={gpu_device}"]
        return cmd + [image.digest, "/bundle"]

    def probe_gpu(self) -> GpuProbe:
        """Run the runner's GPU probe in the engine container, with no network and the same GPU
        flag a job would get. It never raises for a probe failure, which gives gpu=None and a
        reason; a missing image or Docker raises EngineUnavailable."""
        image = self.image_reference()
        cmd = ["run", "--rm", "--network", "none"]
        if self.gpus:
            cmd += ["--gpus", "all"]
        cmd += ["--entrypoint", "python", image.digest, "-m", "qchem_workbench.runner.gpuprobe"]
        proc = self._docker(*cmd)
        if proc.returncode != 0:
            stderr = proc.stderr.strip()
            if NO_GPU_RUNTIME in stderr:
                return GpuProbe(None, f"Docker has no GPU runtime ({stderr})")
            return GpuProbe(None, f"the GPU probe container exited with code "
                                  f"{proc.returncode}: {stderr}")
        probe = parse_probe_output(proc.stdout)
        if probe.gpu is None and not self.gpus:
            return GpuProbe(None, f"{probe.reason}; nvidia-smi was not found on this computer, "
                                  "so containers start without --gpus")
        return probe

    def stage_in(self, bundle_dir: Path) -> None:
        return None  # the bundle folder is already on this machine

    def _remove_if_never_started(self, name: str) -> str | None:
        """Remove a container that docker created but never started, which holds the name.
        Returns None when no container holds the name afterwards, otherwise why one still may;
        a failure is also written to stderr and never raised."""
        try:
            state = self._docker("inspect", "-f", "{{.State.Status}}", name)
            if state.returncode != 0:
                return None  # no container was created
            status = state.stdout.strip()
            if status != "created":
                return f"it is in state {status!r}"
            removed = self._docker("rm", "-f", name)
            if removed.returncode == 0:
                return None
            detail = f"docker rm failed: {removed.stderr.strip()}"
        except Exception as exc:  # a cleanup failure must not replace the error being raised
            detail = f"{type(exc).__name__}: {exc}"
        _report(f"could not remove the container {name}, which never started ({detail})")
        return detail

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        if begin_at is not None:
            raise ValueError("the local executor does not own delayed starts; the scheduler "
                             "starts the job at its start time")
        bundle = JobBundle.read(Path(bundle_dir))
        name = handle_for(bundle.job_id)
        alloc = allocation or Allocation(cpus=self._cpu_count(), gpu_device="all")
        gpus = (alloc.gpu_device is not None and self.gpus and wants_gpu(bundle)
                and not (self.gpu_runtime_missing and can_fall_back_to_cpu(bundle)))
        cmd = self.build_run_command(bundle_dir, name, gpus=gpus, cpus=alloc.cpus,
                                     gpu_device=alloc.gpu_device or "all", job_id=bundle.job_id)
        proc = self._docker(*cmd[1:])
        if proc.returncode == 0:
            return Submission(job_id=bundle.job_id, handle=name)
        stderr = proc.stderr.strip()
        if _NAME_CONFLICT.search(stderr):
            # The name belongs to another container, which may be a running job. Leave it alone.
            raise SubmissionFailed(
                f"A container for this job already exists: {name}. "
                f"If it is stale, run: docker rm -f {name}"
            )
        leftover = self._remove_if_never_started(name)
        if gpus and NO_GPU_RUNTIME in stderr:
            self.gpu_runtime_missing = True
            if can_fall_back_to_cpu(bundle) and leftover is not None:
                raise SubmissionFailed(
                    f"Docker has no GPU runtime ({stderr}), and the container {name}, which "
                    f"never started, could not be removed before the job was started again "
                    f"on the CPU ({leftover}). Remove it with: docker rm -f {name}"
                )
            if can_fall_back_to_cpu(bundle):
                _report(f"Docker has no GPU runtime ({stderr}), so this auto job runs without "
                        "the GPU, on the CPU.")
                return self.submit(bundle_dir, allocation)
            raise EngineUnavailable(
                "This job needs the GPU, but Docker has no GPU runtime, so containers cannot "
                f"use the NVIDIA GPU (docker run: {stderr}). Install the NVIDIA Container "
                "Toolkit (on Windows, use Docker Desktop with the WSL2 backend), or choose a "
                "device and method that run on the CPU."
            )
        raise SubmissionFailed(f"docker run failed: {stderr}")

    def status(self, submission: Submission) -> ExecutionState:
        try:
            proc = self._docker("inspect", "-f", "{{.State.Status}} {{.State.ExitCode}}",
                                submission.handle)
        except EngineUnavailable as exc:
            self.last_error = str(exc)
            return ExecutionState.UNKNOWN
        if proc.returncode != 0:
            stderr = proc.stderr.strip()
            if "No such object" in stderr or "No such container" in stderr:
                self.last_error = None
                return ExecutionState.GONE
            self.last_error = f"docker inspect failed: {stderr}"
            return ExecutionState.UNKNOWN
        fields = proc.stdout.split()
        if len(fields) != 2 or not fields[1].lstrip("-").isdigit():
            self.last_error = f"unexpected docker inspect output: {proc.stdout!r}"
            return ExecutionState.UNKNOWN
        self.last_error = None
        state, code = fields[0], int(fields[1])
        if state == "created":
            return ExecutionState.QUEUED
        if state in ("running", "restarting", "paused"):
            return ExecutionState.RUNNING
        if state == "exited" and code in _RUNNER_FINISHED:
            return ExecutionState.COMPLETED
        return ExecutionState.FAILED

    def find_submission(self, job_id: str) -> Submission | None:
        """The container that carries this job's label, which a crash may have left unrecorded."""
        proc = self._docker("ps", "-a", "--filter", f"label={JOB_LABEL}={job_id}",
                            "--format", "{{.Names}}")
        if proc.returncode != 0:
            raise EngineUnavailable(f"docker ps failed: {proc.stderr.strip()}")
        names = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        return Submission(job_id=job_id, handle=names[0]) if names else None

    def cancel(self, submission: Submission) -> None:
        """Remove the container. The executor keeps no memory of the cancel; the job manager
        records it in the job's history, so a cancel survives a restart."""
        proc = self._docker("rm", "-f", submission.handle)
        if proc.returncode != 0 and "No such container" not in proc.stderr:
            raise EngineUnavailable(f"docker rm failed: {proc.stderr.strip()}")

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        out = Path(bundle_dir) / OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        try:
            logs = self._docker("logs", submission.handle)
            if logs.returncode != 0:
                text = f"The container logs could not be read: {logs.stderr.strip()}\n"
            else:
                text = logs.stdout + logs.stderr
            (out / "container.log").write_text(text, encoding="utf-8")
        finally:
            try:
                removed = self._docker("rm", "-f", submission.handle)
                if removed.returncode != 0:
                    _report(f"could not remove the finished container {submission.handle}: "
                            f"{removed.stderr.strip()}")
            except Exception as exc:  # must not replace the error already propagating
                _report(f"could not remove the finished container {submission.handle}: "
                        f"{type(exc).__name__}: {exc}")

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 2.0) -> ExecutionState:
        submission = self.submit(bundle_dir)
        try:
            state = self._poll(submission, Path(bundle_dir), poll_seconds)
            self.stage_out(submission, bundle_dir)
            return state
        except BaseException:
            try:
                self.cancel(submission)
            except Exception as exc:  # must not replace the error already propagating
                _report(f"could not remove the container {submission.handle} after the run "
                        f"stopped: {type(exc).__name__}: {exc}")
            raise

    def _poll(self, submission: Submission, bundle_dir: Path,
              poll_seconds: float) -> ExecutionState:
        errors = 0
        while True:
            state = self.status(submission)
            if state == ExecutionState.UNKNOWN:
                errors += 1
                if errors > _MAX_TRANSIENT_ERRORS:
                    raise EngineUnavailable(self.last_error or "Docker could not be reached")
                time.sleep(poll_seconds)
                continue
            errors = 0
            if state == ExecutionState.GONE:
                # The container was removed. The result file, if any, says whether the runner
                # finished before that.
                finished = (bundle_dir / OUTPUT_DIR / RESULT_FILE).is_file()
                return ExecutionState.COMPLETED if finished else ExecutionState.FAILED
            if state not in (ExecutionState.QUEUED, ExecutionState.RUNNING):
                return state
            time.sleep(poll_seconds)
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass. `tests/unit/test_cli.py` passes unchanged, because `qcw run` uses `run_to_completion`, whose outcomes are unchanged.

- [ ] **Step 7: Run the Docker integration test**

Run: `QCW_DOCKER_TESTS=1 python -m uv run --extra app pytest tests/docker -v` after `python -m uv run --extra app qcw engine build`
Expected: 1 passed; the engine now runs as UID 10001 with the cache volume mounted.

- [ ] **Step 8: Record the decision in `docs/decisions.md`**

Append:

```markdown
## The local executor reports GONE and UNKNOWN, labels its containers and runs each job in an allocation

Decided 2026-11-24 by Claude for the project lead, from the Plan 1 final review.

- `status()` reports `GONE` for a container that no longer exists and `UNKNOWN` (with the reason in `last_error`) when Docker cannot be asked; it never reports a job as failed because Docker was unreachable. The job manager settles a GONE job from its result file, and `run_to_completion` does the same.
- The executor keeps no record of cancels. The job manager records a cancel in the job's history, so it survives a restart, and `cancel()` treats an already removed container as cancelled.
- Every container carries the label `qcw.job_id=<job id>`, and `find_submission()` finds a job's container by that label, which lets the manager adopt a container that a crash left unrecorded.
- Only Docker's own name-conflict message (`The container name "..." is already in use`, moby `daemon/names.go`) is taken to mean that another container holds the job's name.
- Each job runs in an allocation: `--cpus N` with `OMP_NUM_THREADS=N`, and `--gpus device=K` for one GPU. Without an allocation, a job gets every CPU that `docker info` reports (`NCPU`, which under Docker Desktop is the virtual machine's count) and every GPU. `capacity()` lists the GPUs by the indices `nvidia-smi --query-gpu=index` prints.
- On Linux the container runs as the host user (`--user UID:GID`); elsewhere it runs as the image's user. The named volume `qcw-cupy-cache` is mounted at `/cache`.
- The local executor does not own delayed starts and refuses `begin_at`; the scheduler starts a local job at its start time.
```

- [ ] **Step 9: Commit**

```bash
git add src/qchem_workbench/executors src/qchem_workbench/core/gpu.py tests/unit/test_local_executor.py tests/invariants/test_invariants.py docs/decisions.md
git commit -m "Report vanished and unreachable containers as GONE and UNKNOWN, label containers with their job, run each job in a CPU and GPU allocation, and keep no cancel state in the executor"
```

---

### Task 5: Job model and the forward-only state machine

**Files:**
- Create: `src/qchem_workbench/jobs/__init__.py` (empty), `src/qchem_workbench/jobs/model.py`, `src/qchem_workbench/jobs/statemachine.py`, `tests/unit/test_job_state.py`
- Modify: `tests/conftest.py` (append the `job_spec` fixture)

**Interfaces:**
- Consumes: `Molecule`, `ResolvedCalculation`.
- Produces:
  - `Route = Literal["cli", "interface"]`, `EventRoute = Literal["cli", "interface", "service"]`, `Outcome = Literal["completed", "failed"]`, `Approval = Literal["not_required", "pending", "approved", "rejected"]`.
  - `JobState` (StrEnum: `queued`, `submitted`, `running`, `finished`, `failed`, `cancelled`), `TERMINAL_STATES`, `ACTIVE_STATES` (submitted, running).
  - `JobFailureReason` and `JobFailure(reason, message, dependency_id=None)`.
  - `JobSpec` (immutable: `job_id`, `project_id`, `set_id`, `name`, `created_at`, `molecule`, `calculation`, `target`, `route`, `actor`, `depends_on`, `not_before`, `priority`, `position`, `approval_reasons`, `rerun_of`).
  - `JobEvent(seq, at, kind, route, actor, data)` with `kind` one of `created`, `state`, `submit_started`, `cancel_requested`, `priority`, `position`, `rescheduled`, `approved`, `rejected`, `late_start`.
  - `StateEntry(state, at)`, `LateStart(scheduled_for, reason)`, `JobStatus` (folded; properties `terminal` and `succeeded`).
  - `IllegalTransition(ValueError)`, `CorruptJobHistory(ValueError)`, `RANK`, `check_transition(current, new)`, `initial_status(spec, event)`, `apply_event(status, event)`, `fold(spec, events)`.
  - Event `data` keys: `state` events carry `state`, plus `handle`, `cpus`, `gpu_device` (and `adopted`) for submitted, `outcome` and `result_id` for finished, and `failure` for failed; `priority` carries `priority`; `position` carries `position`; `rescheduled` carries `not_before` (ISO text or null); `late_start` carries `scheduled_for` and `reason`.

- [ ] **Step 1: Add the `job_spec` fixture** to `tests/conftest.py`

Add `from qchem_workbench.jobs.model import JobSpec` to the imports at the top of the file, then append:

```python
def _job_spec(molecule, **overrides) -> JobSpec:
    fields = dict(job_id="33333333-3333-4333-8333-333333333333",
                  project_id="44444444-4444-4444-8444-444444444444", name="water",
                  created_at=FIXED_TIME, molecule=molecule,
                  calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf",
                                                         basis="def2-svp", device="cpu")),
                  target="local", route="cli", position=FIXED_TIME.timestamp())
    fields.update(overrides)
    return JobSpec(**fields)


@pytest.fixture
def job_spec(water):
    """Build a JobSpec for water (Hartree-Fock/def2-SVP single point on the CPU)."""
    return lambda **overrides: _job_spec(water, **overrides)
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_job_state.py`

```python
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.jobs.model import JobEvent, JobState
from qchem_workbench.jobs.statemachine import (
    CorruptJobHistory,
    IllegalTransition,
    apply_event,
    fold,
    initial_status,
)

FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)  # the conftest fixture time


def _event(seq, kind, minutes=0, route="service", **data):
    return JobEvent(seq=seq, at=FIXED_TIME + timedelta(minutes=minutes), kind=kind,
                    route=route, data=data)


CREATED = _event(0, "created", route="cli")


def test_a_new_job_starts_queued_with_one_history_entry(job_spec):
    status = initial_status(job_spec(), CREATED)
    assert status.state == JobState.QUEUED
    assert [(e.state, e.at) for e in status.history] == [(JobState.QUEUED, FIXED_TIME)]
    assert status.approval == "not_required"


def test_a_job_with_approval_reasons_starts_pending_approval(job_spec):
    status = initial_status(job_spec(approval_reasons=("20 jobs is above the limit of 10",)),
                            CREATED)
    assert status.approval == "pending"


def test_a_job_moves_through_submitted_and_running_to_finished_with_the_results_outcome(job_spec):
    status = fold(job_spec(), [
        CREATED,
        _event(1, "state", 1, state="submitted", handle="qcw-x", cpus=8, gpu_device=None),
        _event(2, "state", 2, state="running"),
        _event(3, "state", 9, state="finished", outcome="failed", result_id="r1"),
    ])
    assert [e.state for e in status.history] == [JobState.QUEUED, JobState.SUBMITTED,
                                                 JobState.RUNNING, JobState.FINISHED]
    assert status.outcome == "failed" and status.result_id == "r1"
    assert status.handle == "qcw-x" and status.cpus == 8
    assert status.succeeded is False


def test_a_running_job_cannot_return_to_queued(job_spec):
    running = fold(job_spec(), [CREATED, _event(1, "state", state="running")])
    with pytest.raises(IllegalTransition, match="only moves forward"):
        apply_event(running, _event(2, "state", state="queued"))


def test_a_finished_job_cannot_become_cancelled(job_spec):
    finished = fold(job_spec(), [
        CREATED, _event(1, "state", state="finished", outcome="completed", result_id="r1")])
    with pytest.raises(IllegalTransition, match="already finished"):
        apply_event(finished, _event(2, "state", state="cancelled"))


def test_a_queued_job_can_be_cancelled_directly(job_spec):
    status = fold(job_spec(), [CREATED, _event(1, "cancel_requested", route="cli"),
                               _event(2, "state", state="cancelled")])
    assert status.state == JobState.CANCELLED and status.cancel_requested is True


def test_a_failed_job_records_its_failure_reason_and_message(job_spec):
    status = fold(job_spec(), [CREATED, _event(1, "state", state="failed", failure={
        "reason": "container_vanished", "message": "The container was removed."})])
    assert status.failure.reason == "container_vanished"
    assert status.failure.message == "The container was removed."


def test_an_event_with_a_skipped_sequence_number_is_a_corrupt_history(job_spec):
    with pytest.raises(CorruptJobHistory, match="sequence"):
        fold(job_spec(), [CREATED, _event(2, "state", state="running")])


def test_a_finished_event_without_a_result_id_is_a_corrupt_history(job_spec):
    with pytest.raises(CorruptJobHistory, match="outcome and a result id"):
        fold(job_spec(), [CREATED, _event(1, "state", state="finished", outcome="completed")])


def test_the_priority_changes_only_while_the_job_is_queued(job_spec):
    queued = fold(job_spec(), [CREATED, _event(1, "priority", route="cli", priority=5)])
    assert queued.priority == 5
    running = apply_event(queued, _event(2, "state", state="running"))
    with pytest.raises(IllegalTransition, match="only a queued job"):
        apply_event(running, _event(3, "priority", priority=9))


def test_rescheduling_sets_and_clears_the_start_time(job_spec):
    later = FIXED_TIME + timedelta(hours=8)
    status = fold(job_spec(), [CREATED, _event(1, "rescheduled", not_before=later.isoformat())])
    assert status.not_before == later
    assert apply_event(status, _event(2, "rescheduled", not_before=None)).not_before is None


def test_approval_moves_from_pending_to_approved_once(job_spec):
    status = fold(job_spec(approval_reasons=("over the limit",)),
                  [CREATED, _event(1, "approved", route="interface")])
    assert status.approval == "approved"
    with pytest.raises(IllegalTransition, match="not waiting for approval"):
        apply_event(status, _event(2, "approved", route="interface"))
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_job_state.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.jobs'`.

- [ ] **Step 4: Write** `src/qchem_workbench/jobs/model.py`

```python
"""Job records (spec section 4, data model).

A job is one calculation on one molecule, sent to one compute target. Its JobSpec is written
once to job.json and never changes. Everything that happens to the job afterwards is a JobEvent,
appended to events.jsonl, and the job's JobStatus is folded from those events
(jobs/statemachine.py).
"""

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.calculation import ResolvedCalculation
from ..core.molecule import Molecule

# Who asked for a job or an edit: the credential the request carried decides (Plan 2b).
Route = Literal["cli", "interface"]
# Events also record the workbench's own transitions, such as a job starting or finishing.
EventRoute = Literal["cli", "interface", "service"]
Outcome = Literal["completed", "failed"]
Approval = Literal["not_required", "pending", "approved", "rejected"]


class JobState(StrEnum):
    QUEUED = "queued"  # in the workbench's queue for its target
    SUBMITTED = "submitted"  # handed to the target (container created; Slurm pending in Plan 3)
    RUNNING = "running"
    FINISHED = "finished"  # the runner finished and wrote a readable result; see outcome
    FAILED = "failed"  # the job produced no usable result
    CANCELLED = "cancelled"


TERMINAL_STATES = frozenset({JobState.FINISHED, JobState.FAILED, JobState.CANCELLED})
ACTIVE_STATES = frozenset({JobState.SUBMITTED, JobState.RUNNING})

JobFailureReason = Literal["submission_failed", "engine_crashed", "container_vanished",
                           "result_unreadable", "dependency_failed", "disk_full"]


class JobFailure(BaseModel):
    """Why a job produced no usable result. A calculation that ran and failed is a FINISHED job
    whose outcome is "failed"; its reason is in the result's own failure field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: JobFailureReason
    message: str
    dependency_id: str | None = None


class JobSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    job_id: str
    project_id: str
    set_id: str | None = None
    name: str
    created_at: datetime
    molecule: Molecule
    calculation: ResolvedCalculation
    target: str
    route: Route
    actor: str | None = None
    depends_on: tuple[str, ...] = ()
    not_before: datetime | None = None
    priority: int = 0
    position: float
    approval_reasons: tuple[str, ...] = ()
    rerun_of: str | None = None

    @model_validator(mode="after")
    def _aware_times(self) -> "JobSpec":
        for name in ("created_at", "not_before"):
            value = getattr(self, name)
            if value is not None and value.utcoffset() is None:
                raise ValueError(f"{name} must carry a time zone")
        return self


EventKind = Literal["created", "state", "submit_started", "cancel_requested", "priority",
                    "position", "rescheduled", "approved", "rejected", "late_start"]


class JobEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    seq: int = Field(ge=0)
    at: datetime
    kind: EventKind
    route: EventRoute
    actor: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class StateEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: JobState
    at: datetime


class LateStart(BaseModel):
    model_config = ConfigDict(frozen=True)

    scheduled_for: datetime
    reason: str


class JobStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: str
    state: JobState
    history: tuple[StateEntry, ...]
    outcome: Outcome | None = None
    result_id: str | None = None
    failure: JobFailure | None = None
    handle: str | None = None
    cpus: int | None = None
    gpu_device: str | None = None
    priority: int
    position: float
    not_before: datetime | None
    approval: Approval
    cancel_requested: bool = False
    submit_started: bool = False
    late_start: LateStart | None = None
    updated_at: datetime
    last_seq: int

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL_STATES

    @property
    def succeeded(self) -> bool:
        return self.state == JobState.FINISHED and self.outcome == "completed"
```

- [ ] **Step 5: Write** `src/qchem_workbench/jobs/statemachine.py`

```python
"""The job state machine (spec section 3).

A job's state only moves forward, following the state model of PSI/J (psij-python
src/psij/job_state.py): queued, then submitted and running, then one final state. States of
equal rank cannot follow one another, so a final state never changes. FINISHED means the runner
finished and wrote a readable result, and the result's own status is kept as the outcome, so the
runner finishing and the calculation succeeding stay separate.
"""

from collections.abc import Sequence
from datetime import datetime

from .model import (
    TERMINAL_STATES,
    JobEvent,
    JobFailure,
    JobSpec,
    JobState,
    JobStatus,
    LateStart,
    StateEntry,
)

RANK = {JobState.QUEUED: 0, JobState.SUBMITTED: 1, JobState.RUNNING: 2,
        JobState.FINISHED: 3, JobState.FAILED: 3, JobState.CANCELLED: 3}


class IllegalTransition(ValueError):
    """The event does not apply to the job in its current state."""


class CorruptJobHistory(ValueError):
    """A job's event log cannot be read as a valid history."""


def check_transition(current: JobState, new: JobState) -> None:
    if current in TERMINAL_STATES:
        raise IllegalTransition(f"the job is already {current}; its state cannot change to {new}")
    if RANK[new] <= RANK[current]:
        raise IllegalTransition(f"a job's state only moves forward; {current} cannot become {new}")


def initial_status(spec: JobSpec, event: JobEvent) -> JobStatus:
    if event.kind != "created" or event.seq != 0:
        raise CorruptJobHistory("the first event of a job must be 'created' with sequence 0")
    return JobStatus(
        job_id=spec.job_id, state=JobState.QUEUED,
        history=(StateEntry(state=JobState.QUEUED, at=event.at),),
        priority=spec.priority, position=spec.position, not_before=spec.not_before,
        approval="pending" if spec.approval_reasons else "not_required",
        updated_at=event.at, last_seq=0,
    )


def _require_queued(status: JobStatus, what: str) -> None:
    if status.state != JobState.QUEUED:
        raise IllegalTransition(f"only a queued job can {what}; this job is {status.state}")


def apply_event(status: JobStatus, event: JobEvent) -> JobStatus:
    if event.seq != status.last_seq + 1:
        raise CorruptJobHistory(f"event sequence {event.seq} follows {status.last_seq}; "
                                "the sequence must increase by one")
    data = event.data
    changes: dict = {"updated_at": event.at, "last_seq": event.seq}
    kind = event.kind
    if kind == "created":
        raise CorruptJobHistory("a job has exactly one 'created' event")
    if kind == "state":
        new = JobState(data["state"])
        check_transition(status.state, new)
        changes["state"] = new
        changes["history"] = status.history + (StateEntry(state=new, at=event.at),)
        if new == JobState.SUBMITTED:
            changes.update(handle=data["handle"], cpus=data.get("cpus"),
                           gpu_device=data.get("gpu_device"))
        elif new == JobState.FINISHED:
            if data.get("outcome") not in ("completed", "failed") or not data.get("result_id"):
                raise CorruptJobHistory("a finished job needs an outcome and a result id")
            changes.update(outcome=data["outcome"], result_id=data["result_id"])
        elif new == JobState.FAILED:
            changes["failure"] = JobFailure.model_validate(data["failure"])
    elif kind == "submit_started":
        _require_queued(status, "be handed to its target")
        changes["submit_started"] = True
    elif kind == "cancel_requested":
        if status.terminal:
            raise IllegalTransition(f"the job is already {status.state}; it cannot be cancelled")
        changes["cancel_requested"] = True
    elif kind == "priority":
        _require_queued(status, "change its priority")
        changes["priority"] = int(data["priority"])
    elif kind == "position":
        _require_queued(status, "move in the queue")
        changes["position"] = float(data["position"])
    elif kind == "rescheduled":
        _require_queued(status, "be rescheduled")
        value = data.get("not_before")
        changes["not_before"] = datetime.fromisoformat(value) if value else None
    elif kind in ("approved", "rejected"):
        if status.approval != "pending":
            raise IllegalTransition("the job is not waiting for approval")
        changes["approval"] = kind
    elif kind == "late_start":
        changes["late_start"] = LateStart.model_validate(data)
    return status.model_copy(update=changes)


def fold(spec: JobSpec, events: Sequence[JobEvent]) -> JobStatus:
    if not events:
        raise CorruptJobHistory("the job has no events")
    status = initial_status(spec, events[0])
    for event in events[1:]:
        status = apply_event(status, event)
    return status
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_job_state.py -v`
Expected: 12 passed.

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/jobs tests/unit/test_job_state.py tests/conftest.py
git commit -m "Add the job specification, its event history and the forward-only state machine that keeps the runner finishing apart from the calculation's outcome"
```

---

### Task 6: Project folders, immutable records and the append-only event log

**Files:**
- Create: `src/qchem_workbench/storage/__init__.py` (empty), `src/qchem_workbench/storage/base.py`, `src/qchem_workbench/storage/records.py`, `src/qchem_workbench/storage/layout.py`, `src/qchem_workbench/storage/files.py`, `src/qchem_workbench/storage/eventlog.py`, `tests/unit/test_eventlog.py`

**Interfaces:**
- Consumes: `JobEvent`, `CorruptJobHistory`, `Route`.
- Produces:
  - `StorageError(Exception)`, `StorageFull(StorageError)`, `NotFound(StorageError, LookupError)`, `ProjectExists(StorageError)`, and `RebuildReport(projects: int, jobs: int, sets: int, problems: tuple[str, ...])`.
  - `ProjectRecord(project_id, name, created_at, route, actor)`, `JobSetRecord(set_id, project_id, name, created_at, route, actor, job_ids)`, `ProjectInfo(record, path, available)`.
  - Layout names: `PROJECT_FILE = "project.json"`, `JOBS_DIR = "jobs"`, `SETS_DIR = "sets"`, `JOB_FILE = "job.json"`, `EVENTS_FILE = "events.jsonl"`, `BUNDLE_DIR = "bundle"`, `TMP_PREFIX = ".tmp-"`, and `job_dir(project_path, job_id)`, `set_file(project_path, set_id)`.
  - `write_new_text(path, text)` (atomic, never overwrites), `replace_text(path, text)` (atomic replace); both raise `StorageFull` on a full disk.
  - `append_event(path, event)` (flush and fsync; drops a torn last line first) and `read_events(path) -> list[JobEvent]` (ignores a torn last line; raises `CorruptJobHistory` for a bad complete line).

- [ ] **Step 1: Write the failing tests** `tests/unit/test_eventlog.py`

```python
import errno
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.jobs.model import JobEvent
from qchem_workbench.jobs.statemachine import CorruptJobHistory
from qchem_workbench.storage import eventlog
from qchem_workbench.storage.base import StorageFull
from qchem_workbench.storage.eventlog import append_event, read_events
from qchem_workbench.storage.files import replace_text, write_new_text

FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)  # the conftest fixture time


def _event(seq):
    return JobEvent(seq=seq, at=FIXED_TIME + timedelta(seconds=seq), kind="priority",
                    route="cli", data={"priority": seq})


def test_appended_events_are_read_back_in_order(tmp_path):
    path = tmp_path / "events.jsonl"
    for seq in range(3):
        append_event(path, _event(seq))
    assert [e.seq for e in read_events(path)] == [0, 1, 2]


def test_a_torn_last_line_is_ignored_when_reading(tmp_path):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    with open(path, "ab") as fh:
        fh.write(b'{"seq": 1, "at": "2026-11')
    assert [e.seq for e in read_events(path)] == [0]


def test_appending_after_a_torn_last_line_drops_it_and_keeps_the_log_valid(tmp_path):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    with open(path, "ab") as fh:
        fh.write(b'{"seq": 1, "at": "2026-11')
    append_event(path, _event(1))
    assert [e.seq for e in read_events(path)] == [0, 1]
    assert path.read_bytes().count(b"\n") == 2


def test_a_complete_line_that_is_not_an_event_is_a_corrupt_history(tmp_path):
    path = tmp_path / "events.jsonl"
    append_event(path, _event(0))
    with open(path, "ab") as fh:
        fh.write(b"not json\n")
    with pytest.raises(CorruptJobHistory, match="line 2"):
        read_events(path)


def test_a_full_disk_during_an_append_raises_storage_full(tmp_path, monkeypatch):
    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(eventlog.os, "fsync", full)
    with pytest.raises(StorageFull, match="full"):
        append_event(tmp_path / "events.jsonl", _event(0))


def test_write_new_text_never_overwrites_an_existing_file(tmp_path):
    path = tmp_path / "job.json"
    write_new_text(path, "first")
    with pytest.raises(FileExistsError):
        write_new_text(path, "second")
    assert path.read_text(encoding="utf-8") == "first"


def test_replace_text_replaces_the_whole_file(tmp_path):
    path = tmp_path / "projects.json"
    replace_text(path, "one")
    replace_text(path, "two")
    assert path.read_text(encoding="utf-8") == "two"
    assert [p.name for p in tmp_path.iterdir()] == ["projects.json"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_eventlog.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.storage'`.

- [ ] **Step 3: Write** `src/qchem_workbench/storage/base.py`

```python
from dataclasses import dataclass


class StorageError(Exception):
    """A project folder or the index could not be read or written."""


class StorageFull(StorageError):
    """The disk that holds a project or the index is full."""


class NotFound(StorageError, LookupError):
    """No project, job or job set has this identifier."""


class ProjectExists(StorageError):
    """A project with this name or folder already exists."""


@dataclass(frozen=True)
class RebuildReport:
    projects: int
    jobs: int
    sets: int
    problems: tuple[str, ...]
```

- [ ] **Step 4: Write** `src/qchem_workbench/storage/records.py`

```python
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..jobs.model import Route


class ProjectRecord(BaseModel):
    """project.json: written once when the project is created."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime
    route: Route
    actor: str | None = None


class JobSetRecord(BaseModel):
    """sets/<set id>.json: a named group of jobs created by one submission, such as the isomers
    of job 2 or the molecules of a batch run. Its members never change."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    set_id: str
    project_id: str
    name: str = Field(min_length=1, max_length=200)
    created_at: datetime
    route: Route
    actor: str | None = None
    job_ids: tuple[str, ...] = Field(min_length=1)


@dataclass(frozen=True)
class ProjectInfo:
    record: ProjectRecord
    path: Path
    available: bool  # False when the registered folder is missing, for example after a move
```

- [ ] **Step 5: Write** `src/qchem_workbench/storage/layout.py`

```python
"""The project folder layout (spec section 4, Storage).

<project>/project.json                  ProjectRecord, written once
<project>/sets/<set id>.json            JobSetRecord, written once
<project>/jobs/<job id>/job.json        JobSpec, written once
<project>/jobs/<job id>/events.jsonl    the job's events, appended
<project>/jobs/<job id>/bundle/         the job bundle; the runner writes bundle/output/
"""

from pathlib import Path

PROJECT_FILE = "project.json"
JOBS_DIR = "jobs"
SETS_DIR = "sets"
JOB_FILE = "job.json"
EVENTS_FILE = "events.jsonl"
BUNDLE_DIR = "bundle"
# A job folder is written under this prefix and renamed into place, so a crash never leaves a
# half-written job folder under its real name.
TMP_PREFIX = ".tmp-"


def job_dir(project_path: Path, job_id: str) -> Path:
    return project_path / JOBS_DIR / job_id


def set_file(project_path: Path, set_id: str) -> Path:
    return project_path / SETS_DIR / f"{set_id}.json"
```

- [ ] **Step 6: Write** `src/qchem_workbench/storage/files.py`

```python
import errno
import os
import tempfile
from pathlib import Path

from .base import StorageFull


def _full(path: Path, exc: OSError) -> StorageFull:
    return StorageFull(f"the disk that holds {path} is full ({exc.strerror}); free some space "
                       "and the workbench will retry")


def _temporary(path: Path, text: str) -> Path:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp", mode="w",
                                     encoding="utf-8", newline="\n") as fh:
        tmp = Path(fh.name)
        try:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        except BaseException:
            fh.close()
            tmp.unlink(missing_ok=True)
            raise
    return tmp


def write_new_text(path: Path, text: str) -> None:
    """Create path holding text, atomically. An existing file is never overwritten."""
    path = Path(path)
    try:
        tmp = _temporary(path, text)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise _full(path, exc) from exc
        raise
    try:
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise
        except OSError:
            # Some filesystems lack hard links. Each file has one writer, the service, so the
            # window between the check and the replace is acceptable.
            if path.exists():
                raise FileExistsError(path) from None
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def replace_text(path: Path, text: str) -> None:
    """Replace path with text, atomically."""
    path = Path(path)
    try:
        tmp = _temporary(path, text)
        os.replace(tmp, path)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise _full(path, exc) from exc
        raise
```

- [ ] **Step 7: Write** `src/qchem_workbench/storage/eventlog.py`

```python
"""A job's append-only event log: one JSON event per line.

Each append is flushed and synced before it returns, so an acknowledged event survives a crash
or a power cut. A crash during a write can leave a torn last line. Readers ignore it, and the
next append cuts it off first, because an event whose write did not finish was never
acknowledged to anyone.
"""

import errno
import os
from pathlib import Path

from pydantic import ValidationError

from ..jobs.model import JobEvent
from ..jobs.statemachine import CorruptJobHistory
from .base import StorageFull


def _open_for_append(path: Path):
    try:
        return open(path, "r+b")
    except FileNotFoundError:
        return open(path, "x+b")


def append_event(path: Path, event: JobEvent) -> None:
    line = (event.model_dump_json() + "\n").encode("utf-8")
    try:
        with _open_for_append(Path(path)) as fh:
            size = fh.seek(0, os.SEEK_END)
            if size:
                fh.seek(size - 1)
                if fh.read(1) != b"\n":
                    fh.seek(0)
                    keep = fh.read().rfind(b"\n") + 1
                    fh.truncate(keep)
            fh.seek(0, os.SEEK_END)
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise StorageFull(f"the disk that holds {path} is full ({exc.strerror}); the event "
                              "was not recorded, and the workbench will retry") from exc
        raise


def read_events(path: Path) -> list[JobEvent]:
    lines = Path(path).read_bytes().split(b"\n")
    events = []
    # The last element is empty when the file ends with a newline; otherwise it is a torn line.
    for number, raw in enumerate(lines[:-1], start=1):
        try:
            events.append(JobEvent.model_validate_json(raw))
        except ValidationError as exc:
            raise CorruptJobHistory(f"{path}: line {number} is not a valid event "
                                    f"({exc.error_count()} validation errors)") from exc
    return events
```

- [ ] **Step 8: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_eventlog.py -v`
Expected: 7 passed.

- [ ] **Step 9: Commit**

```bash
git add src/qchem_workbench/storage tests/unit/test_eventlog.py
git commit -m "Add the project folder layout, write-once records and the synced append-only event log that drops a torn last line"
```

---

### Task 7: The SQLite index and the storage interface

**Files:**
- Create: `src/qchem_workbench/storage/index.py`, `src/qchem_workbench/storage/folders.py`, `tests/unit/test_storage.py`
- Modify: `tests/invariants/test_invariants.py`, `docs/decisions.md`

**Interfaces:**
- Consumes: everything from Tasks 5 and 6.
- Produces:
  - `Index(path)` with `recreated: bool`, `reset()`, `transaction()`, `set_clean(bool)`, `is_clean() -> bool`, `set_count() -> int`, `upsert_project(record, path)`, `upsert_set(record)`, `upsert_job(spec, status)`, `job(job_id) -> tuple[JobSpec, JobStatus] | None`, `jobs(project_id=None, set_id=None, states=None, target=None, limit=None, offset=0) -> list[tuple[JobSpec, JobStatus]]`, `job_set(set_id) -> JobSetRecord | None`, `sets(project_id) -> list[JobSetRecord]`, `close()`.
  - `FolderStorage(index_path: Path, registry_path: Path, *, clock=utc_now)`, the one storage interface, with:
    - `create_project(name, path, *, route, actor=None) -> ProjectInfo`, `register_project(path) -> ProjectInfo`, `projects() -> list[ProjectInfo]`, `project(project_id) -> ProjectInfo`, `find_project(name_or_id) -> ProjectInfo`;
    - `create_jobs(specs, job_set=None) -> list[JobStatus]`;
    - `append(job_id, kind, *, route, actor=None, data=None, at=None) -> JobStatus`;
    - `spec(job_id) -> JobSpec`, `status(job_id) -> JobStatus`, `jobs(**filters) -> list[tuple[JobSpec, JobStatus]]`, `job_set(set_id) -> JobSetRecord`, `sets(project_id) -> list[JobSetRecord]`;
    - `job_path(job_id) -> Path`, `bundle_dir(job_id) -> Path`, `project_path(project_id) -> Path`;
    - `rebuild_index() -> RebuildReport`, `index_clean() -> bool`, `mark_clean(clean: bool)`, `index_stale: bool`, `close()`.
  - `utc_now() -> datetime` in `storage/folders.py`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_storage.py`

```python
import shutil
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.jobs.model import JobState
from qchem_workbench.jobs.statemachine import CorruptJobHistory, IllegalTransition
from qchem_workbench.storage.base import ProjectExists
from qchem_workbench.storage.folders import FolderStorage
from qchem_workbench.storage.records import JobSetRecord

FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)  # the conftest fixture time


@pytest.fixture
def storage(tmp_path):
    store = FolderStorage(tmp_path / "home" / "index.sqlite3", tmp_path / "home" / "projects.json",
                          clock=lambda: FIXED_TIME)
    yield store
    store.close()


@pytest.fixture
def project(storage, tmp_path):
    return storage.create_project("Isomers", tmp_path / "isomers", route="cli", actor="agent-1")


def test_a_new_project_folder_holds_project_json_and_empty_jobs_and_sets_folders(project):
    assert sorted(p.name for p in project.path.iterdir()) == ["jobs", "project.json", "sets"]
    assert project.record.name == "Isomers" and project.record.actor == "agent-1"


def test_creating_a_project_in_a_folder_that_holds_files_raises_project_exists(storage, tmp_path):
    folder = tmp_path / "used"
    folder.mkdir()
    (folder / "notes.txt").write_text("x")
    with pytest.raises(ProjectExists, match="not empty"):
        storage.create_project("Used", folder, route="cli")


def test_two_projects_cannot_share_a_name_in_any_letter_case(storage, project, tmp_path):
    with pytest.raises(ProjectExists, match="'Isomers' already exists"):
        storage.create_project("isomers", tmp_path / "other", route="cli")


def test_created_jobs_are_written_to_job_json_and_their_created_event(storage, project, job_spec):
    spec = job_spec(project_id=project.record.project_id)
    [status] = storage.create_jobs([spec])
    folder = storage.job_path(spec.job_id)
    assert sorted(p.name for p in folder.iterdir()) == ["events.jsonl", "job.json"]
    assert status.state == JobState.QUEUED
    assert storage.spec(spec.job_id) == spec


def test_an_appended_event_updates_the_status_in_the_index_and_on_disk(storage, project, job_spec):
    spec = job_spec(project_id=project.record.project_id)
    storage.create_jobs([spec])
    storage.append(spec.job_id, "state", route="service", data={"state": "running"})
    assert storage.status(spec.job_id).state == JobState.RUNNING
    events = (storage.job_path(spec.job_id) / "events.jsonl").read_text().splitlines()
    assert len(events) == 2


def test_an_illegal_transition_writes_nothing(storage, project, job_spec):
    spec = job_spec(project_id=project.record.project_id)
    storage.create_jobs([spec])
    storage.append(spec.job_id, "state", route="service", data={"state": "cancelled"})
    path = storage.job_path(spec.job_id) / "events.jsonl"
    before = path.read_bytes()
    with pytest.raises(IllegalTransition):
        storage.append(spec.job_id, "state", route="service", data={"state": "running"})
    assert path.read_bytes() == before


def test_job_queries_filter_by_project_state_and_set(storage, project, job_spec):
    pid = project.record.project_id
    a = job_spec(job_id="a", project_id=pid, set_id="s1")
    b = job_spec(job_id="b", project_id=pid, set_id="s1", created_at=FIXED_TIME + timedelta(1))
    c = job_spec(job_id="c", project_id=pid)
    storage.create_jobs([a, b], JobSetRecord(set_id="s1", project_id=pid, name="pair",
                                             created_at=FIXED_TIME, route="cli",
                                             job_ids=("a", "b")))
    storage.create_jobs([c])
    storage.append("b", "state", route="service", data={"state": "running"})
    assert [s.job_id for s, _ in storage.jobs(set_id="s1")] == ["a", "b"]
    assert [s.job_id for s, _ in storage.jobs(states=[JobState.QUEUED])] == ["a", "c"]
    assert storage.job_set("s1").job_ids == ("a", "b")


def test_rebuilding_the_index_reproduces_every_job_status(storage, project, job_spec):
    pid = project.record.project_id
    storage.create_jobs([job_spec(job_id="a", project_id=pid),
                         job_spec(job_id="b", project_id=pid)])
    storage.append("a", "priority", route="cli", data={"priority": 3})
    before = storage.jobs()
    report = storage.rebuild_index()
    assert (report.projects, report.jobs, report.problems) == (1, 2, ())
    assert storage.jobs() == before


def test_a_corrupt_index_file_is_replaced_and_flagged_for_rebuild(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "index.sqlite3").write_bytes(b"this is not a database" * 100)
    store = FolderStorage(home / "index.sqlite3", home / "projects.json")
    assert store.index_stale is True
    store.close()


def test_rebuild_reports_a_missing_project_folder_and_continues(storage, project, tmp_path):
    other = storage.create_project("Other", tmp_path / "other", route="cli")
    shutil.rmtree(other.path)
    report = storage.rebuild_index()
    assert report.projects == 1
    assert report.problems == (f"project folder {other.path} is missing (registered as "
                               f"{other.record.project_id})",)


def test_rebuild_reports_a_job_with_a_corrupt_history_and_keeps_the_others(storage, project,
                                                                           job_spec):
    pid = project.record.project_id
    storage.create_jobs([job_spec(job_id="a", project_id=pid),
                         job_spec(job_id="b", project_id=pid)])
    with open(storage.job_path("a") / "events.jsonl", "ab") as fh:
        fh.write(b"garbage\n")
    report = storage.rebuild_index()
    assert report.jobs == 1 and len(report.problems) == 1
    assert "line 2 is not a valid event" in report.problems[0]
    assert [s.job_id for s, _ in storage.jobs()] == ["b"]
    with pytest.raises(CorruptJobHistory, match="line 2"):
        storage.status("a")


def test_a_moved_project_folder_is_found_again_by_registering_its_new_path(storage, project,
                                                                          tmp_path, job_spec):
    storage.create_jobs([job_spec(job_id="a", project_id=project.record.project_id)])
    moved = tmp_path / "moved"
    project.path.rename(moved)
    info = storage.register_project(moved)
    assert info.path == moved.resolve() and info.available
    assert storage.status("a").state == JobState.QUEUED


def test_an_index_write_failure_marks_the_index_stale_and_the_next_query_rebuilds_it(
    storage, project, job_spec, monkeypatch,
):
    spec = job_spec(project_id=project.record.project_id)
    storage.create_jobs([spec])

    def full(*args):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(storage.index, "upsert_job", full)
    storage.append(spec.job_id, "state", route="service", data={"state": "running"})
    assert storage.index_stale is True
    monkeypatch.undo()
    assert [st.state for _, st in storage.jobs()] == [JobState.RUNNING]
    assert storage.index_stale is False
```

Append to `tests/invariants/test_invariants.py`:

```python
def test_deleting_the_search_index_loses_no_data(tmp_path, job_spec):
    from qchem_workbench.storage.folders import FolderStorage

    home = tmp_path / "home"
    store = FolderStorage(home / "index.sqlite3", home / "projects.json")
    project = store.create_project("P", tmp_path / "p", route="cli")
    pid = project.record.project_id
    store.create_jobs([job_spec(job_id="a", project_id=pid), job_spec(job_id="b", project_id=pid)])
    store.append("a", "state", route="service", data={"state": "submitted", "handle": "qcw-a"})
    store.append("b", "state", route="service", data={"state": "cancelled"})
    before = (store.projects(), store.jobs())
    store.close()
    for suffix in ("", "-wal", "-shm"):
        (home / f"index.sqlite3{suffix}").unlink(missing_ok=True)
    store = FolderStorage(home / "index.sqlite3", home / "projects.json")
    store.rebuild_index()
    assert (store.projects(), store.jobs()) == before
    store.close()
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_storage.py tests/invariants -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.storage.folders'`.

- [ ] **Step 3: Write** `src/qchem_workbench/storage/index.py`

```python
"""The search index: a SQLite cache of project, set and job records (spec section 4, Storage).

The project folders hold every record, so the index can be deleted and rebuilt at any time.
Each job row keeps its spec and folded status as JSON, which the storage layer returns as is.
"""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from ..jobs.model import JobSpec, JobState, JobStatus
from .records import JobSetRecord, ProjectRecord

SCHEMA_VERSION = "1"
_TABLES = ("meta", "projects", "sets", "jobs")
_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE projects (project_id TEXT PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL,
                       record_json TEXT NOT NULL);
CREATE TABLE sets (set_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, created_at TEXT NOT NULL,
                   record_json TEXT NOT NULL);
CREATE TABLE jobs (job_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, set_id TEXT,
                   target TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL,
                   position REAL NOT NULL, spec_json TEXT NOT NULL, status_json TEXT NOT NULL);
CREATE INDEX jobs_by_project ON jobs (project_id, created_at);
CREATE INDEX jobs_by_state ON jobs (state, target);
CREATE INDEX jobs_by_set ON jobs (set_id);
"""


class Index:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.recreated = False
        self._db: sqlite3.Connection | None = None
        try:
            self._db = self._connect()
            ok = self._schema_ok()
        except sqlite3.DatabaseError:
            # Not a SQLite database, for example a damaged file: replace it.
            self._discard()
            self._db = self._connect()
            ok = False
        if not ok:
            self.reset()
            self.recreated = True

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
        except BaseException:
            db.close()  # Windows cannot delete a file that a connection holds open
            raise
        return db

    def _discard(self) -> None:
        if self._db is not None:
            try:
                self._db.close()
            except sqlite3.Error:
                pass
            self._db = None
        for suffix in ("", "-wal", "-shm"):
            Path(f"{self.path}{suffix}").unlink(missing_ok=True)

    def _schema_ok(self) -> bool:
        try:
            row = self._db.execute(
                "SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        except sqlite3.OperationalError:
            return False
        return row is not None and row[0] == SCHEMA_VERSION

    def reset(self) -> None:
        with self.transaction():
            for table in _TABLES:
                self._db.execute(f"DROP TABLE IF EXISTS {table}")
            for statement in _SCHEMA.strip().split(";"):
                if statement.strip():
                    self._db.execute(statement)
            self._db.execute("INSERT INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
            self._db.execute("INSERT INTO meta VALUES ('clean', '1')")

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def set_clean(self, clean: bool) -> None:
        self._db.execute("UPDATE meta SET value = ? WHERE key = 'clean'", ("1" if clean else "0",))

    def is_clean(self) -> bool:
        row = self._db.execute("SELECT value FROM meta WHERE key = 'clean'").fetchone()
        return row is not None and row[0] == "1"

    def upsert_project(self, record: ProjectRecord, path: Path) -> None:
        self._db.execute("INSERT OR REPLACE INTO projects VALUES (?, ?, ?, ?)",
                         (record.project_id, record.name, str(path), record.model_dump_json()))

    def upsert_set(self, record: JobSetRecord) -> None:
        self._db.execute("INSERT OR REPLACE INTO sets VALUES (?, ?, ?, ?)",
                         (record.set_id, record.project_id, record.created_at.isoformat(),
                          record.model_dump_json()))

    def upsert_job(self, spec: JobSpec, status: JobStatus) -> None:
        self._db.execute("INSERT OR REPLACE INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (spec.job_id, spec.project_id, spec.set_id, spec.target,
                          status.state.value, spec.created_at.isoformat(), spec.position,
                          spec.model_dump_json(), status.model_dump_json()))

    def project_rows(self) -> list[tuple[ProjectRecord, Path]]:
        rows = self._db.execute("SELECT record_json, path FROM projects").fetchall()
        return [(ProjectRecord.model_validate_json(r), Path(p)) for r, p in rows]

    def job(self, job_id: str) -> tuple[JobSpec, JobStatus] | None:
        row = self._db.execute("SELECT spec_json, status_json FROM jobs WHERE job_id = ?",
                               (job_id,)).fetchone()
        if row is None:
            return None
        return JobSpec.model_validate_json(row[0]), JobStatus.model_validate_json(row[1])

    def jobs(self, project_id: str | None = None, set_id: str | None = None,
             states: Iterable[JobState] | None = None, target: str | None = None,
             limit: int | None = None, offset: int = 0) -> list[tuple[JobSpec, JobStatus]]:
        where, args = [], []
        for column, value in (("project_id", project_id), ("set_id", set_id),
                              ("target", target)):
            if value is not None:
                where.append(f"{column} = ?")
                args.append(value)
        if states is not None:
            states = [JobState(s).value for s in states]
            where.append(f"state IN ({', '.join('?' * len(states))})")
            args.extend(states)
        sql = "SELECT spec_json, status_json FROM jobs"
        if where:
            sql += " WHERE " + " AND ".join(where)
        # Submission order: creation time, then the order within one submission.
        sql += " ORDER BY created_at, position, job_id LIMIT ? OFFSET ?"
        args += [-1 if limit is None else limit, offset]
        return [(JobSpec.model_validate_json(s), JobStatus.model_validate_json(t))
                for s, t in self._db.execute(sql, args).fetchall()]

    def job_set(self, set_id: str) -> JobSetRecord | None:
        row = self._db.execute("SELECT record_json FROM sets WHERE set_id = ?",
                               (set_id,)).fetchone()
        return JobSetRecord.model_validate_json(row[0]) if row else None

    def set_count(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM sets").fetchone()[0]

    def sets(self, project_id: str) -> list[JobSetRecord]:
        rows = self._db.execute("SELECT record_json FROM sets WHERE project_id = ? "
                                "ORDER BY created_at, set_id", (project_id,)).fetchall()
        return [JobSetRecord.model_validate_json(r[0]) for r in rows]

    def close(self) -> None:
        self._db.close()
```

- [ ] **Step 4: Write** `src/qchem_workbench/storage/folders.py`

```python
"""FolderStorage: the one storage interface (spec section 4, Storage).

Every other part of the workbench reads and writes projects, job sets and jobs through this
class, so a shared or synchronised store can replace it later. The folders hold the data; the
index caches it for queries. projects.json, beside the index in the workbench's own data folder,
lists the registered project folders, so a lost index is rebuilt from that list.
"""

import json
import logging
import os
import sqlite3
import threading
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..core.ids import new_id
from ..jobs.model import EventRoute, JobEvent, JobSpec, JobStatus, Route
from ..jobs.statemachine import CorruptJobHistory, IllegalTransition, apply_event, fold
from .base import NotFound, ProjectExists, RebuildReport, StorageFull
from .eventlog import append_event, read_events
from .files import replace_text, write_new_text
from .index import Index
from .layout import (
    BUNDLE_DIR,
    EVENTS_FILE,
    JOB_FILE,
    JOBS_DIR,
    PROJECT_FILE,
    SETS_DIR,
    TMP_PREFIX,
    job_dir,
    set_file,
)
from .records import JobSetRecord, ProjectInfo, ProjectRecord

log = logging.getLogger("qchem_workbench.storage")


def utc_now() -> datetime:
    return datetime.now(UTC)


class FolderStorage:
    def __init__(self, index_path: Path, registry_path: Path, *,
                 clock: Callable[[], datetime] = utc_now):
        self._lock = threading.RLock()
        self._clock = clock
        self.registry_path = Path(registry_path)
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.index = Index(index_path)
        self.index_stale = self.index.recreated

    # The registry of project folders ------------------------------------------------------

    def _registry(self) -> list[dict[str, str]]:
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        return list(data["projects"])

    def _save_registry(self, entries: list[dict[str, str]]) -> None:
        replace_text(self.registry_path, json.dumps({"schema_version": 1, "projects": entries},
                                                    indent=2))

    def _register(self, record: ProjectRecord, path: Path) -> None:
        entries = [e for e in self._registry() if e["project_id"] != record.project_id]
        entries.append({"project_id": record.project_id, "path": str(path)})
        self._save_registry(entries)
        self._index_write(self.index.upsert_project, record, path)

    # Projects -------------------------------------------------------------------------------

    def create_project(self, name: str, path: Path, *, route: Route,
                       actor: str | None = None) -> ProjectInfo:
        with self._lock:
            path = Path(path).resolve()
            if path.exists() and any(path.iterdir()):
                raise ProjectExists(f"{path} already exists and is not empty; choose a new "
                                    "folder, or register an existing project folder")
            for info in self.projects():
                if info.record.name.lower() == name.lower():
                    raise ProjectExists(f"a project named {info.record.name!r} already exists "
                                        f"({info.record.project_id})")
            record = ProjectRecord(project_id=new_id(), name=name, created_at=self._clock(),
                                   route=route, actor=actor)
            path.mkdir(parents=True, exist_ok=True)
            (path / JOBS_DIR).mkdir()
            (path / SETS_DIR).mkdir()
            write_new_text(path / PROJECT_FILE, record.model_dump_json(indent=2))
            self._register(record, path)
            return ProjectInfo(record=record, path=path, available=True)

    def register_project(self, path: Path) -> ProjectInfo:
        """Register an existing project folder, for example one that was moved or copied in."""
        with self._lock:
            path = Path(path).resolve()
            try:
                record = ProjectRecord.model_validate_json(
                    (path / PROJECT_FILE).read_text(encoding="utf-8"))
            except FileNotFoundError:
                raise NotFound(f"{path} holds no {PROJECT_FILE}, so it is not a project "
                               "folder") from None
            self._register(record, path)
            self._index_project(record, path, [])
            return ProjectInfo(record=record, path=path, available=True)

    def projects(self) -> list[ProjectInfo]:
        with self._lock:
            records = {r.project_id: r for r, _ in self.index.project_rows()}
            out = []
            for entry in self._registry():
                path = Path(entry["path"])
                record = records.get(entry["project_id"])
                if record is None:
                    try:
                        record = ProjectRecord.model_validate_json(
                            (path / PROJECT_FILE).read_text(encoding="utf-8"))
                    except (OSError, ValidationError):
                        continue
                out.append(ProjectInfo(record=record, path=path,
                                       available=(path / PROJECT_FILE).is_file()))
            return sorted(out, key=lambda p: (p.record.created_at, p.record.project_id))

    def project(self, project_id: str) -> ProjectInfo:
        for info in self.projects():
            if info.record.project_id == project_id:
                return info
        raise NotFound(f"no project has the identifier {project_id}")

    def find_project(self, name_or_id: str) -> ProjectInfo:
        for info in self.projects():
            if name_or_id in (info.record.project_id, info.record.name) or (
                    info.record.name.lower() == name_or_id.lower()):
                return info
        raise NotFound(f"no project is named {name_or_id!r} or has that identifier")

    def project_path(self, project_id: str) -> Path:
        return self.project(project_id).path

    # Jobs and sets --------------------------------------------------------------------------

    def create_jobs(self, specs: Sequence[JobSpec],
                    job_set: JobSetRecord | None = None) -> list[JobStatus]:
        with self._lock:
            if not specs:
                return []
            project_ids = {s.project_id for s in specs}
            if len(project_ids) != 1:
                raise ValueError("the jobs of one submission belong to one project")
            root = self.project_path(project_ids.pop())
            statuses = []
            for spec in specs:
                final = job_dir(root, spec.job_id)
                tmp = final.with_name(TMP_PREFIX + spec.job_id)
                tmp.mkdir(parents=True)
                write_new_text(tmp / JOB_FILE, spec.model_dump_json(indent=2))
                created = JobEvent(seq=0, at=spec.created_at, kind="created", route=spec.route,
                                   actor=spec.actor)
                append_event(tmp / EVENTS_FILE, created)
                os.rename(tmp, final)
                status = fold(spec, [created])
                self._index_write(self.index.upsert_job, spec, status)
                statuses.append(status)
            if job_set is not None:
                write_new_text(set_file(root, job_set.set_id), job_set.model_dump_json(indent=2))
                self._index_write(self.index.upsert_set, job_set)
            return statuses

    def append(self, job_id: str, kind: str, *, route: EventRoute, actor: str | None = None,
               data: dict[str, Any] | None = None, at: datetime | None = None) -> JobStatus:
        """Record one event. The event is checked against the current status before anything is
        written, so an illegal transition leaves the job unchanged."""
        with self._lock:
            spec, current = self._load(job_id)
            event = JobEvent(seq=current.last_seq + 1, at=at or self._clock(), kind=kind,
                             route=route, actor=actor, data=data or {})
            new = apply_event(current, event)
            append_event(self.job_path(job_id) / EVENTS_FILE, event)
            self._index_write(self.index.upsert_job, spec, new)
            return new

    def spec(self, job_id: str) -> JobSpec:
        return self._load(job_id)[0]

    def status(self, job_id: str) -> JobStatus:
        return self._load(job_id)[1]

    def jobs(self, **filters) -> list[tuple[JobSpec, JobStatus]]:
        with self._lock:
            self._refresh()
            return self.index.jobs(**filters)

    def job_set(self, set_id: str) -> JobSetRecord:
        with self._lock:
            self._refresh()
            record = self.index.job_set(set_id)
            if record is None:
                raise NotFound(f"no job set has the identifier {set_id}")
            return record

    def sets(self, project_id: str) -> list[JobSetRecord]:
        with self._lock:
            self._refresh()
            return self.index.sets(project_id)

    def job_path(self, job_id: str) -> Path:
        with self._lock:
            row = None if self.index_stale else self.index.job(job_id)
            if row is not None:
                return job_dir(self.project_path(row[0].project_id), job_id)
            for info in self.projects():
                candidate = job_dir(info.path, job_id)
                if (candidate / JOB_FILE).is_file():
                    return candidate
            raise NotFound(f"no job has the identifier {job_id}")

    def bundle_dir(self, job_id: str) -> Path:
        return self.job_path(job_id) / BUNDLE_DIR

    # The index ------------------------------------------------------------------------------

    def _load(self, job_id: str) -> tuple[JobSpec, JobStatus]:
        with self._lock:
            if not self.index_stale:
                row = self.index.job(job_id)
                if row is not None:
                    return row
            folder = self.job_path(job_id)
            spec = JobSpec.model_validate_json((folder / JOB_FILE).read_text(encoding="utf-8"))
            return spec, fold(spec, read_events(folder / EVENTS_FILE))

    def _index_write(self, method, *args) -> None:
        """Write to the index. A failure leaves the folders correct, so it only marks the index
        stale; the next query rebuilds it."""
        try:
            method(*args)
        except sqlite3.Error as exc:
            self.index_stale = True
            log.warning("the search index could not be updated (%s); it will be rebuilt", exc)

    def _refresh(self) -> None:
        if self.index_stale:
            self.rebuild_index()

    def _index_project(self, record: ProjectRecord, path: Path, problems: list[str]) -> int:
        self.index.upsert_project(record, path)
        jobs = 0
        for folder in sorted((path / JOBS_DIR).iterdir()) if (path / JOBS_DIR).is_dir() else []:
            if not folder.is_dir() or folder.name.startswith(TMP_PREFIX):
                continue
            try:
                spec = JobSpec.model_validate_json(
                    (folder / JOB_FILE).read_text(encoding="utf-8"))
                status = fold(spec, read_events(folder / EVENTS_FILE))
            except (OSError, ValidationError, CorruptJobHistory, IllegalTransition,
                    KeyError) as exc:
                problems.append(f"{folder}: {exc}")
                continue
            self.index.upsert_job(spec, status)
            jobs += 1
        for path_ in sorted((path / SETS_DIR).glob("*.json")):
            try:
                self.index.upsert_set(
                    JobSetRecord.model_validate_json(path_.read_text(encoding="utf-8")))
            except (OSError, ValidationError) as exc:
                problems.append(f"{path_}: {exc}")
        return jobs

    def rebuild_index(self) -> RebuildReport:
        with self._lock:
            try:
                self.index.reset()
                problems: list[str] = []
                projects = jobs = 0
                with self.index.transaction():
                    for entry in self._registry():
                        path = Path(entry["path"])
                        try:
                            record = ProjectRecord.model_validate_json(
                                (path / PROJECT_FILE).read_text(encoding="utf-8"))
                        except FileNotFoundError:
                            problems.append(f"project folder {path} is missing (registered as "
                                            f"{entry['project_id']})")
                            continue
                        except (OSError, ValidationError) as exc:
                            problems.append(f"{path / PROJECT_FILE}: {exc}")
                            continue
                        projects += 1
                        jobs += self._index_project(record, path, problems)
                sets = self.index.set_count()
            except sqlite3.OperationalError as exc:
                self.index_stale = True
                raise StorageFull(f"the search index could not be rebuilt ({exc})") from exc
            self.index_stale = False
            for problem in problems:
                log.warning("index rebuild: %s", problem)
            return RebuildReport(projects=projects, jobs=jobs, sets=sets,
                                 problems=tuple(problems))

    def index_clean(self) -> bool:
        return not self.index_stale and self.index.is_clean()

    def mark_clean(self, clean: bool) -> None:
        self._index_write(self.index.set_clean, clean)

    def close(self) -> None:
        self.index.close()
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_storage.py tests/invariants -v`
Expected: all pass.

- [ ] **Step 6: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Project folders hold every record, and the SQLite index is rebuilt from them

Decided 2026-11-24 by Claude for the project lead (spec section 4, Storage).

- A project folder holds `project.json`, `sets/<set id>.json` and `jobs/<job id>/` with `job.json`, `events.jsonl` and the job bundle. `project.json`, set files and `job.json` are written once, atomically, and never changed. Everything that happens to a job is an event appended to `events.jsonl`, flushed and synced before the call returns, and the job's state is folded from those events. A crash mid-write leaves at most one torn last line, which readers ignore and the next append removes. A new job folder is written under a `.tmp-` name and renamed into place.
- The workbench's own data folder holds `projects.json`, the list of registered project folders, beside the SQLite index. The index caches each project, set and job (its spec and folded status as JSON) for queries. It is rebuilt when its file is missing or corrupt, when its schema version differs, when the previous service run did not stop cleanly, and after any failed index write; `rebuild_index()` reports folders and jobs it could not read and continues with the rest.
- A project folder that has moved is found again by registering its new path. Project names are unique regardless of letter case.
- Job folders use UUID4 names and are never reused, so later synchronisation between installations needs no renaming.
```

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/storage tests/unit/test_storage.py tests/invariants/test_invariants.py docs/decisions.md
git commit -m "Add the folder storage interface with a SQLite index that is rebuilt from the project folders"
```

---

### Task 8: Run windows and target settings

**Files:**
- Create: `src/qchem_workbench/jobs/windows.py`, `src/qchem_workbench/jobs/targets.py`, `tests/unit/test_windows.py`, `tests/unit/test_targets.py`
- Modify: `pyproject.toml` (dev group), `uv.lock`, `docs/decisions.md`

**Interfaces:**
- Produces:
  - `WindowError(ValueError)`, `RunWindow(text, days: frozenset[int], start: int, end: int)` (minutes after midnight; Monday is day 0), `parse_window(text) -> RunWindow`, `to_local(moment, tz) -> datetime`, `window_open(windows, moment, tz=None) -> bool`, `next_opening(windows, moment, tz=None) -> datetime | None`. `tz=None` means the computer's own local time.
  - `TargetConfig(name, kind="local-docker", max_concurrent=1, cpus_per_job=None, gpu_devices=None, run_windows=(), min_free_disk_mb=1024)` with `windows() -> tuple[RunWindow, ...]`; `DEFAULT_TARGETS`; `load_targets(path) -> dict[str, TargetConfig]`; `save_targets(path, targets)`.

- [ ] **Step 1: Check and record the licence of `tzdata`, then add it**

Read the licence from the repository: open `https://github.com/python/tzdata/blob/master/LICENSE` and confirm it is the Apache License 2.0, and confirm that the IANA time-zone data it packages is in the public domain (`https://github.com/python/tzdata/blob/master/licenses/LICENSE_APACHE` and the README's licence section). If either differs, stop and report it.

Add `"tzdata>=2026.6"` to the `dev` list under `[dependency-groups]` in `pyproject.toml`, then run `python -m uv lock` and `python -m uv sync --extra app`.

Append a row to the "Installed packages" table in `docs/decisions.md`:

```markdown
| tzdata (2026.6) | host development tools | Apache-2.0; the IANA time-zone data it packages is public domain | [LICENSE](https://github.com/python/tzdata/blob/master/LICENSE), read 2026-11-24 | Lets the time-zone tests run on Windows, which has no IANA database. Not shipped. |
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_windows.py`

```python
from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from qchem_workbench.jobs.windows import WindowError, next_opening, parse_window, window_open

MST = timezone(timedelta(hours=-7))


def at(day, hour, minute=0):
    """A time in November 2026 at UTC-7. 2026-11-23 is a Monday."""
    return datetime(2026, 11, day, hour, minute, tzinfo=MST)


NIGHT = (parse_window("mon-fri 20:00-07:00"),)


def test_a_window_within_one_day_is_open_from_its_start_until_just_before_its_end():
    w = (parse_window("daily 09:00-17:00"),)
    assert window_open(w, at(24, 9, 0), MST) is True
    assert window_open(w, at(24, 16, 59), MST) is True
    assert window_open(w, at(24, 17, 0), MST) is False
    assert window_open(w, at(24, 8, 59), MST) is False


def test_a_window_across_midnight_stays_open_until_its_end_the_next_morning():
    assert window_open(NIGHT, at(27, 23, 0), MST) is True  # Friday night
    assert window_open(NIGHT, at(28, 6, 59), MST) is True  # Saturday morning, from Friday
    assert window_open(NIGHT, at(28, 20, 0), MST) is False  # Saturday is not a start day
    assert window_open(NIGHT, at(23, 6, 0), MST) is False  # Monday morning; Sunday is not one


def test_no_run_windows_means_the_target_may_always_start_jobs():
    assert window_open((), at(24, 3), MST) is True


def test_the_next_opening_of_a_closed_window_is_its_next_start():
    assert next_opening(NIGHT, at(24, 7, 30), MST) == at(24, 20, 0)
    assert next_opening(NIGHT, at(28, 9, 0), MST) == at(30, 20, 0)  # Saturday to Monday
    assert next_opening(NIGHT, at(27, 23, 0), MST) is None  # open now


def test_daily_day_lists_and_day_ranges_parse_to_their_days():
    assert parse_window("daily 01:00-02:00").days == frozenset(range(7))
    assert parse_window("sat,sun 00:00-24:00").days == frozenset({5, 6})
    assert parse_window("mon-wed,fri 01:00-02:00").days == frozenset({0, 1, 2, 4})
    assert parse_window("fri-mon 01:00-02:00").days == frozenset({4, 5, 6, 0})


def test_window_text_that_cannot_be_parsed_names_the_expected_form():
    with pytest.raises(WindowError, match="mon-fri 20:00-07:00"):
        parse_window("weeknights after 8")


def test_a_window_that_opens_and_closes_at_the_same_time_is_rejected():
    with pytest.raises(WindowError, match="same time"):
        parse_window("daily 08:00-08:00")


def test_a_window_follows_local_wall_clock_time_across_the_start_of_daylight_saving_time():
    edmonton = ZoneInfo("America/Edmonton")
    w = (parse_window("daily 03:00-04:00"),)
    # On 2026-03-08 Edmonton clocks move from 02:00 MST to 03:00 MDT at 09:00 UTC.
    assert window_open(w, datetime(2026, 3, 8, 9, 30, tzinfo=UTC), edmonton) is True  # 03:30 MDT
    assert window_open(w, datetime(2026, 3, 7, 9, 30, tzinfo=UTC), edmonton) is False  # 02:30 MST
    assert window_open(w, datetime(2026, 3, 7, 10, 30, tzinfo=UTC), edmonton) is True  # 03:30 MST
```

`tests/unit/test_targets.py`:

```python
import pytest
from pydantic import ValidationError

from qchem_workbench.jobs.targets import TargetConfig, load_targets, save_targets


def test_a_missing_targets_file_gives_the_local_target_running_one_job_at_a_time(tmp_path):
    targets = load_targets(tmp_path / "targets.json")
    assert list(targets) == ["local"]
    assert targets["local"].max_concurrent == 1
    assert targets["local"].min_free_disk_mb == 1024
    assert targets["local"].run_windows == ()


def test_saved_targets_load_back_unchanged(tmp_path):
    targets = {"local": TargetConfig(name="local", max_concurrent=2, cpus_per_job=4,
                                     gpu_devices=("0",), run_windows=("mon-fri 20:00-07:00",))}
    save_targets(tmp_path / "targets.json", targets)
    assert load_targets(tmp_path / "targets.json") == targets


def test_a_target_with_a_run_window_that_cannot_be_read_is_rejected_with_that_window():
    with pytest.raises(ValidationError, match="weeknights"):
        TargetConfig(name="local", run_windows=("weeknights",))
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_windows.py tests/unit/test_targets.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.jobs.windows'`.

- [ ] **Step 4: Write** `src/qchem_workbench/jobs/windows.py`

```python
"""Run windows of a compute target (spec section 3, Scheduling).

A run window is a time of the week when the target may start jobs, in the computer's local
wall-clock time. "mon-fri 20:00-07:00" opens at 20:00 on each listed day and closes at 07:00 the
next morning; the listed days are the days a window opens. A window gates when a job starts, and
a running job is not stopped when its window closes.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta, tzinfo

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_FORM = ("'<days> HH:MM-HH:MM', for example 'mon-fri 20:00-07:00', 'daily 22:00-06:00' or "
         "'sat,sun 00:00-24:00'")
_PATTERN = re.compile(r"^\s*(?P<days>[a-z,\-]+)\s+(?P<start>\d{2}:\d{2})-(?P<end>\d{2}:\d{2})\s*$")


class WindowError(ValueError):
    """A run window cannot be read."""


@dataclass(frozen=True)
class RunWindow:
    text: str
    days: frozenset[int]  # the days the window opens; Monday is 0
    start: int  # minutes after midnight, 0 to 1439
    end: int  # minutes after midnight, 1 to 1440


def _minutes(text: str, *, allow_24: bool) -> int:
    hours, minutes = int(text[:2]), int(text[3:])
    if minutes > 59 or hours > 24 or (hours == 24 and (minutes or not allow_24)):
        raise WindowError(f"{text} is not a time of day")
    return hours * 60 + minutes


def _days(text: str) -> frozenset[int]:
    if text == "daily":
        return frozenset(range(7))
    days: set[int] = set()
    for part in text.split(","):
        first, _, last = part.partition("-")
        if first not in DAYS or (last and last not in DAYS):
            raise WindowError(f"{part!r} is not a day or a range of days such as mon-fri")
        a = DAYS.index(first)
        b = DAYS.index(last) if last else a
        days.update(range(a, b + 1) if a <= b else [*range(a, 7), *range(0, b + 1)])
    return frozenset(days)


def parse_window(text: str) -> RunWindow:
    match = _PATTERN.match(text.lower())
    if not match:
        raise WindowError(f"run window {text!r} is not of the form {_FORM}")
    start = _minutes(match["start"], allow_24=False)
    end = _minutes(match["end"], allow_24=True)
    if start == end:
        raise WindowError(f"run window {text!r} opens and closes at the same time")
    return RunWindow(text=text.strip(), days=_days(match["days"]), start=start, end=end)


def to_local(moment: datetime, tz: tzinfo | None) -> datetime:
    """moment in the given zone, or in the computer's local time when tz is None."""
    return moment.astimezone(tz) if tz is not None else moment.astimezone()


def window_open(windows: Sequence[RunWindow], moment: datetime, tz: tzinfo | None = None) -> bool:
    if not windows:
        return True
    local = to_local(moment, tz)
    minute = local.hour * 60 + local.minute
    day = local.weekday()
    for w in windows:
        if w.start < w.end:
            if day in w.days and w.start <= minute < w.end:
                return True
        elif (day in w.days and minute >= w.start) or ((day - 1) % 7 in w.days
                                                       and minute < w.end):
            return True
    return False


def next_opening(windows: Sequence[RunWindow], moment: datetime,
                 tz: tzinfo | None = None) -> datetime | None:
    """The next time after moment at which a window opens; None when a window is open now or
    no window is set."""
    if not windows or window_open(windows, moment, tz):
        return None
    local = to_local(moment, tz)
    candidates = []
    for offset in range(8):
        day = local.date() + timedelta(days=offset)
        for w in windows:
            if day.weekday() in w.days:
                naive = datetime.combine(day, time(w.start // 60, w.start % 60))
                aware = naive.replace(tzinfo=tz) if tz is not None else naive.astimezone()
                if aware > moment:
                    candidates.append(aware)
    return min(candidates) if candidates else None
```

- [ ] **Step 5: Write** `src/qchem_workbench/jobs/targets.py`

```python
"""Compute-target settings, saved in targets.json in the workbench's data folder."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..storage.files import replace_text
from .windows import RunWindow, parse_window


class TargetConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    kind: Literal["local-docker"] = "local-docker"
    max_concurrent: int = Field(default=1, ge=1, le=64)
    # None: the engine's CPU count divided by max_concurrent.
    cpus_per_job: int | None = Field(default=None, ge=1)
    # None: every GPU the executor finds.
    gpu_devices: tuple[str, ...] | None = None
    run_windows: tuple[str, ...] = ()
    min_free_disk_mb: int = Field(default=1024, ge=0)

    @field_validator("run_windows")
    @classmethod
    def _windows_parse(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for text in value:
            parse_window(text)
        return value

    def windows(self) -> tuple[RunWindow, ...]:
        return tuple(parse_window(text) for text in self.run_windows)


DEFAULT_TARGETS: dict[str, TargetConfig] = {"local": TargetConfig(name="local")}


def load_targets(path: Path) -> dict[str, TargetConfig]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return dict(DEFAULT_TARGETS)
    targets = {}
    for entry in data["targets"]:
        config = TargetConfig.model_validate(entry)
        targets[config.name] = config
    return targets


def save_targets(path: Path, targets: dict[str, TargetConfig]) -> None:
    document = {"schema_version": 1,
                "targets": [t.model_dump(mode="json") for t in targets.values()]}
    replace_text(Path(path), json.dumps(document, indent=2))
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_windows.py tests/unit/test_targets.py -v`
Expected: 11 passed.

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/jobs/windows.py src/qchem_workbench/jobs/targets.py tests/unit/test_windows.py tests/unit/test_targets.py pyproject.toml uv.lock docs/decisions.md
git commit -m "Add run windows in local wall-clock time and the compute-target settings file"
```

---

### Task 9: The scheduler

**Files:**
- Create: `src/qchem_workbench/jobs/scheduler.py`, `tests/unit/test_scheduler.py`
- Modify: `tests/invariants/test_invariants.py`, `docs/decisions.md`

**Interfaces:**
- Consumes: `TargetConfig`, `window_open`, `next_opening`, `to_local`.
- Produces:
  - `HoldCode` (`awaiting_approval`, `dependency`, `start_time`, `run_window`, `target_unavailable`, `disk_low`, `target_full`, `gpu_busy`), `DepState` (`pending`, `succeeded`, `failed`).
  - `Hold(code, message)`, `Candidate(job_id, target, priority, position, created_at, not_before=None, depends_on=(), approval="not_required", wants_gpu=False, disk_ok=True)`, `TargetView(config, available=True, unavailable_reason=None, running=0, gpus_in_use=frozenset(), gpu_devices=(), owns_delayed_start=False)`, `Start(job_id, target, gpu_device, begin_at)`, `Plan(starts, holds, dependency_failures)`.
  - `format_local(moment, tz=None) -> str` (`"2026-11-24 20:00 local time"`).
  - `plan(now, candidates, targets, dependencies, tz=None) -> Plan`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_scheduler.py`

```python
from datetime import UTC, datetime, timedelta, timezone

from qchem_workbench.jobs.scheduler import Candidate, Hold, Start, TargetView, plan
from qchem_workbench.jobs.targets import TargetConfig

NOW = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)  # Tuesday 12:00 at UTC-7
MST = timezone(timedelta(hours=-7))
LOCAL = TargetConfig(name="local")


def job(job_id, **fields):
    fields.setdefault("priority", 0)
    fields.setdefault("position", 0.0)
    return Candidate(job_id=job_id, target="local", created_at=NOW, **fields)


def view(**fields):
    return {"local": TargetView(config=fields.pop("config", LOCAL), **fields)}


def test_a_job_with_a_future_start_time_is_held_with_the_local_start_time():
    p = plan(NOW, [job("a", not_before=NOW + timedelta(hours=8))], view(), {}, tz=MST)
    assert p.starts == ()
    assert p.holds["a"] == (Hold("start_time", "scheduled to start at 2026-11-24 20:00 local "
                                               "time"),)


def test_a_job_starts_once_its_start_time_has_passed():
    p = plan(NOW, [job("a", not_before=NOW - timedelta(minutes=1))], view(), {}, tz=MST)
    assert p.starts == (Start("a", "local", None, None),)


def test_a_target_that_owns_delayed_starts_receives_the_job_early_with_its_begin_time():
    later = NOW + timedelta(hours=8)
    p = plan(NOW, [job("a", not_before=later)], view(owns_delayed_start=True), {}, tz=MST)
    assert p.starts == (Start("a", "local", None, later),)


def test_a_job_outside_the_run_window_is_held_until_the_window_opens():
    night = TargetConfig(name="local", run_windows=("mon-fri 20:00-07:00",))
    p = plan(NOW, [job("a")], view(config=night), {}, tz=MST)
    assert p.holds["a"] == (Hold("run_window", "outside the run windows of target local "
                                 "(mon-fri 20:00-07:00); the next window opens at 2026-11-24 "
                                 "20:00 local time"),)


def test_a_job_waits_until_every_dependency_has_succeeded():
    waiting = plan(NOW, [job("a", depends_on=("d1", "d2"))], view(),
                   {"d1": "succeeded", "d2": "pending"}, tz=MST)
    assert waiting.holds["a"] == (Hold("dependency", "waiting for 1 job(s) it depends on to "
                                                     "finish: d2"),)
    ready = plan(NOW, [job("a", depends_on=("d1", "d2"))], view(),
                 {"d1": "succeeded", "d2": "succeeded"}, tz=MST)
    assert [s.job_id for s in ready.starts] == ["a"]


def test_a_job_whose_dependency_failed_is_reported_with_that_dependency():
    p = plan(NOW, [job("a", depends_on=("d1", "d2"))], view(),
             {"d1": "succeeded", "d2": "failed"}, tz=MST)
    assert p.dependency_failures == {"a": "d2"}
    assert p.starts == () and "a" not in p.holds


def test_higher_priority_starts_first_then_queue_position():
    config = TargetConfig(name="local", max_concurrent=3)
    p = plan(NOW, [job("low", position=1.0), job("high", priority=5, position=9.0),
                   job("early", position=0.5)], view(config=config), {}, tz=MST)
    assert [s.job_id for s in p.starts] == ["high", "early", "low"]


def test_no_more_jobs_start_than_the_concurrency_limit_allows():
    config = TargetConfig(name="local", max_concurrent=2)
    p = plan(NOW, [job(x, position=float(i)) for i, x in enumerate("abc")],
             view(config=config, running=1), {}, tz=MST)
    assert [s.job_id for s in p.starts] == ["a"]
    full = (Hold("target_full", "target local runs at most 2 job(s) at once, and that many are "
                                "running or starting"),)
    assert p.holds["b"] == full and p.holds["c"] == full


def test_a_gpu_job_takes_a_free_gpu_and_waits_when_every_gpu_is_busy():
    config = TargetConfig(name="local", max_concurrent=4)
    targets = view(config=config, running=1, gpu_devices=("0", "1"),
                   gpus_in_use=frozenset({"0"}))
    p = plan(NOW, [job("g1", wants_gpu=True, position=1.0), job("g2", wants_gpu=True,
                                                                 position=2.0),
                   job("c", position=3.0)], targets, {}, tz=MST)
    assert [(s.job_id, s.gpu_device) for s in p.starts] == [("g1", "1"), ("c", None)]
    assert p.holds["g2"] == (Hold("gpu_busy", "every GPU of target local is in use (0, 1)"),)


def test_a_held_job_does_not_block_a_later_job_that_can_start():
    p = plan(NOW, [job("first", position=1.0, not_before=NOW + timedelta(hours=1)),
                   job("second", position=2.0)], view(), {}, tz=MST)
    assert [s.job_id for s in p.starts] == ["second"]


def test_a_job_awaiting_approval_is_held_with_that_reason():
    p = plan(NOW, [job("a", approval="pending")], view(), {}, tz=MST)
    assert p.holds["a"] == (Hold("awaiting_approval", "waiting for the researcher's approval "
                                                      "in the workbench window"),)


def test_an_unavailable_target_holds_its_jobs_with_the_reason():
    p = plan(NOW, [job("a")], view(available=False,
                                   unavailable_reason="Docker Desktop is not running"),
             {}, tz=MST)
    assert p.holds["a"] == (Hold("target_unavailable", "Docker Desktop is not running"),)


def test_a_job_whose_project_disk_is_nearly_full_is_held():
    p = plan(NOW, [job("a", disk_ok=False)], view(), {}, tz=MST)
    assert p.holds["a"] == (Hold("disk_low", "the disk that holds the project has less than "
                                             "1024 MB free"),)


def test_a_job_for_a_target_that_is_not_configured_is_held():
    p = plan(NOW, [Candidate(job_id="a", target="cluster", priority=0, position=0.0,
                             created_at=NOW)], view(), {}, tz=MST)
    assert p.holds["a"] == (Hold("target_unavailable", "no compute target named 'cluster' is "
                                                       "configured"),)
```

Append to `tests/invariants/test_invariants.py`:

```python
def test_a_target_never_runs_more_jobs_at_once_than_its_concurrency_limit():
    from datetime import UTC, datetime

    from qchem_workbench.jobs.scheduler import Candidate, TargetView, plan
    from qchem_workbench.jobs.targets import TargetConfig

    now = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
    for limit in range(1, 5):
        for running in range(0, limit + 1):
            for queued in range(0, 7):
                candidates = [Candidate(job_id=f"j{i}", target="local", priority=i % 3,
                                        position=float(i), created_at=now)
                              for i in range(queued)]
                targets = {"local": TargetView(config=TargetConfig(name="local",
                                                                   max_concurrent=limit),
                                               running=running)}
                starts = plan(now, candidates, targets, {}).starts
                assert running + len(starts) <= limit, (limit, running, queued)


def test_a_scheduled_job_never_starts_early_outside_its_window_or_before_its_dependencies():
    from datetime import UTC, datetime, timedelta, timezone

    from qchem_workbench.jobs.scheduler import Candidate, TargetView, plan
    from qchem_workbench.jobs.targets import TargetConfig

    mst = timezone(timedelta(hours=-7))
    night = TargetConfig(name="local", max_concurrent=8, run_windows=("daily 20:00-07:00",))
    targets = {"local": TargetView(config=night)}
    start = datetime(2026, 11, 24, 0, 0, tzinfo=UTC)
    deadline = start + timedelta(hours=1, minutes=30)  # 2026-11-24 01:30 UTC
    for step in range(0, 48 * 4):
        now = start + timedelta(minutes=15 * step)
        local_hour = now.astimezone(mst).hour
        candidates = [
            Candidate(job_id="timed", target="local", priority=0, position=0.0,
                      created_at=start, not_before=deadline),
            Candidate(job_id="dependent", target="local", priority=0, position=1.0,
                      created_at=start, depends_on=("dep",)),
        ]
        deps = {"dep": "succeeded" if step >= 100 else "pending"}
        started = {s.job_id for s in plan(now, candidates, targets, deps, tz=mst).starts}
        in_window = local_hour >= 20 or local_hour < 7
        if "timed" in started:
            assert now >= deadline and in_window, now
        if "dependent" in started:
            assert step >= 100 and in_window, now
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_scheduler.py tests/invariants -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.jobs.scheduler'`.

- [ ] **Step 3: Write** `src/qchem_workbench/jobs/scheduler.py`

```python
"""Which queued jobs may start now (spec section 3, Scheduling).

plan() is a pure function of the clock, the queued jobs, the targets and the state of each
dependency, so every rule is tested with literal inputs. Each target's queue is ordered by
priority (higher first), then queue position, then creation time. A job held for its own reason
(its start time, a dependency, an approval) does not block a later job that can start.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from typing import Literal

from .targets import TargetConfig
from .windows import next_opening, to_local, window_open

HoldCode = Literal["awaiting_approval", "dependency", "start_time", "run_window",
                   "target_unavailable", "disk_low", "target_full", "gpu_busy"]
DepState = Literal["pending", "succeeded", "failed"]


@dataclass(frozen=True)
class Hold:
    code: HoldCode
    message: str


@dataclass(frozen=True)
class Candidate:
    job_id: str
    target: str
    priority: int
    position: float
    created_at: datetime
    not_before: datetime | None = None
    depends_on: tuple[str, ...] = ()
    approval: str = "not_required"
    wants_gpu: bool = False
    disk_ok: bool = True


@dataclass(frozen=True)
class TargetView:
    config: TargetConfig
    available: bool = True
    unavailable_reason: str | None = None
    running: int = 0  # jobs submitted or running on the target
    gpus_in_use: frozenset[str] = field(default_factory=frozenset)
    gpu_devices: tuple[str, ...] = ()
    owns_delayed_start: bool = False


@dataclass(frozen=True)
class Start:
    job_id: str
    target: str
    gpu_device: str | None
    begin_at: datetime | None  # set only for a target that owns delayed starts


@dataclass(frozen=True)
class Plan:
    starts: tuple[Start, ...]
    holds: Mapping[str, tuple[Hold, ...]]
    dependency_failures: Mapping[str, str]  # job id -> the dependency that failed


def format_local(moment: datetime, tz: tzinfo | None = None) -> str:
    return to_local(moment, tz).strftime("%Y-%m-%d %H:%M") + " local time"


def _own_holds(c: Candidate, view: TargetView, now: datetime, is_open: bool,
               dependencies: Mapping[str, DepState], tz: tzinfo | None
               ) -> tuple[list[Hold], datetime | None]:
    config = view.config
    holds: list[Hold] = []
    if c.approval == "pending":
        holds.append(Hold("awaiting_approval",
                          "waiting for the researcher's approval in the workbench window"))
    pending = [d for d in c.depends_on if dependencies.get(d) != "succeeded"]
    if pending:
        holds.append(Hold("dependency", f"waiting for {len(pending)} job(s) it depends on to "
                                        f"finish: {', '.join(pending)}"))
    begin_at = None
    if c.not_before is not None and now < c.not_before:
        if view.owns_delayed_start:
            begin_at = c.not_before
        else:
            holds.append(Hold("start_time",
                              f"scheduled to start at {format_local(c.not_before, tz)}"))
    if not is_open:
        opening = next_opening(config.windows(), now, tz)
        when = f"; the next window opens at {format_local(opening, tz)}" if opening else ""
        holds.append(Hold("run_window", f"outside the run windows of target {config.name} "
                                        f"({', '.join(config.run_windows)}){when}"))
    if not view.available:
        holds.append(Hold("target_unavailable",
                          view.unavailable_reason or f"target {config.name} cannot be reached"))
    if not c.disk_ok:
        holds.append(Hold("disk_low", "the disk that holds the project has less than "
                                      f"{config.min_free_disk_mb} MB free"))
    return holds, begin_at


def plan(now: datetime, candidates: Sequence[Candidate], targets: Mapping[str, TargetView],
         dependencies: Mapping[str, DepState], tz: tzinfo | None = None) -> Plan:
    starts: list[Start] = []
    holds: dict[str, tuple[Hold, ...]] = {}
    failed: dict[str, str] = {}
    by_target: dict[str, list[Candidate]] = {}
    for c in candidates:
        bad = next((d for d in c.depends_on if dependencies.get(d) == "failed"), None)
        if bad is not None:
            failed[c.job_id] = bad
        else:
            by_target.setdefault(c.target, []).append(c)
    for name, queue in by_target.items():
        queue.sort(key=lambda c: (-c.priority, c.position, c.created_at, c.job_id))
        view = targets.get(name)
        if view is None:
            for c in queue:
                holds[c.job_id] = (Hold("target_unavailable",
                                        f"no compute target named {name!r} is configured"),)
            continue
        config = view.config
        is_open = window_open(config.windows(), now, tz)
        free = config.max_concurrent - view.running
        free_gpus = [d for d in view.gpu_devices if d not in view.gpus_in_use]
        for c in queue:
            own, begin_at = _own_holds(c, view, now, is_open, dependencies, tz)
            if own:
                holds[c.job_id] = tuple(own)
                continue
            if free <= 0:
                holds[c.job_id] = (Hold("target_full", f"target {name} runs at most "
                                                       f"{config.max_concurrent} job(s) at once, "
                                                       "and that many are running or starting"),)
                continue
            gpu = None
            if c.wants_gpu and view.gpu_devices:
                if not free_gpus:
                    holds[c.job_id] = (Hold("gpu_busy", f"every GPU of target {name} is in use "
                                                        f"({', '.join(view.gpu_devices)})"),)
                    continue
                gpu = free_gpus.pop(0)
            starts.append(Start(job_id=c.job_id, target=name, gpu_device=gpu, begin_at=begin_at))
            free -= 1
    return Plan(starts=tuple(starts), holds=holds, dependency_failures=failed)
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_scheduler.py tests/invariants -v`
Expected: all pass.

- [ ] **Step 5: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Scheduling rules

Decided 2026-11-24 by Claude for the project lead (spec section 3, Scheduling). `jobs/scheduler.py` applies them, and `tests/unit/test_scheduler.py` tests each one.

- Each target's queue is ordered by priority (higher first), then queue position, then creation time. A job held for its own reason (its start time, a run window, a dependency, an approval, a nearly full disk, an unreachable target) does not block a later job that can start.
- A target never runs more jobs at once than its `max_concurrent` setting, which is 1 for the local target by default, because one DFT job uses every core well.
- A job that wants the GPU takes a free GPU of its target and waits while every GPU is busy. It is never moved to the CPU because the GPU is busy, so a batch's results come from one numerical path.
- Run windows gate when a job starts, in the computer's local wall-clock time. A running job is not stopped when its window closes, because version 1 has no checkpoints and stopping a job discards its work.
- A job waits until each job it depends on has finished with a completed calculation. When one fails, finishes with a failed calculation or is cancelled, the job moves to FAILED with the reason `dependency_failed` and that dependency's ID, and its own dependents fail in turn. A dependency on a job set becomes a dependency on every job in the set.
- A target that owns delayed starts (Plan 3's Slurm executor, through `sbatch --begin`) receives a job as soon as its other conditions hold, with the start time as `begin_at`; the local target does not own them, so the scheduler starts a local job at its start time.
```

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/jobs/scheduler.py tests/unit/test_scheduler.py tests/invariants/test_invariants.py docs/decisions.md
git commit -m "Add the scheduler: priorities, positions, concurrency limits, GPU slots, start times, run windows, dependencies and approvals"
```

---

### Task 10: The job manager

**Files:**
- Create: `src/qchem_workbench/jobs/manager.py`, `tests/unit/test_manager_edits.py`, `tests/unit/test_manager_tick.py`
- Modify: `tests/conftest.py` (test doubles and the `manager_env` fixture), `docs/decisions.md`

**Interfaces:**
- Consumes: `FolderStorage` (Task 7), the job model (Task 5), `plan` (Task 9), `TargetConfig` (Task 8), the executor protocol (Task 4), `calculation_wants_gpu`, `read_result`.
- Produces (Plan 2b relies on every name here):
  - `InvalidOperation(ValueError)`.
  - `NewJob(name: str, molecule: Molecule)`.
  - `SubmissionRequest(project_id, calculation, molecules, route, target="local", actor=None, set_name=None, not_before=None, priority=0, after=(), approval_reasons=(), rerun_of=None)`.
  - `JobView(spec, status, holds, confirmed_current, last_confirmed_at)`.
  - `Notice(kind, title, message, project_id, job_ids, set_id=None)`, with `kind` one of `job_finished`, `job_failed`, `job_cancelled`, `set_ended`, `approval_needed`. Jobs in a set produce one `set_ended` notice when the last member ends, not one notice each.
  - `JobManager(storage, executors, targets, *, clock=utc_now, tz=None, free_bytes=<shutil.disk_usage>, tick_seconds=5.0)` with:
    - `submit(request) -> list[JobView]`;
    - `cancel(job_id, *, route, actor=None) -> JobView`, `cancel_set(set_id, *, route, actor=None) -> list[JobView]`;
    - `set_priority(job_id, priority, *, route, actor=None)`, `move(job_id, *, before=None, after=None, to=None, route, actor=None)` (`to` is `"top"` or `"bottom"`), `reschedule(job_id, not_before, *, route, actor=None)`, `reschedule_set(set_id, not_before, *, route, actor=None)`, `approve(job_id, *, route, actor=None)`, `reject(job_id, *, route, actor=None)`, each returning `JobView` (or a list for sets);
    - `view(job_id) -> JobView`, `views(**filters) -> list[JobView]` (filters as `FolderStorage.jobs`);
    - `tick()`, `reconcile_at_startup()`, `active() -> bool`, `set_target(config)`;
    - attributes `reconciled: bool`, `started_at: datetime`, `storage_problem: str | None`, `job_listeners: list[Callable[[JobView], None]]`, `notice_listeners: list[Callable[[Notice], None]]`, and `unavailable_targets() -> dict[str, str]`.
  - In `tests/conftest.py`: `MST`, `FakeClock`, `FakeExecutor`, `ManagerEnv` and the `manager_env` fixture.

- [ ] **Step 1: Add the test doubles to `tests/conftest.py`**

Replace the import block at the top of `tests/conftest.py` with:

```python
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import (
    Orbitals,
    Provenance,
    ResidualGradient,
    Result,
    Thermochemistry,
    Vibrations,
    write_result,
)
from qchem_workbench.executors.base import (
    Capacity,
    EngineUnavailable,
    ExecutionState,
    Submission,
    SubmissionFailed,
)
from qchem_workbench.jobs.model import JobSpec
```

Append to the end of `tests/conftest.py`:

```python
# Job-manager test doubles -------------------------------------------------------------------

MST = timezone(timedelta(hours=-7))  # the computer's local time in manager tests


class FakeClock:
    def __init__(self, start: datetime = FIXED_TIME):
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta) -> None:
        self.now = self.now + timedelta(**delta)


class FakeExecutor:
    """An executor that keeps its containers in a dictionary."""

    name = "local"
    owns_delayed_start = False
    min_poll_seconds = 0.0

    def __init__(self, cpus: int = 8, gpu_devices: tuple[str, ...] = ()):
        self.cpus, self.gpu_devices = cpus, tuple(gpu_devices)
        self.containers: dict[str, ExecutionState] = {}
        self.bundles: dict[str, Path] = {}
        self.submitted: list[tuple[str, Any]] = []
        self.cancelled: list[str] = []
        self.refuse: set[str] = set()
        self.reachable = True
        self.last_error: str | None = None
        self.digest = "sha256:" + "f" * 64

    def _check(self) -> None:
        if not self.reachable:
            raise EngineUnavailable("Docker Desktop is not running")

    def image_reference(self) -> EngineImage:
        self._check()
        return EngineImage(reference="qcw-engine:test", digest=self.digest)

    def capacity(self) -> Capacity:
        self._check()
        return Capacity(cpus=self.cpus, gpu_devices=self.gpu_devices)

    def stage_in(self, bundle_dir) -> None:
        return None

    def submit(self, bundle_dir, allocation=None, begin_at=None) -> Submission:
        self._check()
        bundle = JobBundle.read(Path(bundle_dir))
        if bundle.job_id in self.refuse:
            raise SubmissionFailed("docker run failed: OCI runtime create failed")
        handle = f"qcw-{bundle.job_id}"
        self.containers[handle] = ExecutionState.RUNNING
        self.bundles[bundle.job_id] = Path(bundle_dir)
        self.submitted.append((bundle.job_id, allocation))
        return Submission(job_id=bundle.job_id, handle=handle)

    def status(self, submission) -> ExecutionState:
        if not self.reachable:
            self.last_error = "docker inspect failed: Cannot connect to the Docker daemon"
            return ExecutionState.UNKNOWN
        self.last_error = None
        return self.containers.get(submission.handle, ExecutionState.GONE)

    def find_submission(self, job_id):
        self._check()
        handle = f"qcw-{job_id}"
        return Submission(job_id=job_id, handle=handle) if handle in self.containers else None

    def cancel(self, submission) -> None:
        self._check()
        self.containers.pop(submission.handle, None)
        self.cancelled.append(submission.job_id)

    def stage_out(self, submission, bundle_dir) -> None:
        self.containers.pop(submission.handle, None)

    def run_to_completion(self, bundle_dir, poll_seconds=2.0):
        raise NotImplementedError("the job manager never calls run_to_completion")

    def finish(self, job_id, result=None, state=ExecutionState.COMPLETED) -> None:
        """Stop the job's container in `state`, first writing `result` with this job's ID."""
        if result is not None:
            out = self.bundles[job_id] / OUTPUT_DIR
            out.mkdir(exist_ok=True)
            write_result(out / RESULT_FILE, result.model_copy(update={"job_id": job_id}))
        self.containers[f"qcw-{job_id}"] = state

    def vanish(self, job_id) -> None:
        self.containers.pop(f"qcw-{job_id}", None)


@dataclass
class ManagerEnv:
    storage: Any
    executor: FakeExecutor
    clock: FakeClock
    project_id: str
    water: Molecule
    free_bytes: int = 10 * 2**30

    def manager(self, **target_settings):
        from qchem_workbench.jobs.manager import JobManager
        from qchem_workbench.jobs.targets import TargetConfig

        targets = {"local": TargetConfig(name="local", **target_settings)}
        return JobManager(self.storage, {"local": self.executor}, targets, clock=self.clock,
                          tz=MST, free_bytes=lambda path: self.free_bytes, tick_seconds=5.0)

    def request(self, n: int = 1, **fields):
        from qchem_workbench.jobs.manager import NewJob, SubmissionRequest

        calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp",
                                          device="cpu"))
        fields.setdefault("route", "cli")
        molecules = tuple(NewJob(name=f"water-{i + 1}", molecule=self.water) for i in range(n))
        return SubmissionRequest(project_id=self.project_id, calculation=calc,
                                 molecules=molecules, **fields)

    def tick(self, manager, seconds: float = 5) -> None:
        self.clock.advance(seconds=seconds)
        manager.tick()


@pytest.fixture
def manager_env(tmp_path, water):
    """Fresh storage with one project "Test", a FakeExecutor and a FakeClock at FIXED_TIME
    (2026-11-23 05:00 at UTC-7)."""
    from qchem_workbench.storage.folders import FolderStorage

    clock = FakeClock()
    storage = FolderStorage(tmp_path / "home" / "index.sqlite3",
                            tmp_path / "home" / "projects.json", clock=clock)
    project = storage.create_project("Test", tmp_path / "project", route="cli")
    yield ManagerEnv(storage=storage, executor=FakeExecutor(), clock=clock,
                     project_id=project.record.project_id, water=water)
    storage.close()
```

- [ ] **Step 2: Write the failing tests for submissions and edits** `tests/unit/test_manager_edits.py`

```python
import dataclasses
from datetime import timedelta

import pytest

from qchem_workbench.jobs.manager import InvalidOperation
from qchem_workbench.jobs.model import JobState
from qchem_workbench.storage.eventlog import read_events


def _events(env, job_id):
    return read_events(env.storage.job_path(job_id) / "events.jsonl")


def test_submitting_two_molecules_creates_a_named_set_of_two_queued_jobs(manager_env):
    views = manager_env.manager().submit(manager_env.request(2, actor="agent-1", set_name="pair"))
    assert [v.status.state for v in views] == [JobState.QUEUED, JobState.QUEUED]
    set_id = views[0].spec.set_id
    assert set_id is not None and views[1].spec.set_id == set_id
    assert manager_env.storage.job_set(set_id).name == "pair"
    assert [(v.spec.route, v.spec.actor) for v in views] == [("cli", "agent-1")] * 2


def test_submitting_one_molecule_without_a_set_name_creates_no_set(manager_env):
    [view] = manager_env.manager().submit(manager_env.request(1))
    assert view.spec.set_id is None


def test_a_dependency_on_a_set_becomes_a_dependency_on_each_of_its_jobs(manager_env):
    manager = manager_env.manager()
    first = manager.submit(manager_env.request(2))
    [second] = manager.submit(manager_env.request(1, after=(first[0].spec.set_id,)))
    assert second.spec.depends_on == (first[0].spec.job_id, first[1].spec.job_id)


def test_a_dependency_on_a_job_in_another_project_is_rejected(manager_env, tmp_path):
    manager = manager_env.manager()
    [other_job] = manager.submit(manager_env.request(1))
    other = manager_env.storage.create_project("Other", tmp_path / "other", route="cli")
    request = dataclasses.replace(manager_env.request(1, after=(other_job.spec.job_id,)),
                                  project_id=other.record.project_id)
    with pytest.raises(InvalidOperation, match="another project"):
        manager.submit(request)


def test_an_unknown_dependency_is_rejected(manager_env):
    with pytest.raises(InvalidOperation, match="neither a job nor a job set"):
        manager_env.manager().submit(manager_env.request(1, after=("nope",)))


def test_cancelling_a_queued_job_cancels_it_at_once_and_records_the_route_and_actor(
    manager_env,
):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    after = manager.cancel(view.spec.job_id, route="interface", actor="Ada")
    assert after.status.state == JobState.CANCELLED
    assert [(e.kind, e.route, e.actor) for e in _events(manager_env, view.spec.job_id)] == [
        ("created", "cli", None), ("cancel_requested", "interface", "Ada"),
        ("state", "service", None)]
    assert manager_env.executor.cancelled == []


def test_cancelling_a_running_job_removes_its_container_then_records_cancelled(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    job_id = view.spec.job_id
    assert manager.view(job_id).status.state == JobState.SUBMITTED
    assert manager.cancel(job_id, route="cli").status.state == JobState.CANCELLED
    assert manager_env.executor.cancelled == [job_id]


def test_a_cancel_the_target_cannot_carry_out_is_kept_and_retried_by_the_next_tick(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    job_id = view.spec.job_id
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    after = manager.cancel(job_id, route="cli")
    assert after.status.state == JobState.SUBMITTED and after.status.cancel_requested is True
    manager_env.executor.reachable = True
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.CANCELLED
    assert manager_env.executor.cancelled == [job_id]


def test_cancelling_a_finished_job_raises_and_changes_nothing(manager_env, completed_result):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    manager_env.executor.finish(view.spec.job_id, completed_result)
    manager_env.tick(manager)
    with pytest.raises(InvalidOperation, match="already ended"):
        manager.cancel(view.spec.job_id, route="cli")
    assert manager.view(view.spec.job_id).status.state == JobState.FINISHED


def test_moving_a_job_to_the_top_gives_it_the_highest_priority_and_the_first_position(
    manager_env,
):
    manager = manager_env.manager()
    _, b, c = manager.submit(manager_env.request(3))
    manager.set_priority(b.spec.job_id, 2, route="cli")
    moved = manager.move(c.spec.job_id, to="top", route="cli")
    assert moved.status.priority == 2
    assert moved.status.position < manager.view(b.spec.job_id).status.position


def test_moving_a_job_before_another_places_it_directly_ahead(manager_env):
    manager = manager_env.manager()
    _, b, c = manager.submit(manager_env.request(3))
    manager.move(c.spec.job_id, before=b.spec.job_id, route="cli")
    order = sorted(manager.views(states=[JobState.QUEUED]),
                   key=lambda v: (-v.status.priority, v.status.position))
    assert [v.spec.name for v in order] == ["water-1", "water-3", "water-2"]


def test_rescheduling_changes_the_start_time_of_a_queued_job(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    later = manager_env.clock.now + timedelta(hours=10)
    assert manager.reschedule(view.spec.job_id, later, route="cli").status.not_before == later


def test_rejecting_a_job_that_awaits_approval_cancels_it(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    after = manager.reject(view.spec.job_id, route="interface", actor="Ada")
    assert after.status.state == JobState.CANCELLED and after.status.approval == "rejected"


def test_approving_a_job_lets_the_next_tick_start_it(manager_env):
    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1, approval_reasons=("over the limit",)))
    manager_env.tick(manager)
    assert [h.code for h in manager.view(view.spec.job_id).holds] == ["awaiting_approval"]
    manager.approve(view.spec.job_id, route="interface")
    manager_env.tick(manager)
    assert manager.view(view.spec.job_id).status.state == JobState.SUBMITTED


def test_a_submission_that_needs_approval_sends_one_approval_notice(manager_env):
    manager = manager_env.manager()
    notices = []
    manager.notice_listeners.append(notices.append)
    manager.submit(manager_env.request(3, approval_reasons=("3 jobs is above the limit of 2",)))
    assert [n.kind for n in notices] == ["approval_needed"]
    assert notices[0].message == ("3 job(s) submitted from the command line in project Test "
                                  "wait for your approval: 3 jobs is above the limit of 2.")
```

- [ ] **Step 3: Write the failing tests for the scheduler pass and recovery** `tests/unit/test_manager_tick.py`

```python
from datetime import timedelta

from qchem_workbench.core.bundle import JobBundle
from qchem_workbench.core.result import Failure
from qchem_workbench.executors.base import Allocation, ExecutionState
from qchem_workbench.jobs.model import JobState


def _one(env, manager, **fields):
    [view] = manager.submit(env.request(1, **fields))
    return view.spec.job_id


def test_a_tick_starts_a_queued_job_with_every_cpu_of_the_target_and_writes_its_bundle(
    manager_env,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager, actor="agent-1")
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.SUBMITTED and status.handle == f"qcw-{job_id}"
    assert manager_env.executor.submitted == [(job_id, Allocation(cpus=8, gpu_device=None))]
    bundle = JobBundle.read(manager_env.storage.bundle_dir(job_id))
    assert bundle.image.digest == "sha256:" + "f" * 64
    assert (bundle.route, bundle.actor) == ("cli", "agent-1")


def test_a_finished_container_with_a_completed_result_finishes_the_job_with_that_outcome(
    manager_env, completed_result,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.RUNNING
    manager_env.executor.finish(job_id, completed_result)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert (status.state, status.outcome, status.result_id) == (
        JobState.FINISHED, "completed", completed_result.result_id)


def test_a_runner_that_finished_with_a_failed_result_is_finished_with_outcome_failed(
    manager_env, completed_result,
):
    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged",
                           message="SCF did not converge in 100 cycles.")})
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, failed)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert (status.state, status.outcome, status.succeeded) == (JobState.FINISHED, "failed",
                                                                False)


def test_a_container_that_stopped_without_a_result_fails_the_job_as_engine_crashed(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.FAILED and status.failure.reason == "engine_crashed"
    assert status.failure.message.endswith("container.log.")


def test_a_vanished_container_with_a_result_finishes_the_job_from_that_result(
    manager_env, completed_result,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, completed_result)
    manager_env.executor.vanish(job_id)
    manager_env.tick(manager)
    assert manager.view(job_id).status.outcome == "completed"


def test_a_vanished_container_without_a_result_fails_the_job_as_container_vanished(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.vanish(job_id)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.FAILED and status.failure.reason == "container_vanished"


def test_an_unreachable_engine_leaves_a_running_job_running_and_unconfirmed(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager.reconcile_at_startup()
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    for _ in range(20):
        manager_env.tick(manager)
    view = manager.view(job_id)
    assert view.status.state == JobState.RUNNING and view.confirmed_current is False
    assert manager.unavailable_targets() == {"local": "Docker Desktop is not running"}
    manager_env.executor.reachable = True
    manager_env.tick(manager)
    assert manager.view(job_id).confirmed_current is True


def test_a_job_whose_dependency_failed_is_failed_naming_that_dependency(manager_env):
    manager = manager_env.manager()
    first = _one(manager_env, manager)
    second = _one(manager_env, manager, after=(first,))
    manager_env.tick(manager)
    manager_env.executor.finish(first, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    status = manager.view(second).status
    assert status.state == JobState.FAILED
    assert status.failure.reason == "dependency_failed"
    assert status.failure.dependency_id == first
    assert status.failure.message == (f"Job water-1 ({first}), which this job depends on, failed "
                                      "(engine_crashed), so this job did not start.")


def test_a_refused_submission_fails_the_job_with_the_reason(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.executor.refuse.add(job_id)
    manager_env.tick(manager)
    status = manager.view(job_id).status
    assert status.state == JobState.FAILED and status.failure.reason == "submission_failed"
    assert status.failure.message == ("The engine could not be started: docker run failed: OCI "
                                      "runtime create failed")


def test_a_job_with_a_start_time_starts_only_once_that_time_has_passed(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager, not_before=manager_env.clock.now + timedelta(hours=1))
    manager_env.tick(manager)
    assert [h.code for h in manager.view(job_id).holds] == ["start_time"]
    manager_env.tick(manager, seconds=3600)
    status = manager.view(job_id).status
    assert status.state == JobState.SUBMITTED and status.late_start is None


def test_a_job_that_starts_after_the_service_was_down_records_why_it_started_late(manager_env):
    due = manager_env.clock.now + timedelta(hours=1)  # 06:00 at UTC-7
    job_id = _one(manager_env, manager_env.manager(), not_before=due)
    manager_env.clock.advance(hours=3)
    restarted = manager_env.manager()  # started at 08:00
    restarted.reconcile_at_startup()
    manager_env.tick(restarted)
    late = restarted.view(job_id).status.late_start
    assert late.scheduled_for == due
    assert late.reason == ("The workbench service was not running at the scheduled time "
                           "(2026-11-23 06:00 local time); it started at 2026-11-23 08:00 local "
                           "time.")


def test_a_job_that_starts_after_a_gap_in_scheduler_passes_records_that_the_computer_slept(
    manager_env,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager, not_before=manager_env.clock.now + timedelta(hours=1))
    manager_env.tick(manager)  # 05:00
    manager_env.tick(manager, seconds=3 * 3600)  # 08:00, after no pass for three hours
    assert manager.view(job_id).status.late_start.reason == (
        "The computer was asleep, or the workbench service was paused, from 2026-11-23 05:00 "
        "local time to 2026-11-23 08:00 local time, which covers the scheduled time "
        "(2026-11-23 06:00 local time).")


def test_startup_reconciliation_adopts_a_container_started_before_a_crash(manager_env):
    job_id = _one(manager_env, manager_env.manager())
    # A crash between docker run and recording the submission leaves only this event.
    manager_env.storage.append(job_id, "submit_started", route="service")
    manager_env.executor.containers[f"qcw-{job_id}"] = ExecutionState.RUNNING
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    status = restarted.view(job_id).status
    assert status.state == JobState.RUNNING and status.handle == f"qcw-{job_id}"
    assert manager_env.executor.submitted == []


def test_a_running_job_is_not_current_until_startup_reconciliation_has_polled_it(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    running_at = manager.view(job_id).status.updated_at
    restarted = manager_env.manager()
    view = restarted.view(job_id)
    assert view.confirmed_current is False and view.last_confirmed_at == running_at
    restarted.reconcile_at_startup()
    assert restarted.view(job_id).confirmed_current is True


def test_a_cancel_requested_before_a_restart_is_carried_out_after_it(manager_env):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    manager.cancel(job_id, route="cli")
    manager_env.executor.reachable = True
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    assert restarted.view(job_id).status.state == JobState.CANCELLED
    assert manager_env.executor.cancelled == [job_id]


def test_a_job_is_held_while_the_project_disk_has_less_than_the_minimum_free_space(manager_env):
    manager = manager_env.manager()
    manager_env.free_bytes = 100 * 2**20
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    assert [h.code for h in manager.view(job_id).holds] == ["disk_low"]
    manager_env.free_bytes = 5 * 2**30
    manager_env.tick(manager)
    assert manager.view(job_id).status.state == JobState.SUBMITTED


def test_a_container_that_stopped_without_a_result_on_a_nearly_full_disk_fails_as_disk_full(
    manager_env,
):
    manager = manager_env.manager()
    job_id = _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.free_bytes = 10 * 2**20
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    assert manager.view(job_id).status.failure.reason == "disk_full"


def test_a_set_sends_one_notice_when_its_last_job_ends(manager_env, completed_result):
    manager = manager_env.manager(max_concurrent=2)
    notices = []
    manager.notice_listeners.append(notices.append)
    a, b = (v.spec.job_id for v in manager.submit(manager_env.request(2)))
    manager_env.tick(manager)
    manager_env.executor.finish(a, completed_result)
    manager_env.tick(manager)
    assert notices == []
    manager_env.executor.finish(b, None, ExecutionState.FAILED)
    manager_env.tick(manager)
    assert [(n.kind, n.message) for n in notices] == [
        ("set_ended", "Job set water-1 in project Test ended: 1 completed, 1 failed, "
                      "0 cancelled.")]


def test_the_manager_is_active_while_a_job_is_queued_or_running_but_not_while_it_awaits_approval(
    manager_env,
):
    manager = manager_env.manager()
    assert manager.active() is False
    _one(manager_env, manager, approval_reasons=("over the limit",))
    assert manager.active() is False
    _one(manager_env, manager)
    assert manager.active() is True


def test_every_recorded_event_is_announced_to_the_job_listeners(manager_env):
    manager = manager_env.manager()
    seen = []
    manager.job_listeners.append(lambda view: seen.append(view.status.state))
    _one(manager_env, manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    # created, submit_started (still queued), submitted, running
    assert seen == [JobState.QUEUED, JobState.QUEUED, JobState.SUBMITTED, JobState.RUNNING]
```

- [ ] **Step 4: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_manager_edits.py tests/unit/test_manager_tick.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.jobs.manager'`.

- [ ] **Step 5: Write** `src/qchem_workbench/jobs/manager.py`

```python
"""The job manager (spec section 4, component `jobs`).

It creates jobs, starts them through the executors when the scheduler allows, polls the jobs
that are running, settles each stopped job from its result file, and reconciles every job after
a restart. All state is recorded as storage events, so a new JobManager on the same storage
continues where an old one stopped; the manager itself keeps only caches (holds, confirmation
times, unreachable targets). One lock serialises every change. Executor calls that can take
seconds, such as starting a container, run outside it.
"""

import logging
import shutil
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from pathlib import Path
from typing import Literal

from ..core.bundle import BUNDLE_FILE, OUTPUT_DIR, RESULT_FILE, JobBundle
from ..core.calculation import ResolvedCalculation
from ..core.gpu import calculation_wants_gpu
from ..core.ids import new_id
from ..core.molecule import Molecule
from ..core.result import read_result
from ..executors.base import (
    Allocation,
    EngineUnavailable,
    ExecutionState,
    Executor,
    Submission,
    SubmissionFailed,
)
from ..storage.base import NotFound, StorageFull
from ..storage.files import replace_text
from ..storage.folders import FolderStorage, utc_now
from ..storage.records import JobSetRecord
from .model import ACTIVE_STATES, EventRoute, JobSpec, JobState, JobStatus, Route
from .scheduler import Candidate, DepState, Hold, Start, TargetView, format_local, plan
from .statemachine import RANK
from .targets import TargetConfig

log = logging.getLogger("qchem_workbench.jobs")

LATE_GRACE = timedelta(minutes=2)
OPEN_STATES = (JobState.QUEUED, JobState.SUBMITTED, JobState.RUNNING)


class InvalidOperation(ValueError):
    """The request does not apply to this job or job set in its current state."""


@dataclass(frozen=True)
class NewJob:
    name: str
    molecule: Molecule


@dataclass(frozen=True)
class SubmissionRequest:
    project_id: str
    calculation: ResolvedCalculation
    molecules: tuple[NewJob, ...]
    route: Route
    target: str = "local"
    actor: str | None = None
    set_name: str | None = None
    not_before: datetime | None = None
    priority: int = 0
    after: tuple[str, ...] = ()  # job or job-set IDs in the same project
    approval_reasons: tuple[str, ...] = ()
    rerun_of: str | None = None


@dataclass(frozen=True)
class JobView:
    spec: JobSpec
    status: JobStatus
    holds: tuple[Hold, ...]
    # False until the manager has confirmed the job's state since it started, and again while
    # its target cannot be reached; last_confirmed_at then says when it was last known.
    confirmed_current: bool
    last_confirmed_at: datetime


NoticeKind = Literal["job_finished", "job_failed", "job_cancelled", "set_ended",
                     "approval_needed"]


@dataclass(frozen=True)
class Notice:
    kind: NoticeKind
    title: str
    message: str
    project_id: str
    job_ids: tuple[str, ...]
    set_id: str | None = None


def _free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


class JobManager:
    def __init__(self, storage: FolderStorage, executors: Mapping[str, Executor],
                 targets: Mapping[str, TargetConfig], *,
                 clock: Callable[[], datetime] = utc_now, tz: tzinfo | None = None,
                 free_bytes: Callable[[Path], int] = _free_bytes, tick_seconds: float = 5.0):
        self.storage = storage
        self.executors = dict(executors)
        self.targets = dict(targets)
        self._clock = clock
        self._tz = tz
        self._free_bytes = free_bytes
        self.tick_seconds = tick_seconds
        self._lock = threading.RLock()
        self.started_at = clock()
        self.reconciled = False
        self.storage_problem: str | None = None
        self._last_tick: datetime | None = None
        self._gaps: list[tuple[datetime, datetime]] = []
        self._holds: dict[str, tuple[Hold, ...]] = {}
        self._confirmed: dict[str, datetime] = {}
        self._last_poll: dict[str, datetime] = {}
        self._unavailable: dict[str, str] = {}
        self.job_listeners: list[Callable[[JobView], None]] = []
        self.notice_listeners: list[Callable[[Notice], None]] = []

    # Recording and announcing ---------------------------------------------------------------

    def _record(self, job_id: str, kind: str, *, route: EventRoute = "service",
                actor: str | None = None, data: dict | None = None) -> JobStatus:
        status = self.storage.append(job_id, kind, route=route, actor=actor, data=data,
                                     at=self._clock())
        spec = self.storage.spec(job_id)
        if kind == "state" and status.terminal:
            self._holds.pop(job_id, None)
            self._notify_ended(spec, status)
        self._emit(spec, status)
        return status

    def _fail(self, job_id: str, reason: str, message: str,
              dependency_id: str | None = None) -> JobStatus:
        failure = {"reason": reason, "message": message, "dependency_id": dependency_id}
        return self._record(job_id, "state", data={"state": "failed", "failure": failure})

    def _emit(self, spec: JobSpec, status: JobStatus) -> None:
        view = self._view(spec, status)
        for listener in list(self.job_listeners):
            try:
                listener(view)
            except Exception:
                log.exception("a job listener failed")

    def _notice(self, notice: Notice) -> None:
        for listener in list(self.notice_listeners):
            try:
                listener(notice)
            except Exception:
                log.exception("a notice listener failed")

    def _notify_ended(self, spec: JobSpec, status: JobStatus) -> None:
        project = self.storage.project(spec.project_id).record.name
        if spec.set_id is None:
            if status.state == JobState.CANCELLED:
                kind, title = "job_cancelled", f"Job cancelled: {spec.name}"
                message = f"{spec.name} in project {project} was cancelled."
            elif status.succeeded:
                kind, title = "job_finished", f"Job finished: {spec.name}"
                message = f"{spec.name} in project {project} finished."
            elif status.state == JobState.FINISHED:
                kind, title = "job_failed", f"Calculation failed: {spec.name}"
                message = (f"The calculation for {spec.name} in project {project} failed; its "
                           "result states the reason.")
            else:
                kind, title = "job_failed", f"Job failed: {spec.name}"
                message = f"{spec.name} in project {project} failed: {status.failure.message}"
            self._notice(Notice(kind, title, message, spec.project_id, (spec.job_id,)))
            return
        members = self.storage.jobs(set_id=spec.set_id)
        if not all(st.terminal for _, st in members):
            return
        job_set = self.storage.job_set(spec.set_id)
        ok = sum(1 for _, st in members if st.succeeded)
        cancelled = sum(1 for _, st in members if st.state == JobState.CANCELLED)
        failed = len(members) - ok - cancelled
        self._notice(Notice(
            "set_ended", f"Job set ended: {job_set.name}",
            f"Job set {job_set.name} in project {project} ended: {ok} completed, {failed} "
            f"failed, {cancelled} cancelled.",
            spec.project_id, tuple(s.job_id for s, _ in members), spec.set_id))

    # Views ------------------------------------------------------------------------------------

    def _poll_seconds(self, target: str) -> float:
        executor = self.executors.get(target)
        return max(self.tick_seconds, executor.min_poll_seconds if executor else 0.0)

    def _view(self, spec: JobSpec, status: JobStatus) -> JobView:
        now = self._clock()
        if status.terminal:
            return JobView(spec, status, (), True, status.history[-1].at)
        holds = self._holds.get(spec.job_id, ())
        if status.state == JobState.QUEUED and not status.submit_started:
            # The queue is the workbench's own record, current once the manager has reconciled.
            return JobView(spec, status, holds, self.reconciled,
                           now if self.reconciled else status.updated_at)
        last = self._confirmed.get(spec.job_id)
        window = timedelta(seconds=3 * self._poll_seconds(spec.target))
        current = (self.reconciled and last is not None and spec.target not in self._unavailable
                   and now - last <= window)
        return JobView(spec, status, holds, current, last or status.updated_at)

    def view(self, job_id: str) -> JobView:
        with self._lock:
            return self._view(self.storage.spec(job_id), self.storage.status(job_id))

    def views(self, **filters) -> list[JobView]:
        with self._lock:
            return [self._view(s, st) for s, st in self.storage.jobs(**filters)]

    def unavailable_targets(self) -> dict[str, str]:
        with self._lock:
            return dict(self._unavailable)

    def active(self) -> bool:
        """True while a job runs, or waits in a queue for anything except the researcher's
        approval. The service keeps the computer awake while this is True."""
        with self._lock:
            return any(st.state in ACTIVE_STATES or st.approval != "pending"
                       for _, st in self.storage.jobs(states=OPEN_STATES))

    def set_target(self, config: TargetConfig) -> None:
        with self._lock:
            self.targets[config.name] = config

    # Submissions and edits ------------------------------------------------------------------

    def submit(self, request: SubmissionRequest) -> list[JobView]:
        with self._lock:
            if request.target not in self.targets:
                raise InvalidOperation(f"there is no compute target named {request.target!r}; "
                                       f"the configured targets are "
                                       f"{', '.join(sorted(self.targets))}")
            if not request.molecules:
                raise InvalidOperation("a submission needs at least one molecule")
            if request.not_before is not None and request.not_before.utcoffset() is None:
                raise InvalidOperation("a start time must carry a time zone")
            project = self.storage.project(request.project_id)
            depends_on = self._expand_dependencies(request.project_id, request.after)
            now = self._clock()
            grouped = request.set_name is not None or len(request.molecules) > 1
            set_id = new_id() if grouped else None
            specs = [JobSpec(job_id=new_id(), project_id=request.project_id, set_id=set_id,
                             name=item.name, created_at=now, molecule=item.molecule,
                             calculation=request.calculation, target=request.target,
                             route=request.route, actor=request.actor, depends_on=depends_on,
                             not_before=request.not_before, priority=request.priority,
                             position=now.timestamp() + index / 1000,
                             approval_reasons=request.approval_reasons,
                             rerun_of=request.rerun_of)
                     for index, item in enumerate(request.molecules)]
            job_set = None
            if set_id is not None:
                job_set = JobSetRecord(set_id=set_id, project_id=request.project_id,
                                       name=request.set_name or specs[0].name, created_at=now,
                                       route=request.route, actor=request.actor,
                                       job_ids=tuple(s.job_id for s in specs))
            statuses = self.storage.create_jobs(specs, job_set)
            for spec, status in zip(specs, statuses, strict=True):
                self._emit(spec, status)
            if request.approval_reasons:
                self._notice(Notice(
                    "approval_needed", "Jobs wait for your approval",
                    f"{len(specs)} job(s) submitted from the command line in project "
                    f"{project.record.name} wait for your approval: "
                    f"{'; '.join(request.approval_reasons)}.",
                    request.project_id, tuple(s.job_id for s in specs), set_id))
            return [self._view(s, st) for s, st in zip(specs, statuses, strict=True)]

    def _expand_dependencies(self, project_id: str, after: Sequence[str]) -> tuple[str, ...]:
        ids: list[str] = []
        for ref in after:
            try:
                spec = self.storage.spec(ref)
            except NotFound:
                spec = None
            if spec is None:
                try:
                    job_set = self.storage.job_set(ref)
                except NotFound:
                    raise InvalidOperation(f"{ref} is neither a job nor a job set") from None
                if job_set.project_id != project_id:
                    raise InvalidOperation(f"job set {ref} belongs to another project; "
                                           "dependencies must be in the same project")
                ids.extend(job_set.job_ids)
                continue
            if spec.project_id != project_id:
                raise InvalidOperation(f"job {ref} belongs to another project; dependencies "
                                       "must be in the same project")
            ids.append(ref)
        return tuple(dict.fromkeys(ids))

    def _require_queued(self, job_id: str, what: str) -> tuple[JobSpec, JobStatus]:
        spec, status = self.storage.spec(job_id), self.storage.status(job_id)
        if status.state != JobState.QUEUED or status.cancel_requested:
            raise InvalidOperation(f"only a queued job can {what}; job {job_id} is "
                                   f"{status.state}")
        return spec, status

    def cancel(self, job_id: str, *, route: Route, actor: str | None = None) -> JobView:
        with self._lock:
            status = self.storage.status(job_id)
            if status.state == JobState.CANCELLED:
                return self.view(job_id)
            if status.terminal:
                raise InvalidOperation(f"job {job_id} has already ended ({status.state}); "
                                       "there is nothing to cancel")
            if not status.cancel_requested:
                self._record(job_id, "cancel_requested", route=route, actor=actor)
        self._carry_out_cancel(job_id)
        return self.view(job_id)

    def cancel_set(self, set_id: str, *, route: Route, actor: str | None = None
                   ) -> list[JobView]:
        for job_id in self.storage.job_set(set_id).job_ids:
            if not self.storage.status(job_id).terminal:
                self.cancel(job_id, route=route, actor=actor)
        return [self.view(job_id) for job_id in self.storage.job_set(set_id).job_ids]

    def _carry_out_cancel(self, job_id: str) -> None:
        """Remove the job's container, then record the cancel. When the target cannot be
        reached, the recorded cancel request stays and the next tick tries again."""
        with self._lock:
            spec, status = self.storage.spec(job_id), self.storage.status(job_id)
            if status.terminal:
                return
            if status.state == JobState.QUEUED and not status.submit_started:
                self._record(job_id, "state", data={"state": "cancelled"})
                return
        executor = self.executors.get(spec.target)
        try:
            if status.handle:
                submission = Submission(job_id=job_id, handle=status.handle)
            else:
                submission = executor.find_submission(job_id) if executor else None
            if submission is not None and executor is not None:
                executor.cancel(submission)
        except EngineUnavailable as exc:
            with self._lock:
                self._unavailable[spec.target] = str(exc)
            log.warning("the cancel of job %s waits for its target: %s", job_id, exc)
            return
        with self._lock:
            if not self.storage.status(job_id).terminal:
                self._record(job_id, "state", data={"state": "cancelled"})

    def set_priority(self, job_id: str, priority: int, *, route: Route,
                     actor: str | None = None) -> JobView:
        with self._lock:
            self._require_queued(job_id, "change its priority")
            self._record(job_id, "priority", route=route, actor=actor,
                         data={"priority": priority})
            return self.view(job_id)

    def move(self, job_id: str, *, before: str | None = None, after: str | None = None,
             to: str | None = None, route: Route, actor: str | None = None) -> JobView:
        if sum(x is not None for x in (before, after, to)) != 1:
            raise InvalidOperation("give exactly one of before, after or to")
        with self._lock:
            spec, status = self._require_queued(job_id, "move in the queue")
            queue = [st for s, st in self.storage.jobs(states=[JobState.QUEUED],
                                                       target=spec.target)
                     if s.job_id != job_id and not st.cancel_requested]
            if to == "top":
                priority = max([st.priority for st in queue] + [status.priority])
                same = [st.position for st in queue if st.priority == priority]
                position = min(same, default=status.position + 1) - 1
            elif to == "bottom":
                priority = min([st.priority for st in queue] + [status.priority])
                same = [st.position for st in queue if st.priority == priority]
                position = max(same, default=status.position - 1) + 1
            elif to is not None:
                raise InvalidOperation(f"to must be 'top' or 'bottom', not {to!r}")
            else:
                ref_id = before if before is not None else after
                ref = next((st for st in queue if st.job_id == ref_id), None)
                if ref is None:
                    raise InvalidOperation(f"job {ref_id} is not queued on target {spec.target}")
                priority = ref.priority
                same = sorted(st.position for st in queue if st.priority == priority)
                i = same.index(ref.position)
                if before is not None:
                    neighbour = same[i - 1] if i > 0 else ref.position - 2
                else:
                    neighbour = same[i + 1] if i + 1 < len(same) else ref.position + 2
                position = (ref.position + neighbour) / 2
            if priority != status.priority:
                self._record(job_id, "priority", route=route, actor=actor,
                             data={"priority": priority})
            self._record(job_id, "position", route=route, actor=actor,
                         data={"position": position})
            return self.view(job_id)

    def reschedule(self, job_id: str, not_before: datetime | None, *, route: Route,
                   actor: str | None = None) -> JobView:
        if not_before is not None and not_before.utcoffset() is None:
            raise InvalidOperation("a start time must carry a time zone")
        with self._lock:
            self._require_queued(job_id, "be rescheduled")
            self._record(job_id, "rescheduled", route=route, actor=actor,
                         data={"not_before": not_before.isoformat() if not_before else None})
            return self.view(job_id)

    def reschedule_set(self, set_id: str, not_before: datetime | None, *, route: Route,
                       actor: str | None = None) -> list[JobView]:
        with self._lock:
            for job_id in self.storage.job_set(set_id).job_ids:
                if self.storage.status(job_id).state == JobState.QUEUED:
                    self.reschedule(job_id, not_before, route=route, actor=actor)
            return [self.view(j) for j in self.storage.job_set(set_id).job_ids]

    def approve(self, job_id: str, *, route: Route, actor: str | None = None) -> JobView:
        with self._lock:
            if self.storage.status(job_id).approval != "pending":
                raise InvalidOperation(f"job {job_id} is not waiting for approval")
            self._record(job_id, "approved", route=route, actor=actor)
            return self.view(job_id)

    def reject(self, job_id: str, *, route: Route, actor: str | None = None) -> JobView:
        with self._lock:
            if self.storage.status(job_id).approval != "pending":
                raise InvalidOperation(f"job {job_id} is not waiting for approval")
            self._record(job_id, "rejected", route=route, actor=actor)
            self._record(job_id, "cancel_requested", route=route, actor=actor)
            self._record(job_id, "state", data={"state": "cancelled"})
            return self.view(job_id)

    # The scheduler pass -----------------------------------------------------------------------

    def tick(self) -> None:
        """One pass: carry out pending cancels, poll the jobs that are due, start what may start.
        A full disk stops the pass and is reported in storage_problem; the next pass retries."""
        now = self._clock()
        with self._lock:
            gap = timedelta(seconds=3 * self.tick_seconds + 30)
            if self._last_tick is not None and now - self._last_tick > gap:
                self._gaps = (self._gaps + [(self._last_tick, now)])[-50:]
            self._last_tick = now
        try:
            self._cancel_pending()
            self._poll(only_due=True)
            self._start_eligible()
        except StorageFull as exc:
            log.error("%s", exc)
            self.storage_problem = str(exc)
        else:
            self.storage_problem = None

    def reconcile_at_startup(self) -> None:
        """Bring every unfinished job up to date before its state is shown as current: adopt a
        container that a crash left unrecorded, carry out pending cancels and poll every job
        that was running."""
        with self._lock:
            rows = self.storage.jobs(states=OPEN_STATES)
        for spec, status in rows:
            executor = self.executors.get(spec.target)
            if (executor is None or status.state != JobState.QUEUED or not status.submit_started
                    or status.cancel_requested):
                continue
            try:
                found = executor.find_submission(spec.job_id)
            except EngineUnavailable as exc:
                with self._lock:
                    self._unavailable[spec.target] = str(exc)
                continue
            if found is not None:
                with self._lock:
                    self._record(spec.job_id, "state", data={
                        "state": "submitted", "handle": found.handle, "adopted": True})
        self._cancel_pending()
        self._poll(only_due=False)
        with self._lock:
            self.reconciled = True

    def _cancel_pending(self) -> None:
        with self._lock:
            pending = [s.job_id for s, st in self.storage.jobs(states=OPEN_STATES)
                       if st.cancel_requested]
        for job_id in pending:
            self._carry_out_cancel(job_id)

    def _record_forward(self, job_id: str, new: JobState) -> None:
        status = self.storage.status(job_id)
        if not status.terminal and RANK[new] > RANK[status.state]:
            self._record(job_id, "state", data={"state": new.value})

    def _poll(self, *, only_due: bool) -> None:
        now = self._clock()
        due = []
        with self._lock:
            for spec, status in self.storage.jobs(states=list(ACTIVE_STATES)):
                executor = self.executors.get(spec.target)
                if executor is None or status.cancel_requested:
                    continue
                last = self._last_poll.get(spec.job_id)
                interval = self._poll_seconds(spec.target)
                if only_due and last is not None and (now - last).total_seconds() < interval:
                    continue
                self._last_poll[spec.job_id] = now
                due.append((spec, status, executor))
        for spec, status, executor in due:
            submission = Submission(job_id=spec.job_id, handle=status.handle)
            try:
                state, detail = executor.status(submission), executor.last_error
            except EngineUnavailable as exc:
                state, detail = ExecutionState.UNKNOWN, str(exc)
            if state == ExecutionState.UNKNOWN:
                # The target cannot be asked. The job keeps its last known state.
                with self._lock:
                    self._unavailable[spec.target] = (detail or
                                                      f"target {spec.target} cannot be reached")
                continue
            with self._lock:
                self._unavailable.pop(spec.target, None)
                self._confirmed[spec.job_id] = self._clock()
            if state == ExecutionState.QUEUED:
                continue
            if state == ExecutionState.RUNNING:
                with self._lock:
                    self._record_forward(spec.job_id, JobState.RUNNING)
                continue
            if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
                try:
                    executor.stage_out(submission, self.storage.bundle_dir(spec.job_id))
                except Exception:
                    log.exception("the output of job %s could not be collected", spec.job_id)
            with self._lock:
                self._settle(spec, state)

    def _min_free_mb(self, target: str) -> int:
        config = self.targets.get(target)
        return config.min_free_disk_mb if config is not None else 1024

    def _disk_low(self, spec: JobSpec) -> bool:
        try:
            free = self._free_bytes(self.storage.project_path(spec.project_id))
        except OSError:
            return False
        return free < self._min_free_mb(spec.target) * 2**20

    def _settle(self, spec: JobSpec, state: ExecutionState) -> None:
        """Record how a stopped job ended. A readable result file means the runner finished,
        and the result's own status is the job's outcome."""
        status = self.storage.status(spec.job_id)
        if status.terminal:
            return
        if status.cancel_requested or state == ExecutionState.CANCELLED:
            self._record(spec.job_id, "state", data={"state": "cancelled"})
            return
        output = self.storage.bundle_dir(spec.job_id) / OUTPUT_DIR
        result_path = output / RESULT_FILE
        if result_path.is_file():
            try:
                result = read_result(result_path)
                if result.job_id != spec.job_id:
                    raise ValueError(f"the result names job {result.job_id}")
            except Exception as exc:
                self._fail(spec.job_id, "result_unreadable",
                           f"The result file {result_path} could not be read "
                           f"({type(exc).__name__}: {exc}).")
                return
            self._record(spec.job_id, "state", data={
                "state": "finished", "outcome": result.status, "result_id": result.result_id})
            return
        if state == ExecutionState.GONE:
            self._fail(spec.job_id, "container_vanished",
                       "The engine container was removed before it wrote a result, for example "
                       "by docker system prune or a reset of Docker Desktop. Re-run the job.")
        elif self._disk_low(spec):
            self._fail(spec.job_id, "disk_full",
                       "The engine stopped without writing a result while the disk that holds "
                       f"the project had less than {self._min_free_mb(spec.target)} MB free. "
                       "Free some space and re-run the job.")
        else:
            self._fail(spec.job_id, "engine_crashed",
                       f"The engine stopped without writing a result; see "
                       f"{output / 'container.log'}.")

    def _target_views(self, rows) -> dict[str, TargetView]:
        views = {}
        for name, config in self.targets.items():
            executor = self.executors.get(name)
            active = [st for s, st in rows if s.target == name and st.state in ACTIVE_STATES]
            if executor is None:
                views[name] = TargetView(config=config, available=False,
                                         unavailable_reason=f"no executor is set up for target "
                                                            f"{name}", running=len(active))
                continue
            devices: tuple[str, ...] = ()
            try:
                if name in self._unavailable:
                    executor.image_reference()  # whether the target is back
                capacity = executor.capacity()
                devices = (config.gpu_devices if config.gpu_devices is not None
                           else capacity.gpu_devices)
                self._unavailable.pop(name, None)
            except EngineUnavailable as exc:
                self._unavailable[name] = str(exc)
            views[name] = TargetView(
                config=config, available=name not in self._unavailable,
                unavailable_reason=self._unavailable.get(name), running=len(active),
                gpus_in_use=frozenset(st.gpu_device for st in active
                                      if st.gpu_device and st.gpu_device != "all"),
                gpu_devices=tuple(devices), owns_delayed_start=executor.owns_delayed_start)
        return views

    def _fail_dependency(self, job_id: str, dep_id: str) -> None:
        try:
            dep_spec, dep = self.storage.spec(dep_id), self.storage.status(dep_id)
            name = f"{dep_spec.name} ({dep_id})"
            if dep.state == JobState.CANCELLED:
                what = "was cancelled"
            elif dep.state == JobState.FINISHED:
                what = "finished with a failed calculation"
            else:
                what = f"failed ({dep.failure.reason})"
        except NotFound:
            name, what = dep_id, "no longer exists"
        self._fail(job_id, "dependency_failed",
                   f"Job {name}, which this job depends on, {what}, so this job did not start.",
                   dependency_id=dep_id)

    def _start_eligible(self) -> None:
        now = self._clock()
        with self._lock:
            rows = self.storage.jobs(states=OPEN_STATES)
            queued = [(s, st) for s, st in rows
                      if st.state == JobState.QUEUED and not st.cancel_requested]
            dependencies: dict[str, DepState] = {}
            for dep in {d for s, _ in queued for d in s.depends_on}:
                try:
                    dep_status = self.storage.status(dep)
                except NotFound:
                    dependencies[dep] = "failed"
                    continue
                dependencies[dep] = ("succeeded" if dep_status.succeeded
                                     else "failed" if dep_status.terminal else "pending")
            candidates = [Candidate(job_id=s.job_id, target=s.target, priority=st.priority,
                                    position=st.position, created_at=s.created_at,
                                    not_before=st.not_before, depends_on=s.depends_on,
                                    approval=st.approval,
                                    wants_gpu=calculation_wants_gpu(s.calculation),
                                    disk_ok=not self._disk_low(s))
                          for s, st in queued]
            result = plan(now, candidates, self._target_views(rows), dependencies, tz=self._tz)
            for job_id, dep in result.dependency_failures.items():
                self._fail_dependency(job_id, dep)
            previous = self._holds
            self._holds = dict(result.holds)
        for start in result.starts:
            self._start(start, previous.get(start.job_id, ()))

    def _hold_unavailable(self, spec: JobSpec, reason: str) -> None:
        with self._lock:
            self._unavailable[spec.target] = reason
            self._holds[spec.job_id] = (Hold("target_unavailable", reason),)

    def _cpus(self, target: str, executor: Executor) -> int:
        config = self.targets[target]
        if config.cpus_per_job is not None:
            return config.cpus_per_job
        return max(1, executor.capacity().cpus // config.max_concurrent)

    def _late_reason(self, status: JobStatus, previous_holds: Sequence[Hold]) -> str | None:
        due = status.not_before
        if due is None or self._clock() - due <= LATE_GRACE:
            return None
        when = format_local(due, self._tz)
        if self.started_at > due:
            return (f"The workbench service was not running at the scheduled time ({when}); it "
                    f"started at {format_local(self.started_at, self._tz)}.")
        for begin, end in self._gaps:
            if begin <= due <= end:
                return (f"The computer was asleep, or the workbench service was paused, from "
                        f"{format_local(begin, self._tz)} to {format_local(end, self._tz)}, "
                        f"which covers the scheduled time ({when}).")
        waits = [h.message for h in previous_holds if h.code != "start_time"]
        if waits:
            return f"It was scheduled for {when} and then waited: {'; '.join(waits)}."
        return f"It was scheduled for {when} and started at the next scheduler pass."

    def _start(self, start: Start, previous_holds: Sequence[Hold]) -> None:
        spec = self.storage.spec(start.job_id)
        executor = self.executors[spec.target]
        try:
            image = executor.image_reference()
            found = (executor.find_submission(spec.job_id)
                     if self.storage.status(spec.job_id).submit_started else None)
            allocation = Allocation(cpus=self._cpus(spec.target, executor),
                                    gpu_device=start.gpu_device)
        except EngineUnavailable as exc:
            self._hold_unavailable(spec, str(exc))
            return
        bundle_dir = self.storage.bundle_dir(spec.job_id)
        with self._lock:
            status = self.storage.status(spec.job_id)
            if status.state != JobState.QUEUED or status.cancel_requested:
                return
            if found is not None:
                self._record(spec.job_id, "state", data={
                    "state": "submitted", "handle": found.handle, "adopted": True})
                return
            bundle = JobBundle(job_id=spec.job_id, created_at=self._clock(),
                               molecule=spec.molecule, calculation=spec.calculation, image=image,
                               target=spec.target, route=spec.route, actor=spec.actor)
            bundle_dir.mkdir(parents=True, exist_ok=True)
            # The bundle is rewritten on each attempt so that it names the image that runs.
            replace_text(bundle_dir / BUNDLE_FILE, bundle.model_dump_json(indent=2))
            late = self._late_reason(status, previous_holds)
            if late is not None:
                self._record(spec.job_id, "late_start", data={
                    "scheduled_for": status.not_before.isoformat(), "reason": late})
            if not status.submit_started:
                self._record(spec.job_id, "submit_started")
        try:
            submission = executor.submit(bundle_dir, allocation=allocation,
                                         begin_at=start.begin_at)
        except SubmissionFailed as exc:
            with self._lock:
                self._fail(spec.job_id, "submission_failed",
                           f"The engine could not be started: {exc}")
            return
        except EngineUnavailable as exc:
            self._hold_unavailable(spec, str(exc))
            return
        with self._lock:
            status = self.storage.status(spec.job_id)
            orphan = status.terminal
            if not orphan:
                self._record(spec.job_id, "state", data={
                    "state": "submitted", "handle": submission.handle, "cpus": allocation.cpus,
                    "gpu_device": allocation.gpu_device})
                self._confirmed[spec.job_id] = self._clock()
                self._last_poll[spec.job_id] = self._clock()
        if orphan:
            # The job was cancelled while its container was being created.
            try:
                executor.cancel(submission)
            except EngineUnavailable as exc:
                log.warning("the container of cancelled job %s could not be removed: %s",
                            spec.job_id, exc)
        elif status.cancel_requested:
            self._carry_out_cancel(spec.job_id)
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_manager_edits.py tests/unit/test_manager_tick.py -v`
Expected: 35 passed.

- [ ] **Step 7: Run the whole host suite and lint**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q` and `python -m uv run ruff check .`
Expected: all pass; ruff reports no problems.

- [ ] **Step 8: Record the decision in `docs/decisions.md`**

Append:

```markdown
## The job manager settles jobs from their result files and reconciles them after a restart

Decided 2026-11-24 by Claude for the project lead (spec sections 3 and 4).

- A job's state moves queued, submitted, running, then finished, failed or cancelled. FINISHED means the runner finished and the result file is readable; the job's outcome is the result's `status`, so a calculation that failed is a finished job whose outcome is `failed`. FAILED means the job produced no usable result: the target refused it (`submission_failed`), the engine stopped without a result (`engine_crashed`, or `disk_full` when the project's disk had less than its minimum free space), the container was removed first (`container_vanished`), the result could not be read (`result_unreadable`), or a dependency failed (`dependency_failed`).
- When the target cannot be asked (`UNKNOWN`), the job keeps its last known state, the view marks it as not current, and `last_confirmed_at` says when it was last confirmed. No job fails because Docker or a connection is down.
- A cancel is recorded as a `cancel_requested` event before the container is removed, so a cancel that the target cannot carry out at once, or that a restart interrupts, is carried out by a later pass.
- The manager records `submit_started` before it starts a container. After a crash, `reconcile_at_startup()` finds a container that carries the job's `qcw.job_id` label and adopts it, then polls every job that was running before the views mark them as current.
- A job that starts more than two minutes after its start time records a `late_start` event whose reason names the service being down, a gap in scheduler passes (the computer was asleep), or the holds it waited on.
- A job in a set produces one notice when the last job of the set ends; a job outside a set produces its own notice. A submission that waits for approval produces one notice.
- The manager counts as active, which keeps the computer awake, while a job runs or waits for anything except the researcher's approval, because a job that waits only for a person cannot start while the computer sleeps anyway.
- An adopted container's GPU device is not known, so the scheduler does not count it as using a GPU; this is a documented limit for the rare case of a crash during a GPU job's start.
```

- [ ] **Step 9: Commit**

```bash
git add src/qchem_workbench/jobs/manager.py tests/unit/test_manager_edits.py tests/unit/test_manager_tick.py tests/conftest.py docs/decisions.md
git commit -m "Add the job manager: submissions, edits, persistent cancels, scheduler passes, settling from result files, late-start reasons and restart reconciliation"
```

---

### Task 11: The job manager against real Docker

**Files:**
- Create: `tests/docker/test_job_manager_docker.py`

**Interfaces:**
- Consumes: `JobManager`, `LocalDockerExecutor`, `FolderStorage`, the built engine image `qcw-engine:<version>`.

- [ ] **Step 1: Write the tests** `tests/docker/test_job_manager_docker.py`

```python
import os
import subprocess
import time

import pytest

from qchem_workbench import __version__
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.local import LocalDockerExecutor
from qchem_workbench.jobs.manager import JobManager, NewJob, SubmissionRequest
from qchem_workbench.jobs.model import TERMINAL_STATES, JobState
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.storage.folders import FolderStorage

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]
IMAGE = f"qcw-engine:{__version__}"
# r2SCAN-3c opt-freq on water takes about 73 s on the CPU (spec section 4, defaults table),
# long enough to restart the manager or remove the container while it runs.
LONG = CalculationRequest(task=Task.OPT_FREQ)
SHORT = CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp", device="cpu")


@pytest.fixture
def env(tmp_path):
    storage = FolderStorage(tmp_path / "home" / "index.sqlite3",
                            tmp_path / "home" / "projects.json")
    project = storage.create_project("Docker test", tmp_path / "project", route="cli")
    yield storage, project.record.project_id
    storage.close()


def _manager(storage):
    manager = JobManager(storage, {"local": LocalDockerExecutor(IMAGE)},
                         {"local": TargetConfig(name="local")}, tick_seconds=1.0)
    manager.reconcile_at_startup()
    return manager


def _submit(manager, project_id, water, request):
    [view] = manager.submit(SubmissionRequest(
        project_id=project_id, calculation=resolve(request),
        molecules=(NewJob(name="water", molecule=water),), route="cli", actor="docker-test"))
    return view.spec.job_id


def _tick_until(manager, job_id, states, timeout=600):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        manager.tick()
        view = manager.view(job_id)
        if view.status.state in states:
            return view
        time.sleep(1)
    raise AssertionError(f"job {job_id} did not reach {states}: {manager.view(job_id)}")


def _containers(job_id):
    out = subprocess.run(["docker", "ps", "-a", "--filter", f"label=qcw.job_id={job_id}",
                          "--format", "{{.Names}}"], capture_output=True, text=True, check=True)
    return out.stdout.split()


def test_a_job_runs_in_a_labelled_container_and_finishes_from_its_result(env, water):
    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, SHORT)
    _tick_until(manager, job_id, {JobState.SUBMITTED, JobState.RUNNING})
    assert _containers(job_id) == [f"qcw-{job_id}"]
    view = _tick_until(manager, job_id, TERMINAL_STATES)
    assert (view.status.state, view.status.outcome) == (JobState.FINISHED, "completed")
    assert _containers(job_id) == []
    result = read_result(storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE)
    assert (result.provenance.route, result.provenance.actor) == ("cli", "docker-test")


def test_a_new_manager_after_a_restart_adopts_the_running_job_and_finishes_it(env, water):
    storage, project_id = env
    first = _manager(storage)
    job_id = _submit(first, project_id, water, LONG)
    _tick_until(first, job_id, {JobState.RUNNING})
    del first  # the service stops without a clean shutdown while the container runs
    second = JobManager(storage, {"local": LocalDockerExecutor(IMAGE)},
                        {"local": TargetConfig(name="local")}, tick_seconds=1.0)
    assert second.view(job_id).confirmed_current is False
    second.reconcile_at_startup()
    assert second.view(job_id).status.state == JobState.RUNNING
    assert second.view(job_id).confirmed_current is True
    view = _tick_until(second, job_id, TERMINAL_STATES)
    assert (view.status.state, view.status.outcome) == (JobState.FINISHED, "completed")
    assert [e.state for e in view.status.history] == [
        JobState.QUEUED, JobState.SUBMITTED, JobState.RUNNING, JobState.FINISHED]


def test_a_container_removed_outside_the_workbench_fails_the_job_as_container_vanished(env, water):
    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, LONG)
    _tick_until(manager, job_id, {JobState.RUNNING})
    subprocess.run(["docker", "rm", "-f", f"qcw-{job_id}"], check=True, capture_output=True)
    view = _tick_until(manager, job_id, TERMINAL_STATES)
    assert view.status.state == JobState.FAILED
    assert view.status.failure.reason == "container_vanished"


def test_a_cancelled_job_stays_cancelled_and_leaves_no_container_after_a_restart(env, water):
    storage, project_id = env
    manager = _manager(storage)
    job_id = _submit(manager, project_id, water, LONG)
    _tick_until(manager, job_id, {JobState.RUNNING})
    assert manager.cancel(job_id, route="cli").status.state == JobState.CANCELLED
    assert _containers(job_id) == []
    restarted = _manager(storage)
    restarted.tick()
    assert restarted.view(job_id).status.state == JobState.CANCELLED
    assert _containers(job_id) == []
```

- [ ] **Step 2: Build the engine image and run the tests**

Run: `python -m uv run --extra app qcw engine build` and then `QCW_DOCKER_TESTS=1 python -m uv run --extra app pytest tests/docker -v`
Expected: 5 passed (the Plan 1 executor test and the four above), in about five minutes.

- [ ] **Step 3: Commit**

```bash
git add tests/docker/test_job_manager_docker.py
git commit -m "Test the job manager against real Docker: a finished job, a restart while a job runs, a removed container and a cancel across a restart"
```

---

### Task 12: Invariants, continuous integration and close-out

**Files:**
- Create: `.github/workflows/host-tests.yml`, `docs/evidence/plan-2a-test-run.md`
- Modify: `tests/invariants/test_invariants.py`, `docs/superpowers/plans/2026-11-23-roadmap.md`, `README.md`, `docs/decisions.md`

- [ ] **Step 1: Write the invariant tests**

Append to `tests/invariants/test_invariants.py`:

```python
def _state_event(seq, state):
    from datetime import UTC, datetime

    from qchem_workbench.jobs.model import JobEvent

    data = {"state": state}
    if state == "submitted":
        data["handle"] = "qcw-x"
    if state == "finished":
        data.update(outcome="completed", result_id="r1")
    if state == "failed":
        data["failure"] = {"reason": "engine_crashed", "message": "stopped"}
    return JobEvent(seq=seq, at=datetime(2026, 11, 23, 12, seq, tzinfo=UTC), kind="state",
                    route="service", data=data)


def test_a_jobs_state_only_moves_forward(job_spec):
    from datetime import UTC, datetime

    from qchem_workbench.jobs.model import TERMINAL_STATES, JobEvent, JobState
    from qchem_workbench.jobs.statemachine import (
        RANK,
        IllegalTransition,
        apply_event,
        initial_status,
    )

    created = JobEvent(seq=0, at=datetime(2026, 11, 23, 12, tzinfo=UTC), kind="created",
                       route="cli")
    for first in JobState:
        if first == JobState.QUEUED:
            continue
        reached = apply_event(initial_status(job_spec(), created), _state_event(1, first.value))
        for second in JobState:
            forward = first not in TERMINAL_STATES and RANK[second] > RANK[first]
            try:
                apply_event(reached, _state_event(2, second.value))
            except IllegalTransition:
                assert not forward, (first, second)
            else:
                assert forward, (first, second)


def test_a_dropped_connection_never_marks_a_job_as_failed(manager_env):
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    for _ in range(100):
        manager_env.tick(manager, seconds=60)
    assert manager.view(view.spec.job_id).status.state == JobState.RUNNING


def test_after_a_restart_every_running_job_is_reconciled_before_its_state_is_shown_as_current(
    manager_env,
):
    manager = manager_env.manager(max_concurrent=3)
    ids = [v.spec.job_id for v in manager.submit(manager_env.request(3))]
    manager_env.tick(manager)
    manager_env.tick(manager)
    restarted = manager_env.manager(max_concurrent=3)
    assert [restarted.view(j).confirmed_current for j in ids] == [False, False, False]
    restarted.reconcile_at_startup()
    assert [restarted.view(j).confirmed_current for j in ids] == [True, True, True]


def test_a_jobs_displayed_state_always_shows_when_it_was_last_confirmed(manager_env,
                                                                        completed_result):
    from qchem_workbench.executors.base import ExecutionState

    manager = manager_env.manager(max_concurrent=2)
    manager.reconcile_at_startup()
    a, b, c = (v.spec.job_id for v in manager.submit(manager_env.request(3)))
    manager_env.tick(manager)
    manager_env.executor.finish(a, completed_result)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    manager_env.tick(manager)
    manager_env.executor.finish(b, None, ExecutionState.FAILED)
    for view in manager.views():
        assert view.last_confirmed_at is not None
        assert view.last_confirmed_at.utcoffset() is not None


def test_a_job_whose_dependency_failed_never_starts_and_names_that_dependency(manager_env):
    from qchem_workbench.executors.base import ExecutionState
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager(max_concurrent=4)
    [first] = manager.submit(manager_env.request(1))
    [second] = manager.submit(manager_env.request(1, after=(first.spec.job_id,)))
    manager_env.tick(manager)
    manager_env.executor.finish(first.spec.job_id, None, ExecutionState.FAILED)
    for _ in range(5):
        manager_env.tick(manager)
    status = manager.view(second.spec.job_id).status
    assert status.state == JobState.FAILED
    assert status.failure.dependency_id == first.spec.job_id
    assert first.spec.job_id in status.failure.message
    assert [job for job, _ in manager_env.executor.submitted] == [first.spec.job_id]


def test_every_job_and_every_edit_records_the_route_that_made_it(manager_env):
    from datetime import timedelta

    from qchem_workbench.storage.eventlog import read_events

    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2, route="cli", actor="agent"))
    manager.set_priority(a.spec.job_id, 3, route="interface", actor="Ada")
    manager.move(b.spec.job_id, to="top", route="cli", actor="agent")
    manager.reschedule(a.spec.job_id, manager_env.clock.now + timedelta(hours=2),
                       route="interface")
    manager.cancel(b.spec.job_id, route="cli", actor="agent")
    edits = {"created", "priority", "position", "rescheduled", "cancel_requested", "approved",
             "rejected"}
    for view in (a, b):
        assert view.spec.route == "cli"
        events = read_events(manager_env.storage.job_path(view.spec.job_id) / "events.jsonl")
        assert all(e.route in ("cli", "interface") for e in events if e.kind in edits)
        assert all(e.route == "service" for e in events if e.kind not in edits)


def test_a_cancelled_job_stays_cancelled_after_a_restart(manager_env):
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    manager.cancel(view.spec.job_id, route="cli")
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    for _ in range(3):
        manager_env.tick(restarted)
    assert restarted.view(view.spec.job_id).status.state == JobState.CANCELLED
    assert len(manager_env.executor.submitted) == 1


def test_a_job_finishes_only_with_a_readable_result_and_takes_its_outcome_from_that_result(
    manager_env, completed_result,
):
    from qchem_workbench.core.result import Failure
    from qchem_workbench.executors.base import ExecutionState
    from qchem_workbench.jobs.model import JobState

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="no convergence")})
    manager = manager_env.manager(max_concurrent=3)
    none, bad, good = (v.spec.job_id for v in manager.submit(manager_env.request(3)))
    manager_env.tick(manager)
    manager_env.executor.finish(none, None, ExecutionState.COMPLETED)
    manager_env.executor.finish(bad, failed, ExecutionState.COMPLETED)
    manager_env.executor.finish(good, completed_result, ExecutionState.FAILED)
    manager_env.tick(manager)
    assert manager.view(none).status.state == JobState.FAILED
    assert (manager.view(bad).status.state, manager.view(bad).status.outcome) == (
        JobState.FINISHED, "failed")
    assert (manager.view(good).status.state, manager.view(good).status.outcome) == (
        JobState.FINISHED, "completed")
```

Run: `python -m uv run --extra app pytest tests/invariants -v`
Expected: all pass.

- [ ] **Step 2: Write the workflow** `.github/workflows/host-tests.yml`

```yaml
name: host tests

on:
  push:
  pull_request:

jobs:
  host:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-24.04, windows-2025, macos-15]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: "3.12"
      - run: python -m pip install uv==0.13.9
      - run: python -m uv sync --extra app --locked
      - run: python -m uv run --extra app pytest tests/unit tests/invariants -v
      - run: python -m uv run ruff check .
```

- [ ] **Step 3: Run every suite and record the evidence**

Run, in order:
- `python -m uv run --extra app pytest tests/unit tests/invariants`
- `python -m uv run ruff check .`
- `bash scripts/engine-tests.sh -v`
- `python -m uv run --extra app qcw engine build --json`
- `QCW_DOCKER_TESTS=1 python -m uv run --extra app pytest tests/docker -v`

Expected: every suite passes. Write `docs/evidence/plan-2a-test-run.md` with the date, the commit, the image IDs from `qcw engine build --json` and `docker image inspect --format "{{.Id}}" qcw-engine-test:dev`, and a table with one row per suite giving the command and its pass, skip and time summary, in the form of `docs/evidence/plan-1-test-run.md`.

- [ ] **Step 4: Update the roadmap**

In `docs/superpowers/plans/2026-11-23-roadmap.md`, replace the row that begins `| 2. Projects, jobs and the service |` with:

```markdown
| 2a. Job store and scheduler | Project folders, the rebuildable SQLite index, immutable records and the event log, the forward-only job state machine, the scheduler (queues with concurrency limits, priorities and reordering, delayed starts, run windows, dependencies, approvals as holds), the job manager with persistent cancels and restart reconciliation, and the engine-image and executor items carried from the Plan 1 review. | 3, 4 (storage, scheduling, error handling), 7 | 1 |
| 2b. Service, API and command line | The background service (starts with the computer, prevents sleep, desktop and email notifications), the FastAPI HTTP API with live updates and its OpenAPI schema, local authentication, approvals, and the full command line with `--json` schemas, actor labels and the agent guide. | 3, 4 (components, agents), 7 | 2a |
```

Under "Carried into Plan 2 from the Plan 1 final review", add at the start of each item the task that handles it, in the form `Plan 2a Task 4:`, using the "Carried items" table of this plan, and replace the Unidecode item with:

```markdown
- Resolved on 2026-11-24: Unidecode (GPL-2.0-or-later), which the runner loads for r2SCAN-3c and ωB97X-3c through basis-set-exchange. basis-set-exchange's own pull request #386 replaces it with the Python standard library, and the engine pin moves to the first basis-set-exchange release that includes it; until then a published engine image meets Unidecode's terms (docs/decisions.md, "Update 2026-11-24").
```

- [ ] **Step 5: Update the README and record the CI decision**

Add these lines to the "Development setup" list in `README.md`, one line each:

```markdown
- Regenerate the basis-set coverage file after any change to the engine pins with `bash scripts/basis-coverage.sh`.
- Continuous integration runs the host tests and lint on Windows, macOS and Linux (`.github/workflows/host-tests.yml`).
```

Append to `docs/decisions.md`:

```markdown
## Host tests run in continuous integration on Windows, macOS and Linux

Decided 2026-11-24 by Claude for the project lead. `.github/workflows/host-tests.yml` runs the host unit and invariant tests and ruff on Ubuntu 24.04, Windows Server 2025 and macOS 15 with Python 3.12 and the locked environment (`uv sync --locked`). The background service in Plan 2b has code for each operating system, and the RDKit embedding hash (`test_ethanol_embedding_matches_the_locked_rdkit_version`) needed a Linux run (Plan 1 final review). Engine and Docker tests stay on the development machine, because hosted runners have no NVIDIA GPU; the containerised Slurm cluster joins continuous integration in Plan 3.
```

- [ ] **Step 6: Commit**

```bash
git add .github/workflows/host-tests.yml tests/invariants/test_invariants.py docs/evidence/plan-2a-test-run.md docs/superpowers/plans/2026-11-23-roadmap.md README.md docs/decisions.md
git commit -m "Add the job-state and storage invariants, run host tests on three operating systems, and record the Plan 2a test run"
```

- [ ] **Step 7: Read the first CI run (after the project lead pushes the branch)**

Ask the project lead before pushing. After the push, run `gh run list --workflow host-tests.yml --limit 1` and `gh run view <run id> --log | grep -E "test_ethanol_embedding|passed|failed"`.
Expected: all three jobs pass, including `test_ethanol_embedding_matches_the_locked_rdkit_version` on `ubuntu-24.04`. Add the run's URL and result to `docs/evidence/plan-2a-test-run.md`. If the ethanol hash differs on Linux or macOS, stop and report it to the project lead: it means RDKit embeds the same SMILES into different starting geometries on different operating systems, which affects reproducibility, and the fix needs his decision.

---

## Self-review notes

**Spec coverage for plan 2a.**

| Spec requirement | Task |
|---|---|
| Project folders, immutable records, globally unique identifiers (section 4, Storage) | 6, 7 |
| SQLite as a rebuildable search index behind one storage interface | 7 |
| Job state history with timestamps, forward-only states, PSI/J model (sections 3, 4) | 5 |
| Queues per target with concurrency limits, reordering and priorities (section 3, Scheduling) | 8, 9, 10 |
| Delayed starts for a job or job set; a target that owns delayed starts | 9, 10 (`reschedule_set`) |
| Run windows | 8, 9 |
| Dependencies between jobs and between job sets | 9, 10 |
| A start time that passed while the computer was off starts on resume with a stated reason | 10 |
| Error handling: app restart, container vanished, disk full | 4, 10, 11 |
| Approvals as a hold, with approve and reject | 5, 9, 10 (limits and the browser-only approval route are Plan 2b) |
| Actor label and route on every job and edit | 5, 10, 12 |
| Invariants: state forward, dropped connection, restart reconciliation, last confirmed, scheduling, dependency failure, concurrency, index deletion, route recorded | 4, 7, 9, 12 |
| Carried items from the Plan 1 review | 1, 2, 3, 4, 10, 12 (table above) |

**Left to Plan 2b by design:** the service process, autostart, sleep prevention, notifications (the manager produces `Notice` objects), the HTTP API and authentication, approval limits and the browser-only approval, the command line for every operation, the JSON schemas and the agent guide.

**Documented limits introduced here:** composed Pople basis names are checked for elements by the engine, not the host; the auxiliary density-fitting basis is not checked on the host; a project folder that moves must be registered again; a crash between writing a job set's jobs and its set file leaves jobs that name a missing set; an adopted container's GPU device is not counted; a container cancelled in its last moments can leave its result file on disk while the job shows as cancelled; queue positions use floating-point midpoints, which lose resolution after about fifty moves into the same gap.
