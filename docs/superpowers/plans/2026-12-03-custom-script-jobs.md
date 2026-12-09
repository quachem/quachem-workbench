# Script Jobs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A researcher runs their own PySCF script as a workbench job on any target, from the New job form, the job file or the HTTP API. The script runs in the engine image with no network, sees only its own job folder, and cannot change its script or inputs. The job goes through the existing queues, approvals, schedules, job sets, notifications, cancel and copy-back, and its result records the script, its inputs, its log, its output files, the values it reported and the engine versions.

**Architecture:** A job holds either a resolved calculation or a `ScriptJob` (`core/script.py`). The job folder keeps the script text in `job.json` and the input files beside it; the bundle carries `script/`, `inputs/` and `structure/`. The executors mount the bundle read-only with only `output/` writable and no kernel-cache volume. Inside the container, the runner (`runner/script.py`) runs the script as a child process, enforces the time limit, and writes a `ScriptResult` (`core/script_result.py`) to `output/result.json`. A standard-library helper module, `qcw_script`, lets the script report energies, structures, values and progress. The service, command line and interface show script results with the label "Computed by your script".

**Tech Stack:** Python 3.12, pydantic, Typer, FastAPI, pytest; the engine image built from `container/engine/Dockerfile` (PySCF 2.15.1, GPU4PySCF 1.9.2); React 19, Vitest and Testing Library.

## When this plan starts

The plan does not depend on the UV-Vis, NMR or transition-state plans, and it can run beside them. It touches `JobSpec`, `JobBundle`, `runner/run.py` and the New job form, which those plans also change, so before Task 1 and before each task that names one of those files:

```bash
git fetch && git rebase origin/main
python -m uv run --extra app pytest tests/unit tests/invariants -q
```

Read the merged code first and use its actual names where they differ from this plan's.

## Requirements this plan follows

- Design: `docs/superpowers/specs/2026-12-03-custom-script-jobs-design.md`, including its "Decisions", which the developer made on 2026-12-08.
- `docs/spec.md` (sections 3, 4 and 7), `docs/decisions.md` ("The engine image and the local executor", "Remote commands", "Pyxis and enroot on Slurm", "Job memory", "Live progress of running jobs", "The local HTTP API trusts the token file and browser sessions", "The HTTP API contract and its request size limits", "Agent-labelled jobs and automation hosts"), `docs/principles.md`.

## Global Constraints

- **Runtime dependencies.** The helper uses only the standard library. The developer approved CodeMirror 6 for the script editor on 2026-12-08: add only the packages the editor needs (`@codemirror/state`, `@codemirror/view`, `@codemirror/commands`, `@codemirror/language`, `@codemirror/lang-python` and what they require), check each licence in its repository and record it in `docs/decisions.md`, and keep the bundle budget test passing, raising the budget only with a recorded reason. Any other new Python or npm runtime dependency stops the task and goes to the developer ("I'd like to add X because it gives us Y").
- **Container isolation for every script job, on every runtime:** no network (whatever `isolate_network` says), the bundle mounted read-only, only `output/` writable, no `/cache` mount, `HOME=/tmp` and `CUPY_CACHE_DIR=/tmp/qcw-cupy`. Docker adds `--read-only --tmpfs /tmp:rw,exec,size=8g`. Preset jobs keep their current commands byte for byte; every existing executor and job-script test passes unchanged.
- **Approval (changed by the developer on 2026-12-08):** a script job with an actor label waits for approval on every route while the setting `Settings.agent_script_approval` is `True`, its default. The researcher can turn it off ("Don't ask me to approve scripts my agents submit") in Settings, or with the checkbox "Don't ask again for scripts from my agents" next to Approve on an agent script's approval (the Approvals screen, the job page and the notification bell's approval item), which applies when they click Approve. Turning it off needs a browser session and is refused for any request that carries an actor label; turning it back on is allowed to any credential (`qcw settings agent-script-approval on`, and `off` prints that only the workbench window can do that). The administrator policy file can force it on (`"agent_script_approval": true`) or switch script jobs off; the researcher's setting cannot override either. A job whose approval was skipped under the setting records it (`JobSpec.approval_skipped = "agent_script_approval_off"`), and the job page, Jobs list and approvals show it. The setting `ApprovalLimits.scripts_from_cli` (default `False`) still holds every command-line script, labelled or not. Only a browser session approves.
- **Switch:** `Settings.script_jobs` (default `True`) and the policy file. Turning off is allowed to any credential; turning on needs a browser session and is refused while the policy file turns them off.
- **Limits (provisional, "chosen to fit the 16 MB request limit with base64 encoding"):** script ≤ 256 KiB UTF-8, ≤ 20 input files, ≤ 10 MiB of inputs together, names matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$`, script name ending in `.py`. Time limit 1440 minutes by default (provisional, "a safety stop, not a measured figure"), 1 to 10080. Report: ≤ 10,000 lines read, ≤ 100 structures, labels ≤ 120 characters.
- **Trust label:** every script result shown, printed or exported carries "Computed by your script"; script energies never enter a set comparison, a minimum marking or the methods paragraph's method sentence.
- **Result schema:** preset results keep schema version 2 and their model; a script result is a separate model with `kind = "script"` and `schema_version = 1`. `ProgressRecord` gains `stage = "script"` and `message`; it stays version 1 because the app and the image ship together, and the decision record says so.
- **Engine image:** this plan changes the image (the `qcw_script` package). Rebuild it with `qcw engine build` before engine tests; record the new image ID in the evidence of Task 17.
- **Engine tests run in the engine image on the local GPU** with `bash scripts/engine-tests.sh <paths> -v`. Never on a rented GPU without the developer's approval of that run.
- **Voice rules** for interface text, messages, docs and commits: keep the true actor; literal verbs for software; no staged antitheses; complete sentences; no performative candor.
- **Tests** cover data handling, job state and security; layout and wording are checked by eye. Each test is named for one behaviour and its outcome, with visible fixtures and literal expected values. New guarantees go into `tests/invariants/test_invariants.py` and `web/app/src/invariants/invariants.test.tsx`.
- **API changes:** regenerate `docs/api/openapi.json` (`python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`), run `npm run gen:api` in `web/app`, update `web/app/src/api/port.ts`, `http.ts` and `mock/mockApi.ts`, add routes to `ROUTES` in `tests/unit/test_api_contract.py`, regenerate `docs/schemas` (`python -m uv run --extra app qcw schemas --write docs/schemas`). A new CLI command or option needs `python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json` and an entry in `cli/coverage.py`.
- **Git:** work on branch `custom-script-jobs`, one commit per task, staged by explicit path. Commit with `git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit`, no co-author trailer and no "Generated with" footer. Never `git stash`. Push and open a pull request at the end.

## Commands used in every task

- Host tests: `python -m uv run --extra app pytest tests/unit tests/invariants -q` (one test: add the file and `-k <name>`).
- Docker integration tests: `python -m uv run --extra app pytest tests/docker -q`.
- Slurm test cluster: `bash scripts/slurm-test-cluster.sh up`, then `python -m uv run --extra app pytest tests/slurm_cluster -q`.
- Engine tests: `bash scripts/engine-tests.sh tests/engine/<file>.py -v`.
- Interface: `npm test` in `web/app` (one file: `npx vitest run src/path/file.test.tsx`); `npm run build` in `web`.
- Lint: `python -m uv run --extra app ruff check src tests scripts` and `npm run typecheck` in `web/app`.

## File structure

| File | Responsibility |
|---|---|
| `src/qchem_workbench/core/script.py` (create) | `ScriptRequest`, `ScriptInput`, `ScriptJob`, limits, `resolve_script()`. |
| `src/qchem_workbench/core/inputfile.py` (modify) | The `[script]` table; molecules optional for a script. |
| `src/qchem_workbench/jobs/model.py`, `core/bundle.py` (modify) | `JobSpec.script`, `JobBundle.script`, optional `calculation` and `molecule`, `write_script_files()`. |
| `src/qchem_workbench/core/gpu.py` (modify) | `job_wants_gpu(calculation, script)`. |
| `src/qchem_workbench/core/script_result.py` (create) | `ScriptResult`, `ScriptProvenance`, report models, `read_job_result()`. |
| `src/qcw_script/__init__.py` (create) | The helper module. |
| `src/qchem_workbench/core/progress.py` (modify) | Stage `"script"` and `message`. |
| `src/qchem_workbench/runner/script.py` (create), `runner/run.py` (modify) | Run a script job. |
| `src/qchem_workbench/executors/local.py`, `remote/jobscript.py`, `executors/ssh.py`, `executors/slurm.py` (modify) | The isolated container line and the stage-in files. |
| `src/qchem_workbench/jobs/approval.py` (modify) | `script_reasons()`, `ApprovalLimits.scripts_from_cli`. |
| `src/qchem_workbench/service/policy.py` (create), `service/settings.py`, `jobs/scheduler.py`, `jobs/manager.py` (modify) | The switch, the policy file, the hold. |
| `src/qchem_workbench/api/app.py`, `api/models.py`, `api/scripts.py` (create) | Submission, results, files, script, templates. |
| `src/qchem_workbench/executors/stub.py` (modify) | Stand-in script results. |
| `src/qchem_workbench/script_templates/*.py` (create) | Four templates. |
| `src/qchem_workbench/cli/main.py`, `cli/job_cmds.py`, `cli/script_cmds.py` (create), `cli/guide.md` | Commands. |
| `src/qchem_workbench/core/methods_text.py`, `storage/archive.py`, `storage/paper.py`, `api/downloads.py` (modify) | Methods sentence and exports. |
| `web/app/src/submit/ScriptStep.tsx` (create), `submit/jobInput.ts`, `screens/SubmitScreen.tsx` | The New job form. |
| `web/app/src/results/ScriptResultView.tsx` (create), `screens/JobScreen.tsx`, `screens/JobList.tsx`, `screens/ApprovalsScreen.tsx`, `screens/SetScreen.tsx`, `screens/SettingsScreen.tsx` | Job page, lists, approvals, sets, settings. |

---

## Task 1: Probe the mounts and environment the design relies on

The design assumes five behaviours. Check each in the engine image before any code depends on it.

**Files:**
- Create: `docs/evidence/2026-12-03-script-jobs-probe/README.md`, `probe.sh`, `probe.py`

- [ ] **Step 1: Write `probe.py`** (runs inside the container) that prints one line per check:

```python
import os, socket, subprocess, sys
from pathlib import Path

def check(name, fn):
    try:
        print(f"{name}: {fn()}")
    except Exception as exc:
        print(f"{name}: {type(exc).__name__}: {exc}")

check("bundle.json writable", lambda: Path("/bundle/bundle.json").open("a").close() or "yes")
check("output writable", lambda: Path("/bundle/output/x").write_text("x") and "yes")
check("network", lambda: socket.create_connection(("1.1.1.1", 53), timeout=3) and "open")
check("/tmp writable", lambda: Path("/tmp/x").write_text("x") and "yes")
check("image writable", lambda: Path("/opt/venv/x").write_text("x") and "yes")
from pyscf import lib
check("PYSCF_MAX_MEMORY", lambda: lib.param.MAX_MEMORY)
check("child sees env", lambda: subprocess.run([sys.executable, "-c",
      "import os;print(os.environ['PYSCF_MAX_MEMORY'])"], capture_output=True, text=True).stdout)
```

- [ ] **Step 2: Write `probe.sh`** that builds a bundle folder with `bundle.json` and `output/`, then runs the image four ways and saves each output: Docker as the plan's local command (`--network none --read-only --tmpfs /tmp:rw,exec,size=8g -v B:/bundle:ro -v B/output:/bundle/output -e HOME=/tmp -e CUPY_CACHE_DIR=/tmp/qcw-cupy -e PYSCF_MAX_MEMORY=1234 --entrypoint python <id> /probe/probe.py`); the same with `--gpus all` and a CuPy kernel compile (`python -c "import cupy; cupy.arange(10).sum()"`) to show the private cache works; Apptainer in the Slurm test cluster (`apptainer run --containall --cleanenv --net --network none --bind B:/bundle:ro --bind B/output:/bundle/output ...`) if the cluster image has Apptainer, otherwise record that it is checked in Task 17; and the enroot mount string `B:/bundle:ro,B/output:/bundle/output` checked against the Pyxis documentation of `--container-mounts` flags.

- [ ] **Step 3: Run it** on the development machine (Docker Desktop with WSL2) and in the Slurm test cluster:

```bash
bash docs/evidence/2026-12-03-script-jobs-probe/probe.sh > docs/evidence/2026-12-03-script-jobs-probe/probe-local.txt 2>&1
```

Expected: `bundle.json writable: PermissionError`/`OSError: [Errno 30] Read-only file system`, `output writable: yes`, `network: OSError`, `/tmp writable: yes`, `image writable: OSError`, `PYSCF_MAX_MEMORY: 1234`, `child sees env: 1234`, and the CuPy line ends without error. If any line differs, stop and tell the developer which assumption failed; the design's isolation depends on it.

- [ ] **Step 4: Write the README** (what was run, on which image ID, the outcome of each check) and commit:

```bash
git add docs/evidence/2026-12-03-script-jobs-probe
git commit -m "Probe the script-job container: a read-only bundle with a writable output folder, no network, a private kernel cache and PYSCF_MAX_MEMORY reaching a child process"
```

## Task 2: The script job model and its limits

**Files:**
- Create: `src/qchem_workbench/core/script.py`
- Test: `tests/unit/test_script_model.py`

**Interfaces:**
- Produces:

```python
SCRIPT_MAX_BYTES = 256 * 1024
INPUTS_MAX_FILES = 20
INPUTS_MAX_BYTES = 10 * 1024 * 1024
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
RESERVED_INPUT_NAMES = frozenset({"structure.xyz", "structure.json"})
DEFAULT_TIME_LIMIT_MINUTES = 1440  # provisional: a safety stop, not a measured figure
MAX_TIME_LIMIT_MINUTES = 10080

class ScriptRequest(BaseModel):          # the [script] table
    model_config = ConfigDict(extra="forbid")
    file: str
    inputs: list[str] = Field(default_factory=list, max_length=INPUTS_MAX_FILES)
    device: Literal["cpu", "gpu"] = "cpu"
    time_limit_minutes: int | None = Field(default=None, ge=1, le=MAX_TIME_LIMIT_MINUTES)

class ScriptInput(BaseModel):            # frozen
    name: str
    bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

class ScriptJob(BaseModel):              # frozen, extra="forbid"
    name: str
    text: str
    sha256: str
    inputs: tuple[ScriptInput, ...] = ()
    device: Literal["cpu", "gpu"]
    time_limit_minutes: ResolvedSetting

def resolve_script(request: ScriptRequest, script_text: str,
                   inputs: Mapping[str, bytes]) -> ScriptJob
```

`resolve_script` checks every limit and raises `InputError` with a sentence that names the file and the limit, hashes the script's UTF-8 bytes and each input, and resolves the time limit as a `ResolvedSetting` (`origin="user"`, `"Set in the job input"`, or `origin="default"`, provisional, source `"Workbench default: a safety stop for a script that does not end, not a measured figure; provisional"`). `ScriptJob` validates that `sha256` matches `text`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_script_model.py
import hashlib

import pytest

from qchem_workbench.core.errors import InputError
from qchem_workbench.core.script import ScriptJob, ScriptRequest, resolve_script

HELLO = "print('hello')\n"
HELLO_SHA = hashlib.sha256(HELLO.encode()).hexdigest()


def test_a_script_resolves_with_its_hash_the_cpu_and_the_provisional_one_day_limit():
    job = resolve_script(ScriptRequest(file="run.py"), HELLO, {})
    assert (job.name, job.sha256, job.device, job.time_limit_minutes.value,
            job.time_limit_minutes.provisional) == ("run.py", HELLO_SHA, "cpu", 1440, True)


def test_each_input_is_recorded_with_its_size_and_hash():
    job = resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"]), HELLO, {"a.csv": b"1,2\n"})
    assert job.inputs[0].model_dump() == {
        "name": "a.csv", "bytes": 4, "sha256": hashlib.sha256(b"1,2\n").hexdigest()}


def test_a_time_limit_from_the_job_file_is_marked_as_the_researchers():
    job = resolve_script(ScriptRequest(file="run.py", time_limit_minutes=60), HELLO, {})
    assert (job.time_limit_minutes.value, job.time_limit_minutes.origin) == (60, "user")


@pytest.mark.parametrize("name", ["../x.py", "a/b.py", ".hidden.py", "run.txt", "x" * 101 + ".py"])
def test_a_script_name_outside_the_allowed_form_is_refused(name):
    with pytest.raises(InputError, match="letters, digits"):
        resolve_script(ScriptRequest(file=name), HELLO, {})


def test_a_script_over_256_kib_is_refused_with_the_limit_named():
    with pytest.raises(InputError, match="256 KiB"):
        resolve_script(ScriptRequest(file="run.py"), "#" * (256 * 1024 + 1), {})


def test_inputs_over_10_mib_together_are_refused():
    big = {f"f{i}.bin": b"0" * (3 * 1024 * 1024) for i in range(4)}
    with pytest.raises(InputError, match="10 MiB"):
        resolve_script(ScriptRequest(file="run.py", inputs=list(big)), HELLO, big)


def test_an_input_named_like_the_structure_file_is_refused():
    with pytest.raises(InputError, match="structure.xyz"):
        resolve_script(ScriptRequest(file="run.py", inputs=["structure.xyz"]), HELLO,
                       {"structure.xyz": b""})


def test_an_input_named_in_the_table_but_not_sent_is_refused():
    with pytest.raises(InputError, match="a.csv"):
        resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"]), HELLO, {})


def test_a_script_job_whose_hash_does_not_match_its_text_is_refused():
    job = resolve_script(ScriptRequest(file="run.py"), HELLO, {})
    with pytest.raises(ValueError, match="SHA-256"):
        ScriptJob.model_validate({**job.model_dump(), "text": "print(2)\n"})
```

- [ ] **Step 2: Run them to see them fail** (`ModuleNotFoundError`). **Step 3: Implement** `core/script.py`. **Step 4: Run the file, then the host suite** (PASS). **Step 5: Commit**

```bash
git add src/qchem_workbench/core/script.py tests/unit/test_script_model.py
git commit -m "Add the script job model: the script and its inputs with sizes and SHA-256, the device, a provisional one-day time limit, and limits that fit the API's request size"
```

## Task 3: The `[script]` table in the job file

**Files:**
- Modify: `src/qchem_workbench/core/inputfile.py`, `src/qchem_workbench/cli/job_cmds.py` (`read_input`)
- Test: `tests/unit/test_inputfile.py` (add)

**Interfaces:**
- `JobInput` gains `script: ScriptRequest | None = None`; `calculation: CalculationRequest | None`; `molecules: list[MoleculeSpec]` with `min_length=0`. A model validator requires exactly one of `calculation` and `script`, and at least one molecule for a calculation.
- `parse_job_input(text, source, *, base_dir=None, files=None, script_files=None)`: `script_files: Mapping[str, bytes]` holds the script and its inputs when the input arrived as text; with `base_dir`, the files are read from that folder.
- `script_payload(job: JobInput) -> tuple[str, dict[str, bytes]]`: the script text and the input bytes, read from `base_dir` or taken from `script_files`.
- `read_input(path, as_json, device)` in `cli/job_cmds.py` returns `(text, files, script_files)`; `script_files` maps each name to base64 text for the request body.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_inputfile.py (add)
def test_a_job_file_with_a_script_table_and_no_molecule_is_read(tmp_path):
    (tmp_path / "run.py").write_text("print(1)\n")
    job = load_job_input(_write(tmp_path, '[script]\nfile = "run.py"\n'))
    assert (job.script.file, job.calculation, job.molecules) == ("run.py", None, [])


def test_a_job_file_with_both_calculation_and_script_is_refused(tmp_path):
    with pytest.raises(InputError, match=r"either \[calculation\] or \[script\]"):
        load_job_input(_write(tmp_path, '[calculation]\ntask = "opt"\n[script]\nfile = "r.py"\n'
                                        '[[molecule]]\nname = "w"\nsmiles = "O"\n'))


def test_a_calculation_still_needs_a_molecule(tmp_path):
    with pytest.raises(InputError, match="at least one"):
        load_job_input(_write(tmp_path, '[calculation]\ntask = "opt"\n'))


def test_the_script_and_its_inputs_are_read_from_the_job_files_folder(tmp_path):
    (tmp_path / "run.py").write_text("print(1)\n")
    (tmp_path / "a.csv").write_bytes(b"1\n")
    job = load_job_input(_write(tmp_path, '[script]\nfile = "run.py"\ninputs = ["a.csv"]\n'))
    assert script_payload(job) == ("print(1)\n", {"a.csv": b"1\n"})


def test_a_script_sent_as_text_is_never_read_from_disk(tmp_path):
    (tmp_path / "run.py").write_text("print('disk')\n")
    job = parse_job_input('[script]\nfile = "run.py"\n', Path("the job input"),
                          script_files={"run.py": b"print('sent')\n"})
    assert script_payload(job)[0] == "print('sent')\n"


def test_a_script_that_is_not_utf8_is_refused_with_its_name(tmp_path):
    job = parse_job_input('[script]\nfile = "run.py"\n', Path("x"),
                          script_files={"run.py": b"\xff\xfe"})
    with pytest.raises(InputError, match="run.py is not UTF-8"):
        script_payload(job)
```

(`_write(tmp_path, text)` writes `job.toml` and returns its path; add it if the file lacks one.)

- [ ] **Step 2: Fail. Step 3: Implement.** The unknown-section message becomes "a job input has [calculation] or [script], and [[molecule]]". **Step 4: Host suite** (PASS; the existing input tests keep passing). **Step 5: Commit**

```bash
git add src/qchem_workbench/core/inputfile.py src/qchem_workbench/cli/job_cmds.py tests/unit/test_inputfile.py
git commit -m "Read a [script] table in the job file, with the script and its inputs from the file's folder or from the request, and molecules optional for a script"
```

## Task 4: Script jobs in the job record and the bundle

**Files:**
- Modify: `src/qchem_workbench/jobs/model.py`, `src/qchem_workbench/core/bundle.py`, `src/qchem_workbench/core/gpu.py`, `src/qchem_workbench/storage/folders.py`, `src/qchem_workbench/jobs/manager.py` (`submit`, `_start`)
- Test: `tests/unit/test_script_bundle.py`

**Interfaces:**

```python
# jobs/model.py
class JobSpec(BaseModel):
    molecule: Molecule | None            # None only for a script job without a molecule
    calculation: ResolvedCalculation | None
    script: ScriptJob | None = None
    # validator: exactly one of calculation and script; a calculation needs a molecule
    @property
    def kind(self) -> Literal["calculation", "script"]

# core/bundle.py
SCRIPT_DIR, INPUTS_DIR, STRUCTURE_DIR = "script", "inputs", "structure"
class JobBundle(BaseModel):              # same fields made optional, plus script: ScriptJob | None
    def files(self, inputs: Mapping[str, bytes]) -> dict[str, bytes]
        # {"script/run.py": ..., "inputs/a.csv": ..., "structure/structure.xyz": ...,
        #  "structure/structure.json": ...}; {} for a calculation
def write_bundle_files(directory: Path, files: Mapping[str, bytes]) -> None  # mode 0o644, refuses overwrite with different bytes

# core/gpu.py
def job_wants_gpu(calculation: ResolvedCalculation | None, script: ScriptJob | None) -> bool

# storage/folders.py
INPUTS_FOLDER = "script-inputs"
def write_script_inputs(self, job_id: str, inputs: Mapping[str, bytes]) -> None   # inside create_jobs' staging
def script_inputs(self, job_id: str) -> dict[str, bytes]                          # checks each SHA-256 against the spec
```

`structure.xyz` is XYZ text with the molecule's name as its comment line; `structure.json` is `{"elements", "coordinates_angstrom", "charge", "multiplicity", "name"}`. `SubmissionRequest` gains `script: ScriptJob | None` and `script_inputs: Mapping[str, bytes]`, with `calculation` optional; `NewJob.molecule` may be `None` (one job, no structure). `_start` builds the bundle with the script, writes `write_bundle_files(bundle_dir, bundle.files(storage.script_inputs(job_id)))`, and creates `bundle_dir/output` for a script job before `executor.submit`. Every call of `calculation_wants_gpu(x.calculation)` becomes `job_wants_gpu(x.calculation, x.script)` (`grep -rn calculation_wants_gpu src`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_script_bundle.py
import hashlib
import json

import pytest

from qchem_workbench.core.bundle import JobBundle, write_bundle_files
from qchem_workbench.core.gpu import job_wants_gpu
from qchem_workbench.core.script import ScriptRequest, resolve_script

SCRIPT = resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"], device="gpu"),
                        "print(1)\n", {"a.csv": b"x"})


def test_a_script_bundle_writes_its_script_inputs_and_structure(water, image, tmp_path):
    bundle = JobBundle(job_id="j", created_at=NOW, molecule=water, calculation=None,
                       script=SCRIPT, image=image)
    files = bundle.files({"a.csv": b"x"})
    assert sorted(files) == ["inputs/a.csv", "script/run.py", "structure/structure.json",
                             "structure/structure.xyz"]
    assert json.loads(files["structure/structure.json"])["elements"] == ["O", "H", "H"]


def test_a_script_bundle_without_a_molecule_has_no_structure_folder(image):
    bundle = JobBundle(job_id="j", created_at=NOW, molecule=None, calculation=None,
                       script=SCRIPT, image=image)
    assert "structure/structure.xyz" not in bundle.files({"a.csv": b"x"})


def test_an_input_whose_bytes_differ_from_the_recorded_hash_is_refused(image):
    bundle = JobBundle(job_id="j", created_at=NOW, molecule=None, calculation=None,
                       script=SCRIPT, image=image)
    with pytest.raises(ValueError, match="a.csv"):
        bundle.files({"a.csv": b"changed"})


def test_a_bundle_needs_a_calculation_or_a_script_and_not_both(water, image, calc):
    with pytest.raises(ValueError, match="calculation or a script"):
        JobBundle(job_id="j", created_at=NOW, molecule=water, calculation=calc, script=SCRIPT,
                  image=image)


def test_a_gpu_script_wants_the_gpu_and_a_cpu_script_does_not():
    cpu = SCRIPT.model_copy(update={"device": "cpu"})
    assert (job_wants_gpu(None, SCRIPT), job_wants_gpu(None, cpu)) == (True, False)


def test_a_script_jobs_inputs_are_saved_once_and_read_back_by_hash(env):
    job = env.submit_script("run.py", "print(1)\n", inputs={"a.csv": b"x"})
    assert env.storage.script_inputs(job.job_id) == {"a.csv": b"x"}


def test_a_changed_input_in_the_job_folder_is_refused_when_the_job_starts(env):
    job = env.submit_script("run.py", "print(1)\n", inputs={"a.csv": b"x"})
    (env.storage.job_path(job.job_id) / "script-inputs" / "a.csv").write_bytes(b"y")
    with pytest.raises(ValueError, match="a.csv"):
        env.storage.script_inputs(job.job_id)


def test_write_bundle_files_never_replaces_a_file_with_other_bytes(tmp_path):
    write_bundle_files(tmp_path, {"script/run.py": b"a"})
    with pytest.raises(FileExistsError):
        write_bundle_files(tmp_path, {"script/run.py": b"b"})
```

(`NOW`, `image` and `calc` come from the existing fixtures in `tests/conftest.py`; `env.submit_script` is a helper added to the manager test environment in `tests/conftest.py` that builds a `SubmissionRequest` with a script.)

- [ ] **Step 2: Fail. Step 3: Implement.** **Step 4: Host suite** (PASS, with every existing test unchanged). **Step 5: Commit**

```bash
git add src/qchem_workbench/jobs/model.py src/qchem_workbench/core/bundle.py src/qchem_workbench/core/gpu.py src/qchem_workbench/storage/folders.py src/qchem_workbench/jobs/manager.py tests/conftest.py tests/unit/test_script_bundle.py
git commit -m "Record a script job's script in its job record and its inputs in its folder, checked by SHA-256, and write the script, inputs and structure into its bundle"
```

## Task 5: Every reader of a job record handles a script job

**Files:**
- Modify: each file that `grep -rn "spec\.calculation\|spec\.molecule\|\.calculation\.\(value\|task\|settings\|uv_vis\)" src/qchem_workbench --include=*.py` lists outside `runner/` and `validation/`, including `storage/index.py`, `service/notify.py`, `cli/activity.py`, `api/models.py` (`job_out`), `api/summary.py`, `api/sets.py`, `jobs/manager.py` (`_notify_ended`, `_target_views`).
- Test: `tests/unit/test_script_readers.py`

**Interfaces:**
- `JobOut` gains `kind: Literal["calculation", "script"]` and `script: ScriptSummaryOut | None` (`name`, `sha256`, `device`, `inputs: list[str]`, `time_limit_minutes`); its calculation fields become nullable for a script job.
- The index gains a `kind` column (rebuilt from the folders, as every index change is).
- A job set of script jobs has `comparison = None` and `kind = "script"` in `SetOut`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_script_readers.py
def test_a_script_job_is_listed_with_its_kind_and_script_name(client, env):
    job = env.submit_script("scan.py", "print(1)\n")
    out = client.get(f"/api/v1/jobs/{job.job_id}").json()
    assert (out["kind"], out["script"]["name"], out["calculation"]) == ("script", "scan.py", None)


def test_the_index_rebuilt_from_the_folders_keeps_a_script_jobs_kind(env):
    job = env.submit_script("scan.py", "print(1)\n")
    env.storage.rebuild_index()
    assert env.storage.views(kind="script")[0].spec.job_id == job.job_id


def test_a_finished_script_job_sends_a_notice_without_an_energy(env, notices):
    job = env.run_script_to_end("scan.py", "print(1)\n")
    assert notices[-1].title == "Job finished" and "hartree" not in notices[-1].body


def test_a_set_of_script_jobs_has_no_energy_comparison(client, env, water, methane):
    set_id = env.submit_script("scan.py", "print(1)\n", molecules=[water, methane]).spec.set_id
    out = client.get(f"/api/v1/sets/{set_id}").json()
    assert (out["kind"], out["comparison"]) == ("script", None)
```

Write one test like these for each file the grep lists, named for what that reader does with a script job.

- [ ] **Step 2: Fail. Step 3: Implement**, file by file. **Step 4: Regenerate the OpenAPI document and schemas, host suite** (PASS). **Step 5: Commit**

```bash
git add -u src tests docs/api docs/schemas && git add tests/unit/test_script_readers.py
git commit -m "Show script jobs in job lists, the index, notices, activity lines and job sets, with their kind and script name and no energy comparison"
```

## Task 6: The script result

**Files:**
- Create: `src/qchem_workbench/core/script_result.py`
- Modify: `src/qchem_workbench/jobs/manager.py` (`_settle`, `_settle_cancelled`), every caller of `read_result` that reads a job's own result (`grep -rn read_result src`)
- Test: `tests/unit/test_script_result.py`

**Interfaces:**

```python
ScriptFailureReason = Literal["script_exited_with_error", "script_time_limit",
                              "script_wrote_reserved_file", "script_not_started",
                              "device_unavailable", "gpu_unavailable",
                              "engine_patch_record_invalid"]

class ScriptFailure(BaseModel):          # reason, message, exit_code: int | None, log_tail: tuple[str, ...]
class ReportedEnergy(BaseModel):         # label, energy_hartree, method: str | None
class ReportedStructure(BaseModel):      # label, elements, coordinates_angstrom, charge, multiplicity
    def molecule(self) -> Molecule       # raises ValueError with the reason when v1 refuses it
class ReportedValue(BaseModel):          # label, value: float | int | str | bool, unit: str | None
class Reported(BaseModel):               # energies, structures, values (tuples)
class OutputFile(BaseModel):             # path (relative to output/files), bytes, sha256
class ScriptProvenance(BaseModel):
    workbench_version: str
    engine_versions: dict[str, str]
    python_packages: dict[str, str]      # every installed distribution, name -> version
    python_version: str
    image: EngineImage
    engine_patches: tuple[EnginePatch, ...]
    device: Literal["cpu", "gpu"] | None
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    memory: EngineMemory | None
    script: ScriptInput                  # the script's name, size and SHA-256
    inputs: tuple[ScriptInput, ...]
    molecule_hash: str | None
    time_limit_minutes: int
    network: Literal["none"] = "none"
    target: str
    route: Literal["cli", "interface"]
    actor: str | None
    started_at: datetime
    finished_at: datetime

class ScriptResult(BaseModel):           # frozen, extra="forbid"
    kind: Literal["script"] = "script"
    schema_version: Literal[1] = 1
    result_id: str
    job_id: str
    status: Literal["completed", "failed"]
    exit_code: int | None
    failure: ScriptFailure | None
    reported: Reported
    files: tuple[OutputFile, ...]
    warnings: tuple[str, ...]
    provenance: ScriptProvenance
    # validator: failed <=> failure; completed => exit_code == 0

TRUST_LABEL = "Computed by your script"
AnyResult = Result | ScriptResult
def read_job_result(path: Path) -> AnyResult   # by the "kind" key: absent -> Result
```

`_settle` records `is_minimum = None` and `imaginary_count = None` for a script result.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_script_result.py
def test_a_preset_result_file_is_read_as_a_result(tmp_path, completed_result):
    write_result(tmp_path / "result.json", completed_result)
    assert type(read_job_result(tmp_path / "result.json")) is Result


def test_a_script_result_file_is_read_as_a_script_result(tmp_path):
    write_result(tmp_path / "result.json", script_result())
    assert read_job_result(tmp_path / "result.json").kind == "script"


def test_a_completed_script_result_has_exit_code_0():
    with pytest.raises(ValueError, match="exit code 0"):
        script_result(status="completed", exit_code=1)


def test_a_failed_script_result_needs_its_failure():
    with pytest.raises(ValueError, match="failure"):
        script_result(status="failed", exit_code=1, failure=None)


def test_a_reported_structure_with_iron_is_kept_but_cannot_start_a_preset_job():
    s = ReportedStructure(label="x", elements=("Fe",), coordinates_angstrom=((0, 0, 0),),
                          charge=0, multiplicity=5)
    with pytest.raises(ValueError, match="Fe"):
        s.molecule()


def test_a_finished_script_job_records_no_minimum_marking(env):
    job = env.run_script_to_end("run.py", "print(1)\n")
    status = env.storage.status(job.job_id)
    assert (status.state, status.outcome, status.is_minimum) == ("finished", "completed", None)
```

(`script_result(**changes)` is a builder added to `tests/helpers.py` with literal values: water's hash, image `sha256:` + `"a" * 64`, one energy `-76.0`, one file `out.txt` of 3 bytes.)

- [ ] **Step 2: Fail. Step 3: Implement.** **Step 4: Host suite** (PASS). **Step 5: Commit**

```bash
git add src/qchem_workbench/core/script_result.py src/qchem_workbench/jobs/manager.py tests/helpers.py tests/unit/test_script_result.py
git add -u src
git commit -m "Add the script result: exit code, reported energies, structures and values, output files with SHA-256, and provenance with every installed package; settle script jobs from it"
```

## Task 7: The `qcw_script` helper module

**Files:**
- Create: `src/qcw_script/__init__.py`
- Modify: `pyproject.toml` (`packages = ["src/qchem_workbench", "src/qcw_script"]`)
- Test: `tests/unit/test_qcw_script.py`

**Interfaces:**

```python
REPORT_VAR, INPUTS_VAR, STRUCTURE_VAR, PROGRESS_VAR = (
    "QCW_SCRIPT_REPORT", "QCW_SCRIPT_INPUTS", "QCW_SCRIPT_STRUCTURE", "QCW_SCRIPT_PROGRESS")

@dataclass(frozen=True)
class Structure:
    name: str | None
    elements: tuple[str, ...]
    coordinates_angstrom: tuple[tuple[float, float, float], ...]
    charge: int
    multiplicity: int
    @property
    def atom(self) -> list[tuple[str, tuple[float, float, float]]]   # PySCF's atom= form
    @property
    def spin(self) -> int                                             # multiplicity - 1

def structure() -> Structure
def input_path(name: str) -> Path
def report_energy(energy_hartree: float, *, label: str, method: str | None = None) -> None
def report_structure(mol_or_atoms, *, label: str, charge: int | None = None,
                     multiplicity: int | None = None) -> None
def report_value(label: str, value, *, unit: str | None = None) -> None
def progress(message: str) -> None
```

In the workbench, the runner sets the four variables. Outside it, `structure()` reads `structure.xyz` (charge 0, multiplicity 1, or the values on its comment line written as `charge=1 multiplicity=2`) from the working folder and raises `FileNotFoundError` with a sentence that says how to provide one; `input_path` returns `Path(name)`; the report functions print `qcw_script: <kind> <label> = <value>`. `report_structure` accepts a PySCF `Mole` (duck-typed: `elements`, `atom_coords(unit="Angstrom")`, `charge`, `spin`) or a list of `(symbol, (x, y, z))`. Each report line is one JSON object with `"type"` (`energy`, `structure`, `value`), written with `flush()` and `os.fsync()`. Labels over 120 characters raise `ValueError` in the script, so the researcher sees it at once.

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_qcw_script.py
import json

import pytest

import qcw_script as qcw

WATER_XYZ = "3\nwater charge=0 multiplicity=1\nO 0 0 0.117\nH 0 0.757 -0.467\nH 0 -0.757 -0.467\n"


def test_report_energy_appends_one_json_line_to_the_report_file(tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_REPORT", str(tmp_path / "r.jsonl"))
    qcw.report_energy(-76.4, label="SCF energy", method="HF/STO-3G")
    assert json.loads((tmp_path / "r.jsonl").read_text()) == {
        "type": "energy", "label": "SCF energy", "energy_hartree": -76.4, "method": "HF/STO-3G"}


def test_outside_the_workbench_a_report_is_printed(capsys, monkeypatch):
    monkeypatch.delenv("QCW_SCRIPT_REPORT", raising=False)
    qcw.report_value("gap", 0.21, unit="hartree")
    assert capsys.readouterr().out == "qcw_script: value gap = 0.21 hartree\n"


def test_structure_reads_the_jobs_structure_file(tmp_path, monkeypatch):
    (tmp_path / "structure.xyz").write_text(WATER_XYZ)
    monkeypatch.setenv("QCW_SCRIPT_STRUCTURE", str(tmp_path / "structure.xyz"))
    s = qcw.structure()
    assert (s.elements, s.charge, s.spin, s.atom[1]) == (
        ("O", "H", "H"), 0, 0, ("H", (0.0, 0.757, -0.467)))


def test_outside_the_workbench_structure_reads_structure_xyz_in_the_working_folder(
        tmp_path, monkeypatch):
    monkeypatch.delenv("QCW_SCRIPT_STRUCTURE", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "structure.xyz").write_text(WATER_XYZ)
    assert qcw.structure().name == "water"


def test_a_job_without_a_molecule_says_so_when_the_script_asks_for_one(monkeypatch, tmp_path):
    monkeypatch.setenv("QCW_SCRIPT_STRUCTURE", "")
    with pytest.raises(FileNotFoundError, match="has no molecule"):
        qcw.structure()


def test_report_structure_takes_a_pyscf_like_molecule(tmp_path, monkeypatch):
    class Mol:
        elements, charge, spin = ["O", "H", "H"], 0, 0
        def atom_coords(self, unit):
            assert unit == "Angstrom"
            return [[0, 0, 0.1], [0, 0.7, -0.4], [0, -0.7, -0.4]]
    monkeypatch.setenv("QCW_SCRIPT_REPORT", str(tmp_path / "r.jsonl"))
    qcw.report_structure(Mol(), label="opt")
    line = json.loads((tmp_path / "r.jsonl").read_text())
    assert (line["elements"], line["multiplicity"]) == (["O", "H", "H"], 1)


def test_a_label_over_120_characters_is_refused_in_the_script():
    with pytest.raises(ValueError, match="120"):
        qcw.report_energy(-1.0, label="x" * 121)


def test_the_helper_imports_only_the_standard_library():
    import ast, sys
    tree = ast.parse(open(qcw.__file__, encoding="utf-8").read())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)
             for a in n.names}
    names |= {n.module.split(".")[0] for n in ast.walk(tree)
              if isinstance(n, ast.ImportFrom) and n.module}
    assert names <= set(sys.stdlib_module_names) | {"__future__"}
```

- [ ] **Step 2: Fail. Step 3: Implement.** **Step 4: Host suite**, then `python -m uv build` and check the wheel holds `qcw_script/__init__.py` (`python -m zipfile -l dist/*.whl | grep qcw_script`). **Step 5: Commit**

```bash
git add src/qcw_script pyproject.toml tests/unit/test_qcw_script.py
git commit -m "Add qcw_script, a standard-library helper that gives a script its structure and inputs and records reported energies, structures, values and progress, and prints them outside the workbench"
```

## Task 8: Progress for script jobs

**Files:**
- Modify: `src/qchem_workbench/core/progress.py`, `src/qcw_script/__init__.py` (`progress`), `cli/activity.py`, `web/app/src/live/*` where stage names map to words
- Test: `tests/unit/test_progress.py` (add)

**Interfaces:** `Stage` gains `"script"`; `ProgressRecord.message: str | None = Field(default=None, max_length=200)`, allowed only with stage `"script"`. `planned_stages("script") == ("script",)`. `qcw_script.progress(message)` appends a `ProgressRecord`-shaped line to `QCW_SCRIPT_PROGRESS` (the runner points it at `output/progress.jsonl`), at most one line per 5 seconds (later calls within 5 s are dropped), with messages cut to 200 characters. Words: stage `script` is "Running your script".

- [ ] **Step 1: Failing tests**

```python
def test_a_script_progress_line_carries_its_message():
    r = ProgressRecord.model_validate_json(
        '{"at":"2026-12-03T10:00:00Z","stage":"script","message":"conformer 3 of 10"}')
    assert (r.stage, r.message) == ("script", "conformer 3 of 10")


def test_a_message_on_a_preset_stage_is_refused():
    with pytest.raises(ValueError, match="script"):
        ProgressRecord(at=NOW, stage="scf", message="x")


def test_helper_progress_writes_at_most_one_line_per_five_seconds(tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_SCRIPT_PROGRESS", str(tmp_path / "p.jsonl"))
    clock = iter([100.0, 101.0, 106.0])
    monkeypatch.setattr(qcw, "_monotonic", lambda: next(clock))
    for m in ("a", "b", "c"):
        qcw.progress(m)
    assert [json.loads(l)["message"] for l in (tmp_path / "p.jsonl").read_text().splitlines()] \
        == ["a", "c"]
```

- [ ] **Step 2–4:** fail, implement, host suite and `npm test` (PASS). **Step 5: Commit**

```bash
git add src/qchem_workbench/core/progress.py src/qcw_script/__init__.py src/qchem_workbench/cli/activity.py tests/unit/test_progress.py web/app/src/live
git commit -m "Show a running script job as 'Running your script', with the latest message the script sends through qcw_script.progress, at most one every five seconds"
```

## Task 9: The runner runs a script

**Files:**
- Create: `src/qchem_workbench/runner/script.py`
- Modify: `src/qchem_workbench/runner/run.py` (`run_bundle` dispatches on `bundle.script`)
- Test: `tests/unit/test_runner_script.py`

**Interfaces:**

```python
RESERVED = ("result.json", "progress.jsonl", "engine.log", "script.log", "script-report.jsonl")
FILES_DIR = "files"          # output/files: the script's working folder
STOP_GRACE_SECONDS = 30

def script_environment(bundle_dir: Path, base: Mapping[str, str], *, memory_mb: int | None,
                       synchronous: bool, has_structure: bool) -> dict[str, str]
def installed_packages() -> dict[str, str]          # importlib.metadata, lower-case names, sorted
def read_report(path: Path) -> tuple[Reported, tuple[str, ...]]   # values and warnings
def list_output_files(files_dir: Path) -> tuple[OutputFile, ...]  # sorted, no links followed
def run_script_bundle(bundle: JobBundle, image: EngineImage, bundle_dir: Path,
                      *, clock=time.monotonic) -> int   # 0 completed, 2 failed, 1 no result
```

Order inside `run_script_bundle`: refuse when `output/` already holds `result.json`; read the patch record; for a GPU job, probe the GPU (`probe_gpu_detailed`) and choose the launch mode as `choose_job_devices` does for a GPU calculation (factor the mode choice out of `runner/device.py` into `gpu_launch_mode(gpu, patches)` and call it from both), failing with `device_unavailable` when no usable GPU is found; create `output/files`; start `[sys.executable, "-u", "/bundle/script/<name>"]` with `cwd=output/files`, stdout and stderr to `output/script.log`, `start_new_session=True` on POSIX; wait up to the time limit, then send `SIGTERM` to the process group, wait `STOP_GRACE_SECONDS`, send `SIGKILL`; handle `SIGTERM` to the runner itself (a cancel) the same way; check the reserved names (`output/files` is the script's folder, so a reserved name at the top of `output/` that the runner did not write means the script wrote it); read the report; list the files; write the `ScriptResult`. The environment holds `PYSCF_MAX_MEMORY` (from `job_engine_memory()`), `QCW_SCRIPT_REPORT=<out>/script-report.jsonl`, `QCW_SCRIPT_PROGRESS=<out>/progress.jsonl`, `QCW_SCRIPT_INPUTS=/bundle/inputs`, `QCW_SCRIPT_STRUCTURE` (the path, or empty without a molecule), `HOME=/tmp`, `CUPY_CACHE_DIR=/tmp/qcw-cupy`, `MPLBACKEND=Agg`, and `CUDA_LAUNCH_BLOCKING=1` for synchronous mode. The log tail in a failure is the last 20 lines of `script.log`, each cut to 300 characters.

- [ ] **Step 1: Write the failing tests.** They run the runner on the host with a small Python script and the image variables set, so no PySCF is needed.

```python
# tests/unit/test_runner_script.py
import os
import sys

import pytest

from qchem_workbench.core.script_result import read_job_result
from qchem_workbench.runner.script import run_script_bundle

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the runner runs on Linux inside the engine image")


def run(tmp_path, text, *, minutes=1, molecule=None, clock=None):
    bundle = script_bundle(tmp_path, text, minutes=minutes, molecule=molecule)  # tests/helpers.py
    code = run_script_bundle(bundle, IMAGE, tmp_path, **({"clock": clock} if clock else {}))
    return code, read_job_result(tmp_path / "output" / "result.json")


def test_a_script_that_exits_0_completes_and_its_files_are_listed(tmp_path):
    code, result = run(tmp_path, "open('out.txt','w').write('abc')\n")
    assert (code, result.status, result.exit_code) == (0, "completed", 0)
    assert [(f.path, f.bytes) for f in result.files] == [("out.txt", 3)]


def test_a_script_that_raises_fails_with_its_exit_code_and_the_end_of_its_log(tmp_path):
    code, result = run(tmp_path, "print('before')\nraise SystemExit(3)\n")
    assert (code, result.failure.reason, result.exit_code) == (2, "script_exited_with_error", 3)
    assert result.failure.log_tail[-1] == "before"


def test_a_script_past_its_time_limit_is_stopped_and_the_reason_recorded(tmp_path):
    ticks = iter([0.0] + [61.0] * 100)
    code, result = run(tmp_path, "import time\ntime.sleep(30)\n", minutes=1,
                       clock=lambda: next(ticks))
    assert (code, result.failure.reason) == (2, "script_time_limit")


def test_reported_values_are_read_and_a_bad_line_becomes_a_warning(tmp_path):
    code, result = run(tmp_path, (
        "import json, os\n"
        "f = open(os.environ['QCW_SCRIPT_REPORT'], 'a')\n"
        "f.write(json.dumps({'type':'energy','label':'E','energy_hartree':-1.5}) + '\\n')\n"
        "f.write('not json\\n')\n"))
    assert [e.energy_hartree for e in result.reported.energies] == [-1.5]
    assert result.warnings == ("line 2 of the script's report is not JSON; it was skipped",)


def test_a_script_that_writes_result_json_fails_as_a_reserved_file(tmp_path):
    code, result = run(tmp_path, "open('../result.json','w').write('{}')\n")
    assert result.failure.reason == "script_wrote_reserved_file"


def test_the_script_runs_in_output_files_with_the_documented_environment(tmp_path):
    code, result = run(tmp_path, (
        "import os\nprint(os.getcwd().endswith('output/files'), os.environ['HOME'],\n"
        "      os.environ['CUPY_CACHE_DIR'], 'PYSCF_MAX_MEMORY' in os.environ)\n"))
    assert (tmp_path / "output" / "script.log").read_text() == "True /tmp /tmp/qcw-cupy True\n"


def test_the_provenance_records_the_script_hash_and_every_installed_package(tmp_path):
    code, result = run(tmp_path, "pass\n")
    assert result.provenance.script.sha256 == SCRIPT_SHA["pass\n"]
    assert "pydantic" in result.provenance.python_packages


def test_a_gpu_script_on_a_computer_without_a_gpu_is_refused_before_it_starts(tmp_path, monkeypatch):
    monkeypatch.setattr("qchem_workbench.runner.script.probe_gpu_detailed", no_gpu_probe)
    code, result = run_gpu(tmp_path, "open('ran','w')\n")
    assert result.failure.reason == "device_unavailable"
    assert not (tmp_path / "output" / "files" / "ran").exists()


def test_synchronous_mode_sets_cuda_launch_blocking_for_the_script():
    env = script_environment(Path("/bundle"), {}, memory_mb=1000, synchronous=True,
                             has_structure=False)
    assert (env["CUDA_LAUNCH_BLOCKING"], env["PYSCF_MAX_MEMORY"], env["QCW_SCRIPT_STRUCTURE"]) \
        == ("1", "1000", "")
```

`script_bundle`, `run_gpu`, `no_gpu_probe`, `IMAGE` and `SCRIPT_SHA` are added to `tests/helpers.py`: a bundle folder written with `write_bundle_files`, the same for `device="gpu"`, a `GpuProbe(None, "no GPU in this test")`, the image `sha256:` + `"a" * 64`, and a dict of script texts to their SHA-256 computed with `hashlib`.

- [ ] **Step 2: Fail. Step 3: Implement.** **Step 4: Host suite** on Linux in CI and in WSL2 (`wsl -- python3 -m uv run --extra app pytest tests/unit/test_runner_script.py -q`), since Windows skips these tests. **Step 5: Commit**

```bash
git add src/qchem_workbench/runner/script.py src/qchem_workbench/runner/run.py src/qchem_workbench/runner/device.py tests/helpers.py tests/unit/test_runner_script.py
git commit -m "Run a script job in the runner as a child process in output/files, with the job's memory, a time limit that stops its process group, its log, its report and its files, and refuse a GPU script without a GPU"
```

## Task 10: The local container for a script job

**Files:**
- Modify: `src/qchem_workbench/executors/local.py` (`build_run_command`, `submit`)
- Test: `tests/unit/test_local_executor.py` (add)

**Interfaces:** `build_run_command(..., script: bool = False)`. For a script job the command is the preset command with these differences: `-v <bundle>:/bundle:ro`, `-v <bundle>/output:/bundle/output`, no `-v qcw-cupy-cache:/cache`, `--read-only`, `--tmpfs /tmp:rw,exec,size=8g`, `-e HOME=/tmp`, `-e CUPY_CACHE_DIR=/tmp/qcw-cupy`, `--label qcw.kind=script`. `submit` passes `script=bundle.script is not None` and skips `_ensure_cache_volume()` for a script job.

- [ ] **Step 1: Failing tests**

```python
def test_a_script_job_runs_with_a_read_only_bundle_a_writable_output_and_no_cache(tmp_path):
    ex = LocalDockerExecutor("qcw-engine:0.1.0", gpus=True, cpus=8, run_as=None,
                             command_runner=_inspect_ok())
    assert ex.build_run_command(tmp_path, "qcw-job", gpus=False, job_id="job-1",
                                script=True) == [
        "docker", "run", "-d", "--name", "qcw-job", "--network", "none",
        "--label", "qcw.job_id=job-1",
        "--label", "qcw.cpus=8",
        "--label", "qcw.gpu_device=none",
        "--label", "qcw.kind=script",
        "--read-only", "--tmpfs", "/tmp:rw,exec,size=8g",
        "-v", f"{tmp_path.resolve()}:/bundle:ro",
        "-v", f"{(tmp_path / 'output').resolve()}:/bundle/output",
        "--cpus", "8",
        "-e", "OMP_NUM_THREADS=8",
        "-e", "HOME=/tmp",
        "-e", "CUPY_CACHE_DIR=/tmp/qcw-cupy",
        "-e", "QCW_IMAGE_REFERENCE=qcw-engine:0.1.0",
        "-e", f"QCW_IMAGE_DIGEST={DIGEST}",
        DIGEST, "/bundle",
    ]


def test_a_script_job_does_not_set_up_the_shared_kernel_cache(tmp_path, script_bundle_dir):
    fake = _inspect_ok()
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as=None, command_runner=fake)
    ex.submit(script_bundle_dir)
    assert not [c for c in fake.calls if c[1] == "volume"]


def test_a_gpu_script_job_gets_the_gpu_it_was_allocated(tmp_path, gpu_script_bundle_dir):
    fake = _inspect_ok()
    ex = LocalDockerExecutor("img", gpus=True, cpus=2, run_as=None, command_runner=fake)
    ex.submit(gpu_script_bundle_dir, Allocation(cpus=2, gpu_device="0"))
    assert fake.ran("run")[0][-4:-2] == ["--gpus", "device=0"]
```

- [ ] **Step 2–4:** fail, implement, host suite (every existing `build_run_command` test passes unchanged). **Step 5: Commit**

```bash
git add src/qchem_workbench/executors/local.py tests/unit/test_local_executor.py
git commit -m "Start a local script job with a read-only bundle, a writable output folder, a read-only image, a private /tmp and no shared kernel cache"
```

## Task 11: Script jobs on SSH workstations and Slurm

**Files:**
- Modify: `src/qchem_workbench/remote/jobscript.py` (`RunSpec.script: bool = False`, `_apptainer`, `_enroot`, `_docker`), `src/qchem_workbench/executors/ssh.py`, `src/qchem_workbench/executors/slurm.py` (`submit`: stage-in files and `isolate_network=True` for a script)
- Test: `tests/unit/test_jobscript.py`, `tests/unit/test_slurm_executor.py`, `tests/unit/test_ssh_executor.py` (add)

**Interfaces:** For `script=True`:
- Apptainer: `--bind <dir>:/bundle:ro --bind <dir>/output:/bundle/output`, no `/cache` bind, `--env HOME=/tmp --env CUPY_CACHE_DIR=/tmp/qcw-cupy`, and `--net --network none` always.
- enroot: `MOUNTS=<dir>:/bundle:ro,<dir>/output:/bundle/output` (plus `/etc/slurm` as now), `export ... HOME=/tmp CUPY_CACHE_DIR=/tmp/qcw-cupy`, `--container-unshare=net` always.
- Docker on a workstation: as Task 10's local command.
- The body's `mkdir` leaves out `{root}/cache` for a script job.
- Stage-in: `pack_stage_in` gets every file of `bundle.files(...)` read from the bundle folder (`script/`, `inputs/`, `structure/`), mode `0o644`. `untar_into` already creates folders; check that `remote/transfer.py` accepts the nested names and the guard script allows them (`tests/unit/test_guard_script.py`).

- [ ] **Step 1: Failing tests** (literal command strings as `test_jobscript.py` writes them):

```python
SCRIPT_RUN = (f"apptainer run --containall --cleanenv --net --network none "
              f"--bind {ROOT}/jobs/{JOB}:/bundle:ro --bind {ROOT}/jobs/{JOB}/output:/bundle/output "
              f"--env OMP_NUM_THREADS=8 --env HOME=/tmp --env CUPY_CACHE_DIR=/tmp/qcw-cupy "
              f"--env QCW_IMAGE_REFERENCE={SIF.reference} --env QCW_IMAGE_DIGEST={DIGEST} "
              f"{SIF.reference} /bundle")


def test_an_apptainer_script_job_mounts_the_bundle_read_only_and_has_no_cache_bind():
    text = slurm_script(_spec(script=True, gpu=None), SlurmConfig(), begin_seconds=None, gpus=0,
                        version="0.4.0")
    assert SCRIPT_RUN in text and f"{ROOT}/cache" not in text


def test_a_script_job_has_no_network_even_when_the_target_allows_it():
    text = slurm_script(_spec(script=True, isolate_network=False, gpu=None), SlurmConfig(),
                        begin_seconds=None, gpus=0, version="0.4.0")
    assert "--net --network none" in text


def test_an_enroot_script_job_mounts_the_bundle_read_only_and_unshares_the_network():
    text = slurm_script(_spec(script=True, runtime="enroot", isolate_network=False, gpu=None),
                        SlurmConfig(), begin_seconds=None, gpus=0, version="0.4.0")
    assert f"MOUNTS={ROOT}/jobs/{JOB}:/bundle:ro,{ROOT}/jobs/{JOB}/output:/bundle/output" in text
    assert "--container-unshare=net" in text and "HOME=/tmp" in text


def test_a_slurm_script_job_uploads_its_script_inputs_and_structure(slurm_env, script_bundle_dir):
    slurm_env.executor.submit(script_bundle_dir)
    assert {"bundle.json", "script/run.py", "inputs/a.csv", "structure/structure.xyz",
            "structure/structure.json"} <= set(slurm_env.uploaded_names())
```

Add the same two checks for the SSH workstation's Docker and Apptainer lines.

- [ ] **Step 2–4:** fail, implement, host suite (existing job-script tests unchanged), then the Slurm test cluster suite. **Step 5: Commit**

```bash
git add src/qchem_workbench/remote/jobscript.py src/qchem_workbench/executors/ssh.py src/qchem_workbench/executors/slurm.py tests/unit/test_jobscript.py tests/unit/test_slurm_executor.py tests/unit/test_ssh_executor.py
git commit -m "Run script jobs on workstations and Slurm with a read-only bundle, a writable output folder and no network on every runtime, and upload the script, inputs and structure with the bundle"
```

## Task 12: Approval rules for scripts

**Files:**
- Modify: `src/qchem_workbench/jobs/approval.py`, `src/qchem_workbench/api/app.py` (`_submit`), `web/app/src/screens/SettingsScreen.tsx` (the new limit, by eye)
- Test: `tests/unit/test_approval.py` (add), `tests/invariants/test_invariants.py` (add)

**Interfaces:**

```python
class ApprovalLimits(BaseModel):
    ...
    scripts_from_cli: bool = False   # every command-line script waits, labelled or not

def script_reasons(route: Route, actor: str | None, limits: ApprovalLimits) -> tuple[str, ...]
# actor set (any route): (f"a script submitted by {actor!r} always needs your approval",)
# route "cli", scripts_from_cli: ("scripts from the command line always need approval",)
```

`_submit` adds `script_reasons(...)` to the submission's `approval_reasons` for a script job, on every route, including `interface` when a request carries an actor label. A rerun of a script job by an agent waits again. `script_reasons` gains `agent_approval: bool` (the effective value: the policy's force, else `Settings.agent_script_approval`); with it off, an agent-labelled script gets no actor reason and its job records `approval_skipped`. `PUT /settings/agent-script-approval {"enabled": bool}`: `true` from any credential; `false` only from a browser session without an actor label (403 otherwise) and 409 `agent_script_approval_forced_by_policy` while the policy forces it. The approve routes take an optional body `{"stop_asking_for_agent_scripts": true}` with the same checks; the change is recorded with `record_change`.

Extra failing tests: an agent's script starts without approval once the researcher turns the setting off, and its job records `approval_skipped`; an agent-labelled request cannot turn the setting off, by the settings route or by the approve body (403), and the setting is unchanged; a token without a browser session cannot turn it off; approving with `stop_asking_for_agent_scripts` approves the job and turns the setting off; while the policy forces approval, the setting cannot be turned off (409) and an agent script still waits. Invariant: `test_an_agent_labelled_request_can_never_switch_off_the_approval_of_scripts` (renamed after the security review, with `test_an_agent_labelled_request_can_never_sign_in_a_browser_session`).

- [ ] **Step 1: Failing tests**

```python
def test_a_script_from_an_agent_waits_for_approval_even_within_every_limit(client_as_agent):
    sub = client_as_agent.post("/api/v1/submissions", json=script_body("run.py")).json()
    assert sub["approval_reasons"] == ["a script submitted by 'claude-code' always needs your "
                                       "approval"]


def test_a_script_from_the_command_line_without_a_label_starts_without_approval(client):
    assert client.post("/api/v1/submissions", json=script_body("run.py")).json()[
        "approval_required"] is False


def test_with_scripts_from_cli_on_every_command_line_script_waits(client, settings):
    settings.update(approval=ApprovalLimits(scripts_from_cli=True))
    assert client.post("/api/v1/submissions", json=script_body("run.py")).json()[
        "approval_reasons"] == ["scripts from the command line always need approval"]


def test_a_rerun_of_an_agents_script_by_an_agent_waits_again(client_as_agent, finished_script_job):
    out = client_as_agent.post(f"/api/v1/jobs/{finished_script_job}/rerun").json()
    assert out["approval_required"] is True
```

Invariant (plain-English name): `test_a_script_submitted_with_an_actor_label_never_starts_before_the_researcher_approves_it` — submit through the manager with `actor="agent"`, run ten scheduler ticks against a canned executor, assert nothing was submitted, approve, tick, assert it was.

- [ ] **Step 2–4:** fail, implement, host suite. **Step 5: Commit**

```bash
git add src/qchem_workbench/jobs/approval.py src/qchem_workbench/api/app.py tests/unit/test_approval.py tests/invariants/test_invariants.py web/app/src/screens/SettingsScreen.tsx
git commit -m "Hold every script an agent submits for the researcher's approval, and offer a setting that holds every command-line script"
```

## Task 13: Switching script jobs off

**Files:**
- Create: `src/qchem_workbench/service/policy.py`
- Modify: `src/qchem_workbench/service/settings.py`, `src/qchem_workbench/jobs/scheduler.py` (`Candidate.script_off`, hold `"script_jobs_off"`), `src/qchem_workbench/jobs/manager.py`, `src/qchem_workbench/api/app.py` (`PUT /settings/script-jobs`, submission check), `src/qchem_workbench/api/models.py` (`ServiceOut.script_jobs`)
- Test: `tests/unit/test_script_switch.py`, `tests/invariants/test_invariants.py` (add)

**Interfaces:**

```python
# service/policy.py
POLICY_PATHS = {"win32": r"%ProgramData%\Quachem\policy.json",
                "darwin": "/Library/Application Support/Quachem/policy.json",
                "linux": "/etc/quachem/policy.json"}
class Policy(BaseModel):              # extra="ignore", so a newer policy file still reads
    script_jobs: bool = True
def policy_path(platform: str = sys.platform, environ=os.environ) -> Path
def load_policy(path: Path | None = None) -> tuple[Policy, str | None]
    # missing file -> (Policy(), None); unreadable or invalid -> (Policy(script_jobs=False), why)

# service/settings.py
class Settings(BaseModel):
    ...
    script_jobs: bool = True

def script_jobs_state(settings: Settings, policy: Policy) -> Literal["on", "off", "off_by_policy"]
```

`PUT /api/v1/settings/script-jobs` with `{"enabled": bool}`: `false` from any credential; `true` only from a browser session (403 otherwise, with the message of `security.py`) and 409 `script_jobs_off_by_policy` while the policy turns them off. Every change is recorded with `record_change(kind="script-jobs")`. A submission of a script job while the state is not `"on"` answers 409 `script_jobs_off` with "Script jobs are switched off in Settings" or "Script jobs are switched off on this computer by its administrator". The scheduler holds a queued script job with `Hold("script_jobs_off", <same sentence>)`; a running one continues. An unreadable policy file counts as off, with the reason in the service log and in `ServiceOut`, because an administrator who wrote it meant to restrict something.

- [ ] **Step 1: Failing tests**

```python
def test_without_a_policy_file_script_jobs_follow_the_researchers_setting(tmp_path):
    assert load_policy(tmp_path / "none.json") == (Policy(script_jobs=True), None)


def test_a_policy_file_can_switch_script_jobs_off(tmp_path):
    (tmp_path / "policy.json").write_text('{"script_jobs": false}')
    policy, _ = load_policy(tmp_path / "policy.json")
    assert script_jobs_state(Settings(), policy) == "off_by_policy"


def test_an_unreadable_policy_file_switches_script_jobs_off_and_says_why(tmp_path):
    (tmp_path / "policy.json").write_text("{not json")
    policy, why = load_policy(tmp_path / "policy.json")
    assert policy.script_jobs is False and "policy.json" in why


def test_the_windows_policy_path_is_under_programdata():
    assert policy_path("win32", {"ProgramData": r"C:\ProgramData"}) == Path(
        r"C:\ProgramData\Quachem\policy.json")


def test_any_credential_can_switch_script_jobs_off_but_only_the_window_can_switch_them_on(
        client, browser):
    assert client.put("/api/v1/settings/script-jobs", json={"enabled": False}).status_code == 200
    assert client.put("/api/v1/settings/script-jobs", json={"enabled": True}).status_code == 403
    assert browser.put("/api/v1/settings/script-jobs", json={"enabled": True}).status_code == 200


def test_a_script_submission_while_switched_off_is_refused(client, settings):
    settings.update(script_jobs=False)
    r = client.post("/api/v1/submissions", json=script_body("run.py"))
    assert (r.status_code, r.json()["code"]) == (409, "script_jobs_off")


def test_a_queued_script_job_waits_while_script_jobs_are_switched_off(env, settings):
    job = env.submit_script("run.py", "print(1)\n")
    settings.update(script_jobs=False)
    env.manager.tick()
    assert [h.code for h in env.manager.view(job.job_id).holds] == ["script_jobs_off"]
```

Invariant: `test_while_script_jobs_are_switched_off_no_script_job_is_accepted_or_started`.

- [ ] **Step 2–4:** fail, implement, regenerate the OpenAPI document and schemas, host suite. **Step 5: Commit**

```bash
git add src/qchem_workbench/service/policy.py src/qchem_workbench/service/settings.py src/qchem_workbench/jobs/scheduler.py src/qchem_workbench/jobs/manager.py src/qchem_workbench/api tests/unit/test_script_switch.py tests/invariants/test_invariants.py docs/api docs/schemas
git commit -m "Let the researcher switch script jobs off in Settings and an administrator switch them off with a policy file; refuse script submissions and hold queued script jobs while they are off"
```

## Task 14: The HTTP API for script jobs

**Files:**
- Create: `src/qchem_workbench/api/scripts.py`
- Modify: `src/qchem_workbench/api/app.py` (`submit`, `GET /jobs/{id}/result`), `src/qchem_workbench/api/models.py`, `tests/unit/test_api_contract.py` (`ROUTES`)
- Test: `tests/unit/test_api_scripts.py`

**Interfaces:**
- `SubmissionIn.script_files: dict[FileName, Base64Text] = {}` (at most 21 entries; each value decoded once and refused with 422 when it is not base64). `submit` reads a `[script]` input: it resolves the script (Task 2), builds a `NewJob` per molecule (or one with `molecule=None`), skips the method and basis checks, and passes `script` and the inputs to `SubmissionRequest`. `device` in the body overrides `[script] device` with `cpu` or `gpu` (`auto` is refused for a script with 422, "a script job runs on cpu or gpu").
- `GET /jobs/{id}/result` returns `ResultOut | ScriptResultOut` (discriminated by `kind`); `ScriptResultOut` carries `trust_label` (`"Computed by your script"`).
- `GET /jobs/{id}/files` → `list[OutputFileOut]` (path, bytes, sha256; plus `script.log`); 409 before the job ends.
- `GET /jobs/{id}/files/{name}` → the file with `Content-Disposition: attachment`; the name must be one the result lists (or `script.log`), so no request names a path outside `output/`.
- `GET /jobs/{id}/script` → `ScriptOut` (name, text, sha256, inputs with sizes and hashes).
- `GET /script-templates` → `list[ScriptTemplateOut]` (id, title, description, file name, text, needs_structure, device) from Task 16's loader.

- [ ] **Step 1: Failing tests**

```python
def test_a_script_job_is_submitted_with_its_inputs_as_base64(client):
    body = script_body("run.py", inputs={"a.csv": b"1,2\n"})
    sub = client.post("/api/v1/submissions", json=body).json()
    script = client.get(f"/api/v1/jobs/{sub['jobs'][0]['job_id']}/script").json()
    assert script["inputs"] == [{"name": "a.csv", "bytes": 4,
                                 "sha256": hashlib.sha256(b"1,2\n").hexdigest()}]


def test_a_script_job_with_two_molecules_becomes_a_set_of_two_jobs(client):
    sub = client.post("/api/v1/submissions", json=script_body("run.py", molecules=2)).json()
    assert (len(sub["jobs"]), sub["set_id"] is not None) == (2, True)


def test_device_auto_is_refused_for_a_script(client):
    r = client.post("/api/v1/submissions", json={**script_body("run.py"), "device": "auto"})
    assert r.status_code == 422 and "cpu or gpu" in r.text


def test_a_file_the_result_does_not_list_cannot_be_downloaded(client, finished_script_job):
    assert client.get(f"/api/v1/jobs/{finished_script_job}/files/..%2Fresult.json"
                      ).status_code == 404


def test_an_output_file_downloads_with_its_bytes(client, finished_script_job):
    r = client.get(f"/api/v1/jobs/{finished_script_job}/files/out.txt")
    assert (r.status_code, r.content) == (200, b"abc")


def test_a_script_result_carries_the_trust_label(client, finished_script_job):
    out = client.get(f"/api/v1/jobs/{finished_script_job}/result").json()
    assert (out["kind"], out["trust_label"]) == ("script", "Computed by your script")


def test_the_template_list_names_the_four_templates(client):
    assert [t["id"] for t in client.get("/api/v1/script-templates").json()] == [
        "single-point", "optimisation", "opt-freq", "uv-vis"]
```

- [ ] **Step 2–4:** fail, implement, regenerate the OpenAPI document and schemas, host suite including `test_api_contract.py`. **Step 5: Commit**

```bash
git add src/qchem_workbench/api tests/unit/test_api_scripts.py tests/unit/test_api_contract.py docs/api docs/schemas
git commit -m "Accept script jobs in POST /submissions and add routes for a script job's result, output files, script and the template list"
```

## Task 15: Stand-in script results for the demonstration target

**Files:**
- Modify: `src/qchem_workbench/executors/stub.py`, `src/qchem_workbench/executors/remote_common.py` (`_write_stub_result`)
- Test: `tests/unit/test_stub_engine.py` (add)

**Interfaces:** `stub_script_result(bundle, started_at) -> ScriptResult`: completed, exit code 0, one energy labelled "Stand-in energy" (the same seeded value rule as `stub_result`), the input structure as "Stand-in structure" when the job has one, one file `stand-in.txt` holding `STUB_NOTICE`, and `engine_versions` holding `STUB_ENGINE_KEY`, so `is_stub()` (generalised to both result kinds) reports it.

- [ ] **Step 1: Failing test**

```python
def test_a_stub_script_job_gets_a_labelled_stand_in_result(stub_env):
    job = stub_env.run_script_to_end("run.py", "print(1)\n")
    result = stub_env.result(job.job_id)
    assert (result.kind, is_stub(result), result.files[0].path) == ("script", True, "stand-in.txt")
```

- [ ] **Step 2–4:** fail, implement, host suite. **Step 5: Commit**

```bash
git add src/qchem_workbench/executors/stub.py src/qchem_workbench/executors/remote_common.py src/qchem_workbench/core/result.py tests/unit/test_stub_engine.py
git commit -m "Give script jobs on the demonstration target a labelled stand-in result"
```

## Task 16: The starter templates

**Files:**
- Create: `src/qchem_workbench/script_templates/__init__.py`, `single_point.py`, `optimisation.py`, `opt_freq.py`, `uv_vis.py`
- Test: `tests/unit/test_script_templates.py`

**Interfaces:** Each template starts with a docstring whose first lines are `Title: ...`, `Description: ...` (one sentence), `Device: cpu`, `Needs a structure: yes`, followed by a plain explanation. Each uses `qcw_script.structure()`, builds the molecule with B3LYP-D3(BJ)/def2-SVP (UV-Vis: CAM-B3LYP/def2-SVP TDDFT, 10 singlets), runs the calculation with PySCF calls the researcher can read top to bottom (`gto.M`, `dft.RKS`, `.run()`, `pyscf.geomopt.geometric_solver.optimize`, `mf.Hessian()` with `pyscf.hessian.thermo.harmonic_analysis` and `thermo.thermo`, `tddft.TDDFT`), reports energies, the final structure and values with `qcw_script`, and writes a plain text summary file. Each states in a comment that its method and basis are examples, and that the workbench's preset jobs add checks the template leaves out (the minimum check, the residual gradient, the symmetry number). `list_templates() -> list[ScriptTemplate]` reads the docstrings.

- [ ] **Step 1: Failing tests**

```python
def test_every_template_compiles_and_declares_its_title_description_and_device():
    for t in list_templates():
        compile(t.text, t.file_name, "exec")
        assert t.title and t.description.endswith(".") and t.device in ("cpu", "gpu")


def test_every_template_reports_through_qcw_script():
    assert all("qcw.report_energy(" in t.text for t in list_templates())


def test_the_templates_are_listed_in_the_order_of_the_presets():
    assert [t.id for t in list_templates()] == ["single-point", "optimisation", "opt-freq",
                                                "uv-vis"]
```

- [ ] **Step 2–4:** fail, implement, host suite. **Step 5: Commit**

```bash
git add src/qchem_workbench/script_templates tests/unit/test_script_templates.py
git commit -m "Add four starter script templates made from the presets: single point, optimisation, optimisation with frequencies and UV-Vis"
```

## Task 17: Script jobs in the engine image, the Docker daemon and the Slurm test cluster

**Files:**
- Create: `tests/engine/test_engine_script.py`, `tests/docker/test_script_job_docker.py`
- Modify: `tests/slurm_cluster/test_slurm_cluster.py` (add), `docs/evidence/2026-12-03-script-jobs-probe/README.md` (the run of this task)

- [ ] **Step 1: Engine tests** (in the image, through `run_bundle`):

```python
def test_a_script_job_cannot_open_a_network_connection(tmp_path):
    result = run_script(tmp_path, "import socket\nsocket.create_connection(('1.1.1.1', 53), 3)\n")
    assert result.failure.reason == "script_exited_with_error"
    assert "OSError" in "\n".join(result.failure.log_tail)


@pytest.mark.parametrize("template", ["single-point", "optimisation", "opt-freq", "uv-vis"])
def test_each_template_gives_the_preset_jobs_energy_for_water(tmp_path, water, template):
    script = run_template(tmp_path, template, water)
    preset = run_preset(tmp_path, PRESET_OF[template], water)  # B3LYP-D3(BJ)/def2-SVP, CPU
    assert abs(script.reported.energies[-1].energy_hartree - preset.energy_hartree) < 1e-8


def test_a_gpu_script_without_concurrent_managed_access_runs_with_synchronous_launches(tmp_path):
    result = run_script(tmp_path, "import os\nprint(os.environ.get('CUDA_LAUNCH_BLOCKING'))\n",
                        device="gpu")
    assert result.provenance.gpu_mode == expected_mode()  # from the GPU probe and patch record
```

For UV-Vis, compare the first excitation energy with the preset's to 1e-6 eV as well. If a template cannot match a preset because the preset uses a setting a short script should not repeat (for example the grid level of an r2SCAN-3c Hessian), change the template's method to one that matches, and say why in the template's comment.

- [ ] **Step 2: Docker integration test** (`tests/docker/test_script_job_docker.py`): submit a script job through a real service and the local executor; the script tries to write `/bundle/bundle.json`, `/bundle/inputs/a.csv` and `/opt/venv/x`, and the test asserts each attempt raised (the script prints the exception class), that `output/files/out.txt` came back, and that the container is gone afterwards.

- [ ] **Step 3: Slurm test cluster:** the same script through the Slurm executor with the Apptainer runtime, asserting the copy-back of `output/files/out.txt` and the read-only bundle.

- [ ] **Step 4: Run** `qcw engine build`, the engine tests, the Docker tests and the cluster tests; record the image ID and the outcomes in the evidence README. **Step 5: Commit**

```bash
git add tests/engine/test_engine_script.py tests/docker/test_script_job_docker.py tests/slurm_cluster/test_slurm_cluster.py docs/evidence/2026-12-03-script-jobs-probe/README.md
git commit -m "Show in the engine image, the Docker daemon and the Slurm test cluster that script jobs have no network and cannot change their bundle, and that each template gives the preset job's energy for water"
```

## Task 18: The command line

**Files:**
- Create: `src/qchem_workbench/cli/script_cmds.py`
- Modify: `src/qchem_workbench/cli/main.py` (`run` sends `script_files`; register `scripts` and `jobs files`), `src/qchem_workbench/cli/job_cmds.py` (`result` prints script results), `src/qchem_workbench/cli/documents.py` (schemas `qcw.script-result.v1`, `qcw.files.v1`, `qcw.templates.v1`), `src/qchem_workbench/cli/coverage.py`, `src/qchem_workbench/cli/guide.md`, `docs/cli-reference.json`, `examples/script-single-point/` (create: `job.toml`, `single_point.py`)
- Test: `tests/unit/test_cli_scripts.py`

**Interfaces:**
- `qcw run job.toml` with a `[script]` table works as for a calculation; the end-of-run lines print the reported energies by label and "Computed by your script".
- `qcw jobs result JOB [--json]`: a script result prints its status, exit code, reported values, files, warnings and the trust label.
- `qcw jobs files JOB [--out DIR] [--json]`: copies every output file and `script.log` into `DIR` (default `./<job name>-files`), refusing to overwrite a file without `--force`.
- `qcw scripts templates [--write ID] [--out FILE] [--json]`: lists the templates, or writes one.
- `qcw settings script-jobs off` (any caller) and `qcw settings script-jobs on`, which prints that only the workbench window can turn them on and exits with the "needs the browser" exit code the approval-limit command uses.
- The agent guide gains a short section: how to write a script job, that an agent's script always waits for approval, and that the researcher sees the whole script before approving it.

- [ ] **Step 1: Failing tests**

```python
def test_qcw_run_sends_the_script_and_its_inputs_from_the_job_files_folder(tmp_path, fake_service):
    (tmp_path / "run.py").write_text("print(1)\n")
    (tmp_path / "a.csv").write_bytes(b"1\n")
    (tmp_path / "job.toml").write_text('[script]\nfile = "run.py"\ninputs = ["a.csv"]\n')
    invoke(["run", str(tmp_path / "job.toml"), "--json"])
    body = fake_service.last_body("/submissions")
    assert body["script_files"] == {"run.py": "cHJpbnQoMSkK", "a.csv": "MQo="}


def test_qcw_jobs_files_copies_each_output_file(tmp_path, fake_service_with_script_result):
    invoke(["jobs", "files", JOB, "--out", str(tmp_path)])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out.txt", "script.log"]


def test_qcw_scripts_templates_writes_the_chosen_template(tmp_path):
    invoke(["scripts", "templates", "--write", "single-point", "--out", str(tmp_path / "sp.py")])
    assert "qcw.report_energy(" in (tmp_path / "sp.py").read_text()


def test_every_new_json_output_validates_against_its_schema(...):  # extend the existing schema test
```

- [ ] **Step 2–4:** fail, implement, regenerate the CLI reference and schemas, host suite including `test_cli_reference.py` and the coverage test. **Step 5: Commit**

```bash
git add src/qchem_workbench/cli docs/cli-reference.json docs/schemas examples/script-single-point tests/unit/test_cli_scripts.py
git commit -m "Run script jobs from job files, print their results, copy their output files, write templates, and switch script jobs off from the command line"
```

## Task 19: The methods sentence and the exports

**Files:**
- Modify: `src/qchem_workbench/core/methods_text.py`, `src/qchem_workbench/core/citations.py`, `src/qchem_workbench/storage/archive.py`, `src/qchem_workbench/storage/paper.py`, `src/qchem_workbench/api/downloads.py`
- Test: `tests/unit/test_methods_text.py`, `tests/unit/test_archive.py`, `tests/unit/test_paper_downloads.py` (add)

**Interfaces:** `script_methods_paragraph(result: ScriptResult, job_name: str) -> str`: "The calculation was run with a researcher-supplied Python script (`<name>`, SHA-256 `<first 12 hex>`) in the engine image of Quachem Workbench <version> (image `<digest>`), with PySCF <version>[ and GPU4PySCF <version> on an <GPU name>]. The method, basis set and settings are those the script sets." The citation list holds PySCF (and GPU4PySCF for a GPU run). The project archive already copies job folders; check that it includes `script-inputs/` and `bundle/output/files/`, and add them if not. The paper download for a script job holds `<stem>/script/<name>`, `<stem>/inputs/*`, `<stem>/files/*`, `<stem>/script.log`, `<stem>/result.json` and `<stem>/README.txt` with the trust label, the methods sentence and the line `docker run --rm --network none -v "$PWD:/work" -w /work --entrypoint python <digest> script/<name>` with a note that the image is the one named by that digest.

- [ ] **Step 1: Failing tests** (literal expected sentence for the fixture result of Task 6; archive and paper file lists as literal sorted lists). **Step 2–4:** fail, implement, host suite. **Step 5: Commit**

```bash
git add src/qchem_workbench/core/methods_text.py src/qchem_workbench/core/citations.py src/qchem_workbench/storage src/qchem_workbench/api/downloads.py tests/unit/test_methods_text.py tests/unit/test_archive.py tests/unit/test_paper_downloads.py
git commit -m "Write a methods sentence for script jobs and include the script, inputs, output files, log and a docker run line in the project archive and the download for a paper"
```

## Task 20: The interface's API layer

**Files:**
- Modify: `web/app/src/api/schema.ts` (generated), `web/app/src/api/port.ts`, `web/app/src/api/http.ts`, `web/app/src/mock/mockApi.ts`
- Test: `web/app/src/api/http.test.ts`, `web/app/src/mock/mockApi.test.ts` (add)

**Interfaces:** `ApiPort` gains `jobScript(id)`, `jobFiles(id)`, `jobFileUrl(id, name)`, `scriptTemplates()`, `setScriptJobs(enabled)`, and `submit` takes `scriptFiles: Record<string, string>` (base64). The mock holds one finished script job with two reported energies, one structure, two files and a log, one running script job with a progress message, and the four templates.

- [ ] **Step 1: Failing tests** for each new port method against the mock and for the base64 body `http.ts` sends. **Step 2–4:** `npm run gen:api`, implement, `npm test`, `npm run typecheck`. **Step 5: Commit**

```bash
git add web/app/src/api web/app/src/mock
git commit -m "Add script jobs to the interface's API port, HTTP client and mock"
```

## Task 21: "Your script" in the New job form

**Files:**
- Create: `web/app/src/submit/ScriptStep.tsx`, `web/app/src/submit/ScriptStep.test.tsx`, `web/app/src/submit/ScriptEditor.tsx` (CodeMirror 6 with the Python language package), `web/app/src/submit/base64.ts`
- Modify: `web/app/src/submit/jobInput.ts` (`buildScriptInput`), `web/app/src/submit/draft.ts`, `web/app/src/submit/summary.ts`, `web/app/src/screens/SubmitScreen.tsx`

**Interfaces:**

```ts
export type ScriptDraft = {
  fileName: string; text: string;
  inputs: { name: string; bytes: number; base64: string }[];
  device: "cpu" | "gpu"; timeLimitMinutes: number | null;
};
export function buildScriptInput(script: ScriptDraft, molecules: MoleculeDraft[]): {
  inputToml: string; scriptFiles: Record<string, string> };
export function scriptProblems(script: ScriptDraft): string[]; // the limits of Task 2, in words
```

Section 2 gets a two-option control, "Preset" and "Your script". "Your script" shows: "Start from a template" (a menu of the four templates; choosing one replaces the text after a confirm when the text box is not empty); the code editor (`ScriptEditor`: CodeMirror 6 with Python highlighting, line numbers, undo history, Tab indenting by four spaces, Ctrl+S saving the text to a file, and an accessible label); "Upload a .py file" and "Save to a file"; "Input files" (add and remove, sizes shown, the 10 MiB total shown); "Run on" CPU or GPU; "Stop after" with hours and the one-day default. Section 3 (Spectra) is hidden. Section 1 says "Optional for a script: each molecule becomes one job". The summary column states "Your script <name>, on <device>, stops after <time>" and, when the service reports `script_jobs` off, replaces the Submit button's area with the sentence of Task 13. The draft keeps the script with the rest of the form.

- [ ] **Step 1: Failing tests** (Vitest and Testing Library): the job input `buildScriptInput` writes for a script with one input and two molecules (literal TOML string); `scriptProblems` for a 257 KiB script and 21 inputs (literal messages); choosing a template fills the editor; the editor reports its text through `onChange`; the Spectra section is absent in script mode; submitting sends `scriptFiles` with the base64 of the text. **Step 2–4:** fail, implement (add the CodeMirror packages, record their licences in `docs/decisions.md`), `npm test`, `npm run build` (record "interface N bytes"; if the budget test fails, load the editor with a dynamic `import()` first, and raise the budget only with a recorded reason). **Step 5: Commit**

```bash
git add web/app/package.json web/app/package-lock.json web/app/src/submit web/app/src/screens/SubmitScreen.tsx docs/decisions.md
git commit -m "Add 'Your script' to the New job form: templates, a CodeMirror editor with upload and save, input files, device and time limit (interface N bytes)"
```

## Task 22: Script jobs on the job page, the lists, approvals and sets

**Files:**
- Create: `web/app/src/results/ScriptResultView.tsx`, `web/app/src/results/ScriptResultView.test.tsx`
- Modify: `web/app/src/screens/JobScreen.tsx`, `JobList.tsx`, `ApprovalsScreen.tsx`, `SetScreen.tsx` and their tests

**Interfaces:** A script job's page has the tabs Reported values, Files, Log, Script and Provenance, and the trust label under the job's title. Reported values: energies (hartree and kJ/mol relative to the lowest of the same job, in one table with labels and methods), values with units, and each structure in `StructureSlot` with "Use in a new job" (which calls the existing handoff into the New job form, and shows the reason when `ReportedStructure.molecule()` refuses it). Files: name, size, SHA-256 and a download link per file. Log: the end of `script.log` (the last 2000 lines with "Show all"), refreshed every 5 s while a local job runs. Script: the script text with line numbers, its SHA-256 and the inputs. Provenance: the fields of `ScriptProvenance`, with the package list collapsed. The Jobs list shows "Script: <name>" in the method column. An approval of a script job shows the script text and its inputs above Approve and Reject. A set of script jobs shows a table with one row per job and one column per reported energy or value label.

- [ ] **Step 1: Failing tests:** the trust label renders for a script result; a failed script shows its exit code and the log tail; a structure refused by `molecule()` shows the reason in place of the button; the approvals row of a script job shows the script; the set table has one column per label (literal header list). **Step 2–4:** fail, implement, `npm test`, `npm run build`. **Step 5: Commit**

```bash
git add web/app/src/results web/app/src/screens
git commit -m "Show script jobs on the job page with reported values, files, log, script and provenance, and in the Jobs list, approvals and job sets (interface N bytes)"
```

## Task 23: The settings switch and the interface invariants

**Files:**
- Modify: `web/app/src/screens/SettingsScreen.tsx`, `web/app/src/invariants/invariants.test.tsx`

Settings gains "Script jobs": a switch with one sentence ("Lets you run your own PySCF scripts as jobs."), the switch "Ask me to approve scripts my agents submit" (on by default; disabled with "Required on this computer by its administrator." when the policy forces it), and the "Every script from the command line needs approval" checkbox beside the approval limits. Next to Approve on an agent script's approval (Approvals screen, job page, notification bell), a checkbox "Don't ask again for scripts from my agents" sends `stop_asking_for_agent_scripts` with the approval; it is hidden when the policy forces approval. Test the approve-with-opt-out path in each place. With `off_by_policy`, the switch is disabled with "Switched off on this computer by its administrator."

- [ ] **Step 1:** invariants (plain-English names): "A script result is always shown with the label Computed by your script" and "A script job's energies never appear in a job set's energy ranking". **Step 2–4:** fail, implement, `npm test`. **Step 5: Commit**

```bash
git add web/app/src/screens/SettingsScreen.tsx web/app/src/invariants/invariants.test.tsx
git commit -m "Add the script-jobs switch to Settings, disabled when the administrator's policy turns script jobs off"
```

## Task 24: The specification, decisions and docs

**Files:**
- Modify: `docs/spec.md` (sections 2, 3 data model "Job", provenance, invariants list, section 5 scope), `docs/decisions.md` (new section "Script jobs" with the isolation choices, the limits and their reasons, the policy file, the result model and the `ProgressRecord` version), `README.md` (one line under the features list), `CHANGELOG.md` (Unreleased), the roadmap's "Done since the latest release", `docs/guides/` (a new `script-jobs.md` guide: writing a script, the helper, templates, limits, approvals), `docs/chemist-review.md` (the templates' example methods are marked as examples, not defaults)
- The website (separate repository `quachem/quachem-website`): a docs page "Run your own script" in its own branch and pull request.

- [ ] **Step 1:** update each file; check every statement against the code (`grep` the names). **Step 2:** `python -m uv run --extra app pytest tests/invariants -q` (the decision-link test covers new anchors). **Step 3: Commit**

```bash
git add docs/spec.md docs/decisions.md README.md CHANGELOG.md docs/guides/script-jobs.md docs/chemist-review.md docs/superpowers/plans/2026-11-23-roadmap.md
git commit -m "Document script jobs in the specification, the decision record, the guides, the README and the changelog"
```

## Task 25: End-to-end check and the pull request

- [ ] **Step 1:** Run every suite: host, Docker, Slurm test cluster, engine (local GPU), `npm test`, `npm run build`, both linters.
- [ ] **Step 2:** By hand, through `qcw start`: submit the single-point template from the New job form on water; watch "Running your script"; open each tab; download a file; use the reported structure in a new preset job; submit the same script with `QCW_ACTOR=test-agent qcw run` and approve it in the window; switch script jobs off and see the queued one wait. Record the outcomes in `docs/evidence/plan-script-jobs-manual-checks.md`.
- [ ] **Step 3:** Push the branch and open a pull request with a short body.

## Self-review notes

- Every decision in the design maps to a task: isolation (10, 11, 17), network (10, 11), limits (2, 9), helper (7, 8), structures (3, 4, 22), editing with CodeMirror (21), templates (16, 17), the switch and approvals (12, 13, 23).
- Preset jobs keep their commands, result model and tests unchanged; Tasks 4, 5, 10 and 11 each run the full existing suite.
- Names to check against merged code before each task: `choose_job_devices` and the launch-mode logic (Task 9), `StructureSlot` and the New job form's section components (Tasks 21 and 22), the UV-Vis plan's `JobSpec.make` (validation suite only, untouched here).
