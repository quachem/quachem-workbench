# Plan 2b: Service, HTTP API and command line implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A background service hosts the Plan 2a job manager and a FastAPI HTTP API on the researcher's own computer. It runs without a browser, starts when the researcher logs in, keeps the computer awake while jobs are queued or running, and sends desktop notifications and optional email. The command line drives every operation through that API with `--json` output that follows published schemas, never prompts, records actor labels, and leaves approval of large command-line submissions to the researcher's browser.

**Architecture:** `service` builds one process: the storage, the job manager and a scheduler thread that calls `tick()`, the sleep inhibitor, the notifier, and a uvicorn server for the `api` package, bound to 127.0.0.1. `api` is a FastAPI application whose routes call the job manager and storage, authenticate each request by the credential it carries, and stream job changes as Server-Sent Events. `cli` becomes a client of that API: it reads the service's address and token from the workbench's data folder, starts the service when it is not running, and prints one JSON document per command. Approvals are a hold in the scheduler (Plan 2a) that only a browser session can lift.

**Tech Stack:** Python 3.12+, FastAPI, uvicorn, httpx, platformdirs, desktop-notifier, keyring, typer, pydantic 2, jsonschema (tests), pytest, ruff, uv.

**Roadmap position:** plan 2b of the roadmap's plan 2; it starts after Plan 2a ([2026-11-24-plan-2a-job-store-and-scheduler.md](2026-11-24-plan-2a-job-store-and-scheduler.md)) is merged with its tests passing.

## Global Constraints

- Everything in Plan 2a's Global Constraints applies.
- The HTTP API binds to 127.0.0.1 only and accepts only the Host values `127.0.0.1:<port>` and `localhost:<port>`.
- The existing `qcw` JSON contract is extended, never replaced: one JSON document on stdout per command, schemas named `qcw.<thing>.v1`, and the exit codes 0, 1, 2, 3, 4 and 130 keep their meanings. Plan 2b adds 5 (the workbench service is unavailable) and 6 (a wait timed out). Every document is published as a JSON Schema in `docs/schemas/`.
- No command waits for terminal input, and no command prompts for a password or a confirmation (spec section 4, "Use by local agents").
- A job submitted from the command line that exceeds the researcher's approval limits never starts before the researcher approves it in the browser (spec section 7, invariants).
- Every edit, including changes to targets and settings, records the route that made it and the caller's actor label.
- Credentials (the SMTP password in Plan 2b; SSH and Duo prompts in Plan 3) are never written to disk, logs or results. The SMTP password is kept in the operating system's keyring.
- The service, autostart, sleep prevention and notifications work on Windows, macOS and Linux. Unit tests cover each platform's code path with fakes; the real system effects are checked by hand and recorded.
- Stopping or restarting the service never stops a running job.

## Decisions this plan makes

| Decision | Reason | Task |
|---|---|---|
| The local API trusts a request only when it carries the service's bearer token (the command line) or a session cookie (the browser). The token is 32 random bytes in a file in the workbench's data folder, readable only by the researcher. The browser gets its cookie by redeeming a one-time code that `qcw open` delivers in a private sign-in file (never on a command line), and it also needs a session key that the sign-in page keeps in sessionStorage and sends as the `X-QCW-Session-Key` header, because cookies are shared across ports; the cookie is HttpOnly and SameSite=Strict. The service rejects a request whose Host is not `127.0.0.1:<port>` or `localhost:<port>`, rejects a browser request that changes something without a matching Origin, and sends no CORS headers. | Threat model: other local user accounts can reach a localhost port but cannot read the researcher's files; web pages in the researcher's browser can send requests to localhost but cannot read the token, cannot attach the Strict cookie cross-site, and cannot pass the Host check through DNS rebinding. Software running as the researcher can read the token, which matches spec section 4's documented limit for agents. | 4 |
| A request's route comes from its credential: the bearer token gives `cli` and a browser session gives `interface`. `Provenance.route` keeps exactly these two values. | A caller cannot claim to be the interface, and the HTTP API adds no third route (roadmap item "Confirm the Provenance.route values"). | 4 |
| Approval limits are a maximum number of jobs per command-line submission (default 20), a maximum molecule size (default 50 atoms, the spec's molecule-size target) and a list of targets whose jobs always need approval (empty until Plan 3 adds cluster targets). Only a browser session can approve, reject or change these limits. Limits on estimated run time wait for benchmarks (Plan 6). | Spec section 4 asks for approval of command-line jobs that exceed limits the researcher sets; an agent's bearer token must not lift its own hold. | 2, 7 |
| Live job updates use Server-Sent Events at `GET /api/v1/events`, with event IDs and `Last-Event-ID` replay from a 1,000-event buffer. | Updates flow one way, browsers reconnect an EventSource themselves, and Starlette streams it without another dependency. || 5, 6 |
| One service process hosts the API (uvicorn) and the scheduler thread. Its port is chosen once and kept in `settings.json`. A lock file allows one service per data folder. Engine containers run detached, so stopping the service never stops a job, and the next start reconciles them. | One researcher per installation (spec section 4), and a stable port keeps the browser's address stable. | 8 |
| The researcher chooses how the service starts. The default starts it at login: a `HKCU\...\Run` registry value with `pythonw.exe` on Windows, a LaunchAgent with `RunAtLoad` and `KeepAlive` on failure on macOS, and a systemd user unit with `Restart=on-failure` on Linux. The opt-in `--at-boot` mode starts it at boot without a login, for machines that must resume after an unattended reboot: a Windows scheduled task with a boot trigger that runs as the researcher (S4U logon), a macOS LaunchDaemon with `UserName` set to the researcher, and a Linux systemd system unit with `User=` set to the researcher. Every command that needs the service also starts it when it is not running. | The project lead's rule: where each choice has caveats, the user chooses, with the caveats stated. Login mode needs no administrator rights. Boot mode needs them, and on Windows and macOS Docker Desktop itself starts only at login, so jobs wait, shown as "target unavailable", until someone logs in; a Linux Docker Engine runs as a system service, so boot mode works fully there. The CLI help, the install output and the `start_mode` setting state these caveats. | 3, 10, 12 |
| Sleep prevention: `SetThreadExecutionState(ES_CONTINUOUS \| ES_SYSTEM_REQUIRED)` from one dedicated thread on Windows, `caffeinate -i -w <service pid>` on macOS, and `systemd-inhibit --what=sleep:idle --mode=block` around a child that exits when the service's pipe closes on Linux. The service holds it while a job runs or waits for anything except approval. Each system keeps its normal behaviour, and the difference is documented. | These are each system's own mechanisms. Windows and macOS still sleep when the researcher chooses sleep or closes a laptop lid. On Linux, logind also blocks a suspend that the researcher requests from the desktop while the lock is held (the desktop shows why), and `systemctl suspend -i` overrides it. Missed start times are handled on wake (Plan 2a). | 9 |
| Desktop notifications use desktop-notifier. Email uses the standard library's SMTP client with STARTTLS or TLS, and the password is kept in the operating system's keyring under `qchem-workbench-smtp`. By default an email names only the kind of event, the project ID and the job IDs. The researcher can turn on `include_names`, which adds molecule and job-set names; the setting's help states that some institutions restrict sending unpublished compound names by email. | The project lead's rule: the user chooses, with the caveat stated. Email leaves the researcher's machine, so the default sends no names. | 11 |
| Approval has no password. Software running as the researcher can sign in a browser session through `qcw open` or edit the settings file, which stays a documented limit as spec section 4 already states. | A password would add a credential to manage without stopping software that runs as the researcher. | 7 |
| The workbench's data folder comes from platformdirs (`%LOCALAPPDATA%\qchem-workbench`, `~/Library/Application Support/qchem-workbench`, `~/.local/share/qchem-workbench`) and can be set with `QCW_HOME`. New projects go under `~/qchem-workbench/<project>` by default. Settings and targets are JSON files. | The home folder avoids the OneDrive-synced Documents folder on Windows, and the standard library writes JSON but not TOML. | 3 |
| `qcw run` submits through the service and waits, keeping the `qcw.run.v1` document. `--out` now names the project folder (created and registered when new). The engine image is a service setting, so `qcw run --image` is removed. | Every route must pass the same approval check, and jobs from `qcw run` then appear in the interface with the others. | 13 |
| Published JSON Schemas for the command documents, the stored records and the OpenAPI document are generated from the models and kept in `docs/schemas/` and `docs/api/`; tests fail when the models drift from them. Until the first release they change in place; from the first release a breaking change raises the version (`.v2`, `schema_version: 2`). | Agents and the interface rely on these schemas (spec section 4), and the roadmap carries "Bump schema_version from the first release". | 6, 12 |
| Settings and target changes are appended to `changes.jsonl` in the data folder with the route and actor. | Spec section 7: every edit records the route that made it. | 3 |

## File structure

```
pyproject.toml                          app extra: fastapi, uvicorn, httpx, platformdirs, desktop-notifier, keyring; dev: jsonschema
src/qchem_workbench/
  core/inputfile.py                     parse_job_input() for text and sent XYZ files
  chem/materialise.py                   reads XYZ files from the sent files
  jobs/approval.py                      ApprovalLimits, approval_reasons()
  service/__init__.py
  service/__main__.py                   python -m qchem_workbench.service run [--home DIR]
  service/home.py                       Home (every path in the data folder), resolve_home()
  service/settings.py                   Settings, NotificationSettings, EmailSettings, SettingsStore
  service/audit.py                      record_change() for settings and target edits
  service/auth.py                       Credentials: token file, one-time codes, browser sessions
  service/lock.py                       InstanceLock
  service/inhibit.py                    sleep inhibitors for Windows, macOS and Linux
  service/autostart.py                  AutostartPlan, plan_install(), plan_uninstall(), apply_plan()
  service/notify.py                     Notifier, DesktopSender, EmailSender
  service/host.py                       build_service(), Ticker, run_service(), service.json
  api/__init__.py
  api/context.py                        ApiContext, ServiceInfo
  api/summary.py                        result_summary() (moved from cli/main.py)
  api/models.py                         request and response models, job_out()
  api/security.py                       Caller, caller(), browser_caller(), LocalOnlyMiddleware
  api/events.py                         EventBus and the SSE stream
  api/pages.py                          the approvals page and the browser sign-in
  api/app.py                            create_app() and every /api/v1 route
  api/openapi.py                        writes docs/api/openapi.json
  cli/main.py                           the typer app, run through the service, registration of the groups
  cli/common.py                         exit codes, output, errors, the client factory
  cli/client.py                         ServiceClient, connect(), start_detached()
  cli/documents.py                      every qcw.<thing>.v1 document model and schema export
  cli/service_cmds.py                   qcw service start|stop|status|install|uninstall|run
  cli/project_cmds.py                   qcw project create|register|list|show
  cli/job_cmds.py                       qcw submit, qcw jobs ..., qcw sets ...
  cli/admin_cmds.py                     qcw targets|settings|approvals|index|open|guide|schemas
  cli/guide.md                          the agent guide
docs/schemas/                           published JSON Schemas (documents and records)
docs/api/openapi.json                   published OpenAPI document
tests/
  conftest.py                           FakeExecutor.on_submit; service fixtures
  unit/test_inputfile.py  test_approval.py  test_settings.py  test_auth.py  test_api.py
  unit/test_events.py  test_pages.py  test_host.py  test_inhibit.py  test_autostart.py  test_notify.py
  unit/test_cli.py                      rewritten for the service; engine and methods tests kept
  unit/test_cli_jobs.py  test_cli_admin.py  test_schemas.py
  invariants/test_invariants.py         CLI, approval, route, credential and coverage guarantees
  docker/test_service_docker.py         a job through the real service and Docker
docs/evidence/plan-2b-manual-checks.md  autostart, sleep and notifications checked by hand on each system
```

---

### Task 1: Dependencies and their licences

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `docs/decisions.md`, `docs/evidence/2026-11-23-licences/host.jsonl`

**Interfaces:**
- Produces: the `app` extra installs fastapi, uvicorn, httpx, platformdirs, desktop-notifier and keyring; the dev group adds jsonschema.

- [ ] **Step 1: Read each new direct dependency's licence from its repository**

Open each file below and confirm the licence. If any differs from the table, stop and report it before adding the dependency.

| Package | Licence file | Expected |
|---|---|---|
| FastAPI | `https://github.com/fastapi/fastapi/blob/master/LICENSE` | MIT (already recorded) |
| Starlette | `https://github.com/encode/starlette/blob/master/LICENSE.md` | BSD-3-Clause |
| uvicorn | `https://github.com/encode/uvicorn/blob/master/LICENSE.md` | BSD-3-Clause |
| httpx | `https://github.com/encode/httpx/blob/master/LICENSE.md` | BSD-3-Clause |
| platformdirs | `https://github.com/tox-dev/platformdirs/blob/main/LICENSE` | MIT |
| desktop-notifier | `https://github.com/samschott/desktop-notifier/blob/main/LICENSE` | MIT |
| keyring | `https://github.com/jaraco/keyring/blob/main/LICENSE` | MIT |
| jsonschema | `https://github.com/python-jsonschema/jsonschema/blob/main/COPYING` | MIT |

- [ ] **Step 2: Add the dependencies**

In `pyproject.toml`, set:

```toml
[project.optional-dependencies]
app = ["typer>=0.29,<1", "rdkit>=2026.9", "fastapi>=0.165,<1", "uvicorn>=0.54,<1",
       "httpx>=0.28,<1", "platformdirs>=4.14,<5", "desktop-notifier>=6.2,<7",
       "keyring>=25.7,<26"]

[dependency-groups]
dev = ["pytest>=9.2", "ruff>=0.17", "tzdata>=2026.6", "jsonschema>=4.26"]
```

and add `"src/qchem_workbench/cli/guide.md"` to the `artifacts` list under `[tool.hatch.build.targets.wheel]`.

Run: `python -m uv lock` and `python -m uv sync --extra app`, then `python -m uv run --extra app python -c "import fastapi, uvicorn, httpx, platformdirs, keyring; from desktop_notifier import DesktopNotifierSync; print('ok')"`
Expected: `ok`.

- [ ] **Step 3: Record every new installed package**

Run: `python -m uv run --extra app python docs/evidence/2026-11-23-licences/licences.py > docs/evidence/2026-11-23-licences/host.jsonl`

For every package in the new `host.jsonl` that the "Installed packages" table in `docs/decisions.md` does not list yet, add a row with its version from `host.jsonl`, its licence from the metadata, the metadata field the licence came from, and its obligations. Expect at least these, and check each against its metadata and licence file: Starlette, uvicorn, httpx, httpcore, h11, anyio, idna and click (BSD-3-Clause or MIT); certifi (MPL-2.0: file-scoped copyleft, no obligation for unmodified use; keep the licence); opentelemetry-api (Apache-2.0, which FastAPI 0.165 requires); platformdirs, keyring, jaraco.classes, jaraco.functools, jaraco.context, desktop-notifier, dbus-fast and the winrt packages (MIT); bidict (MPL-2.0); rubicon-objc, pywin32-ctypes and SecretStorage (BSD-3-Clause); jeepney (MIT); cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT) and pycparser (BSD-3-Clause), which SecretStorage needs on Linux; jsonschema and its dependencies (MIT, development only). A package that appears only on another operating system (winrt on Windows, rubicon-objc on macOS, dbus-fast, SecretStorage and jeepney on Linux) is recorded from its PyPI metadata at `https://pypi.org/pypi/<name>/json`, with that source named.

Add rows for the direct dependencies to the "Dependency licences" table:

```markdown
| Starlette, uvicorn, httpx | BSD-3-Clause | [Starlette](https://github.com/encode/starlette/blob/master/LICENSE.md), [uvicorn](https://github.com/encode/uvicorn/blob/master/LICENSE.md), [httpx](https://github.com/encode/httpx/blob/master/LICENSE.md), read 2026-11-24 | None beyond the notice. |
| platformdirs | MIT | [LICENSE](https://github.com/tox-dev/platformdirs/blob/main/LICENSE), read 2026-11-24 | None beyond the notice. |
| desktop-notifier | MIT | [LICENSE](https://github.com/samschott/desktop-notifier/blob/main/LICENSE), read 2026-11-24 | On macOS it needs a signed Python (the python.org installer's is signed; Homebrew's is not), a documented limit. |
| keyring | MIT | [LICENSE](https://github.com/jaraco/keyring/blob/main/LICENSE), read 2026-11-24 | Uses Windows Credential Manager, the macOS Keychain or the Secret Service on Linux. |
| jsonschema | MIT | [COPYING](https://github.com/python-jsonschema/jsonschema/blob/main/COPYING), read 2026-11-24 | Development only, for the schema tests. |
```

- [ ] **Step 4: Run the existing tests**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock docs/decisions.md docs/evidence/2026-11-23-licences/host.jsonl
git commit -m "Add FastAPI, uvicorn, httpx, platformdirs, desktop-notifier and keyring, with their licences checked and recorded"
```

---

### Task 2: Input sent as text, and the approval limits

**Files:**
- Create: `src/qchem_workbench/jobs/approval.py`, `tests/unit/test_approval.py`
- Modify: `src/qchem_workbench/core/inputfile.py`, `src/qchem_workbench/chem/materialise.py`, `tests/unit/test_inputfile.py`

**Interfaces:**
- Produces:
  - `parse_job_input(text: str, source: Path, *, base_dir: Path | None = None, files: Mapping[str, str] | None = None) -> JobInput`; `JobInput.base_dir` becomes `Path | None` and `JobInput.files: dict[str, str]` holds XYZ files sent with the input. With `base_dir=None`, an `xyz_file` must be among the sent files, so the service never reads a path from a request.
  - `referenced_files(job: JobInput) -> list[str]`.
  - `ApprovalLimits(max_jobs_per_submission=20, max_atoms=50, targets_requiring_approval=())` and `approval_reasons(route, molecules, target, limits) -> tuple[str, ...]`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/unit/test_inputfile.py`:

```python
def test_input_sent_as_text_reads_its_xyz_file_from_the_sent_files():
    from qchem_workbench.chem.materialise import build_molecules
    from qchem_workbench.core.inputfile import parse_job_input, referenced_files

    text = '[calculation]\ntask = "single-point"\n[[molecule]]\nname = "h2"\nxyz_file = "h2.xyz"\n'
    job = parse_job_input(text, Path("submitted input"),
                          files={"h2.xyz": "2\nh2\nH 0 0 0\nH 0 0 0.74\n"})
    assert referenced_files(job) == ["h2.xyz"]
    assert build_molecules(job)[0].elements == ("H", "H")


def test_input_sent_as_text_without_its_xyz_file_never_reads_the_disk(tmp_path, monkeypatch):
    from qchem_workbench.chem.materialise import build_molecules
    from qchem_workbench.core.inputfile import parse_job_input

    (tmp_path / "h2.xyz").write_text("2\nh2\nH 0 0 0\nH 0 0 0.74\n")
    monkeypatch.chdir(tmp_path)
    text = '[calculation]\ntask = "single-point"\n[[molecule]]\nname = "h2"\nxyz_file = "h2.xyz"\n'
    job = parse_job_input(text, Path("submitted input"))
    with pytest.raises(InputError, match="the XYZ file h2.xyz was not sent with the input"):
        build_molecules(job)
```

`tests/unit/test_approval.py`:

```python
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.jobs.approval import ApprovalLimits, approval_reasons

H2 = Molecule.from_xyz("H 0 0 0\nH 0 0 0.74", name="h2")
LIMITS = ApprovalLimits(max_jobs_per_submission=2, max_atoms=1,
                        targets_requiring_approval=("cluster",))


def test_a_command_line_submission_within_the_limits_needs_no_approval():
    assert approval_reasons("cli", [H2], "local", ApprovalLimits()) == ()


def test_a_command_line_submission_above_each_limit_lists_every_reason():
    assert approval_reasons("cli", [H2, H2, H2], "cluster", LIMITS) == (
        "3 jobs in one submission is above the limit of 2",
        "a molecule with 2 atoms is above the limit of 1 atom",
        "jobs on target cluster always need approval",
    )


def test_a_submission_from_the_interface_never_needs_approval():
    assert approval_reasons("interface", [H2, H2, H2], "cluster", LIMITS) == ()
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_inputfile.py tests/unit/test_approval.py -v`
Expected: FAIL with `ImportError: cannot import name 'parse_job_input'` and `ModuleNotFoundError: No module named 'qchem_workbench.jobs.approval'`.

- [ ] **Step 3: Rewrite the loading half of** `src/qchem_workbench/core/inputfile.py`

Replace everything from `class JobInput(BaseModel):` to the end of the file with:

```python
class JobInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation: CalculationRequest
    molecules: list[MoleculeSpec] = Field(min_length=1)
    # The folder XYZ files are read from; None when the input arrived as text, in which case
    # every XYZ file must be among `files` and nothing is read from disk.
    base_dir: Path | None
    source_path: Path
    files: dict[str, str] = Field(default_factory=dict)


def load_job_input(path: Path) -> JobInput:
    path = Path(path)
    if not path.is_file():
        raise InputError(f"{path}: input file not found")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{path}: the file is not valid UTF-8 text: {exc}") from exc
    except OSError as exc:
        raise InputError(f"{path}: cannot read the input file: {exc}") from exc
    return parse_job_input(text, path, base_dir=path.resolve().parent)


def parse_job_input(text: str, source: Path, *, base_dir: Path | None = None,
                    files: Mapping[str, str] | None = None) -> JobInput:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"{source}: not valid TOML: {exc}") from exc
    for key in data:
        if key not in ("calculation", "molecule"):
            raise InputError(
                f"{source}: unknown section [{key}]; expected [calculation] and [[molecule]]"
            )
    if not data.get("molecule"):
        raise InputError(f"{source}: the input needs at least one [[molecule]] entry")
    try:
        return JobInput(
            calculation=data.get("calculation", {}),
            molecules=data["molecule"],
            base_dir=base_dir,
            source_path=Path(source),
            files=dict(files or {}),
        )
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        raise InputError(f"{source}: {details}") from exc


def referenced_files(job: JobInput) -> list[str]:
    """The XYZ files the input names, in molecule order."""
    return [m.xyz_file for m in job.molecules if m.xyz_file is not None]
```

Add `from collections.abc import Mapping` to the imports.

In `src/qchem_workbench/chem/materialise.py`, replace the `if spec.xyz_file is not None:` branch with:

```python
    if spec.xyz_file is not None:
        if spec.xyz_file in job.files:
            text = job.files[spec.xyz_file]
        elif job.base_dir is None:
            raise InputError(prefix + f"the XYZ file {spec.xyz_file} was not sent with the input")
        else:
            path = job.base_dir / spec.xyz_file
            if not path.is_file():
                raise InputError(prefix + f"XYZ file {path} not found")
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise InputError(prefix + f"cannot read XYZ file {path}: {exc}") from exc
```

- [ ] **Step 4: Write** `src/qchem_workbench/jobs/approval.py`

```python
"""Approval limits for command-line submissions (spec section 4, "Approval for compute").

A submission from the command line that exceeds a limit waits until the researcher approves it
in the workbench window. Submissions from the interface never wait, because the researcher made
them. These limits protect against mistakes; an agent with full shell access could change the
settings file itself, which is a documented limit.
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from ..core.molecule import Molecule


class ApprovalLimits(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_jobs_per_submission: int = Field(default=20, ge=1)
    # The spec's molecule-size target: up to about 50 atoms on an 8 GB GPU (section 4).
    max_atoms: int = Field(default=50, ge=1)
    targets_requiring_approval: tuple[str, ...] = ()


def approval_reasons(route: str, molecules: Sequence[Molecule], target: str,
                     limits: ApprovalLimits) -> tuple[str, ...]:
    if route != "cli":
        return ()
    reasons = []
    if len(molecules) > limits.max_jobs_per_submission:
        reasons.append(f"{len(molecules)} jobs in one submission is above the limit of "
                       f"{limits.max_jobs_per_submission}")
    largest = max((len(m.elements) for m in molecules), default=0)
    if largest > limits.max_atoms:
        unit = "atom" if limits.max_atoms == 1 else "atoms"
        reasons.append(f"a molecule with {largest} atoms is above the limit of "
                       f"{limits.max_atoms} {unit}")
    if target in limits.targets_requiring_approval:
        reasons.append(f"jobs on target {target} always need approval")
    return tuple(reasons)
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass, including the Plan 1 input-file tests.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/core/inputfile.py src/qchem_workbench/chem/materialise.py src/qchem_workbench/jobs/approval.py tests/unit/test_inputfile.py tests/unit/test_approval.py
git commit -m "Accept job input as text with its XYZ files, and add the approval limits for command-line submissions"
```

---

### Task 3: The workbench's data folder, settings and change log

**Files:**
- Create: `src/qchem_workbench/service/__init__.py` (empty), `src/qchem_workbench/service/home.py`, `src/qchem_workbench/service/settings.py`, `src/qchem_workbench/service/audit.py`, `tests/unit/test_settings.py`
- Modify: `docs/decisions.md`

**Interfaces:**
- Produces:
  - `APP_NAME = "qchem-workbench"`, `Home(root)` with the paths `index`, `registry`, `targets`, `settings`, `service_file`, `token`, `lock`, `logs`, `changes` and `ensure()`; `resolve_home(explicit=None) -> Home` (argument, then `QCW_HOME`, then platformdirs); `default_projects_root() -> Path` (`~/qchem-workbench`).
  - `DEFAULT_IMAGE = f"qcw-engine:{__version__}"`, `EmailSettings`, `NotificationSettings(desktop=True, email=None, kinds=<all notice kinds>)`, `Settings(port=0, engine_image=DEFAULT_IMAGE, projects_root=None, start_mode="none", approval=ApprovalLimits(), notifications=NotificationSettings())`, `SettingsStore(path)` with `load()`, `save(settings)` and `update(**changes) -> Settings`.
  - `record_change(path, *, route, actor, kind, data)` appends one line to `changes.jsonl`; `read_changes(path) -> list[dict]`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_settings.py`

```python
from pathlib import Path

from qchem_workbench import __version__
from qchem_workbench.jobs.approval import ApprovalLimits
from qchem_workbench.service.audit import read_changes, record_change
from qchem_workbench.service.home import Home, resolve_home
from qchem_workbench.service.settings import Settings, SettingsStore


def test_qcw_home_chooses_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "data"))
    home = resolve_home()
    assert home.root == tmp_path / "data"
    assert home.index == tmp_path / "data" / "index.sqlite3"
    assert home.token == tmp_path / "data" / "token"


def test_an_explicit_folder_wins_over_qcw_home(monkeypatch, tmp_path):
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "env"))
    assert resolve_home(tmp_path / "arg").root == tmp_path / "arg"


def test_missing_settings_give_the_defaults(tmp_path):
    settings = SettingsStore(tmp_path / "settings.json").load()
    assert settings == Settings()
    assert settings.engine_image == f"qcw-engine:{__version__}"
    assert settings.approval == ApprovalLimits(max_jobs_per_submission=20, max_atoms=50)
    assert settings.notifications.desktop is True and settings.notifications.email is None


def test_updated_settings_are_saved_and_load_back(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.update(port=48211, approval=ApprovalLimits(max_jobs_per_submission=5))
    assert SettingsStore(tmp_path / "settings.json").load().port == 48211
    assert store.load().approval.max_jobs_per_submission == 5


def test_each_recorded_change_keeps_its_route_and_actor(tmp_path):
    path = tmp_path / "changes.jsonl"
    record_change(path, route="cli", actor="agent-1", kind="target", data={"name": "local"})
    record_change(path, route="interface", actor=None, kind="settings", data={"port": 1})
    assert [(c["route"], c["actor"], c["kind"]) for c in read_changes(path)] == [
        ("cli", "agent-1", "target"), ("interface", None, "settings")]


def test_ensure_creates_the_data_folder_and_its_log_folder(tmp_path):
    home = Home(tmp_path / "data")
    home.ensure()
    assert home.root.is_dir() and home.logs.is_dir()
    assert isinstance(home.root, Path)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_settings.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.service'`.

- [ ] **Step 3: Write** `src/qchem_workbench/service/home.py`

```python
"""The workbench's own data folder: the index, the project registry, settings, targets, the
service's address and token, its lock and its logs. Project folders are elsewhere."""

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "qchem-workbench"


@dataclass(frozen=True)
class Home:
    root: Path

    @property
    def index(self) -> Path:
        return self.root / "index.sqlite3"

    @property
    def registry(self) -> Path:
        return self.root / "projects.json"

    @property
    def targets(self) -> Path:
        return self.root / "targets.json"

    @property
    def settings(self) -> Path:
        return self.root / "settings.json"

    @property
    def service_file(self) -> Path:
        return self.root / "service.json"

    @property
    def token(self) -> Path:
        return self.root / "token"

    @property
    def lock(self) -> Path:
        return self.root / "service.lock"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def changes(self) -> Path:
        return self.root / "changes.jsonl"

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(self.root, 0o700)
        self.logs.mkdir(exist_ok=True)


def resolve_home(explicit: Path | None = None) -> Home:
    if explicit is not None:
        return Home(Path(explicit))
    if os.environ.get("QCW_HOME"):
        return Home(Path(os.environ["QCW_HOME"]))
    return Home(Path(user_data_dir(APP_NAME, appauthor=False, roaming=False)))


def default_projects_root() -> Path:
    return Path.home() / APP_NAME
```

- [ ] **Step 4: Write** `src/qchem_workbench/service/settings.py`

```python
"""The researcher's settings, saved as settings.json in the data folder."""

import json
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..jobs.approval import ApprovalLimits
from ..jobs.manager import NoticeKind
from ..storage.files import replace_text

DEFAULT_IMAGE = f"qcw-engine:{__version__}"
ALL_NOTICES: tuple[NoticeKind, ...] = ("job_finished", "job_failed", "job_cancelled",
                                       "set_ended", "approval_needed")


class EmailSettings(BaseModel):
    """SMTP settings. The password is kept in the operating system's keyring, never here."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    smtp_host: str = Field(min_length=1)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    security: Literal["starttls", "ssl"] = "starttls"
    username: str = Field(min_length=1)
    from_address: str = Field(min_length=3)
    to_address: str = Field(min_length=3)
    # False (the default): an email names the kind of event, the project ID and the job IDs
    # only. True adds molecule and job-set names; some institutions restrict sending
    # unpublished compound names by email.
    include_names: bool = False


class NotificationSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    desktop: bool = True
    email: EmailSettings | None = None
    kinds: tuple[NoticeKind, ...] = ALL_NOTICES


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    port: int = Field(default=0, ge=0, le=65535)  # 0: choose a free port on first start
    engine_image: str = DEFAULT_IMAGE
    projects_root: str | None = None
    # How the service starts, recorded by qcw service install and uninstall. "login" needs no
    # administrator rights. "boot" needs them, and on Windows and macOS Docker Desktop starts
    # only at login, so jobs wait for a login; on Linux with Docker Engine it works fully.
    start_mode: Literal["none", "login", "boot"] = "none"
    approval: ApprovalLimits = ApprovalLimits()
    notifications: NotificationSettings = NotificationSettings()


class SettingsStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def load(self) -> Settings:
        try:
            return Settings.model_validate_json(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Settings()

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        replace_text(self.path, json.dumps(settings.model_dump(mode="json"), indent=2))

    def update(self, **changes) -> Settings:
        with self._lock:
            merged = self.load().model_dump()
            merged.update({k: v.model_dump() if isinstance(v, BaseModel) else v
                           for k, v in changes.items()})
            settings = Settings.model_validate(merged)
            self.save(settings)
            return settings
```

- [ ] **Step 5: Write** `src/qchem_workbench/service/audit.py`

```python
"""The change log for settings and targets (spec section 7: every edit records its route)."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def record_change(path: Path, *, route: str, actor: str | None, kind: str,
                  data: dict[str, Any]) -> None:
    line = json.dumps({"at": datetime.now(UTC).isoformat(), "route": route, "actor": actor,
                       "kind": kind, "data": data}, sort_keys=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def read_changes(path: Path) -> list[dict[str, Any]]:
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    return [json.loads(line) for line in lines if line.strip()]
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_settings.py -v`
Expected: 6 passed.

- [ ] **Step 7: Record the decision in `docs/decisions.md`**

Append:

```markdown
## The workbench's data folder and settings

Decided 2026-11-24 by Claude for the project lead.

- The workbench keeps its own files in one data folder: platformdirs' user data folder (`%LOCALAPPDATA%\qchem-workbench` on Windows, `~/Library/Application Support/qchem-workbench` on macOS, `~/.local/share/qchem-workbench` on Linux), or the folder named by `QCW_HOME`. It holds the search index, `projects.json`, `targets.json`, `settings.json`, `changes.jsonl`, the service's address (`service.json`), its token, its lock file and its logs. Project folders are elsewhere; new ones go under `~/qchem-workbench/<project name>` by default, outside the Documents folder that OneDrive synchronises on many Windows installations.
- Settings and targets are JSON files, because the standard library writes JSON but not TOML; the job input stays TOML, which people write by hand.
- Each change to settings or targets is appended to `changes.jsonl` with its time, route and actor label.
```

- [ ] **Step 8: Commit**

```bash
git add src/qchem_workbench/service tests/unit/test_settings.py docs/decisions.md
git commit -m "Add the workbench's data folder, its settings file and the change log for settings and targets"
```

---

### Task 4: Local credentials and request checks

> **Revised after the security review (the code in the repository is authoritative; the listing below is the first version).** `redeem_code(code)` returns `BrowserSession(session, key)` or None, and `check_session(session, key)` needs both the cookie value and the session key (header `X-QCW-Session-Key`, constant `SESSION_KEY_HEADER`). `issue_code()` raises `TooManyCodes` after 16 outstanding codes; expired codes and sessions are purged on every issue and redeem; `revoke_session(session)` signs one session out. `SignInFiles(folder, port, *, clock)` (`service/signin.py`; `write(code, next_path) -> Path`, `forget(code)`, `remove_all()`), `default_signin_folder(data_folder)` (a visible, private folder `~/qchem-workbench-signin/<short hash of the data folder>` created with mode 0700, one for each `QCW_HOME`, because snap and Flatpak browsers cannot open files in hidden folders) and `safe_next(path)` (a path of this service without backslash, control characters or an encoded slash, else `/approvals`) are defined in Task 4; the sign-in file holds the code in a redirect whose `code` and `next` are URL-encoded and HTML-escaped, and there is no fallback that puts the code in a URL on a command line. `write_private_file(path, text)` creates a file readable by the current user only (POSIX `O_EXCL|O_NOFOLLOW` 0600 temporary file, Windows `CreateFileW` with a protected single-SID access list), fsyncs it and renames it into place; the token file and the sign-in file both use it, and `load_or_create_token` reads the token with `read_private_file`, which opens the file once and checks that same handle (POSIX `fstat` on a descriptor opened with `O_NOFOLLOW`; Windows `GetSecurityInfo` on the handle), refusing a symbolic link, a file the user does not own, a file with a null, empty or wider access list or any permission for others (`UnsafeTokenFile`). Browser sessions are not capped; the 16-code cap and the 60-second code life bound how fast they can be made, and each ends after 7 days or at a restart. `LocalOnlyMiddleware` also checks websocket handshakes. `app.py` imports `SESSION_COOKIE`, `ACTOR_HEADER` and `SESSION_KEY_HEADER` from `api/security.py`. The decision entry in `docs/decisions.md` records the attacks each part stops.

**Files:**
- Create: `src/qchem_workbench/service/auth.py`, `src/qchem_workbench/service/signin.py`, `src/qchem_workbench/api/__init__.py` (empty), `src/qchem_workbench/api/security.py`, `tests/unit/test_auth.py`, `tests/unit/test_signin.py`
- Modify: `docs/decisions.md`

**Interfaces:**
- Produces:
  - `Credentials(token_path, *, clock=time.monotonic)` with `token: str`, `check_token(presented) -> bool`, `issue_code() -> str` (valid 60 s, single use), `redeem_code(code) -> str | None` (a session ID valid 7 days), `check_session(session) -> bool`.
  - `load_or_create_token(path) -> str` (file mode 0600 on POSIX).
  - `SESSION_COOKIE = "qcw_session"`, `ACTOR_HEADER = "X-QCW-Actor"`, `Caller(route, actor, scope)`, `caller(request) -> Caller` and `browser_caller(...) -> Caller` (FastAPI dependencies that read `request.app.state.ctx.credentials`), and `LocalOnlyMiddleware(app, port)`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_auth.py`

```python
import os
import sys
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from qchem_workbench.api.security import (
    ACTOR_HEADER,
    SESSION_COOKIE,
    Caller,
    LocalOnlyMiddleware,
    browser_caller,
    caller,
)
from qchem_workbench.service.auth import Credentials


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def setup(tmp_path):
    clock = Clock()
    creds = Credentials(tmp_path / "token", clock=clock)
    app = FastAPI()
    app.add_middleware(LocalOnlyMiddleware, port=8765)
    app.state.ctx = type("Ctx", (), {"credentials": creds})()

    @app.get("/who")
    def who(c: Annotated[Caller, Depends(caller)]):
        return {"route": c.route, "actor": c.actor, "scope": c.scope}

    @app.post("/change")
    def change(c: Annotated[Caller, Depends(caller)]):
        return {"route": c.route}

    @app.post("/approve")
    def approve(c: Annotated[Caller, Depends(browser_caller)]):
        return {"route": c.route}

    return creds, clock, TestClient(app, base_url="http://127.0.0.1:8765")


def test_the_token_is_32_random_bytes_kept_in_the_token_file(tmp_path):
    creds = Credentials(tmp_path / "token")
    assert len(creds.token) >= 43
    assert (tmp_path / "token").read_text().strip() == creds.token
    assert Credentials(tmp_path / "token").token == creds.token


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_the_token_file_is_readable_by_its_owner_only(tmp_path):
    Credentials(tmp_path / "token")
    assert os.stat(tmp_path / "token").st_mode & 0o777 == 0o600


def test_a_request_with_the_token_is_a_command_line_caller_with_its_actor(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    ACTOR_HEADER: "claude-code"})
    assert r.json() == {"route": "cli", "actor": "claude-code", "scope": "cli"}


def test_a_request_without_a_credential_is_refused_with_401(setup):
    _, _, client = setup
    assert client.get("/who").status_code == 401


def test_a_wrong_token_is_refused_with_401(setup):
    _, _, client = setup
    assert client.get("/who", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_a_one_time_code_gives_a_browser_session_once(setup):
    creds, _, client = setup
    code = creds.issue_code()
    session = creds.redeem_code(code)
    assert session is not None and creds.redeem_code(code) is None
    client.cookies.set(SESSION_COOKIE, session)
    assert client.get("/who").json()["route"] == "interface"


def test_a_one_time_code_expires_after_60_seconds(setup):
    creds, clock, _ = setup
    code = creds.issue_code()
    clock.now += 61
    assert creds.redeem_code(code) is None


def test_a_browser_change_without_an_origin_header_is_refused(setup):
    creds, _, client = setup
    client.cookies.set(SESSION_COOKIE, creds.redeem_code(creds.issue_code()))
    assert client.post("/change").status_code == 403
    assert client.post("/change", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 200


def test_a_request_from_another_origin_is_refused(setup):
    creds, _, client = setup
    r = client.post("/change", headers={"Authorization": f"Bearer {creds.token}",
                                        "Origin": "https://example.org"})
    assert r.status_code == 403


def test_a_request_with_a_foreign_host_header_is_refused(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    "Host": "attacker.example:8765"})
    assert r.status_code == 400


def test_the_command_line_token_cannot_reach_a_browser_only_route(setup):
    creds, _, client = setup
    r = client.post("/approve", headers={"Authorization": f"Bearer {creds.token}"})
    assert r.status_code == 403
    assert "workbench window" in r.json()["detail"]


def test_an_actor_label_with_control_characters_is_refused(setup):
    creds, _, client = setup
    r = client.get("/who", headers={"Authorization": f"Bearer {creds.token}",
                                    ACTOR_HEADER: "bad\x01label"})
    assert r.status_code == 400
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_auth.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.api'`.

- [ ] **Step 3: Write** `src/qchem_workbench/service/auth.py`

```python
"""Credentials for the local HTTP API.

The command line authenticates with a bearer token kept in a file that only the researcher can
read. The browser authenticates with a session cookie that it gets by redeeming a one-time code,
which `qcw open` puts in the URL it opens. Codes and sessions are held in memory, so a restart
of the service ends every browser session.
"""

import hmac
import os
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

CODE_SECONDS = 60
SESSION_SECONDS = 7 * 24 * 3600


def load_or_create_token(path: Path) -> str:
    path = Path(path)
    try:
        token = path.read_text(encoding="utf-8").strip()
        if len(token) >= 43:
            return token
    except FileNotFoundError:
        pass
    token = secrets.token_urlsafe(32)
    # On Windows the file inherits the data folder's access list, which grants the user,
    # SYSTEM and Administrators only; on POSIX the mode is 0600.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    return token


class Credentials:
    def __init__(self, token_path: Path, *, clock: Callable[[], float] = time.monotonic):
        self.token = load_or_create_token(token_path)
        self._clock = clock
        self._codes: dict[str, float] = {}
        self._sessions: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_token(self, presented: str) -> bool:
        return hmac.compare_digest(presented.encode(), self.token.encode())

    def issue_code(self) -> str:
        code = secrets.token_urlsafe(24)
        with self._lock:
            self._codes[code] = self._clock() + CODE_SECONDS
        return code

    def redeem_code(self, code: str) -> str | None:
        with self._lock:
            expiry = self._codes.pop(code, None)
            if expiry is None or self._clock() > expiry:
                return None
            session = secrets.token_urlsafe(32)
            self._sessions[session] = self._clock() + SESSION_SECONDS
            return session

    def check_session(self, session: str) -> bool:
        with self._lock:
            expiry = self._sessions.get(session)
            if expiry is None:
                return False
            if self._clock() > expiry:
                del self._sessions[session]
                return False
            return True
```

- [ ] **Step 4: Write** `src/qchem_workbench/api/security.py`

```python
"""Request checks for the local HTTP API.

Threat model: the service listens on 127.0.0.1, so other computers cannot reach it. Other user
accounts on the same computer can reach the port but cannot read the token file. Web pages in
the researcher's browser can send requests to localhost: the Host check stops DNS rebinding,
the Origin check and the SameSite=Strict cookie stop cross-site requests that change something,
and the absence of CORS headers stops cross-site pages from reading responses. Software that
runs as the researcher can read the token, which spec section 4 records as a documented limit.
"""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SESSION_COOKIE = "qcw_session"
ACTOR_HEADER = "X-QCW-Actor"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class Caller:
    route: Literal["cli", "interface"]
    actor: str | None
    scope: Literal["cli", "browser"]


def _actor(request: Request) -> str | None:
    actor = request.headers.get(ACTOR_HEADER)
    if actor is None or actor == "":
        return None
    if len(actor) > 100 or not actor.isprintable():
        raise HTTPException(400, f"the {ACTOR_HEADER} header must be printable text of at most "
                                 "100 characters")
    return actor


def caller(request: Request) -> Caller:
    credentials = request.app.state.ctx.credentials
    actor = _actor(request)
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer ") and credentials.check_token(auth[len("Bearer "):]):
        return Caller(route="cli", actor=actor, scope="cli")
    session = request.cookies.get(SESSION_COOKIE)
    if session and credentials.check_session(session):
        if request.method not in SAFE_METHODS and request.headers.get("origin") is None:
            raise HTTPException(403, "a browser request that changes something must carry an "
                                     "Origin header")
        return Caller(route="interface", actor=actor, scope="browser")
    raise HTTPException(401, "this request carries no valid credential; the command line reads "
                             "the token from the workbench's data folder, and the browser signs "
                             "in through qcw open", headers={"WWW-Authenticate": "Bearer"})


def browser_caller(who: Annotated[Caller, Depends(caller)]) -> Caller:
    if who.scope != "browser":
        raise HTTPException(403, "only the researcher, in the workbench window, can approve jobs "
                                 "or change approval limits; run qcw open to open it")
    return who


class LocalOnlyMiddleware:
    """Reject requests whose Host or Origin is not this service's own address."""

    def __init__(self, app: ASGIApp, port: int):
        self.app = app
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {f"http://{host}" for host in self.hosts}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in scope.get("headers", [])}
        if headers.get("host") not in self.hosts:
            response = JSONResponse({"detail": "unexpected Host header"}, status_code=400)
            await response(scope, receive, send)
            return
        origin = headers.get("origin")
        cross_site = headers.get("sec-fetch-site") == "cross-site"
        if scope["method"] not in SAFE_METHODS and (
                cross_site or (origin is not None and origin not in self.origins)):
            response = JSONResponse({"detail": "requests from other sites are refused"},
                                    status_code=403)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_auth.py -v`
Expected: 12 passed on Linux and macOS; 11 passed and 1 skipped on Windows.

- [ ] **Step 6: Record the decision in `docs/decisions.md`**

Append:

```markdown
## The local HTTP API trusts the token file and browser sessions, and checks Host and Origin

Decided 2026-11-24 by Claude for the project lead. Threat model: the service listens on 127.0.0.1 only. Other user accounts on the same computer can connect to the port but cannot read the researcher's files. Web pages open in the researcher's browser can send requests to localhost, including through DNS rebinding. Software running as the researcher, such as an agent, can do anything the researcher can.

- The command line sends `Authorization: Bearer <token>`. The token is 32 random bytes (`secrets.token_urlsafe(32)`) in `<data folder>/token`, mode 0600 on POSIX; on Windows the data folder's inherited access list grants the user, SYSTEM and Administrators only. The token is a local session secret that the service creates; it is not one of the researcher's credentials, which the workbench never writes to disk.
- The browser signs in by opening `/auth/browser?code=<one-time code>`, which `qcw open` builds. A code is valid for 60 seconds and once. The service then sets an HttpOnly, SameSite=Strict session cookie valid for 7 days; sessions are held in memory, so a restart signs the browser out.
- The service refuses a Host other than `127.0.0.1:<port>` or `localhost:<port>` (DNS rebinding), refuses a request that changes something when its Origin is another site or `Sec-Fetch-Site` is `cross-site`, requires an Origin on browser requests that change something, and sends no CORS headers.
- A request's route comes from its credential: the token gives `cli` and a browser session gives `interface`, so `Provenance.route` keeps exactly these two values (roadmap item from the Plan 1 review). The optional `X-QCW-Actor` header carries the actor label; the command line sets it from `--actor` or `QCW_ACTOR`.
- Only a browser session can approve or reject jobs or change approval limits. Software running as the researcher could still sign in a browser session through `qcw open` or edit the settings file, which is the documented limit spec section 4 already states.
```

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/service/auth.py src/qchem_workbench/api tests/unit/test_auth.py docs/decisions.md
git commit -m "Authenticate local API requests by the token file or a browser session, take the route from the credential, and refuse foreign Host and Origin headers"
```

---

### Task 5: The event bus for live updates

**Files:**
- Create: `src/qchem_workbench/api/events.py`, `tests/unit/test_events.py`

**Interfaces:**
- Produces:
  - `EventBus(epoch: str, backlog: int = 1000)` with `publish(kind, payload) -> str` (the event ID, `"<epoch>:<seq>"`), `subscribe(last_id) -> (queue, backlog, resync)`, `unsubscribe(queue)`, `subscriber_count() -> int`. `publish` is safe to call from any thread.
  - `format_event(event) -> str` and the async generator `stream(bus, last_id, *, is_disconnected, max_events=None, keepalive=15.0)`.
  - A client whose `Last-Event-ID` comes from an earlier service run (another epoch) or from before the buffer receives `event: resync`, which tells it to fetch the current state.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_events.py`

```python
import asyncio
import threading

from qchem_workbench.api.events import EventBus, stream


async def _never():
    return False


async def _collect(chunks):
    return [chunk async for chunk in chunks]


def test_a_subscriber_receives_the_events_published_after_it_subscribed():
    async def main():
        bus = EventBus(epoch="e1")

        async def publish_later():
            await asyncio.sleep(0.01)
            bus.publish("job", {"n": 1})
            bus.publish("job", {"n": 2})

        task = asyncio.create_task(publish_later())
        out = await _collect(stream(bus, None, is_disconnected=_never, max_events=2))
        await task
        return out

    assert asyncio.run(main()) == ['id: e1:1\nevent: job\ndata: {"n":1}\n\n',
                                   'id: e1:2\nevent: job\ndata: {"n":2}\n\n']


def test_a_reconnecting_subscriber_receives_the_events_it_missed():
    bus = EventBus(epoch="e1")
    for n in range(3):
        bus.publish("job", {"n": n})
    out = asyncio.run(_collect(stream(bus, "e1:1", is_disconnected=_never, max_events=2)))
    assert [chunk.splitlines()[0] for chunk in out] == ["id: e1:2", "id: e1:3"]


def test_a_subscriber_from_an_earlier_service_run_is_told_to_resync():
    bus = EventBus(epoch="e2")
    bus.publish("job", {"n": 1})
    out = asyncio.run(_collect(stream(bus, "e1:7", is_disconnected=_never, max_events=1)))
    assert out == ["event: resync\ndata: {}\n\n"]


def test_a_subscriber_older_than_the_buffer_is_told_to_resync():
    bus = EventBus(epoch="e1", backlog=2)
    for n in range(5):
        bus.publish("job", {"n": n})
    out = asyncio.run(_collect(stream(bus, "e1:1", is_disconnected=_never, max_events=1)))
    assert out == ["event: resync\ndata: {}\n\n"]


def test_an_event_published_from_another_thread_reaches_the_subscriber():
    async def main():
        bus = EventBus(epoch="e1")
        threading.Timer(0.02, bus.publish, args=("job", {"from": "thread"})).start()
        return await _collect(stream(bus, None, is_disconnected=_never, max_events=1))

    assert asyncio.run(main()) == ['id: e1:1\nevent: job\ndata: {"from":"thread"}\n\n']


def test_a_finished_stream_removes_its_subscriber():
    bus = EventBus(epoch="e1")
    bus.publish("job", {})
    asyncio.run(_collect(stream(bus, "e1:0", is_disconnected=_never, max_events=1)))
    assert bus.subscriber_count() == 0
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_events.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.api.events'`.

- [ ] **Step 3: Write** `src/qchem_workbench/api/events.py`

```python
"""Live job updates as Server-Sent Events (spec section 4, component api).

Each event has the ID "<epoch>:<sequence>". The epoch changes with every service start, so a
browser that reconnects after a restart, or after more events than the buffer holds, receives
"resync" and fetches the current state instead of missing changes.
"""

import asyncio
import json
import threading
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable

Event = tuple[int, str, dict]


class EventBus:
    def __init__(self, epoch: str, backlog: int = 1000):
        self.epoch = epoch
        self._lock = threading.Lock()
        self._seq = 0
        self._backlog: deque[Event] = deque(maxlen=backlog)
        self._subscribers: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}

    def event_id(self, seq: int) -> str:
        return f"{self.epoch}:{seq}"

    def publish(self, kind: str, payload: dict) -> str:
        with self._lock:
            self._seq += 1
            event = (self._seq, kind, payload)
            self._backlog.append(event)
            subscribers = list(self._subscribers.items())
        for queue, loop in subscribers:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                pass  # that subscriber's event loop has closed
        return self.event_id(event[0])

    def subscribe(self, last_id: str | None) -> tuple[asyncio.Queue, list[Event], bool]:
        queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()
        with self._lock:
            backlog: list[Event] = []
            resync = False
            if last_id is not None:
                epoch, _, seq_text = last_id.partition(":")
                if epoch != self.epoch or not seq_text.isdigit():
                    resync = True
                else:
                    seq = int(seq_text)
                    oldest = self._backlog[0][0] if self._backlog else self._seq + 1
                    if seq < oldest - 1:
                        resync = True
                    else:
                        backlog = [e for e in self._backlog if e[0] > seq]
            self._subscribers[queue] = loop
        return queue, backlog, resync

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.pop(queue, None)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)


def format_event(bus: EventBus, event: Event) -> str:
    seq, kind, payload = event
    data = json.dumps(payload, separators=(",", ":"))
    return f"id: {bus.event_id(seq)}\nevent: {kind}\ndata: {data}\n\n"


async def stream(bus: EventBus, last_id: str | None, *,
                 is_disconnected: Callable[[], Awaitable[bool]],
                 max_events: int | None = None, keepalive: float = 15.0) -> AsyncIterator[str]:
    queue, backlog, resync = bus.subscribe(last_id)
    sent = 0
    try:
        if resync:
            yield "event: resync\ndata: {}\n\n"
            sent += 1
        for event in backlog:
            if max_events is not None and sent >= max_events:
                return
            yield format_event(bus, event)
            sent += 1
        while max_events is None or sent < max_events:
            if await is_disconnected():
                return
            try:
                event = await asyncio.wait_for(queue.get(), timeout=keepalive)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield format_event(bus, event)
            sent += 1
    finally:
        bus.unsubscribe(queue)
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_events.py -v`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/api/events.py tests/unit/test_events.py
git commit -m "Add the event bus that streams job changes as Server-Sent Events with replay and resync"
```

---

### Task 6: The HTTP API

**Files:**
- Create: `src/qchem_workbench/api/context.py`, `src/qchem_workbench/api/summary.py`, `src/qchem_workbench/api/models.py`, `src/qchem_workbench/api/app.py`, `src/qchem_workbench/api/openapi.py`, `docs/api/openapi.json` (generated), `tests/unit/test_api.py`
- Modify: `tests/conftest.py` (the `api_env` fixture)

**Interfaces:**
- Consumes: `JobManager`, `FolderStorage`, `SettingsStore`, `Credentials`, `EventBus`, `parse_job_input`, `build_molecules`, `resolve`, `check_basis_covers`, `approval_reasons`, `record_change`, `save_targets`.
- Produces:
  - `ServiceInfo(version, pid, port, started_at)` with `url`; `ApiContext(home, storage, manager, settings, credentials, bus, info, inhibitor, notifier, sign_in_files, shutdown=<no-op>, startup_report=None)` (`sign_in_files` is a `SignInFiles` from Task 4). `inhibitor` and `notifier` need only a `status() -> str` method here.
  - `result_summary(result) -> dict` with the keys `status`, `phase`, `energy_hartree`, `is_minimum`, `imaginary_count`, `warnings`, `device`, `thermochemistry`, `failure`, `methods_paragraph`, `citations`.
  - Models: `HoldOut`, `JobOut` (with `job_out(view, storage)`), `ProjectOut` (`project_out(info)`), `ProjectIn`, `RegisterIn`, `SubmissionIn`, `SubmissionOut`, `SetOut`, `ResultOut`, `PriorityIn`, `MoveIn`, `RescheduleIn`, `RerunIn`, `TargetOut`, `TargetPatch`, `SettingsPatch`, `ServiceOut`, `BrowserCodeOut`, `RebuildOut`, `HealthOut`.
  - `create_app(ctx: ApiContext | None) -> FastAPI` (with `ctx=None` it serves only to build the OpenAPI document), `publish_jobs(ctx)` (connects the manager's job listener to the bus), and `router` (`APIRouter(prefix="/api/v1")`) for later tasks to add routes to.
  - Routes, all under `/api/v1`: `GET /health` (no credential); `GET /service`, `POST /service/stop`, `POST /auth/browser-code`; `GET /projects`, `POST /projects`, `POST /projects/register`, `GET /projects/{project}`; `POST /submissions`; `GET /jobs`, `GET /jobs/{job_id}`, `GET /jobs/{job_id}/result`, `POST /jobs/{job_id}/cancel`, `POST /jobs/{job_id}/priority`, `POST /jobs/{job_id}/move`, `POST /jobs/{job_id}/reschedule`, `POST /jobs/{job_id}/rerun`; `GET /sets`, `GET /sets/{set_id}`, `POST /sets/{set_id}/cancel`, `POST /sets/{set_id}/reschedule`; `GET /targets`, `PATCH /targets/{name}`; `GET /settings`, `PATCH /settings`; `POST /index/rebuild`; `GET /events`.
  - Errors are JSON `{"detail": "<message>"}`: 401 no credential, 403 refused, 404 `NotFound`, 409 `InvalidOperation` or `ProjectExists`, 422 input, setting or validation errors, 503 `EngineUnavailable`, 507 `StorageFull`.
  - In `tests/conftest.py`: `StubStatus`, `ApiEnv` (with `auth(actor=None)`, `browser()`, `tick(seconds=5)`) and the `api_env` fixture.

- [ ] **Step 1: Add the `api_env` fixture** to the end of `tests/conftest.py`

```python
class StubStatus:
    def __init__(self, text: str):
        self.text = text

    def status(self) -> str:
        return self.text


WATER_INPUT = ('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
               'device = "cpu"\n[[molecule]]\nname = "water"\nxyz_file = "water.xyz"\n')


@dataclass
class ApiEnv:
    ctx: Any
    client: Any
    executor: FakeExecutor
    clock: FakeClock
    project_id: str

    def auth(self, actor: str | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.ctx.credentials.token}"}
        if actor is not None:
            headers["X-QCW-Actor"] = actor
        return headers

    def browser(self):
        from fastapi.testclient import TestClient

        creds = self.ctx.credentials
        session = creds.redeem_code(creds.issue_code())
        browser = TestClient(self.client.app, base_url="http://127.0.0.1:8765",
                             headers={"Origin": "http://127.0.0.1:8765",
                                      "X-QCW-Session-Key": session.key})
        browser.cookies.set("qcw_session", session.session)
        return browser

    def tick(self, seconds: float = 5) -> None:
        self.clock.advance(seconds=seconds)
        self.ctx.manager.tick()

    def submit(self, n: int = 1, actor: str | None = None, **fields) -> dict:
        molecules = "".join(f'[[molecule]]\nname = "water-{i + 1}"\nxyz_file = "water.xyz"\n'
                            for i in range(n))
        text = WATER_INPUT.split("[[molecule]]")[0] + molecules
        body = {"project": self.project_id, "input_toml": text,
                "files": {"water.xyz": WATER_XYZ}, **fields}
        response = self.client.post("/api/v1/submissions", json=body, headers=self.auth(actor))
        assert response.status_code == 201, response.text
        self.clock.advance(seconds=1)  # later submissions queue behind this one
        return response.json()


@pytest.fixture
def api_env(tmp_path, water):
    """The API over a JobManager with a FakeExecutor, a FakeClock, one project "Test", and a
    TestClient that sends Host 127.0.0.1:8765."""
    from fastapi.testclient import TestClient

    from qchem_workbench import __version__
    from qchem_workbench.api.app import create_app, publish_jobs
    from qchem_workbench.api.context import ApiContext, ServiceInfo
    from qchem_workbench.api.events import EventBus
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.targets import TargetConfig
    from qchem_workbench.service.auth import Credentials
    from qchem_workbench.service.home import Home
    from qchem_workbench.service.settings import SettingsStore
    from qchem_workbench.service.signin import SignInFiles
    from qchem_workbench.storage.folders import FolderStorage

    home = Home(tmp_path / "home")
    home.ensure()
    clock = FakeClock()
    storage = FolderStorage(home.index, home.registry, clock=clock)
    project = storage.create_project("Test", tmp_path / "project", route="cli")
    executor = FakeExecutor()
    manager = JobManager(storage, {"local": executor}, {"local": TargetConfig(name="local")},
                         clock=clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    ctx = ApiContext(home=home, storage=storage, manager=manager,
                     settings=SettingsStore(home.settings), credentials=Credentials(home.token),
                     bus=EventBus(epoch="test"),
                     info=ServiceInfo(version=__version__, pid=4242, port=8765,
                                      started_at=FIXED_TIME),
                     inhibitor=StubStatus("sleep is allowed: no job is queued or running"),
                     notifier=StubStatus("desktop notifications are on"),
                     sign_in_files=SignInFiles(tmp_path / "signin", port=8765))
    publish_jobs(ctx)
    client = TestClient(create_app(ctx), base_url="http://127.0.0.1:8765")
    yield ApiEnv(ctx=ctx, client=client, executor=executor, clock=clock,
                 project_id=project.record.project_id)
    storage.close()
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_api.py`

```python
import json
from datetime import timedelta
from pathlib import Path

from qchem_workbench.service.audit import read_changes

OPENAPI = Path(__file__).parents[2] / "docs" / "api" / "openapi.json"


def test_health_answers_without_a_credential(api_env):
    from qchem_workbench import __version__

    assert api_env.client.get("/api/v1/health").json() == {"status": "ok",
                                                           "version": __version__}


def test_every_other_route_needs_a_credential(api_env):
    assert api_env.client.get("/api/v1/jobs").status_code == 401


def test_creating_a_project_records_the_command_line_route_and_actor(api_env, tmp_path):
    r = api_env.client.post("/api/v1/projects", json={"name": "Tautomers",
                                                       "path": str(tmp_path / "taut")},
                            headers=api_env.auth("agent-1"))
    assert r.status_code == 201
    body = r.json()
    assert (body["name"], body["route"], body["actor"]) == ("Tautomers", "cli", "agent-1")
    assert (tmp_path / "taut" / "project.json").is_file()


def test_a_project_without_a_path_is_created_under_the_projects_root(api_env, tmp_path):
    api_env.ctx.settings.update(projects_root=str(tmp_path / "root"))
    r = api_env.client.post("/api/v1/projects", json={"name": "Keto Enol"},
                            headers=api_env.auth())
    assert Path(r.json()["path"]) == (tmp_path / "root" / "keto-enol").resolve()


def test_a_submission_creates_one_queued_job_per_molecule_from_the_sent_input(api_env):
    body = api_env.submit(2, actor="agent-1", set_name="pair")
    assert [j["state"] for j in body["jobs"]] == ["queued", "queued"]
    assert [j["name"] for j in body["jobs"]] == ["water-1", "water-2"]
    assert body["set_id"] is not None and body["approval_required"] is False
    assert body["jobs"][0]["route"] == "cli" and body["jobs"][0]["actor"] == "agent-1"
    assert body["jobs"][0]["provisional_defaults"]


def test_a_submission_with_an_unknown_basis_is_refused_with_422(api_env):
    text = ('[calculation]\ntask = "single-point"\nmethod = "b3lyp-d3bj"\n'
            'basis = "def2-svvp"\n[[molecule]]\nname = "h2"\nxyz = "H 0 0 0\\nH 0 0 0.74"\n')
    r = api_env.client.post("/api/v1/submissions", json={"project": api_env.project_id,
                                                          "input_toml": text},
                            headers=api_env.auth())
    assert r.status_code == 422
    assert "unknown basis set 'def2-svvp'" in r.json()["detail"]


def test_a_command_line_submission_above_the_limits_is_held_for_approval(api_env):
    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    body = api_env.submit(2)
    assert body["approval_required"] is True
    assert body["approval_reasons"] == ["2 jobs in one submission is above the limit of 1"]
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{body['jobs'][0]['job_id']}",
                             headers=api_env.auth()).json()
    assert job["state"] == "queued" and job["holds"][0]["code"] == "awaiting_approval"


def test_job_listing_filters_by_project_and_state(api_env):
    first = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.submit(1)
    api_env.tick()
    r = api_env.client.get("/api/v1/jobs", params={"project": "Test", "state": "submitted"},
                           headers=api_env.auth())
    assert [j["job_id"] for j in r.json()] == [first]


def test_cancelling_through_the_api_records_the_route_and_actor(api_env):
    from qchem_workbench.storage.eventlog import read_events

    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.post(f"/api/v1/jobs/{job_id}/cancel", headers=api_env.auth("agent-1"))
    assert r.json()["state"] == "cancelled"
    events = read_events(api_env.ctx.storage.job_path(job_id) / "events.jsonl")
    assert ("cancel_requested", "cli", "agent-1") in [(e.kind, e.route, e.actor) for e in events]


def test_moving_a_job_to_the_top_of_its_queue(api_env):
    ids = [j["job_id"] for j in api_env.submit(3)["jobs"]]
    r = api_env.client.post(f"/api/v1/jobs/{ids[2]}/move", json={"to": "top"},
                            headers=api_env.auth())
    queued = api_env.client.get("/api/v1/jobs", params={"state": "queued"},
                                headers=api_env.auth()).json()
    first = min(queued, key=lambda j: (-j["priority"], j["position"]))
    assert r.status_code == 200 and first["job_id"] == ids[2]


def test_a_finished_job_returns_its_result_and_summary(api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=api_env.auth()).json()
    assert body["summary"]["status"] == "completed"
    assert body["summary"]["phase"] == "gas"
    assert body["summary"]["methods_paragraph"]
    assert body["result"]["energy_hartree"] == -76.41888582246563


def test_the_result_of_a_job_that_has_not_finished_is_refused_with_409(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=api_env.auth())
    assert r.status_code == 409 and "has no result" in r.json()["detail"]


def test_rescheduling_a_set_moves_every_queued_job_in_it(api_env):
    body = api_env.submit(2)
    later = (api_env.clock.now + timedelta(hours=10)).isoformat()
    r = api_env.client.post(f"/api/v1/sets/{body['set_id']}/reschedule",
                            json={"not_before": later}, headers=api_env.auth())
    assert [j["not_before"] for j in r.json()["jobs"]] == [later.replace("+00:00", "Z")] * 2


def test_rerunning_a_job_creates_a_new_job_that_names_the_original(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.post(f"/api/v1/jobs/{job_id}/rerun", json={}, headers=api_env.auth())
    new = r.json()["jobs"][0]
    assert r.status_code == 201 and new["job_id"] != job_id
    assert api_env.ctx.storage.spec(new["job_id"]).rerun_of == job_id


def test_changing_a_target_saves_it_records_the_change_and_applies_it(api_env):
    r = api_env.client.patch("/api/v1/targets/local",
                             json={"max_concurrent": 2, "run_windows": ["daily 20:00-07:00"]},
                             headers=api_env.auth("agent-1"))
    assert r.json()["config"]["max_concurrent"] == 2
    assert api_env.ctx.manager.targets["local"].run_windows == ("daily 20:00-07:00",)
    saved = json.loads(api_env.ctx.home.targets.read_text())
    assert saved["targets"][0]["max_concurrent"] == 2
    [change] = read_changes(api_env.ctx.home.changes)
    assert (change["kind"], change["route"], change["actor"]) == ("target", "cli", "agent-1")


def test_a_target_change_with_a_window_that_cannot_be_read_is_refused_with_422(api_env):
    r = api_env.client.patch("/api/v1/targets/local", json={"run_windows": ["weeknights"]},
                             headers=api_env.auth())
    assert r.status_code == 422 and "weeknights" in r.json()["detail"]


def test_rebuilding_the_index_reports_what_it_found(api_env):
    api_env.submit(2)
    r = api_env.client.post("/api/v1/index/rebuild", headers=api_env.auth())
    assert r.json() == {"projects": 1, "jobs": 2, "sets": 1, "problems": []}


def test_the_service_status_reports_reconciliation_sleep_and_notifications(api_env):
    body = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert body["reconciled"] is True and body["port"] == 8765
    assert body["sleep"] == "sleep is allowed: no job is queued or running"
    assert body["notifications"] == "desktop notifications are on"


def test_the_event_stream_replays_job_events_after_a_last_event_id(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    headers = {**api_env.auth(), "Last-Event-ID": "test:0"}
    with api_env.client.stream("GET", "/api/v1/events", params={"max_events": 1},
                               headers=headers) as r:
        text = "".join(r.iter_text())
    assert text.startswith("id: test:1\nevent: job\n")
    assert json.loads(text.split("data: ", 1)[1])["job_id"] == job_id


def test_an_unknown_job_is_404(api_env):
    assert api_env.client.get("/api/v1/jobs/nope", headers=api_env.auth()).status_code == 404


def test_the_openapi_document_matches_the_published_copy():
    from qchem_workbench.api.app import create_app

    assert create_app(None).openapi() == json.loads(OPENAPI.read_text(encoding="utf-8"))
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.api.app'`.

- [ ] **Step 4: Write** `src/qchem_workbench/api/context.py`

```python
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..jobs.manager import JobManager
from ..service.auth import Credentials
from ..service.home import Home
from ..service.settings import SettingsStore
from ..service.signin import SignInFiles
from ..storage.base import RebuildReport
from ..storage.folders import FolderStorage
from .events import EventBus


@dataclass(frozen=True)
class ServiceInfo:
    version: str
    pid: int
    port: int
    started_at: datetime

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


@dataclass
class ApiContext:
    home: Home
    storage: FolderStorage
    manager: JobManager
    settings: SettingsStore
    credentials: Credentials
    bus: EventBus
    info: ServiceInfo
    inhibitor: Any  # status() -> str (service/inhibit.py)
    notifier: Any  # status() -> str (service/notify.py)
    sign_in_files: SignInFiles  # service/signin.py (Task 4)
    shutdown: Callable[[], None] = field(default=lambda: None)
    startup_report: RebuildReport | None = None
```

- [ ] **Step 5: Write** `src/qchem_workbench/api/summary.py`

```python
"""A result's summary for the command line and the API, with the same chemistry warnings,
minimum markings and gas-phase label as the interface (spec section 4, "Same chemistry checks")."""

from dataclasses import asdict
from typing import Any

from ..core.methods_text import citations_for, methods_paragraph
from ..core.result import Result


def result_summary(result: Result) -> dict[str, Any]:
    done = result.status == "completed"
    vib = result.vibrations
    warnings = [w for w in (vib.residual_gradient.warning if vib else None,
                            result.thermochemistry_warning) if w]
    return {
        "status": result.status,
        "phase": result.phase,
        "energy_hartree": result.energy_hartree,
        "is_minimum": vib.is_minimum if vib else None,
        "imaginary_count": vib.imaginary_count if vib else None,
        "warnings": warnings,
        "device": result.provenance.device,
        # enthalpy_hartree and gibbs_hartree are absolute totals that include E0.
        "thermochemistry": result.thermochemistry.model_dump() if result.thermochemistry
        else None,
        "failure": result.failure.model_dump() if result.failure else None,
        "methods_paragraph": methods_paragraph(result) if done else None,
        "citations": [asdict(c) for c in citations_for(result)] if done else [],
    }
```

- [ ] **Step 6: Write** `src/qchem_workbench/api/models.py`

```python
"""Request and response models of the HTTP API. TypeScript types for the interface are
generated from the OpenAPI document built from these (spec section 4, component api)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.calculation import Device
from ..jobs.manager import JobView
from ..jobs.model import Approval, JobFailure, JobState, LateStart, Outcome, StateEntry
from ..jobs.targets import TargetConfig
from ..service.settings import NotificationSettings
from ..storage.folders import FolderStorage
from ..storage.records import ProjectInfo


class HoldOut(BaseModel):
    code: str
    message: str


class JobOut(BaseModel):
    job_id: str
    project_id: str
    set_id: str | None
    name: str
    target: str
    task: str
    method: str
    basis: str
    route: str
    actor: str | None
    created_at: datetime
    state: JobState
    outcome: Outcome | None
    failure: JobFailure | None
    priority: int
    position: float
    not_before: datetime | None
    approval: Approval
    approval_reasons: list[str]
    cancel_requested: bool
    depends_on: list[str]
    rerun_of: str | None
    holds: list[HoldOut]
    late_start: LateStart | None
    history: list[StateEntry]
    confirmed_current: bool
    last_confirmed_at: datetime
    provisional_defaults: list[str]
    bundle_dir: str
    result_available: bool


def job_out(view: JobView, storage: FolderStorage) -> JobOut:
    spec, status = view.spec, view.status
    bundle = storage.bundle_dir(spec.job_id)
    calc = spec.calculation
    return JobOut(
        job_id=spec.job_id, project_id=spec.project_id, set_id=spec.set_id, name=spec.name,
        target=spec.target, task=calc.task.value, method=calc.value("method"),
        basis=calc.value("basis"), route=spec.route, actor=spec.actor,
        created_at=spec.created_at, state=status.state, outcome=status.outcome,
        failure=status.failure, priority=status.priority, position=status.position,
        not_before=status.not_before, approval=status.approval,
        approval_reasons=list(spec.approval_reasons), cancel_requested=status.cancel_requested,
        depends_on=list(spec.depends_on), rerun_of=spec.rerun_of,
        holds=[HoldOut(code=h.code, message=h.message) for h in view.holds],
        late_start=status.late_start, history=list(status.history),
        confirmed_current=view.confirmed_current, last_confirmed_at=view.last_confirmed_at,
        provisional_defaults=calc.provisional_defaults(), bundle_dir=str(bundle),
        result_available=(bundle / OUTPUT_DIR / RESULT_FILE).is_file(),
    )


class ProjectOut(BaseModel):
    project_id: str
    name: str
    path: str
    created_at: datetime
    route: str
    actor: str | None
    available: bool


def project_out(info: ProjectInfo) -> ProjectOut:
    r = info.record
    return ProjectOut(project_id=r.project_id, name=r.name, path=str(info.path),
                      created_at=r.created_at, route=r.route, actor=r.actor,
                      available=info.available)


class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    path: str | None = None


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class SubmissionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str  # the project's name or ID
    input_toml: str
    files: dict[str, str] = Field(default_factory=dict)  # XYZ files named by the input
    target: str = "local"
    device: Device | None = None
    not_before: datetime | None = None
    after: list[str] = Field(default_factory=list)
    priority: int = 0
    set_name: str | None = None


class SubmissionOut(BaseModel):
    jobs: list[JobOut]
    set_id: str | None
    approval_required: bool
    approval_reasons: list[str]


class SetOut(BaseModel):
    set_id: str
    project_id: str
    name: str
    created_at: datetime
    route: str
    actor: str | None
    jobs: list[JobOut]


class ResultOut(BaseModel):
    job_id: str
    summary: dict[str, Any]
    result: dict[str, Any]


class PriorityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    priority: int


class MoveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    before: str | None = None
    after: str | None = None
    to: Literal["top", "bottom"] | None = None


class RescheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    not_before: datetime | None


class RerunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str | None = None


class TargetOut(BaseModel):
    name: str
    config: TargetConfig
    available: bool
    unavailable_reason: str | None
    running: int
    queued: int


class TargetPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_concurrent: int | None = None
    cpus_per_job: int | None = None
    gpu_devices: list[str] | None = None
    run_windows: list[str] | None = None
    min_free_disk_mb: int | None = None
    # Settings to return to their defaults (every CPU, every GPU).
    clear: list[Literal["cpus_per_job", "gpu_devices"]] = Field(default_factory=list)


class SettingsPatch(BaseModel):
    """Settings the command line may change. Approval limits change only in the browser."""

    model_config = ConfigDict(extra="forbid")

    port: int | None = Field(default=None, ge=0, le=65535)
    engine_image: str | None = None
    projects_root: str | None = None
    notifications: NotificationSettings | None = None


class ServiceOut(BaseModel):
    version: str
    pid: int
    port: int
    url: str
    started_at: datetime
    reconciled: bool
    sleep: str
    notifications: str
    storage_problem: str | None
    unavailable_targets: dict[str, str]


class BrowserCodeOut(BaseModel):
    """The sign-in page the service wrote: a file in the data folder that only the researcher can
    read and that holds the one-time code, so the code never appears on a command line."""

    path: str


class RebuildOut(BaseModel):
    projects: int
    jobs: int
    sets: int
    problems: list[str]


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str
```

- [ ] **Step 7: Write** `src/qchem_workbench/api/app.py`

```python
"""The workbench's local HTTP API (spec section 4, component api).

The interface and the command line both use these routes, so every operation the interface
offers has a command (spec section 4, "Use by local agents"). Every route except /health needs
a credential (api/security.py), and every change records the caller's route and actor.
"""

import re
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from .. import __version__
from ..chem.materialise import build_molecules
from ..core.basis import check_basis_covers
from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.calculation import resolve
from ..core.errors import InputError, SettingError
from ..core.inputfile import parse_job_input
from ..core.methods import METHODS
from ..core.result import read_result
from ..executors.base import EngineUnavailable
from ..jobs.approval import approval_reasons
from ..jobs.manager import InvalidOperation, NewJob, SubmissionRequest
from ..jobs.model import ACTIVE_STATES, JobState
from ..jobs.targets import TargetConfig, save_targets
from ..service.audit import record_change
from ..service.auth import TooManyCodes, UnsafeTokenFile
from ..service.home import default_projects_root
from ..service.settings import Settings
from ..storage.base import NotFound, ProjectExists, StorageFull
from .context import ApiContext
from .events import stream
from .models import (
    BrowserCodeOut,
    HealthOut,
    JobOut,
    MoveIn,
    PriorityIn,
    ProjectIn,
    ProjectOut,
    RebuildOut,
    RegisterIn,
    RerunIn,
    RescheduleIn,
    ResultOut,
    ServiceOut,
    SetOut,
    SettingsPatch,
    SubmissionIn,
    SubmissionOut,
    TargetOut,
    TargetPatch,
    job_out,
    project_out,
)
from .security import Caller, LocalOnlyMiddleware, caller
from .summary import result_summary

router = APIRouter(prefix="/api/v1")


def _ctx(request: Request) -> ApiContext:
    return request.app.state.ctx


Ctx = Annotated[ApiContext, Depends(_ctx)]
Who = Annotated[Caller, Depends(caller)]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "project"


def _validation_text(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'value'}: {e['msg']}"
                     for e in exc.errors())


def _job(ctx: ApiContext, job_id: str) -> JobOut:
    return job_out(ctx.manager.view(job_id), ctx.storage)


def _set_out(ctx: ApiContext, set_id: str) -> SetOut:
    record = ctx.storage.job_set(set_id)
    return SetOut(set_id=record.set_id, project_id=record.project_id, name=record.name,
                  created_at=record.created_at, route=record.route, actor=record.actor,
                  jobs=[_job(ctx, j) for j in record.job_ids])


def _target_out(ctx: ApiContext, name: str) -> TargetOut:
    config = ctx.manager.targets.get(name)
    if config is None:
        raise NotFound(f"there is no compute target named {name!r}")
    unavailable = ctx.manager.unavailable_targets()
    rows = ctx.storage.jobs(target=name, states=[JobState.QUEUED, *ACTIVE_STATES])
    return TargetOut(name=name, config=config, available=name not in unavailable,
                     unavailable_reason=unavailable.get(name),
                     running=sum(1 for _, st in rows if st.state in ACTIVE_STATES),
                     queued=sum(1 for _, st in rows if st.state == JobState.QUEUED))


def _submit(ctx: ApiContext, who: Caller, *, project_id: str, calculation, molecules, target,
            not_before=None, after=(), priority=0, set_name=None,
            rerun_of=None) -> SubmissionOut:
    limits = ctx.settings.load().approval
    reasons = approval_reasons(who.route, molecules, target, limits)
    views = ctx.manager.submit(SubmissionRequest(
        project_id=project_id, calculation=calculation,
        molecules=tuple(NewJob(name=m.name or f"molecule-{i + 1}", molecule=m)
                        for i, m in enumerate(molecules)),
        route=who.route, target=target, actor=who.actor, set_name=set_name,
        not_before=not_before, priority=priority, after=tuple(after),
        approval_reasons=reasons, rerun_of=rerun_of))
    return SubmissionOut(jobs=[job_out(v, ctx.storage) for v in views],
                         set_id=views[0].spec.set_id, approval_required=bool(reasons),
                         approval_reasons=list(reasons))


# Service ------------------------------------------------------------------------------------

@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok", version=__version__)


@router.get("/service", response_model=ServiceOut)
def service_status(ctx: Ctx, who: Who) -> ServiceOut:
    info = ctx.info
    return ServiceOut(version=info.version, pid=info.pid, port=info.port, url=info.url,
                      started_at=info.started_at, reconciled=ctx.manager.reconciled,
                      sleep=ctx.inhibitor.status(), notifications=ctx.notifier.status(),
                      storage_problem=ctx.manager.storage_problem,
                      unavailable_targets=ctx.manager.unavailable_targets())


@router.post("/service/stop", status_code=202)
def service_stop(ctx: Ctx, who: Who) -> dict:
    ctx.shutdown()
    return {"stopping": True}


@router.post("/auth/browser-code", response_model=BrowserCodeOut, responses=errors(403, 409))
def browser_code(ctx: Ctx, who: Who,
                 next_path: Annotated[str, Query(alias="next", max_length=2048,
                                                 pattern=r"^/([^/\\].*)?$")] = "/approvals",
                 ) -> BrowserCodeOut:
    try:
        code = ctx.credentials.issue_code()
    except TooManyCodes as error:
        raise HTTPException(409, str(error)) from None
    try:
        return BrowserCodeOut(path=str(ctx.sign_in_files.write(code, next_path)))
    except UnsafeTokenFile as error:  # the sign-in folder is loose or not the user's own
        raise HTTPException(409, str(error)) from None


# Projects -----------------------------------------------------------------------------------

@router.get("/projects", response_model=list[ProjectOut])
def list_projects(ctx: Ctx, who: Who) -> list[ProjectOut]:
    return [project_out(p) for p in ctx.storage.projects()]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, ctx: Ctx, who: Who) -> ProjectOut:
    settings = ctx.settings.load()
    root = Path(settings.projects_root) if settings.projects_root else default_projects_root()
    path = Path(body.path) if body.path else root / _slug(body.name)
    return project_out(ctx.storage.create_project(body.name, path, route=who.route,
                                                  actor=who.actor))


@router.post("/projects/register", response_model=ProjectOut)
def register_project(body: RegisterIn, ctx: Ctx, who: Who) -> ProjectOut:
    info = ctx.storage.register_project(Path(body.path))
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="project-register",
                  data={"project_id": info.record.project_id, "path": str(info.path)})
    return project_out(info)


@router.get("/projects/{project}", response_model=ProjectOut)
def show_project(project: str, ctx: Ctx, who: Who) -> ProjectOut:
    return project_out(ctx.storage.find_project(project))


# Jobs ---------------------------------------------------------------------------------------

@router.post("/submissions", response_model=SubmissionOut, status_code=201)
def submit(body: SubmissionIn, ctx: Ctx, who: Who) -> SubmissionOut:
    project = ctx.storage.find_project(body.project)
    job = parse_job_input(body.input_toml, Path("submitted input"), files=body.files)
    request = job.calculation
    if body.device is not None:
        request = request.model_copy(update={"device": body.device})
    calculation = resolve(request)
    molecules = build_molecules(job)
    fixed = METHODS[calculation.value("method")].basis_fixed
    for molecule in molecules:
        try:
            check_basis_covers(calculation.value("basis"), molecule.elements, strict=not fixed)
        except SettingError as exc:
            raise SettingError(f"molecule {molecule.name!r}: {exc}") from exc
    return _submit(ctx, who, project_id=project.record.project_id, calculation=calculation,
                   molecules=molecules, target=body.target, not_before=body.not_before,
                   after=body.after, priority=body.priority, set_name=body.set_name)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(ctx: Ctx, who: Who, project: str | None = None,
              state: Annotated[list[JobState] | None, Query()] = None,
              set_id: str | None = None, target: str | None = None,
              limit: Annotated[int, Query(ge=1, le=1000)] = 200,
              offset: Annotated[int, Query(ge=0)] = 0) -> list[JobOut]:
    project_id = ctx.storage.find_project(project).record.project_id if project else None
    views = ctx.manager.views(project_id=project_id, states=state, set_id=set_id,
                              target=target, limit=limit, offset=offset)
    return [job_out(v, ctx.storage) for v in views]


@router.get("/jobs/{job_id}", response_model=JobOut)
def show_job(job_id: str, ctx: Ctx, who: Who) -> JobOut:
    return _job(ctx, job_id)


@router.get("/jobs/{job_id}/result", response_model=ResultOut)
def job_result(job_id: str, ctx: Ctx, who: Who) -> ResultOut:
    status = ctx.storage.status(job_id)
    if status.state != JobState.FINISHED:
        raise InvalidOperation(f"job {job_id} has no result (it is {status.state})")
    result = read_result(ctx.storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE)
    return ResultOut(job_id=job_id, summary=result_summary(result),
                     result=result.model_dump(mode="json"))


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: str, ctx: Ctx, who: Who) -> JobOut:
    return job_out(ctx.manager.cancel(job_id, route=who.route, actor=who.actor), ctx.storage)


@router.post("/jobs/{job_id}/priority", response_model=JobOut)
def set_priority(job_id: str, body: PriorityIn, ctx: Ctx, who: Who) -> JobOut:
    view = ctx.manager.set_priority(job_id, body.priority, route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/move", response_model=JobOut)
def move_job(job_id: str, body: MoveIn, ctx: Ctx, who: Who) -> JobOut:
    view = ctx.manager.move(job_id, before=body.before, after=body.after, to=body.to,
                            route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/reschedule", response_model=JobOut)
def reschedule_job(job_id: str, body: RescheduleIn, ctx: Ctx, who: Who) -> JobOut:
    view = ctx.manager.reschedule(job_id, body.not_before, route=who.route, actor=who.actor)
    return job_out(view, ctx.storage)


@router.post("/jobs/{job_id}/rerun", response_model=SubmissionOut, status_code=201)
def rerun_job(job_id: str, body: RerunIn, ctx: Ctx, who: Who) -> SubmissionOut:
    spec = ctx.storage.spec(job_id)
    molecule = spec.molecule.model_copy(update={"name": spec.name})
    return _submit(ctx, who, project_id=spec.project_id, calculation=spec.calculation,
                   molecules=[molecule], target=body.target or spec.target, rerun_of=job_id)


# Job sets -----------------------------------------------------------------------------------

@router.get("/sets", response_model=list[SetOut])
def list_sets(ctx: Ctx, who: Who, project: str) -> list[SetOut]:
    project_id = ctx.storage.find_project(project).record.project_id
    return [_set_out(ctx, s.set_id) for s in ctx.storage.sets(project_id)]


@router.get("/sets/{set_id}", response_model=SetOut)
def show_set(set_id: str, ctx: Ctx, who: Who) -> SetOut:
    return _set_out(ctx, set_id)


@router.post("/sets/{set_id}/cancel", response_model=SetOut)
def cancel_set(set_id: str, ctx: Ctx, who: Who) -> SetOut:
    ctx.manager.cancel_set(set_id, route=who.route, actor=who.actor)
    return _set_out(ctx, set_id)


@router.post("/sets/{set_id}/reschedule", response_model=SetOut)
def reschedule_set(set_id: str, body: RescheduleIn, ctx: Ctx, who: Who) -> SetOut:
    ctx.manager.reschedule_set(set_id, body.not_before, route=who.route, actor=who.actor)
    return _set_out(ctx, set_id)


# Targets and settings -----------------------------------------------------------------------

@router.get("/targets", response_model=list[TargetOut])
def list_targets(ctx: Ctx, who: Who) -> list[TargetOut]:
    return [_target_out(ctx, name) for name in sorted(ctx.manager.targets)]


@router.patch("/targets/{name}", response_model=TargetOut)
def patch_target(name: str, body: TargetPatch, ctx: Ctx, who: Who) -> TargetOut:
    current = ctx.manager.targets.get(name)
    if current is None:
        raise NotFound(f"there is no compute target named {name!r}")
    changes = body.model_dump(exclude_unset=True, exclude={"clear"})
    data = {**current.model_dump(), **changes, **dict.fromkeys(body.clear)}
    config = TargetConfig.model_validate(data)
    save_targets(ctx.home.targets, {**ctx.manager.targets, name: config})
    ctx.manager.set_target(config)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, **changes, "clear": list(body.clear)})
    return _target_out(ctx, name)


@router.get("/settings", response_model=Settings)
def show_settings(ctx: Ctx, who: Who) -> Settings:
    return ctx.settings.load()


@router.patch("/settings", response_model=Settings)
def patch_settings(body: SettingsPatch, ctx: Ctx, who: Who) -> Settings:
    changes = body.model_dump(exclude_unset=True)
    settings = ctx.settings.update(**changes)
    if "engine_image" in changes:
        for executor in ctx.manager.executors.values():
            if hasattr(executor, "image"):
                executor.image = settings.engine_image
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="settings",
                  data=body.model_dump(mode="json", exclude_unset=True))
    return settings


# Index and live updates ---------------------------------------------------------------------

@router.post("/index/rebuild", response_model=RebuildOut)
def rebuild_index(ctx: Ctx, who: Who) -> RebuildOut:
    report = ctx.storage.rebuild_index()
    return RebuildOut(projects=report.projects, jobs=report.jobs, sets=report.sets,
                      problems=list(report.problems))


@router.get("/events")
async def events(request: Request, ctx: Ctx, who: Who,
                 last_event_id: Annotated[str | None, Header()] = None,
                 max_events: Annotated[int | None, Query(ge=1)] = None) -> StreamingResponse:
    """Job changes as Server-Sent Events; each event's data is a JobOut."""
    return StreamingResponse(
        stream(ctx.bus, last_event_id, is_disconnected=request.is_disconnected,
               max_events=max_events),
        media_type="text/event-stream", headers={"Cache-Control": "no-store"})


# The application ----------------------------------------------------------------------------

_STATUS = ((NotFound, 404), (InvalidOperation, 409), (ProjectExists, 409), (InputError, 422),
           (SettingError, 422), (EngineUnavailable, 503), (StorageFull, 507))


def _add_error_handlers(app: FastAPI) -> None:
    for exc_type, status in _STATUS:
        async def handle(request, exc, status=status):
            return JSONResponse({"detail": str(exc)}, status_code=status)
        app.add_exception_handler(exc_type, handle)

    async def invalid(request, exc: ValidationError):
        return JSONResponse({"detail": _validation_text(exc)}, status_code=422)
    app.add_exception_handler(ValidationError, invalid)


def publish_jobs(ctx: ApiContext) -> None:
    """Send every job change to the event bus."""
    ctx.manager.job_listeners.append(
        lambda view: ctx.bus.publish("job", job_out(view, ctx.storage).model_dump(mode="json")))


def create_app(ctx: ApiContext | None) -> FastAPI:
    app = FastAPI(title="qchem-workbench local API (working name)", version=__version__,
                  openapi_url="/api/v1/openapi.json", docs_url=None, redoc_url=None)
    app.state.ctx = ctx
    if ctx is not None:
        app.add_middleware(LocalOnlyMiddleware, port=ctx.info.port)
    _add_error_handlers(app)
    app.include_router(router)
    return app
```

- [ ] **Step 8: Write** `src/qchem_workbench/api/openapi.py` **and generate the published copy**

```python
"""Write the API's OpenAPI document: python -m qchem_workbench.api.openapi docs/api/openapi.json"""

import json
import sys
from pathlib import Path

from .app import create_app


def main(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(create_app(None).openapi(), indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
```

Run: `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`
Expected: the file holds an OpenAPI 3.1 document whose `paths` include `/api/v1/submissions` and `/api/v1/jobs/{job_id}/cancel`.

- [ ] **Step 9: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_api.py -v`
Expected: 21 passed.

- [ ] **Step 10: Commit**

```bash
git add src/qchem_workbench/api docs/api/openapi.json tests/unit/test_api.py tests/conftest.py
git commit -m "Add the local HTTP API for projects, submissions, jobs, sets, targets, settings, the index and live updates, with its published OpenAPI document"
```

---

### Task 7: Approvals in the browser

**Files:**
- Create: `src/qchem_workbench/api/pages.py`, `src/qchem_workbench/api/static/signin.js`, `src/qchem_workbench/api/static/approvals.js`, `src/qchem_workbench/api/static/approvals.css`, `tests/unit/test_pages.py`
- Package data: the `static` folder is included in the wheel (add it to the build's include list in `pyproject.toml`)
- Modify: `src/qchem_workbench/api/app.py`, `docs/api/openapi.json` (regenerated)

**Interfaces:**
- Consumes: `browser_caller`, `Credentials.redeem_code`, `JobManager.approve`/`reject`.
- Produces:
  - API routes `GET /api/v1/approvals` (any credential), `POST /api/v1/approvals/{job_id}/approve`, `POST /api/v1/approvals/{job_id}/reject` and `PUT /api/v1/settings/approval` (browser session only).
  - Pages and files (not in the OpenAPI document): `GET /auth/browser?code=&next=` (sign-in), `GET /approvals` (a shell page with no job data), and `GET /static/signin.js` and `GET /static/approvals.js`. A browser session needs the `X-QCW-Session-Key` header as well as the cookie, and a page navigation or a plain HTML form cannot add a header, so the shell page holds no data and its script reads the key from `sessionStorage` and calls the JSON routes with `fetch` (`GET /api/v1/approvals`, the approve and reject routes, `PUT /api/v1/settings/approval`). Pages carry `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'`, so the pages hold no inline script, and the scripts build the table with `textContent`, never `innerHTML`.
  - `ctx.sign_in_files` is the `SignInFiles` of Task 4 (`service/signin.py`), already part of `ApiContext` from Task 6. This task calls `forget(code)` when a code is redeemed; Task 8 removes leftover files at start.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_pages.py`

```python
from qchem_workbench.jobs.approval import ApprovalLimits


def _held(api_env, n=2):
    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    return [j["job_id"] for j in api_env.submit(n)["jobs"]]


def test_the_command_line_can_list_but_not_approve_jobs_that_wait_for_approval(api_env):
    ids = _held(api_env)
    listed = api_env.client.get("/api/v1/approvals", headers=api_env.auth()).json()
    assert [j["job_id"] for j in listed] == ids
    r = api_env.client.post(f"/api/v1/approvals/{ids[0]}/approve", headers=api_env.auth())
    assert r.status_code == 403


def test_a_browser_session_approves_a_job_and_the_next_pass_starts_it(api_env):
    ids = _held(api_env)
    r = api_env.browser().post(f"/api/v1/approvals/{ids[0]}/approve")
    assert r.json()["approval"] == "approved" and r.json()["route"] == "cli"
    api_env.tick()
    assert api_env.ctx.manager.view(ids[0]).status.state == "submitted"
    assert api_env.ctx.manager.view(ids[1]).status.state == "queued"


def test_a_browser_rejection_cancels_the_job(api_env):
    ids = _held(api_env)
    r = api_env.browser().post(f"/api/v1/approvals/{ids[1]}/reject")
    assert (r.json()["state"], r.json()["approval"]) == ("cancelled", "rejected")


def test_only_the_browser_can_change_the_approval_limits(api_env):
    body = {"max_jobs_per_submission": 5, "max_atoms": 80, "targets_requiring_approval": []}
    assert api_env.client.put("/api/v1/settings/approval", json=body,
                              headers=api_env.auth()).status_code == 403
    r = api_env.browser().put("/api/v1/settings/approval", json=body)
    assert r.json()["approval"]["max_atoms"] == 80


def test_signing_in_with_a_one_time_code_sets_a_strict_http_only_cookie(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code, "next": "/approvals"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "qcw_session=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert '<meta name="qcw-next" content="/approvals">' in r.text


def test_the_sign_in_page_hands_the_session_key_to_a_script_served_by_the_service(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code})
    key = r.text.split('name="qcw-session-key" content="')[1].split('"')[0]
    assert len(key) >= 43 and "<script>" not in r.text
    assert '<script src="/static/signin.js"></script>' in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    cookie = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    assert api_env.ctx.credentials.check_session(cookie, key)


def test_a_used_sign_in_code_is_refused(api_env):
    code = api_env.ctx.credentials.issue_code()
    api_env.client.get("/auth/browser", params={"code": code})
    r = api_env.client.get("/auth/browser", params={"code": code})
    assert r.status_code == 401 and "qcw open" in r.text and "set-cookie" not in r.headers


def test_the_sign_in_never_sends_the_browser_to_another_site(api_env):
    code = api_env.ctx.credentials.issue_code()
    r = api_env.client.get("/auth/browser", params={"code": code, "next": "//evil.example/"})
    assert '<meta name="qcw-next" content="/approvals">' in r.text


def test_redeeming_a_code_deletes_its_sign_in_file(api_env):
    path = api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth()).json()["path"]
    page = open(path, encoding="utf-8").read()
    code = page.split("code=")[1].split("&")[0]
    api_env.client.get("/auth/browser", params={"code": code})
    assert not os.path.exists(path)


def test_the_sign_in_file_redirects_to_the_service_and_is_readable_by_the_user_only(api_env):
    path = api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth()).json()["path"]
    page = open(path, encoding="utf-8").read()
    assert "http://127.0.0.1:8765/auth/browser?code=" in page
    check_private_file(path)


def test_the_approvals_page_is_a_shell_with_no_job_data(api_env):
    _held(api_env)
    r = api_env.client.get("/approvals")
    assert r.status_code == 200 and "water" not in r.text and "<script>" not in r.text
    assert '<script src="/static/approvals.js"></script>' in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_the_scripts_build_the_page_with_text_nodes_only(api_env):
    for name in ("signin.js", "approvals.js"):
        script = api_env.client.get(f"/static/{name}").text
        assert "innerHTML" not in script and "outerHTML" not in script
    assert "X-QCW-Session-Key" in api_env.client.get("/static/approvals.js").text


def test_an_unknown_static_file_is_404(api_env):
    assert api_env.client.get("/static/../pages.py").status_code == 404
    assert api_env.client.get("/static/other.js").status_code == 404
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_pages.py -v`
Expected: FAIL; the approval routes return 404.

- [ ] **Step 3: Add the approval routes to** `src/qchem_workbench/api/app.py`

Add `from ..jobs.approval import ApprovalLimits, approval_reasons` (replacing the existing `approval_reasons` import) and `from .security import Caller, LocalOnlyMiddleware, browser_caller, caller` (replacing the existing security import), and define, after the `Who` alias:

```python
Browser = Annotated[Caller, Depends(browser_caller)]
```

Add these routes before the "Index and live updates" section:

```python
# Approvals ----------------------------------------------------------------------------------

@router.get("/approvals", response_model=list[JobOut])
def list_approvals(ctx: Ctx, who: Who) -> list[JobOut]:
    return [job_out(v, ctx.storage) for v in ctx.manager.views(states=[JobState.QUEUED])
            if v.status.approval == "pending"]


@router.post("/approvals/{job_id}/approve", response_model=JobOut)
def approve_job(job_id: str, ctx: Ctx, who: Browser) -> JobOut:
    return job_out(ctx.manager.approve(job_id, route=who.route, actor=who.actor), ctx.storage)


@router.post("/approvals/{job_id}/reject", response_model=JobOut)
def reject_job(job_id: str, ctx: Ctx, who: Browser) -> JobOut:
    return job_out(ctx.manager.reject(job_id, route=who.route, actor=who.actor), ctx.storage)


@router.put("/settings/approval", response_model=Settings)
def set_approval_limits(body: ApprovalLimits, ctx: Ctx, who: Browser) -> Settings:
    settings = ctx.settings.update(approval=body)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="approval-limits",
                  data=body.model_dump(mode="json"))
    return settings
```

In `create_app`, after `app.include_router(router)`, add:

```python
    from .pages import router as pages_router

    app.include_router(pages_router)
```

- [ ] **Step 4: Write** `src/qchem_workbench/api/pages.py`, `src/qchem_workbench/api/static/signin.js` and `src/qchem_workbench/api/static/approvals.js`

`pages.py` holds the router for `/auth/browser`, `/approvals` and `/static/{name}` (a fixed table of the two script files, read with `importlib.resources`; any other name is 404), and these helpers:

```python
_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "connect-src 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}

```

The sign-in route uses `safe_next` from `service/signin.py` for the `next` value.

The sign-in route redeems the code with `credentials.redeem_code(code)`. When it returns None the route answers 401 with a page that says the link works once for 60 seconds and that `qcw open` makes a new one. Otherwise it calls `ctx.sign_in_files.forget(code)`, sets the `qcw_session` cookie (`max_age=SESSION_SECONDS`, `httponly=True`, `samesite="strict"`, `path="/"`) and answers 200 with a page whose body is only two meta tags, `qcw-session-key` and `qcw-next` (both HTML-escaped), and `<script src="/static/signin.js"></script>`. `signin.js` stores the key with `sessionStorage.setItem("qcwSessionKey", ...)` and calls `location.replace(next)`. The key appears in this one response, which is `no-store`, and nowhere in a URL.

The approvals route answers the same shell page to every request: a heading, an empty `<div id="waiting">`, the limits form with its inputs and `<script src="/static/approvals.js"></script>`; it contains no job data and needs no credential. `approvals.js` reads `qcwSessionKey` from `sessionStorage` (when it is missing it shows "Open this page from a terminal with qcw open"), calls `fetch("/api/v1/approvals", {headers: {"X-QCW-Session-Key": key}})`, builds each row with `textContent`, and wires the Approve and Reject buttons to `POST /api/v1/approvals/{id}/approve|reject` and the form to `PUT /api/v1/settings/approval` with the same header (the browser adds the cookie and the Origin). The page has no stylesheet inline: it links `/static/approvals.css`, added to the table of static files.

- [ ] **Step 5: Regenerate the OpenAPI document and run the tests**

Run: `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json` and then `python -m uv run --extra app pytest tests/unit/test_pages.py tests/unit/test_api.py -v`
Expected: all pass (13 in `test_pages.py`).

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/api docs/api/openapi.json tests/unit/test_pages.py
git commit -m "Let only a browser session approve, reject or change approval limits, and add the sign-in and approvals pages"
```

---

### Task 8: The service process

**Files:**
- Create: `src/qchem_workbench/service/lock.py`, `src/qchem_workbench/service/host.py`, `src/qchem_workbench/service/__main__.py`, `tests/unit/test_host.py`

**Interfaces:**
- Consumes: everything above; `LocalDockerExecutor`; `load_targets`.
- Produces:
  - `InstanceLock(path)` with `acquire() -> bool` and `release()`.
  - `build_service(home, *, executors=None, inhibitor=None, notifier=None, tick_seconds=5.0) -> ApiContext`: rebuilds the index when the last run did not stop cleanly, marks it in use, chooses and keeps the port, connects the bus, creates `ctx.sign_in_files = SignInFiles(default_signin_folder(home.root), port=port)` (a subfolder named by a short hash of the data folder, so another service's files are never touched) and calls `ctx.sign_in_files.remove_all()` to delete the sign-in files that an earlier run left behind (a test passes its own folder through `build_service(..., signin_folder=...)` so that no test touches the real home folder). `ctx.startup_report` holds the rebuild report or `None`.
  - `Ticker(manager, inhibitor, interval)`: a daemon thread that runs `reconcile_at_startup()` once and then `tick()` every interval, and sets the sleep request from `manager.active()`.
  - `write_service_file(home, info)`, `read_service_file(home) -> dict | None`.
  - `run_service(home, **build_options) -> int`: holds the lock, runs uvicorn on 127.0.0.1 and the ticker, and on stop releases sleep, marks the index clean and removes `service.json`. Returns 0, or 3 when another service holds the lock.
  - `python -m qchem_workbench.service run [--home DIR]`.
  - Before Task 9 and Task 11 exist, `build_service` uses `NullInhibitor` and a notifier stub when none is given; Tasks 9 and 11 replace those defaults.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_host.py`

```python
import json
import socket
import threading
import time

import httpx

from qchem_workbench import __version__
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import (
    Ticker,
    build_service,
    read_service_file,
    run_service,
)
from qchem_workbench.service.lock import InstanceLock
from qchem_workbench.service.settings import SettingsStore
from qchem_workbench.storage.folders import FolderStorage


class RecordingInhibitor:
    def __init__(self):
        self.calls = []

    def set_active(self, active, reason):
        self.calls.append(active)

    def release(self):
        self.calls.append("released")

    def status(self):
        return "recording"


def test_a_second_lock_on_the_same_file_is_refused_while_the_first_is_held(tmp_path):
    first, second = InstanceLock(tmp_path / "service.lock"), InstanceLock(tmp_path / "service.lock")
    assert first.acquire() is True
    assert second.acquire() is False
    first.release()
    assert second.acquire() is True
    second.release()


def test_build_service_rebuilds_an_index_whose_last_run_did_not_stop_cleanly(tmp_path,
                                                                            job_spec):
    home = Home(tmp_path / "home")
    home.ensure()
    store = FolderStorage(home.index, home.registry)
    project = store.create_project("P", tmp_path / "p", route="cli")
    store.create_jobs([job_spec(project_id=project.record.project_id)])
    store.mark_clean(False)
    store.close()
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                         signin_folder=tmp_path / "signin")
    assert ctx.startup_report is not None and ctx.startup_report.jobs == 1
    assert ctx.storage.index_clean() is False  # in use until a clean stop
    ctx.storage.close()


def test_build_service_chooses_a_port_once_and_keeps_it(tmp_path):
    home = Home(tmp_path / "home")
    ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                         signin_folder=tmp_path / "signin")
    port = ctx.info.port
    ctx.storage.close()
    assert SettingsStore(home.settings).load().port == port
    again = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                         signin_folder=tmp_path / "signin")
    assert again.info.port == port
    again.storage.close()


def test_build_service_moves_to_a_new_port_when_the_kept_one_is_taken(tmp_path):
    home = Home(tmp_path / "home")
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        taken = busy.getsockname()[1]
        SettingsStore(home.settings).update(port=taken)
        ctx = build_service(home, executors={}, inhibitor=RecordingInhibitor(),
                         signin_folder=tmp_path / "signin")
        assert ctx.info.port != taken
        assert SettingsStore(home.settings).load().port == ctx.info.port
        ctx.storage.close()


def test_the_ticker_reconciles_first_then_passes_and_sets_the_sleep_request():
    calls = []

    class Manager:
        def reconcile_at_startup(self):
            calls.append("reconcile")

        def tick(self):
            calls.append("tick")

        def active(self):
            return True

    inhibitor = RecordingInhibitor()
    ticker = Ticker(Manager(), inhibitor, interval=0.01)
    ticker.start()
    time.sleep(0.1)
    ticker.stop()
    ticker.join(timeout=2)
    assert calls[0] == "reconcile" and "tick" in calls
    assert True in inhibitor.calls


def test_the_running_service_answers_writes_its_service_file_and_cleans_up_on_stop(tmp_path):
    home = Home(tmp_path / "home")
    inhibitor = RecordingInhibitor()
    thread = threading.Thread(target=run_service, args=(home,),
                              kwargs={"executors": {}, "inhibitor": inhibitor,
                                    "signin_folder": tmp_path / "signin"}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    info = None
    while time.monotonic() < deadline:
        info = read_service_file(home)
        if info:
            try:
                if httpx.get(info["url"] + "/api/v1/health", timeout=1).status_code == 200:
                    break
            except httpx.TransportError:
                pass
        time.sleep(0.1)
    assert info is not None and info["version"] == __version__
    token = home.token.read_text().strip()
    r = httpx.post(info["url"] + "/api/v1/service/stop",
                   headers={"Authorization": f"Bearer {token}"}, timeout=5)
    assert r.status_code == 202
    thread.join(timeout=20)
    assert not thread.is_alive()
    assert read_service_file(home) is None
    assert inhibitor.calls[-1] == "released"
    store = FolderStorage(home.index, home.registry)
    assert store.index_clean() is True
    store.close()


def test_a_second_service_on_the_same_data_folder_exits_with_code_3(tmp_path):
    home = Home(tmp_path / "home")
    home.ensure()
    lock = InstanceLock(home.lock)
    assert lock.acquire()
    try:
        assert run_service(home, executors={}, inhibitor=RecordingInhibitor(),
                           signin_folder=tmp_path / "signin") == 3
    finally:
        lock.release()


def test_the_service_file_holds_the_url_port_pid_and_version(tmp_path):
    from datetime import UTC, datetime

    from qchem_workbench.api.context import ServiceInfo
    from qchem_workbench.service.host import write_service_file

    home = Home(tmp_path / "home")
    home.ensure()
    write_service_file(home, ServiceInfo(version="9.9", pid=77, port=48211,
                                         started_at=datetime(2026, 11, 24, tzinfo=UTC)))
    assert json.loads(home.service_file.read_text()) == {
        "schema_version": 1, "url": "http://127.0.0.1:48211", "port": 48211, "pid": 77,
        "version": "9.9", "started_at": "2026-11-24T00:00:00+00:00"}
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_host.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.service.host'`.

- [ ] **Step 3: Write** `src/qchem_workbench/service/lock.py`

```python
"""One service per data folder: an exclusive lock on service.lock, released when the process
ends, so a crashed service never leaves a stale lock."""

import os
from pathlib import Path


class InstanceLock:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._fh = None

    def acquire(self) -> bool:
        fh = open(self.path, "a+")
        try:
            if os.name == "nt":
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self._fh = fh
        return True

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._fh.seek(0)
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        finally:
            self._fh.close()
            self._fh = None
```

- [ ] **Step 4: Write** `src/qchem_workbench/service/host.py`

```python
"""The background service (spec section 4, component service).

One process hosts the job manager, a scheduler thread and the HTTP API. It runs without the
browser open. Engine containers run detached from it, so stopping the service never stops a
job; the next start reconciles every job before showing it as current.
"""

import json
import logging
import logging.handlers
import os
import socket
import threading
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex

import uvicorn

from .. import __version__
from ..api.app import create_app, publish_jobs
from ..api.context import ApiContext, ServiceInfo
from ..api.events import EventBus
from ..executors.local import LocalDockerExecutor
from ..jobs.manager import JobManager
from ..jobs.targets import load_targets
from ..storage.files import replace_text
from ..storage.folders import FolderStorage
from .auth import Credentials
from .home import Home
from .lock import InstanceLock
from .settings import SettingsStore
from .signin import SignInFiles, default_signin_folder

log = logging.getLogger("qchem_workbench.service")
EXIT_ALREADY_RUNNING = 3


class _NoNotifier:
    def send(self, notice) -> None:
        return None

    def status(self) -> str:
        return "notifications are not set up"


def _default_inhibitor():
    from .inhibit import NullInhibitor

    return NullInhibitor("sleep prevention is not set up")


def _default_notifier(settings: SettingsStore):
    return _NoNotifier()


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _configure_logging(home: Home) -> logging.Handler:
    handler = logging.handlers.RotatingFileHandler(home.logs / "service.log",
                                                   maxBytes=5 * 2**20, backupCount=3,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger("qchem_workbench")
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    return handler


def build_service(home: Home, *, executors=None, inhibitor=None, notifier=None,
                  tick_seconds: float = 5.0, signin_folder: Path | None = None) -> ApiContext:
    home.ensure()
    settings_store = SettingsStore(home.settings)
    settings = settings_store.load()
    storage = FolderStorage(home.index, home.registry)
    report = None
    if not storage.index_clean():
        report = storage.rebuild_index()
        log.info("rebuilt the search index: %s projects, %s jobs, %s problems",
                 report.projects, report.jobs, len(report.problems))
    storage.mark_clean(False)
    targets = load_targets(home.targets)
    if executors is None:
        executors = {name: LocalDockerExecutor(settings.engine_image)
                     for name, config in targets.items() if config.kind == "local-docker"}
    manager = JobManager(storage, executors, targets, tick_seconds=tick_seconds)
    port = settings.port
    if port == 0 or not _port_free(port):
        if port:
            log.warning("port %s is in use by another program; moving to a new port", port)
        port = _free_port()
        settings_store.update(port=port)
    info = ServiceInfo(version=__version__, pid=os.getpid(), port=port,
                       started_at=datetime.now(UTC))
    notifier = notifier if notifier is not None else _default_notifier(settings_store)
    ctx = ApiContext(home=home, storage=storage, manager=manager, settings=settings_store,
                     credentials=Credentials(home.token), bus=EventBus(epoch=token_hex(4)),
                     info=info, inhibitor=inhibitor if inhibitor is not None
                     else _default_inhibitor(), notifier=notifier, startup_report=report,
                     sign_in_files=SignInFiles(signin_folder or default_signin_folder(home.root),
                                               port=port))
    ctx.sign_in_files.remove_all()  # files of codes from an earlier run
    publish_jobs(ctx)
    manager.notice_listeners.append(notifier.send)
    return ctx


class Ticker(threading.Thread):
    """The scheduler thread: reconcile once, then one pass per interval."""

    def __init__(self, manager, inhibitor, interval: float):
        super().__init__(daemon=True, name="qcw-scheduler")
        self.manager, self.inhibitor, self.interval = manager, inhibitor, interval
        self._stop = threading.Event()

    def run(self) -> None:
        try:
            self.manager.reconcile_at_startup()
        except Exception:
            log.exception("start-up reconciliation failed; the scheduler continues")
        while True:
            try:
                self.inhibitor.set_active(self.manager.active(),
                                          "workbench jobs are queued or running")
            except Exception:
                log.exception("the sleep request could not be updated")
            if self._stop.wait(self.interval):
                return
            try:
                self.manager.tick()
            except Exception:
                log.exception("a scheduler pass failed; the next pass retries")

    def stop(self) -> None:
        self._stop.set()


def write_service_file(home: Home, info: ServiceInfo) -> None:
    replace_text(home.service_file, json.dumps({
        "schema_version": 1, "url": info.url, "port": info.port, "pid": info.pid,
        "version": info.version, "started_at": info.started_at.isoformat()}, indent=2))


def read_service_file(home: Home) -> dict | None:
    try:
        return json.loads(home.service_file.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def run_service(home: Home, **build_options) -> int:
    home.ensure()
    lock = InstanceLock(home.lock)
    if not lock.acquire():
        print(f"qcw: a workbench service already runs for {home.root}")
        return EXIT_ALREADY_RUNNING
    handler = _configure_logging(home)
    try:
        ctx = build_service(home, **build_options)
        config = uvicorn.Config(create_app(ctx), host="127.0.0.1", port=ctx.info.port,
                                log_config=None, access_log=False, lifespan="off")
        server = uvicorn.Server(config)
        ctx.shutdown = lambda: setattr(server, "should_exit", True)
        ticker = Ticker(ctx.manager, ctx.inhibitor, ctx.manager.tick_seconds)
        ticker.start()
        write_service_file(home, ctx.info)
        log.info("service %s listening on %s", __version__, ctx.info.url)
        try:
            server.run()
        finally:
            ticker.stop()
            ticker.join(timeout=60)
            ctx.inhibitor.release()
            ctx.storage.mark_clean(True)
            ctx.storage.close()
            home.service_file.unlink(missing_ok=True)
            log.info("service stopped")
    finally:
        logging.getLogger("qchem_workbench").removeHandler(handler)
        handler.close()
        lock.release()
    return 0
```

The `_default_inhibitor` import needs `NullInhibitor`; create `src/qchem_workbench/service/inhibit.py` now with only that class, which Task 9 extends:

```python
class NullInhibitor:
    """Used where the system offers no sleep prevention; status() says why."""

    def __init__(self, reason: str):
        self.reason = reason

    def set_active(self, active: bool, reason: str) -> None:
        return None

    def release(self) -> None:
        return None

    def status(self) -> str:
        return self.reason
```

- [ ] **Step 5: Write** `src/qchem_workbench/service/__main__.py`

```python
"""python -m qchem_workbench.service run [--home DIR]: run the workbench service in the
foreground. Autostart and `qcw service start` run this command."""

import argparse
import sys
from pathlib import Path

from .home import resolve_home
from .host import run_service


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m qchem_workbench.service")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run the service in the foreground")
    run.add_argument("--home", type=Path, default=None,
                     help="the workbench's data folder (default: QCW_HOME or the system's)")
    args = parser.parse_args(argv)
    return run_service(resolve_home(args.home))


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_host.py -v`
Expected: 8 passed.

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/service tests/unit/test_host.py
git commit -m "Add the service process: one instance per data folder, the scheduler thread, uvicorn on 127.0.0.1, a kept port, and a clean stop that marks the index clean"
```

---

### Task 9: Keeping the computer awake while jobs are queued or running

**Files:**
- Modify: `src/qchem_workbench/service/inhibit.py` (replace), `src/qchem_workbench/service/host.py` (`_default_inhibitor`)
- Create: `tests/unit/test_inhibit.py`

**Interfaces:**
- Produces: `NullInhibitor(reason)`, `WindowsInhibitor(kernel32=None)`, `CommandInhibitor(command, description, popen=subprocess.Popen)`, and `make_inhibitor(platform=sys.platform, *, popen=subprocess.Popen, which=shutil.which, pid=None, kernel32=None)`. Each has `set_active(active: bool, reason: str)`, `release()` and `status() -> str`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_inhibit.py`

```python
import sys

from qchem_workbench.service.inhibit import (
    CommandInhibitor,
    NullInhibitor,
    WindowsInhibitor,
    make_inhibitor,
)

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


class FakeKernel32:
    def __init__(self):
        self.calls = []

    def SetThreadExecutionState(self, flags):  # noqa: N802 (the Windows API name)
        self.calls.append(flags)
        return ES_CONTINUOUS


class FakeProc:
    def __init__(self, args):
        self.args, self.alive, self.stdin = args, True, self

    def close(self):
        self.stdin_closed = True

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.alive = False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.alive = False


class FakePopen:
    def __init__(self):
        self.started = []

    def __call__(self, args, **kwargs):
        proc = FakeProc(args)
        self.started.append(proc)
        return proc


def test_windows_requests_system_required_while_active_and_clears_it_when_idle():
    kernel32 = FakeKernel32()
    inhibitor = WindowsInhibitor(kernel32)
    inhibitor.set_active(True, "jobs are running")
    inhibitor.set_active(True, "jobs are running")  # unchanged, so no second call
    inhibitor.set_active(False, "")
    inhibitor.release()
    assert kernel32.calls == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED, ES_CONTINUOUS, ES_CONTINUOUS]


def test_macos_runs_caffeinate_for_the_service_process_only_while_active():
    popen = FakePopen()
    inhibitor = make_inhibitor("darwin", popen=popen, which=lambda name: "/usr/bin/" + name,
                               pid=4242)
    inhibitor.set_active(True, "jobs are running")
    assert popen.started[0].args == ["caffeinate", "-i", "-w", "4242"]
    assert inhibitor.status() == "the computer is kept awake (caffeinate -i)"
    inhibitor.set_active(False, "")
    assert popen.started[0].alive is False
    assert inhibitor.status() == "sleep is allowed: no job is queued or running"


def test_linux_holds_a_systemd_inhibitor_lock_that_ends_with_the_service():
    popen = FakePopen()
    inhibitor = make_inhibitor("linux", popen=popen, which=lambda name: "/usr/bin/" + name)
    inhibitor.set_active(True, "workbench jobs are queued or running")
    assert popen.started[0].args == [
        "systemd-inhibit", "--what=sleep:idle", "--who=qchem-workbench",
        "--why=workbench jobs are queued or running", "--mode=block",
        sys.executable, "-c", "import sys; sys.stdin.read()"]
    inhibitor.release()
    assert popen.started[0].alive is False


def test_a_child_that_ended_on_its_own_is_started_again_when_jobs_are_still_active():
    popen = FakePopen()
    inhibitor = CommandInhibitor(lambda reason: ["keep-awake"], "keep-awake", popen)
    inhibitor.set_active(True, "x")
    popen.started[0].alive = False
    inhibitor.set_active(True, "x")
    assert len(popen.started) == 2


def test_linux_without_systemd_inhibit_reports_that_sleep_cannot_be_prevented():
    inhibitor = make_inhibitor("linux", which=lambda name: None)
    assert isinstance(inhibitor, NullInhibitor)
    assert inhibitor.status() == ("systemd-inhibit was not found, so the computer may sleep "
                                  "while jobs run")


def test_make_inhibitor_uses_the_windows_api_on_windows():
    inhibitor = make_inhibitor("win32", kernel32=FakeKernel32())
    assert isinstance(inhibitor, WindowsInhibitor)
    inhibitor.release()
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_inhibit.py -v`
Expected: FAIL with `ImportError: cannot import name 'CommandInhibitor'`.

- [ ] **Step 3: Replace** `src/qchem_workbench/service/inhibit.py`

```python
"""Keeping the computer awake while workbench jobs are queued or running (spec section 3).

Each system's own mechanism is used:
- Windows: SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED), from one long-lived
  thread, because the request belongs to the thread that made it (Microsoft Learn,
  "SetThreadExecutionState function").
- macOS: caffeinate -i -w <service pid>, which prevents idle sleep until it is stopped or the
  service process exits (man caffeinate).
- Linux: systemd-inhibit --what=sleep:idle --mode=block around a child that exits when the
  service's pipe to it closes, so the lock never outlives the service (man systemd-inhibit).
Windows and macOS still sleep when the researcher chooses sleep or closes a laptop lid; logind on
Linux also blocks a requested suspend while the lock is held. A start time missed while the
computer slept is handled when it wakes (jobs/manager.py, late_start).
"""

import ctypes
import os
import queue
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable

_ALLOWED = "sleep is allowed: no job is queued or running"


class NullInhibitor:
    """Used where the system offers no sleep prevention; status() says why."""

    def __init__(self, reason: str):
        self.reason = reason

    def set_active(self, active: bool, reason: str) -> None:
        return None

    def release(self) -> None:
        return None

    def status(self) -> str:
        return self.reason


class WindowsInhibitor:
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001

    def __init__(self, kernel32=None):
        if kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.SetThreadExecutionState.argtypes = [ctypes.c_uint32]
            kernel32.SetThreadExecutionState.restype = ctypes.c_uint32
        self._kernel32 = kernel32
        self._requests: queue.Queue = queue.Queue()
        self._active = False
        self.error: str | None = None
        self._thread = threading.Thread(target=self._run, daemon=True, name="qcw-keep-awake")
        self._thread.start()

    def _run(self) -> None:
        while True:
            active = self._requests.get()
            if active is None:
                self._kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
                return
            flags = self.ES_CONTINUOUS | (self.ES_SYSTEM_REQUIRED if active else 0)
            self.error = (None if self._kernel32.SetThreadExecutionState(flags)
                          else "SetThreadExecutionState failed, so the computer may sleep")

    def set_active(self, active: bool, reason: str) -> None:
        if active != self._active:
            self._active = active
            self._requests.put(active)

    def release(self) -> None:
        self._requests.put(None)
        self._thread.join(timeout=5)

    def status(self) -> str:
        if self.error:
            return self.error
        return ("the computer is kept awake (SetThreadExecutionState)" if self._active
                else _ALLOWED)


class CommandInhibitor:
    """Runs a child command for as long as the computer must stay awake."""

    def __init__(self, command: Callable[[str], list[str]], description: str,
                 popen=subprocess.Popen):
        self._command, self._description, self._popen = command, description, popen
        self._proc = None
        self.error: str | None = None

    def set_active(self, active: bool, reason: str) -> None:
        if self._proc is not None and self._proc.poll() is not None:
            self._proc = None  # the child ended on its own
        if active and self._proc is None:
            try:
                self._proc = self._popen(self._command(reason), stdin=subprocess.PIPE,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.error = None
            except OSError as exc:
                self.error = f"{self._description} could not start ({exc}), so the computer " \
                             "may sleep"
        elif not active and self._proc is not None:
            self._stop()

    def _stop(self) -> None:
        proc, self._proc = self._proc, None
        try:
            if proc.stdin is not None:
                proc.stdin.close()
            proc.terminate()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()

    def release(self) -> None:
        if self._proc is not None:
            self._stop()

    def status(self) -> str:
        if self.error:
            return self.error
        if self._proc is not None and self._proc.poll() is None:
            return f"the computer is kept awake ({self._description})"
        return _ALLOWED


def make_inhibitor(platform: str = sys.platform, *, popen=subprocess.Popen, which=shutil.which,
                   pid: int | None = None, kernel32=None):
    if platform == "win32":
        return WindowsInhibitor(kernel32)
    if platform == "darwin":
        if which("caffeinate") is None:
            return NullInhibitor("caffeinate was not found, so the computer may sleep while "
                                 "jobs run")
        owner = str(pid or os.getpid())
        return CommandInhibitor(lambda reason: ["caffeinate", "-i", "-w", owner],
                                "caffeinate -i", popen)
    if platform.startswith("linux"):
        if which("systemd-inhibit") is None:
            return NullInhibitor("systemd-inhibit was not found, so the computer may sleep "
                                 "while jobs run")
        return CommandInhibitor(
            lambda reason: ["systemd-inhibit", "--what=sleep:idle", "--who=qchem-workbench",
                            f"--why={reason}", "--mode=block", sys.executable, "-c",
                            "import sys; sys.stdin.read()"],
            "systemd-inhibit", popen)
    return NullInhibitor(f"sleep prevention is not available on {platform}")
```

In `src/qchem_workbench/service/host.py`, replace `_default_inhibitor` with:

```python
def _default_inhibitor():
    from .inhibit import make_inhibitor

    return make_inhibitor()
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_inhibit.py tests/unit/test_host.py -v`
Expected: all pass (6 in `test_inhibit.py`).

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/service/inhibit.py src/qchem_workbench/service/host.py tests/unit/test_inhibit.py
git commit -m "Keep the computer awake while jobs are queued or running, with each system's own mechanism"
```

---

### Task 10: Starting the service when the researcher logs in

**Files:**
- Create: `src/qchem_workbench/service/autostart.py`, `tests/unit/test_autostart.py`

**Interfaces:**
- Produces: `LABEL`, `RUN_KEY`, `RUN_VALUE`, `UNIT`, `TASK`, `BOOT_CAVEAT`, `ADMIN_HINT`; `AutostartError(RuntimeError)`; `AutostartPlan(platform, action, mode, description, write={}, remove=(), commands=(), optional_commands=(), registry_set=None, registry_delete=None, needs_admin=False)`; `windows_python(python) -> Path`; `service_command(python, home) -> list[str]`; `plan_install(platform, *, python, home, user_home, uid=None, user=None, mode="login", system_root=Path("/"))`; `plan_uninstall(platform, *, home, user_home, uid=None, mode="login", system_root=Path("/"))`; `apply_plan(plan, *, runner=subprocess.run, registry=None)`; `WindowsRunKey` with `set`, `delete` and `get`. `mode` is `"login"` (no administrator rights) or `"boot"` (administrator rights). `system_root` lets tests place the system files of boot mode under a temporary folder.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_autostart.py`

```python
import plistlib
import shlex
import subprocess
from pathlib import Path

import pytest

from qchem_workbench.service.autostart import (
    LABEL,
    RUN_VALUE,
    AutostartError,
    apply_plan,
    plan_install,
    plan_uninstall,
    service_command,
)
from qchem_workbench.service.home import Home


class FakeRegistry:
    def __init__(self):
        self.values = {}

    def set(self, name, value):
        self.values[name] = value

    def delete(self, name):
        self.values.pop(name, None)

    def get(self, name):
        return self.values.get(name)


class FakeRunner:
    def __init__(self, fail=()):
        self.calls, self.fail = [], set(fail)

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        code = 1 if args[0] in self.fail else 0
        return subprocess.CompletedProcess(args, code, stdout="", stderr="refused")


def test_the_service_command_runs_the_service_module_for_the_data_folder(tmp_path):
    home = Home(tmp_path / "data")
    assert service_command(Path("python3"), home) == [
        "python3", "-m", "qchem_workbench.service", "run", "--home", str(home.root)]


def test_windows_runs_pythonw_from_the_run_key_so_no_console_window_opens(tmp_path):
    (tmp_path / "python.exe").write_text("")
    (tmp_path / "pythonw.exe").write_text("")
    home = Home(tmp_path / "data")
    plan = plan_install("win32", python=tmp_path / "python.exe", home=home, user_home=tmp_path)
    assert plan.registry_set == (RUN_VALUE, subprocess.list2cmdline(
        [str(tmp_path / "pythonw.exe"), "-m", "qchem_workbench.service", "run", "--home",
         str(home.root)]))


def test_macos_writes_a_launch_agent_that_starts_at_login_and_restarts_after_a_crash(tmp_path):
    home = Home(tmp_path / "data")
    plan = plan_install("darwin", python=Path("/usr/bin/python3"), home=home,
                        user_home=tmp_path, uid=501)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    agent = plistlib.loads(content.encode())
    assert agent["RunAtLoad"] is True and agent["KeepAlive"] == {"SuccessfulExit": False}
    assert agent["ProgramArguments"][1:4] == ["-m", "qchem_workbench.service", "run"]
    assert plan.commands == (("launchctl", "bootstrap", "gui/501", str(path)),)


def test_linux_writes_a_user_unit_that_restarts_on_failure_and_enables_it(tmp_path):
    home = Home(tmp_path / "data")
    plan = plan_install("linux", python=Path("python3"), home=home, user_home=tmp_path)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / ".config" / "systemd" / "user" / "qchem-workbench.service"
    assert "Restart=on-failure" in content and "WantedBy=default.target" in content
    command = shlex.join(["python3", "-m", "qchem_workbench.service", "run", "--home",
                          str(home.root)])
    assert f"ExecStart={command}\n" in content
    assert plan.commands == (("systemctl", "--user", "daemon-reload"),
                             ("systemctl", "--user", "enable", "--now",
                              "qchem-workbench.service"))


def test_windows_boot_mode_creates_a_scheduled_task_that_runs_at_boot_as_the_researcher(
    tmp_path,
):
    home = Home(tmp_path / "data")
    plan = plan_install("win32", python=tmp_path / "python.exe", home=home, user_home=tmp_path,
                        user="ada", mode="boot")
    [(xml_path, xml)] = plan.write.items()
    assert xml_path == home.root / "boot-task.xml" and plan.needs_admin is True
    assert "<BootTrigger>" in xml and "<UserId>ada</UserId>" in xml
    assert "<LogonType>S4U</LogonType>" in xml and "<RestartOnFailure>" in xml
    assert "-m qchem_workbench.service run --home" in xml
    assert plan.commands == (("schtasks", "/Create", "/TN", "qchem-workbench", "/XML",
                              str(xml_path), "/F"),)
    assert "Docker Desktop" in plan.description and "administrator" in plan.description


def test_macos_boot_mode_writes_a_launch_daemon_that_runs_as_the_researcher(tmp_path):
    plan = plan_install("darwin", python=Path("/usr/bin/python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path, user="ada", mode="boot", system_root=tmp_path)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / "Library" / "LaunchDaemons" / f"{LABEL}.plist"
    daemon = plistlib.loads(content.encode())
    assert daemon["UserName"] == "ada" and daemon["RunAtLoad"] is True
    assert plan.commands == (("launchctl", "bootstrap", "system", str(path)),)
    assert plan.needs_admin is True


def test_linux_boot_mode_writes_a_system_unit_that_runs_as_the_researcher(tmp_path):
    plan = plan_install("linux", python=Path("python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path, user="ada", mode="boot", system_root=tmp_path)
    [(path, content)] = plan.write.items()
    assert path == tmp_path / "etc" / "systemd" / "system" / "qchem-workbench.service"
    assert "User=ada" in content and "WantedBy=multi-user.target" in content
    assert "After=network-online.target docker.service" in content
    assert plan.commands == (("systemctl", "daemon-reload"),
                             ("systemctl", "enable", "--now", "qchem-workbench.service"))


def test_a_boot_install_without_administrator_rights_names_the_rights_it_needs(tmp_path,
                                                                             monkeypatch):
    plan = plan_install("linux", python=Path("python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path, user="ada", mode="boot", system_root=tmp_path)

    def refused(self, *args, **kwargs):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(Path, "write_text", refused)
    with pytest.raises(AutostartError, match="needs administrator rights"):
        apply_plan(plan, runner=FakeRunner(), registry=FakeRegistry())


def test_applying_a_plan_writes_its_files_sets_the_registry_and_runs_its_commands(tmp_path):
    registry, runner = FakeRegistry(), FakeRunner()
    linux = plan_install("linux", python=Path("/usr/bin/python3"), home=Home(tmp_path / "d"),
                         user_home=tmp_path)
    apply_plan(linux, runner=runner, registry=registry)
    assert next(iter(linux.write)).is_file()
    assert runner.calls[-1] == ["systemctl", "--user", "enable", "--now",
                                "qchem-workbench.service"]
    windows = plan_install("win32", python=tmp_path / "python.exe", home=Home(tmp_path / "d"),
                           user_home=tmp_path)
    apply_plan(windows, runner=runner, registry=registry)
    assert registry.get(RUN_VALUE) == windows.registry_set[1]


def test_uninstalling_removes_what_installing_created_in_either_mode(tmp_path):
    registry, runner = FakeRegistry(), FakeRunner()
    home = Home(tmp_path / "d")
    for mode in ("login", "boot"):
        for platform in ("win32", "linux", "darwin"):
            apply_plan(plan_install(platform, python=tmp_path / "python.exe", home=home,
                                    user_home=tmp_path, uid=501, user="ada", mode=mode,
                                    system_root=tmp_path), runner=runner, registry=registry)
            apply_plan(plan_uninstall(platform, home=home, user_home=tmp_path, uid=501,
                                      mode=mode, system_root=tmp_path),
                       runner=runner, registry=registry)
    assert registry.values == {}
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
    assert ["schtasks", "/Delete", "/TN", "qchem-workbench", "/F"] in runner.calls


def test_a_failed_required_command_raises_with_its_error(tmp_path):
    plan = plan_install("linux", python=Path("/usr/bin/python3"), home=Home(tmp_path / "d"),
                        user_home=tmp_path)
    with pytest.raises(AutostartError, match="systemctl --user daemon-reload failed: refused"):
        apply_plan(plan, runner=FakeRunner(fail={"systemctl"}), registry=FakeRegistry())
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_autostart.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.service.autostart'`.

- [ ] **Step 3: Write** `src/qchem_workbench/service/autostart.py`

```python
"""Starting the workbench service automatically (spec section 3).

The researcher chooses the mode (a project rule: the user chooses, with each choice's caveats
stated):
- "login" (the default, no administrator rights): a value under HKEY_CURRENT_USER\\Software\\
  Microsoft\\Windows\\CurrentVersion\\Run that runs pythonw.exe, which opens no console window;
  a macOS LaunchAgent with RunAtLoad and KeepAlive on failure; a systemd user unit with
  Restart=on-failure.
- "boot" (administrator rights): a Windows scheduled task with a boot trigger that runs as the
  researcher with the S4U logon type; a macOS LaunchDaemon with UserName set to the researcher;
  a systemd system unit with User= set to the researcher. On Windows and macOS, Docker Desktop
  starts only when someone logs in, so jobs wait, shown as "target unavailable", until then.
"""

import plistlib
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from .home import Home

LABEL = "qchem-workbench.service"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "qchem-workbench"
UNIT = "qchem-workbench.service"
TASK = "qchem-workbench"
ADMIN_HINT = ("this needs administrator rights: run it from an administrator terminal on "
              "Windows, or with sudo on macOS and Linux")
BOOT_CAVEAT = {
    "win32": "Starting at boot needs administrator rights. Docker Desktop starts only when "
             "someone logs in, so jobs wait, shown as \"target unavailable\", until then.",
    "darwin": "Starting at boot needs administrator rights. Docker Desktop starts only when "
              "someone logs in, so jobs wait, shown as \"target unavailable\", until then.",
    "linux": "Starting at boot needs administrator rights. With Docker Engine, which runs as a "
             "system service, jobs also run before anyone logs in.",
}
UNIT_TEMPLATE = """[Unit]
Description=qchem-workbench background service (working name)

[Service]
ExecStart={command}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
"""
SYSTEM_UNIT_TEMPLATE = """[Unit]
Description=qchem-workbench background service (working name)
After=network-online.target docker.service

[Service]
User={user}
ExecStart={command}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
"""
TASK_TEMPLATE = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>qchem-workbench background service (working name)</Description>
  </RegistrationInfo>
  <Triggers>
    <BootTrigger><Enabled>true</Enabled></BootTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>S4U</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{command}</Command>
      <Arguments>{arguments}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


class AutostartError(RuntimeError):
    """A command that installs or removes autostart failed."""


@dataclass(frozen=True)
class AutostartPlan:
    platform: str
    action: str
    mode: str
    description: str
    write: dict[Path, str] = field(default_factory=dict)
    remove: tuple[Path, ...] = ()
    commands: tuple[tuple[str, ...], ...] = ()
    optional_commands: tuple[tuple[str, ...], ...] = ()  # run first; a failure is ignored
    registry_set: tuple[str, str] | None = None
    registry_delete: str | None = None
    needs_admin: bool = False


def windows_python(python: Path) -> Path:
    pythonw = Path(python).with_name("pythonw.exe")
    return pythonw if pythonw.exists() else Path(python)


def service_command(python: Path, home: Home | None) -> list[str]:
    command = [str(python), "-m", "qchem_workbench.service", "run"]
    if home is not None:
        command += ["--home", str(home.root)]
    return command


def _plist(user_home: Path) -> Path:
    return user_home / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _daemon(system_root: Path) -> Path:
    return system_root / "Library" / "LaunchDaemons" / f"{LABEL}.plist"


def _unit(user_home: Path) -> Path:
    return user_home / ".config" / "systemd" / "user" / UNIT


def _system_unit(system_root: Path) -> Path:
    return system_root / "etc" / "systemd" / "system" / UNIT


def _task_xml(home: Home) -> Path:
    return home.root / "boot-task.xml"


def _platform(platform: str) -> str:
    if platform in ("win32", "darwin"):
        return platform
    if platform.startswith("linux"):
        return "linux"
    raise AutostartError(f"starting the service automatically is not supported on {platform}")


def plan_install(platform: str, *, python: Path, home: Home, user_home: Path,
                 uid: int | None = None, user: str | None = None, mode: str = "login",
                 system_root: Path = Path("/")) -> AutostartPlan:
    platform = _platform(platform)
    if mode == "boot":
        return _plan_boot_install(platform, python=python, home=home, user=user or "",
                                  system_root=system_root)
    if mode != "login":
        raise AutostartError(f"the start mode must be login or boot, not {mode!r}")
    if platform == "win32":
        value = subprocess.list2cmdline(service_command(windows_python(python), home))
        return AutostartPlan("win32", "install", "login",
                             f"The service starts when you log in to Windows (registry value "
                             f"{RUN_VALUE} under HKEY_CURRENT_USER\\{RUN_KEY}).",
                             registry_set=(RUN_VALUE, value))
    if platform == "darwin":
        path = _plist(user_home)
        agent = {"Label": LABEL, "ProgramArguments": service_command(python, home),
                 "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False},
                 "ProcessType": "Background",
                 "StandardOutPath": str(home.logs / "launchd.log"),
                 "StandardErrorPath": str(home.logs / "launchd.log")}
        domain = f"gui/{uid}"
        return AutostartPlan("darwin", "install", "login",
                             f"The service starts when you log in to macOS (LaunchAgent {path}).",
                             write={path: plistlib.dumps(agent).decode("utf-8")},
                             optional_commands=(("launchctl", "bootout", f"{domain}/{LABEL}"),),
                             commands=(("launchctl", "bootstrap", domain, str(path)),))
    path = _unit(user_home)
    return AutostartPlan("linux", "install", "login",
                         f"The service starts when you log in (systemd user unit {path}).",
                         write={path: UNIT_TEMPLATE.format(
                             command=shlex.join(service_command(python, home)))},
                         commands=(("systemctl", "--user", "daemon-reload"),
                                   ("systemctl", "--user", "enable", "--now", UNIT)))


def _plan_boot_install(platform: str, *, python: Path, home: Home, user: str,
                       system_root: Path) -> AutostartPlan:
    caveat = BOOT_CAVEAT[platform]
    if platform == "win32":
        command = service_command(windows_python(python), home)
        xml = TASK_TEMPLATE.format(user=escape(user), command=escape(command[0]),
                                   arguments=escape(subprocess.list2cmdline(command[1:])))
        path = _task_xml(home)
        return AutostartPlan("win32", "install", "boot",
                             f"The service starts when Windows starts, as {user} (scheduled task "
                             f"{TASK}). {caveat}", write={path: xml},
                             commands=(("schtasks", "/Create", "/TN", TASK, "/XML", str(path),
                                        "/F"),), needs_admin=True)
    if platform == "darwin":
        path = _daemon(system_root)
        daemon = {"Label": LABEL, "UserName": user,
                  "ProgramArguments": service_command(python, home), "RunAtLoad": True,
                  "KeepAlive": {"SuccessfulExit": False},
                  "StandardOutPath": str(home.logs / "launchd.log"),
                  "StandardErrorPath": str(home.logs / "launchd.log")}
        return AutostartPlan("darwin", "install", "boot",
                             f"The service starts when macOS starts, as {user} (LaunchDaemon "
                             f"{path}). {caveat}",
                             write={path: plistlib.dumps(daemon).decode("utf-8")},
                             optional_commands=(("launchctl", "bootout", f"system/{LABEL}"),),
                             commands=(("launchctl", "bootstrap", "system", str(path)),),
                             needs_admin=True)
    path = _system_unit(system_root)
    unit = SYSTEM_UNIT_TEMPLATE.format(user=user,
                                       command=shlex.join(service_command(python, home)))
    return AutostartPlan("linux", "install", "boot",
                         f"The service starts when the computer starts, as {user} (systemd "
                         f"system unit {path}). {caveat}", write={path: unit},
                         commands=(("systemctl", "daemon-reload"),
                                   ("systemctl", "enable", "--now", UNIT)), needs_admin=True)


def plan_uninstall(platform: str, *, home: Home, user_home: Path, uid: int | None = None,
                   mode: str = "login", system_root: Path = Path("/")) -> AutostartPlan:
    platform = _platform(platform)
    done = "The service no longer starts automatically."
    if mode == "boot":
        if platform == "win32":
            return AutostartPlan("win32", "uninstall", "boot", done,
                                 commands=(("schtasks", "/Delete", "/TN", TASK, "/F"),),
                                 remove=(_task_xml(home),), needs_admin=True)
        if platform == "darwin":
            return AutostartPlan("darwin", "uninstall", "boot", done,
                                 optional_commands=(("launchctl", "bootout", f"system/{LABEL}"),),
                                 remove=(_daemon(system_root),), needs_admin=True)
        return AutostartPlan("linux", "uninstall", "boot", done,
                             optional_commands=(("systemctl", "disable", "--now", UNIT),),
                             remove=(_system_unit(system_root),),
                             commands=(("systemctl", "daemon-reload"),), needs_admin=True)
    if platform == "win32":
        return AutostartPlan("win32", "uninstall", "login", done, registry_delete=RUN_VALUE)
    if platform == "darwin":
        return AutostartPlan("darwin", "uninstall", "login", done,
                             optional_commands=(("launchctl", "bootout", f"gui/{uid}/{LABEL}"),),
                             remove=(_plist(user_home),))
    return AutostartPlan("linux", "uninstall", "login", done,
                         optional_commands=(("systemctl", "--user", "disable", "--now", UNIT),),
                         remove=(_unit(user_home),),
                         commands=(("systemctl", "--user", "daemon-reload"),))


class WindowsRunKey:
    def set(self, name: str, value: str) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def delete(self, name: str) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass

    def get(self, name: str) -> str | None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            try:
                return winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                return None


def apply_plan(plan: AutostartPlan, *, runner=subprocess.run, registry=None) -> None:
    hint = f"; {ADMIN_HINT}" if plan.needs_admin else ""
    try:
        for path, content in plan.write.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            # schtasks reads a task definition as UTF-16, as its XML declaration states.
            path.write_text(content, encoding="utf-16" if path.suffix == ".xml" else "utf-8")
        if plan.registry_set is not None or plan.registry_delete is not None:
            registry = registry or WindowsRunKey()
            if plan.registry_set is not None:
                registry.set(*plan.registry_set)
            if plan.registry_delete is not None:
                registry.delete(plan.registry_delete)
        for command in plan.optional_commands:
            runner(list(command), capture_output=True, text=True, check=False)
        for path in plan.remove:
            path.unlink(missing_ok=True)
    except PermissionError as exc:
        raise AutostartError(f"could not change {exc.filename or 'a system file'}: "
                             f"{exc.strerror}{hint}") from exc
    for command in plan.commands:
        done = runner(list(command), capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise AutostartError(f"{' '.join(command)} failed: {done.stderr.strip()}{hint}")
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_autostart.py -v`
Expected: 11 passed.

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/service/autostart.py tests/unit/test_autostart.py
git commit -m "Start the service at login on Windows, macOS and Linux without administrator rights"
```

---

### Task 11: Desktop notifications and optional email

**Files:**
- Create: `src/qchem_workbench/service/notify.py`, `tests/unit/test_notify.py`
- Modify: `src/qchem_workbench/service/host.py` (`_default_notifier`), `src/qchem_workbench/api/app.py` and `src/qchem_workbench/api/models.py` (the email-password route), `docs/api/openapi.json` (regenerated)

**Interfaces:**
- Consumes: `Notice` (Plan 2a), `SettingsStore`, `EmailSettings`.
- Produces:
  - `KEYRING_SERVICE = "qchem-workbench-smtp"`, `KIND_TEXT`, `DesktopSender(app_name)`, `EmailSender(connect=_connect, password=<keyring lookup>)`, `email_message(settings, notice) -> EmailMessage`.
  - `Notifier(settings, *, desktop=None, email=None, submit=None, password_setter=None)` with `send(notice)`, `status() -> str`, `store_password(username, password)`, `last_error`.
  - API route `PUT /api/v1/settings/email-password` (body `{"password": "..."}`, answers 204; 409 when email is not set up).

- [ ] **Step 1: Write the failing tests** `tests/unit/test_notify.py`

```python
from qchem_workbench.jobs.manager import Notice
from qchem_workbench.service.notify import EmailSender, Notifier
from qchem_workbench.service.settings import EmailSettings, NotificationSettings, SettingsStore

NOTICE = Notice("set_ended", "Job set ended: tautomers",
                "Job set tautomers in project Keto ended: 2 completed, 0 failed, 0 cancelled.",
                "p-1", ("j-1", "j-2"), "s-1")
EMAIL = EmailSettings(smtp_host="smtp.example.org", username="lab@example.org",
                      from_address="lab@example.org", to_address="me@example.org")


class FakeDesktop:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def send(self, title, message):
        if self.fail:
            raise OSError("no notification service")
        self.sent.append((title, message))


class FakeSMTP:
    def __init__(self):
        self.logins, self.messages = [], []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.logins.append((user, password))

    def send_message(self, message):
        self.messages.append(message)


def _notifier(tmp_path, passwords=None, desktop=None, **settings):
    store = SettingsStore(tmp_path / "settings.json")
    store.update(notifications=NotificationSettings(**settings))
    smtp = FakeSMTP()
    passwords = {"lab@example.org": "s3cret-pass"} if passwords is None else passwords
    email = EmailSender(connect=lambda s: smtp, password=passwords.get)
    notifier = Notifier(store, desktop=desktop or FakeDesktop(), email=email,
                        submit=lambda fn, *args: fn(*args), password_setter=passwords.__setitem__)
    return notifier, smtp


def test_a_desktop_notice_carries_the_title_and_message(tmp_path):
    desktop = FakeDesktop()
    notifier, _ = _notifier(tmp_path, desktop=desktop)
    notifier.send(NOTICE)
    assert desktop.sent == [(NOTICE.title, NOTICE.message)]


def test_a_notice_kind_that_is_switched_off_is_not_sent(tmp_path):
    desktop = FakeDesktop()
    notifier, _ = _notifier(tmp_path, desktop=desktop, kinds=("job_failed",))
    notifier.send(NOTICE)
    assert desktop.sent == []


def test_an_email_without_names_states_only_the_kind_the_project_id_and_the_job_ids(tmp_path):
    notifier, smtp = _notifier(tmp_path, desktop=FakeDesktop(), email=EMAIL)
    notifier.send(NOTICE)
    [message] = smtp.messages
    assert message["Subject"] == "[qchem-workbench] A workbench job set ended"
    body = message.get_content()
    assert "Project ID: p-1" in body and "Job IDs: j-1, j-2" in body
    assert "tautomers" not in body and "Keto" not in body
    assert smtp.logins == [("lab@example.org", "s3cret-pass")]


def test_an_email_with_names_includes_the_title_and_message(tmp_path):
    notifier, smtp = _notifier(tmp_path, email=EMAIL.model_copy(update={"include_names": True}))
    notifier.send(NOTICE)
    [message] = smtp.messages
    assert message["Subject"] == "[qchem-workbench] Job set ended: tautomers"
    assert NOTICE.message in message.get_content()


def test_a_missing_smtp_password_is_reported_and_no_email_is_sent(tmp_path):
    notifier, smtp = _notifier(tmp_path, passwords={}, email=EMAIL)
    notifier.send(NOTICE)
    assert smtp.messages == []
    assert "no SMTP password is stored for lab@example.org" in notifier.status()


def test_a_failed_desktop_notification_is_reported_in_the_status(tmp_path):
    notifier, _ = _notifier(tmp_path, desktop=FakeDesktop(fail=True))
    notifier.send(NOTICE)
    assert notifier.status() == ("notifications by desktop; the last one failed: desktop "
                                 "notification failed (OSError: no notification service)")


def test_the_smtp_password_set_through_the_api_goes_to_the_keyring_not_the_settings(
    api_env, tmp_path,
):
    passwords = {}
    notifier, _ = _notifier(tmp_path, passwords=passwords, email=EMAIL)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EMAIL))
    r = api_env.client.put("/api/v1/settings/email-password", json={"password": "s3cret-pass"},
                           headers=api_env.auth())
    assert r.status_code == 204
    assert passwords == {"lab@example.org": "s3cret-pass"}
    assert "s3cret-pass" not in api_env.ctx.home.settings.read_text()
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_notify.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.service.notify'`.

- [ ] **Step 3: Write** `src/qchem_workbench/service/notify.py`

```python
"""Desktop notifications, and optional email, when a job or job set ends or jobs wait for
approval (spec section 3, Scheduling). Delivery runs on its own thread, so a slow mail server
never delays the scheduler. The SMTP password is kept in the operating system's keyring."""

import logging
import smtplib
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage

from ..jobs.manager import Notice
from .settings import EmailSettings, NotificationSettings, SettingsStore

log = logging.getLogger("qchem_workbench.notify")
KEYRING_SERVICE = "qchem-workbench-smtp"
KIND_TEXT = {
    "job_finished": "A workbench job finished",
    "job_failed": "A workbench job failed",
    "job_cancelled": "A workbench job was cancelled",
    "set_ended": "A workbench job set ended",
    "approval_needed": "Workbench jobs wait for your approval",
}


class DesktopSender:
    def __init__(self, app_name: str = "qchem-workbench"):
        self._app_name = app_name
        self._notifier = None

    def send(self, title: str, message: str) -> None:
        if self._notifier is None:
            from desktop_notifier import DesktopNotifierSync

            self._notifier = DesktopNotifierSync(app_name=self._app_name)
        self._notifier.send(title=title, message=message)


def _keyring_password(username: str) -> str | None:
    import keyring

    return keyring.get_password(KEYRING_SERVICE, username)


def _keyring_store(username: str, password: str) -> None:
    import keyring

    keyring.set_password(KEYRING_SERVICE, username, password)


def _connect(settings: EmailSettings) -> smtplib.SMTP:
    context = ssl.create_default_context()
    if settings.security == "ssl":
        return smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30,
                                context=context)
    smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
    smtp.starttls(context=context)
    return smtp


def email_message(settings: EmailSettings, notice: Notice) -> EmailMessage:
    message = EmailMessage()
    if settings.include_names:
        message["Subject"] = f"[qchem-workbench] {notice.title}"
        body = notice.message
    else:
        message["Subject"] = f"[qchem-workbench] {KIND_TEXT[notice.kind]}"
        body = (f"{KIND_TEXT[notice.kind]}.\nProject ID: {notice.project_id}\n"
                f"Job IDs: {', '.join(notice.job_ids)}")
    message["From"] = settings.from_address
    message["To"] = settings.to_address
    message.set_content(body + "\n\nOpen the workbench to see the details.\n")
    return message


class EmailSender:
    def __init__(self, connect=_connect, password=_keyring_password):
        self._connect, self._password = connect, password

    def send(self, settings: EmailSettings, notice: Notice) -> None:
        password = self._password(settings.username)
        if password is None:
            raise RuntimeError(f"no SMTP password is stored for {settings.username}; store one "
                               "with qcw settings email-password --from-env NAME")
        with self._connect(settings) as smtp:
            smtp.login(settings.username, password)
            smtp.send_message(email_message(settings, notice))


class Notifier:
    def __init__(self, settings: SettingsStore, *, desktop=None, email=None, submit=None,
                 password_setter=None):
        self._settings = settings
        self._desktop = desktop or DesktopSender()
        self._email = email or EmailSender()
        if submit is None:
            self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qcw-notify")
            submit = self._pool.submit
        self._submit = submit
        self._store = password_setter or _keyring_store
        self._lock = threading.Lock()
        self.last_error: str | None = None

    def send(self, notice: Notice) -> None:
        settings = self._settings.load().notifications
        if notice.kind in settings.kinds:
            self._submit(self._deliver, notice, settings)

    def _deliver(self, notice: Notice, settings: NotificationSettings) -> None:
        errors = []
        if settings.desktop:
            try:
                self._desktop.send(notice.title, notice.message)
            except Exception as exc:
                errors.append(f"desktop notification failed ({type(exc).__name__}: {exc})")
        if settings.email is not None:
            try:
                self._email.send(settings.email, notice)
            except Exception as exc:
                errors.append(f"email failed ({type(exc).__name__}: {exc})")
        for error in errors:
            log.warning("%s", error)
        with self._lock:
            self.last_error = "; ".join(errors) or None

    def store_password(self, username: str, password: str) -> None:
        self._store(username, password)

    def status(self) -> str:
        settings = self._settings.load().notifications
        channels = [name for name, on in (("desktop", settings.desktop),
                                          ("email", settings.email is not None)) if on]
        text = f"notifications by {' and '.join(channels)}" if channels \
            else "notifications are off"
        with self._lock:
            return text + (f"; the last one failed: {self.last_error}" if self.last_error else "")
```

In `src/qchem_workbench/service/host.py`, replace `_default_notifier` with:

```python
def _default_notifier(settings: SettingsStore):
    from .notify import Notifier

    return Notifier(settings)
```

and delete the `_NoNotifier` class.

- [ ] **Step 4: Add the email-password route**

Append to `src/qchem_workbench/api/models.py`:

```python
class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1)
```

Add `PasswordIn` to the models import in `src/qchem_workbench/api/app.py` and add `from fastapi import Response` to the FastAPI import line, then add this route after `patch_settings`:

```python
@router.put("/settings/email-password", status_code=204)
def set_email_password(body: PasswordIn, ctx: Ctx, who: Who) -> Response:
    """Store the SMTP password in the operating system's keyring. It is never written to the
    settings file, the logs or the change log."""
    email = ctx.settings.load().notifications.email
    if email is None:
        raise InvalidOperation("email notifications are not set up; set them up with "
                               "qcw settings email first")
    ctx.notifier.store_password(email.username, body.password)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="email-password",
                  data={"username": email.username})
    return Response(status_code=204)
```

Regenerate the OpenAPI document: `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_notify.py tests/unit/test_api.py tests/unit/test_host.py -v`
Expected: all pass (7 in `test_notify.py`).

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/service src/qchem_workbench/api docs/api/openapi.json tests/unit/test_notify.py
git commit -m "Send desktop notifications and optional email when jobs end or wait for approval, with the SMTP password in the keyring"
```

---

### Task 12: The command-line client, published schemas, and the service and project commands

**Files:**
- Create: `src/qchem_workbench/cli/common.py`, `src/qchem_workbench/cli/client.py`, `src/qchem_workbench/cli/documents.py`, `src/qchem_workbench/cli/service_cmds.py`, `src/qchem_workbench/cli/project_cmds.py`, `docs/schemas/` (generated), `tests/unit/test_cli_service.py`, `tests/unit/test_schemas.py`
- Modify: `src/qchem_workbench/cli/main.py` (imports and registration), `tests/conftest.py` (`cli_client` fixture), `docs/decisions.md`

**Interfaces:**
- Produces:
  - `cli.common`: `EXIT_OK`, `EXIT_INTERNAL`, `EXIT_INPUT`, `EXIT_FAILED`, `EXIT_ENGINE`, `EXIT_SERVICE` (5), `EXIT_TIMEOUT` (6), `EXIT_INTERRUPTED`, `EXIT_HELP`, `STATUS_EXIT`, `DeviceChoice`, `JsonOption`, `ActorOption`, `error_document()`, `fail()`, `emit(document, as_json, text)`, `CLIENT_FACTORY(actor, autostart=True) -> ServiceClient` (tests replace it), `service(actor, as_json, autostart=True) -> ServiceClient`, `api(as_json, call)`.
  - `cli.client`: `ServiceUnavailable`, `ApiError(status, message)`, `ServiceClient(http, actor)` with `request`, `get(path, **params)`, `post(path, body=None)`, `patch`, `put`; `connect(home, actor, *, autostart=True, wait_seconds=30.0, popen=subprocess.Popen, sleep=time.sleep)`; `start_detached(home, popen)`.
  - `cli.documents`: `DOCUMENTS` (every `qcw.<thing>.v1` model), `RECORDS` (stored-record models), `RunEntry`, `document(name, **fields) -> dict`, `json_schemas() -> dict[str, dict]`, `write_schemas(folder)`.
  - Commands: `qcw service start|stop|status|restart|run|install [--at-boot]|uninstall [--at-boot]` and `qcw project create|register|list|show`, each with `--json`.
  - In `tests/conftest.py`: the `cli_client` fixture, which points `CLIENT_FACTORY` at the `api_env` application.

- [ ] **Step 1: Add the `cli_client` fixture** to the end of `tests/conftest.py`

```python
@pytest.fixture
def cli_client(api_env, monkeypatch):
    """Point the command line at the api_env application through a TestClient."""
    from fastapi.testclient import TestClient

    from qchem_workbench.cli import common
    from qchem_workbench.cli.client import ServiceClient

    def factory(actor, autostart=True):
        http = TestClient(api_env.client.app, base_url="http://127.0.0.1:8765",
                          headers=api_env.auth())
        return ServiceClient(http, actor)

    monkeypatch.setattr(common, "CLIENT_FACTORY", factory)
    return api_env
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_cli_service.py`

```python
import json
import subprocess

from typer.testing import CliRunner

from qchem_workbench.cli import common, service_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import ServiceUnavailable, connect
from qchem_workbench.service.home import Home

runner = CliRunner()


def _json(result):
    return json.loads(result.stdout)


def test_service_status_reports_the_running_service(cli_client):
    result = runner.invoke(cli.app, ["service", "status", "--json"])
    body = _json(result)
    assert result.exit_code == 0 and body["schema"] == "qcw.service.v1"
    assert body["running"] is True and body["service"]["port"] == 8765


def test_service_status_when_nothing_runs_reports_not_running_and_exits_0(monkeypatch):
    def unavailable(actor, autostart=True):
        raise ServiceUnavailable("the workbench service is not running")
    monkeypatch.setattr(common, "CLIENT_FACTORY", unavailable)
    result = runner.invoke(cli.app, ["service", "status", "--json"])
    assert result.exit_code == 0
    assert _json(result) == {"schema": "qcw.service.v1", "running": False, "service": None}


def test_a_command_that_needs_the_service_exits_5_when_it_cannot_start(monkeypatch):
    def unavailable(actor, autostart=True):
        raise ServiceUnavailable("the workbench service did not start within 30 s")
    monkeypatch.setattr(common, "CLIENT_FACTORY", unavailable)
    result = runner.invoke(cli.app, ["project", "list", "--json"])
    assert result.exit_code == 5
    assert _json(result) == {"schema": "qcw.error.v1", "code": 5,
                             "error": "the workbench service did not start within 30 s"}


def test_service_stop_asks_the_service_to_stop(cli_client):
    stopped = []
    cli_client.ctx.shutdown = lambda: stopped.append(True)
    result = runner.invoke(cli.app, ["service", "stop", "--json"])
    assert result.exit_code == 0 and stopped == [True]
    assert _json(result)["running"] is False


def test_service_install_applies_the_plan_for_this_system(monkeypatch, tmp_path):
    applied = []
    monkeypatch.setenv("QCW_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(service_cmds, "apply_plan", lambda plan: applied.append(plan))
    result = runner.invoke(cli.app, ["service", "install", "--json"])
    body = _json(result)
    assert result.exit_code == 0 and body["schema"] == "qcw.autostart.v1"
    assert body["action"] == "install" and body["installed"] is True
    assert (body["mode"], applied[0].mode) == ("login", "login")
    from qchem_workbench.service.settings import SettingsStore

    assert SettingsStore(tmp_path / "data" / "settings.json").load().start_mode == "login"


def test_project_create_records_the_actor_from_qcw_actor(cli_client, tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "claude-code")
    result = runner.invoke(cli.app, ["project", "create", "Keto", "--path",
                                     str(tmp_path / "keto"), "--json"])
    body = _json(result)
    assert result.exit_code == 0 and body["schema"] == "qcw.project.v1"
    assert (body["project"]["name"], body["project"]["actor"]) == ("Keto", "claude-code")


def test_project_create_with_a_name_in_use_exits_2_with_the_reason(cli_client, tmp_path):
    result = runner.invoke(cli.app, ["project", "create", "test", "--path",
                                     str(tmp_path / "x"), "--json"])
    assert result.exit_code == 2
    assert "a project named 'Test' already exists" in _json(result)["error"]


def test_project_list_lists_every_registered_project(cli_client):
    result = runner.invoke(cli.app, ["project", "list", "--json"])
    assert [p["name"] for p in _json(result)["projects"]] == ["Test"]


def test_connect_starts_the_service_when_it_is_not_running_and_waits_for_it(tmp_path,
                                                                           monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    started = []

    def popen(command, **kwargs):
        started.append(command)
        home.token.write_text("t" * 43)
        home.service_file.write_text(json.dumps({"url": "http://127.0.0.1:1"}))
        return subprocess.CompletedProcess(command, 0)

    versions = iter([None, None, "0.1.0.dev0"])
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda url: next(versions))
    monkeypatch.setattr("qchem_workbench.cli.client.__version__", "0.1.0.dev0")
    client = connect(home, "agent", popen=popen, sleep=lambda s: None)
    assert started[0][1:4] == ["-m", "qchem_workbench.service", "run"]
    assert client.actor == "agent"


def test_connect_refuses_a_service_of_another_version(tmp_path, monkeypatch):
    home = Home(tmp_path / "data")
    home.ensure()
    home.service_file.write_text(json.dumps({"url": "http://127.0.0.1:1"}))
    monkeypatch.setattr("qchem_workbench.cli.client._healthy", lambda url: "0.0.9")
    try:
        connect(home, None)
    except ServiceUnavailable as exc:
        assert "restart it with: qcw service restart" in str(exc)
    else:
        raise AssertionError("connect accepted a service of another version")
```

`tests/unit/test_schemas.py`:

```python
import json
from pathlib import Path

from qchem_workbench.cli.documents import DOCUMENTS, json_schemas

PUBLISHED = Path(__file__).parents[2] / "docs" / "schemas"


def test_every_published_schema_matches_the_models_that_produce_it():
    generated = json_schemas()
    on_disk = {str(p.relative_to(PUBLISHED).with_suffix("")).replace("\\", "/"):
               json.loads(p.read_text(encoding="utf-8"))
               for p in PUBLISHED.rglob("*.json")}
    assert on_disk == generated


def test_every_document_schema_names_its_own_schema_string():
    for name, model in DOCUMENTS.items():
        schema = model.model_json_schema(by_alias=True)
        assert schema["properties"]["schema"]["const"] == name
        assert name.startswith("qcw.") and name.endswith(".v1")
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_cli_service.py tests/unit/test_schemas.py -v`
Expected: FAIL with `ImportError: cannot import name 'common'`.

- [ ] **Step 4: Write** `src/qchem_workbench/cli/client.py`

```python
"""The command line's client for the workbench service.

connect() reads the service's address from service.json and its token from the token file in
the data folder, starts the service when it is not running, and refuses a service of another
version. A command never prompts: everything it needs comes from options, the environment or
these files.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from .. import __version__
from ..api.security import ACTOR_HEADER
from ..service.autostart import service_command, windows_python
from ..service.home import Home


class ServiceUnavailable(Exception):
    """The workbench service is not running and could not be started, or does not answer."""


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class ServiceClient:
    def __init__(self, http: httpx.Client, actor: str | None = None):
        self.http, self.actor = http, actor

    def request(self, method: str, path: str, **kwargs) -> Any:
        headers = dict(kwargs.pop("headers", None) or {})
        if self.actor:
            headers[ACTOR_HEADER] = self.actor
        try:
            response = self.http.request(method, f"/api/v1{path}", headers=headers, **kwargs)
        except httpx.TransportError as exc:
            raise ServiceUnavailable(f"the workbench service did not answer ({exc})") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            if isinstance(detail, list):  # FastAPI's own request validation errors
                detail = "; ".join(f"{'.'.join(str(p) for p in d.get('loc', []))}: "
                                   f"{d.get('msg')}" for d in detail)
            raise ApiError(response.status_code, str(detail))
        return response.json() if response.content else None

    def get(self, path: str, **params) -> Any:
        return self.request("GET", path, params=params or None)

    def post(self, path: str, body: Any = None) -> Any:
        return self.request("POST", path, json=body)

    def patch(self, path: str, body: Any) -> Any:
        return self.request("PATCH", path, json=body)

    def put(self, path: str, body: Any) -> Any:
        return self.request("PUT", path, json=body)


def _service_file(home: Home) -> dict | None:
    try:
        return json.loads(home.service_file.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def _healthy(url: str) -> str | None:
    """The version of the service answering at url, or None."""
    try:
        response = httpx.get(f"{url}/api/v1/health", timeout=2.0)
    except httpx.TransportError:
        return None
    if response.status_code != 200:
        return None
    return response.json().get("version")


def start_detached(home: Home, popen=subprocess.Popen) -> None:
    python = Path(sys.executable)
    command = service_command(windows_python(python) if os.name == "nt" else python, home)
    options: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
                               "stderr": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        options["creationflags"] = (subprocess.DETACHED_PROCESS
                                    | subprocess.CREATE_NEW_PROCESS_GROUP
                                    | subprocess.CREATE_NO_WINDOW)
    else:
        options["start_new_session"] = True
    popen(command, **options)


def connect(home: Home, actor: str | None, *, autostart: bool = True,
            wait_seconds: float = 30.0, popen=subprocess.Popen, sleep=time.sleep
            ) -> ServiceClient:
    info = _service_file(home)
    version = _healthy(info["url"]) if info else None
    if version is None:
        if not autostart or os.environ.get("QCW_NO_AUTOSTART") == "1":
            raise ServiceUnavailable("the workbench service is not running; start it with: "
                                     "qcw service start")
        start_detached(home, popen)
        deadline = time.monotonic() + wait_seconds
        while version is None and time.monotonic() < deadline:
            sleep(0.25)
            info = _service_file(home)
            version = _healthy(info["url"]) if info else None
        if version is None:
            raise ServiceUnavailable(f"the workbench service did not start within "
                                     f"{wait_seconds:.0f} s; see "
                                     f"{home.logs / 'service.log'}")
    if version != __version__:
        raise ServiceUnavailable(f"the running workbench service is version {version} and this "
                                 f"command line is {__version__}; restart it with: "
                                 "qcw service restart")
    token = home.token.read_text(encoding="utf-8").strip()
    http = httpx.Client(base_url=info["url"], headers={"Authorization": f"Bearer {token}"},
                        timeout=60.0)
    return ServiceClient(http, actor)
```

- [ ] **Step 5: Write** `src/qchem_workbench/cli/common.py`

```python
"""What every qcw command shares: exit codes, --json output, errors and the service client."""

import json
from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, Any, NoReturn

import typer

from ..core.calculation import DEVICES
from ..service.home import resolve_home
from .client import ApiError, ServiceClient, ServiceUnavailable, connect

EXIT_OK, EXIT_INTERNAL, EXIT_INPUT, EXIT_FAILED, EXIT_ENGINE = 0, 1, 2, 3, 4
EXIT_SERVICE, EXIT_TIMEOUT, EXIT_INTERRUPTED = 5, 6, 130
EXIT_HELP = ("Exit codes: 0 success, 1 internal error (please report), 2 input or usage error, "
             "3 a job failed, 4 engine unavailable, 5 workbench service unavailable, 6 timed "
             "out, 130 interrupted.")
STATUS_EXIT = {400: EXIT_INPUT, 401: EXIT_SERVICE, 403: EXIT_INPUT, 404: EXIT_INPUT,
               409: EXIT_INPUT, 422: EXIT_INPUT, 503: EXIT_ENGINE, 507: EXIT_SERVICE}

# The --device choices come from the resolver's own list, so the two cannot drift apart.
DeviceChoice = StrEnum("DeviceChoice", {d.upper(): d for d in DEVICES})
JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document (its schema "
                                                         "is listed by qcw schemas)")]
ActorOption = Annotated[str | None, typer.Option(
    "--actor", envvar="QCW_ACTOR",
    help="Label for who made this request, for example an agent's name (also QCW_ACTOR)")]


def error_document(message: str, code: int, **extra) -> dict:
    return {"schema": "qcw.error.v1", "error": message, "code": code, **extra}


def fail(message: str, code: int, as_json: bool) -> NoReturn:
    if as_json:
        typer.echo(json.dumps(error_document(message, code)))
    else:
        typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def emit(document: dict, as_json: bool, text: Callable[[], None]) -> None:
    if as_json:
        typer.echo(json.dumps(document, indent=2))
    else:
        text()


def default_client(actor: str | None, autostart: bool = True) -> ServiceClient:
    return connect(resolve_home(), actor, autostart=autostart)


CLIENT_FACTORY: Callable[..., ServiceClient] = default_client


def service(actor: str | None, as_json: bool, autostart: bool = True) -> ServiceClient:
    try:
        return CLIENT_FACTORY(actor, autostart)
    except ServiceUnavailable as exc:
        fail(str(exc), EXIT_SERVICE, as_json)


def api(as_json: bool, call: Callable[[], Any]) -> Any:
    try:
        return call()
    except ServiceUnavailable as exc:
        fail(str(exc), EXIT_SERVICE, as_json)
    except ApiError as exc:
        fail(exc.message, STATUS_EXIT.get(exc.status, EXIT_INTERNAL), as_json)
```

- [ ] **Step 6: Write** `src/qchem_workbench/cli/documents.py`

```python
"""Every JSON document the command line prints, as models, and the published JSON Schemas.

`qcw schemas` prints them; docs/schemas/ holds the published copies, and
tests/unit/test_schemas.py fails when a model drifts from them. Until the first release a
schema changes in place at version 1. From the first release, a change that removes or renames
a field or narrows a type raises the version: the document name becomes .v2 and stored records
get schema_version 2 (docs/decisions.md).
"""

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from ..api.models import JobOut, ProjectOut, ServiceOut, SetOut, TargetOut
from ..core.bundle import JobBundle
from ..core.molecule import Molecule
from ..core.result import Result
from ..jobs.model import JobEvent, JobSpec
from ..service.settings import Settings
from ..storage.records import JobSetRecord, ProjectRecord

_CONFIG = ConfigDict(extra="forbid", populate_by_name=True)


def _document(name: str, **fields) -> type[BaseModel]:
    model_name = "".join(part.title() for part in name.replace("-", ".").split(".")[1:-1])
    return create_model(model_name + "Document", __config__=_CONFIG,
                        schema_=(Literal[name], Field(alias="schema")), **fields)


ErrorDocument = _document("qcw.error.v1", error=(str, ...), code=(int, ...),
                          reason=(str | None, None))


class RunEntry(BaseModel):
    """One job of `qcw run`. "waiting" marks a job still queued or running when the command
    stopped (a timeout)."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    molecule: str | None
    directory: str
    phase: Literal["gas"]
    provisional_defaults: list[str]
    status: Literal["completed", "failed", "cancelled", "waiting"]
    energy_hartree: float | None
    is_minimum: bool | None
    imaginary_count: int | None
    warnings: list[str]
    device: Literal["cpu", "gpu"] | None
    thermochemistry: dict[str, Any] | None
    failure: dict[str, Any] | None
    methods_paragraph: str | None
    citations: list[dict[str, Any]]


DOCUMENTS: dict[str, type[BaseModel]] = {m.model_fields["schema_"].annotation.__args__[0]: m
                                         for m in [
    ErrorDocument,
    _document("qcw.run.v1", jobs=(list[RunEntry], ...), error=(ErrorDocument | None, None)),
    _document("qcw.methods.v1", methods=(list[dict[str, Any]], ...),
              defaults=(dict[str, Any], ...)),
    _document("qcw.engine-info.v1", image=(str, ...), digest=(str, ...),
              gpu=(dict[str, Any], ...)),
    _document("qcw.engine-build.v1", image=(str, ...), digest=(str, ...)),
    _document("qcw.service.v1", running=(bool, ...), service=(ServiceOut | None, None)),
    _document("qcw.autostart.v1", platform=(str, ...),
              action=(Literal["install", "uninstall"], ...),
              mode=(Literal["login", "boot"], ...), installed=(bool, ...),
              description=(str, ...)),
    _document("qcw.projects.v1", projects=(list[ProjectOut], ...)),
    _document("qcw.project.v1", project=(ProjectOut, ...)),
    _document("qcw.submit.v1", jobs=(list[JobOut], ...), set_id=(str | None, ...),
              approval_required=(bool, ...), approval_reasons=(list[str], ...)),
    _document("qcw.jobs.v1", jobs=(list[JobOut], ...)),
    _document("qcw.job.v1", job=(JobOut, ...)),
    _document("qcw.wait.v1", jobs=(list[JobOut], ...), timed_out=(bool, ...)),
    _document("qcw.result.v1", job_id=(str, ...), summary=(dict[str, Any], ...),
              result=(dict[str, Any], ...)),
    _document("qcw.set.v1", set_=(SetOut, Field(alias="set"))),
    _document("qcw.sets.v1", sets=(list[SetOut], ...)),
    _document("qcw.targets.v1", targets=(list[TargetOut], ...)),
    _document("qcw.target.v1", target=(TargetOut, ...)),
    _document("qcw.settings.v1", settings=(Settings, ...)),
    _document("qcw.approvals.v1", jobs=(list[JobOut], ...), approve_in=(str, ...)),
    _document("qcw.index-rebuild.v1", projects=(int, ...), jobs=(int, ...), sets=(int, ...),
              problems=(list[str], ...)),
    _document("qcw.open.v1", opened=(bool, ...), url=(str | None, ...)),
    _document("qcw.guide.v1", text=(str, ...)),
    _document("qcw.schemas.v1", schemas=(dict[str, Any], ...)),
]}

RECORDS: dict[str, type[BaseModel]] = {
    "result": Result, "job-bundle": JobBundle, "job-spec": JobSpec, "job-event": JobEvent,
    "project": ProjectRecord, "job-set": JobSetRecord, "molecule": Molecule,
}


def document(name: str, **fields) -> dict:
    """Validate a document against its model and return it as JSON-ready data."""
    model = DOCUMENTS[name].model_validate({"schema": name, **fields})
    return model.model_dump(mode="json", by_alias=True)


def json_schemas() -> dict[str, dict]:
    schemas = {name: model.model_json_schema(by_alias=True) for name, model in DOCUMENTS.items()}
    schemas.update({f"records/{name}": model.model_json_schema()
                    for name, model in RECORDS.items()})
    return schemas


def write_schemas(folder: Path) -> list[Path]:
    written = []
    for name, schema in json_schemas().items():
        path = Path(folder) / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)
    return written
```

- [ ] **Step 7: Write** `src/qchem_workbench/cli/service_cmds.py`

```python
"""qcw service ...: run, start, stop and install the background service."""

import json
import os
import sys
import time
from pathlib import Path
from typing import Annotated

import typer

from ..service.autostart import AutostartError, apply_plan, plan_install, plan_uninstall
from ..service.home import resolve_home
from ..service.settings import SettingsStore
from . import common
from .client import ServiceUnavailable
from .common import EXIT_HELP, EXIT_SERVICE, JsonOption, api, emit, fail
from .documents import document

service_app = typer.Typer(no_args_is_help=True,
                          help="Run, start, stop and install the background service. " + EXIT_HELP)


def _status_document(as_json: bool) -> dict:
    try:
        client = common.CLIENT_FACTORY(None, False)
    except ServiceUnavailable:
        return document("qcw.service.v1", running=False, service=None)
    status = api(as_json, lambda: client.get("/service"))
    return document("qcw.service.v1", running=True, service=status)


def _print_status(doc: dict) -> None:
    if not doc["running"]:
        typer.echo("the workbench service is not running")
        return
    s = doc["service"]
    typer.echo(f"the workbench service {s['version']} runs at {s['url']} (process {s['pid']})")
    typer.echo(f"  {s['sleep']}")
    typer.echo(f"  {s['notifications']}")
    for target, reason in s["unavailable_targets"].items():
        typer.echo(f"  target {target} cannot be reached: {reason}")


@service_app.command("status", help="Show whether the service runs, where, and whether it keeps "
                     "the computer awake. Never starts the service. Example: qcw service status "
                     "--json")
def status(as_json: JsonOption = False) -> None:
    doc = _status_document(as_json)
    emit(doc, as_json, lambda: _print_status(doc))


@service_app.command("start", help="Start the service in the background if it is not running. "
                     "Example: qcw service start")
def start(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json, autostart=True)
    doc = document("qcw.service.v1", running=True,
                   service=api(as_json, lambda: client.get("/service")))
    emit(doc, as_json, lambda: _print_status(doc))


@service_app.command("stop", help="Stop the service. Running jobs continue in their containers "
                     "and are reconciled at the next start. Example: qcw service stop")
def stop(as_json: JsonOption = False) -> None:
    try:
        client = common.CLIENT_FACTORY(None, False)
    except ServiceUnavailable:
        client = None
    if client is not None:
        api(as_json, lambda: client.post("/service/stop"))
    doc = document("qcw.service.v1", running=False, service=None)
    emit(doc, as_json, lambda: typer.echo("the workbench service is stopping"
                                          if client else "the workbench service is not running"))


@service_app.command("restart", help="Stop the service, wait for it to exit, and start it again. "
                     "Example: qcw service restart")
def restart(as_json: JsonOption = False) -> None:
    home = resolve_home()
    try:
        client = common.CLIENT_FACTORY(None, False)
        api(as_json, lambda: client.post("/service/stop"))
    except ServiceUnavailable:
        pass
    deadline = time.monotonic() + 60
    while home.service_file.exists() and time.monotonic() < deadline:
        time.sleep(0.25)
    start(as_json)


@service_app.command("run", help="Run the service in the foreground; autostart uses this. "
                     "Example: qcw service run")
def run(as_json: JsonOption = False) -> None:
    from ..service.host import run_service

    code = run_service(resolve_home())
    if as_json:
        typer.echo(json.dumps(document("qcw.service.v1", running=False, service=None)))
    raise typer.Exit(code)


def _user() -> str:
    return os.environ.get("USER") or os.environ.get("USERNAME") or Path.home().name


@service_app.command("install", help="Start the service automatically. By default it starts "
                     "when you log in (Windows registry Run value, macOS LaunchAgent, Linux "
                     "systemd user unit), which needs no administrator rights. --at-boot starts "
                     "it when the computer starts, without a login, for machines that must "
                     "resume after an unattended reboot; it needs administrator rights, and on "
                     "Windows and macOS Docker Desktop still starts only at login, so jobs wait "
                     "until someone logs in. Example: qcw service install")
def install(at_boot: Annotated[bool, typer.Option("--at-boot", help="Start at boot as you "
            "(Windows scheduled task, macOS LaunchDaemon, Linux systemd system unit); needs "
            "administrator rights")] = False,
            as_json: JsonOption = False) -> None:
    mode = "boot" if at_boot else "login"
    home = resolve_home()
    try:
        plan = plan_install(sys.platform, python=Path(sys.executable), home=home,
                            user_home=Path.home(), uid=getattr(os, "getuid", lambda: None)(),
                            user=_user(), mode=mode)
        apply_plan(plan)
    except AutostartError as exc:
        fail(str(exc), EXIT_SERVICE, as_json)
    SettingsStore(home.settings).update(start_mode=mode)
    doc = document("qcw.autostart.v1", platform=sys.platform, action="install", mode=mode,
                   installed=True, description=plan.description)
    emit(doc, as_json, lambda: typer.echo(plan.description))


@service_app.command("uninstall", help="Stop starting the service automatically. Give "
                     "--at-boot to remove the boot mode, which needs administrator rights. "
                     "Example: qcw service uninstall")
def uninstall(at_boot: Annotated[bool, typer.Option("--at-boot", help="Remove the boot "
              "mode")] = False,
              as_json: JsonOption = False) -> None:
    mode = "boot" if at_boot else "login"
    home = resolve_home()
    try:
        plan = plan_uninstall(sys.platform, home=home, user_home=Path.home(),
                              uid=getattr(os, "getuid", lambda: None)(), mode=mode)
        apply_plan(plan)
    except AutostartError as exc:
        fail(str(exc), EXIT_SERVICE, as_json)
    SettingsStore(home.settings).update(start_mode="none")
    doc = document("qcw.autostart.v1", platform=sys.platform, action="uninstall", mode=mode,
                   installed=False, description=plan.description)
    emit(doc, as_json, lambda: typer.echo(plan.description))


def register(app: typer.Typer) -> None:
    app.add_typer(service_app, name="service")
```

- [ ] **Step 8: Write** `src/qchem_workbench/cli/project_cmds.py`

```python
"""qcw project ...: create, register, list and show projects."""

from pathlib import Path
from typing import Annotated

import typer

from . import common
from .common import EXIT_HELP, ActorOption, JsonOption, api, emit
from .documents import document

project_app = typer.Typer(no_args_is_help=True, help="Create and list projects. " + EXIT_HELP)


def _print_project(p: dict) -> None:
    missing = "" if p["available"] else "  (folder missing; register its new path)"
    typer.echo(f"{p['name']}  {p['project_id']}  {p['path']}{missing}")


@project_app.command("create", help="Create a project folder and register it. Without --path "
                     "the folder goes under ~/qchem-workbench. Example: qcw project create "
                     "Tautomers --json")
def create(name: Annotated[str, typer.Argument(help="Project name, unique in any letter case")],
           path: Annotated[Path | None, typer.Option(help="Folder for the project")] = None,
           actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    body = {"name": name, "path": str(path.resolve()) if path else None}
    project = api(as_json, lambda: client.post("/projects", body))
    emit(document("qcw.project.v1", project=project), as_json, lambda: _print_project(project))


@project_app.command("register", help="Register an existing project folder, for example after "
                     "moving it. Example: qcw project register D:/projects/tautomers")
def register_folder(path: Annotated[Path, typer.Argument(help="The project folder")],
                    actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    project = api(as_json, lambda: client.post("/projects/register",
                                               {"path": str(path.resolve())}))
    emit(document("qcw.project.v1", project=project), as_json, lambda: _print_project(project))


@project_app.command("list", help="List registered projects. Example: qcw project list --json")
def list_projects(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    projects = api(as_json, lambda: client.get("/projects"))
    emit(document("qcw.projects.v1", projects=projects), as_json,
         lambda: [_print_project(p) for p in projects])


@project_app.command("show", help="Show one project by name or ID. Example: qcw project show "
                     "Tautomers")
def show(project: Annotated[str, typer.Argument(help="Project name or ID")],
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(f"/projects/{project}"))
    emit(document("qcw.project.v1", project=body), as_json, lambda: _print_project(body))


def register(app: typer.Typer) -> None:
    app.add_typer(project_app, name="project")
```

- [ ] **Step 9: Connect the new groups in** `src/qchem_workbench/cli/main.py`

Replace the module docstring with:

```python
"""The qcw command line.

Every command accepts --json and then prints exactly one JSON document on stdout; `qcw schemas`
lists the schema of each (qcw.<thing>.v1), and docs/schemas/ publishes them. Exit codes are the
same for every command:
  0    success; every job completed
  1    internal error, please report
  2    input or usage error
  3    a job failed
  4    the engine is unavailable
  5    the workbench service is unavailable
  6    a wait timed out
  130  interrupted (SIGINT or SIGTERM)
An error is printed as qcw.error.v1 {"schema", "error", "code"}, where "code" equals the exit
code; an unexpected exception also carries "reason": "internal_error". The same applies to usage
errors such as a missing argument or an unknown option. No command waits for terminal input.
"""
```

Add these imports to the import block at the top of the file:

```python
from . import project_cmds, service_cmds
from .common import (
    EXIT_ENGINE,
    EXIT_FAILED,
    EXIT_HELP,
    EXIT_INPUT,
    EXIT_INTERNAL,
    EXIT_INTERRUPTED,
    EXIT_OK,
    DeviceChoice,
)
from .common import error_document as _error_document
from .common import fail as _fail
```

Then replace the lines from `DEFAULT_IMAGE = f"qcw-engine:{__version__}"` through the `_error_document` function with:

```python
DEFAULT_IMAGE = f"qcw-engine:{__version__}"
REPO_ROOT = Path(__file__).resolve().parents[3]
```

and delete the old `_fail` function, which now comes from `common`. After the line `app.add_typer(engine_app, name="engine")`, add:

```python
service_cmds.register(app)
project_cmds.register(app)
```

Remove `from enum import StrEnum` and `DEVICES` from the imports if ruff reports them unused.

- [ ] **Step 10: Generate the published schemas and run the tests**

Run: `python -m uv run --extra app python -c "from qchem_workbench.cli.documents import write_schemas; write_schemas('docs/schemas')"` and then `python -m uv run --extra app pytest tests/unit/test_cli_service.py tests/unit/test_schemas.py tests/unit/test_cli.py -v`
Expected: all pass (10 in `test_cli_service.py`, 2 in `test_schemas.py`); `docs/schemas/` holds 24 document schemas and 7 record schemas under `records/`.

- [ ] **Step 11: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Published schemas, and when their versions change

Decided 2026-11-24 by Claude for the project lead, from the Plan 1 final review ("Bump schema_version from the first release").

- Every JSON document the command line prints is a model in `cli/documents.py`, named `qcw.<thing>.v1`; each stored record (result, job bundle, job specification, job event, project, job set, molecule) is a model with `schema_version`. Their JSON Schemas, generated from the models, are published in `docs/schemas/` (records under `docs/schemas/records/`), and the HTTP API's OpenAPI document in `docs/api/openapi.json`. Tests fail when a model and its published schema differ.
- Until the first release, schemas change in place at version 1. From the first release, a change that removes or renames a field, or narrows a type, raises the version: the document becomes `qcw.<thing>.v2`, a stored record gets `schema_version: 2`, and the reader keeps accepting version 1 records. Adding an optional field or a new value to an open list (such as a failure reason) keeps the version.
- `qcw.run.v1` gains the job status `waiting` (a job still queued or running when `--timeout` stopped the command) and failure reasons from the job manager (`engine_crashed`, `container_vanished`, `result_unreadable`, `dependency_failed`, `disk_full`; a refused submission keeps Plan 1's `engine_error`). Exit codes 5 (the workbench service is unavailable) and 6 (a wait timed out) are added; 0 to 4 and 130 keep their meanings.
```

- [ ] **Step 12: Commit**

```bash
git add src/qchem_workbench/cli docs/schemas docs/decisions.md tests/unit/test_cli_service.py tests/unit/test_schemas.py tests/conftest.py
git commit -m "Add the command line's service client, the published JSON Schemas, and the service and project commands"
```

---

### Task 13: Jobs, job sets and `qcw run` through the service

**Files:**
- Create: `src/qchem_workbench/cli/job_cmds.py`, `tests/unit/test_cli_jobs.py`, `tests/unit/test_cli_run.py`, `tests/unit/test_summary.py`
- Modify: `src/qchem_workbench/cli/main.py` (`run`), `tests/unit/test_cli.py`, `tests/conftest.py` (`FakeExecutor.on_submit` and the `cli_env` fixture), `README.md`

**Interfaces:**
- Consumes: `cli.common`, `cli.documents`, the API.
- Produces:
  - `job_cmds.read_input(path, as_json, device=None) -> (text, files)`, `project_for_folder(client, folder) -> str`, `when(text, as_json) -> str | None`, `wait_for(client, ids, *, timeout=None, stop_when_unavailable=False) -> (jobs, outcome)` with outcome `done`, `timeout` or `engine_unavailable`, `run_entry(client, job) -> dict`, and the constants `POLL_SECONDS = 1.0`, `UNAVAILABLE_GRACE = 10.0`.
  - Commands: `qcw submit`; `qcw jobs list|show|wait|cancel|priority|move|reschedule|rerun|result`; `qcw sets list|show|cancel|reschedule`; and `qcw run`, which keeps the `qcw.run.v1` document.

- [ ] **Step 1: Let the fake executor finish jobs as they start, and add the `cli_env` fixture**

In `FakeExecutor.__init__` in `tests/conftest.py`, add `self.on_submit = None`. In `FakeExecutor.submit`, before `return Submission(...)`, add:

```python
        if self.on_submit is not None:
            self.on_submit(bundle.job_id)
```

Append to `tests/conftest.py`:

```python
@pytest.fixture
def cli_env(cli_client, completed_result, monkeypatch):
    """cli_client with a scheduler thread, and a FakeExecutor that finishes each job with the
    completed water result as soon as it starts."""
    import threading
    import time

    from qchem_workbench.cli import job_cmds

    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    cli_client.executor.on_submit = lambda job_id: cli_client.executor.finish(job_id,
                                                                              completed_result)
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            cli_client.tick()
            time.sleep(0.005)

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    yield cli_client
    stop.set()
    thread.join(timeout=5)
```

- [ ] **Step 2: Remove the Plan 1 `qcw run` tests that drove the executor directly**

`qcw run` no longer calls an executor itself, so delete these tests from `tests/unit/test_cli.py`, together with the `non_stationary` fixture and the `STATIONARY_POINT_WARNING` constant: `test_run_writes_one_bundle_per_molecule_and_exits_0`, `test_run_json_lists_each_job_with_status_energy_and_provisional_defaults`, `test_run_json_includes_the_methods_paragraph_and_citations_for_a_completed_job`, `test_run_json_reports_a_null_device_when_the_job_was_refused_before_a_device_was_chosen`, `test_actor_label_is_recorded_in_the_bundle`, `test_device_option_overrides_the_input_file`, `test_each_run_writes_a_new_job_folder_and_never_overwrites_an_earlier_one`, `test_writing_a_bundle_into_an_existing_folder_raises_file_exists_error`, `test_failed_calculation_exits_3_and_reports_the_reason`, `test_a_refused_submission_is_recorded_as_a_failed_job_and_exits_3`, `test_engine_unavailable_exits_4`, `test_engine_unavailable_exits_4_with_a_json_error_under_json`, `test_run_text_output_labels_enthalpy_and_gibbs_energy_as_absolute`, `test_run_json_carries_the_thermochemistry_with_its_point_group`, `test_run_json_methods_paragraph_states_the_thermochemistry_of_a_minimum`, `test_interrupt_exits_130_cancels_the_running_job_and_keeps_finished_jobs`, `test_engine_lost_mid_run_exits_4_and_keeps_the_finished_jobs`, `test_engine_lost_during_the_first_job_prints_only_the_error_document`, `test_a_job_folder_that_cannot_be_written_for_the_second_molecule_exits_2_with_job_one`, `test_a_corrupt_result_file_becomes_a_failed_job_naming_the_file_and_exits_3`, `test_an_error_while_writing_the_methods_paragraph_becomes_a_failed_job`, `test_an_unexpected_os_error_from_the_executor_becomes_a_failed_job_and_exits_3`, `test_run_json_lists_no_warnings_for_a_stationary_minimum`, `test_run_json_carries_the_stationary_point_warning_and_no_minimum_claim`, `test_run_text_output_prints_the_stationary_point_warning`, `test_failed_job_json_lists_no_warnings` and `test_run_json_lists_the_thermochemistry_warning_of_a_minimum_without_a_symmetry_number`. The new `test_cli_run.py` and `test_summary.py` below cover the same behaviour through the service.

In `test_an_unexpected_exception_exits_1_with_an_internal_error_document`, replace `monkeypatch.setattr(cli, "resolve", boom)` with:

```python
    from qchem_workbench.cli import job_cmds

    monkeypatch.setattr(job_cmds, "resolve", boom)
```

The other Plan 1 tests (usage errors, input errors, `qcw methods`, `qcw engine`) stay: they fail before any service call.

- [ ] **Step 3: Write the failing tests** `tests/unit/test_summary.py`

```python
from qchem_workbench.api.summary import result_summary


def test_a_stationary_minimum_has_no_warnings_and_states_its_thermochemistry(completed_result):
    summary = result_summary(completed_result)
    assert summary["warnings"] == [] and summary["is_minimum"] is True
    assert summary["thermochemistry"]["point_group"] == "C2v"
    assert "thermochemical" in summary["methods_paragraph"].lower()


def test_a_structure_that_is_not_stationary_carries_the_warning_and_no_minimum_claim(
    completed_result, make_gradient, non_stationary_rows,
):
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(non_stationary_rows).model_dump()
    data["thermochemistry"] = None
    summary = result_summary(type(completed_result).model_validate(data))
    assert summary["is_minimum"] is False
    assert summary["warnings"][0].startswith("This structure is not at a stationary point")


def test_a_minimum_without_a_symmetry_number_lists_the_thermochemistry_warning(completed_result):
    result = completed_result.model_copy(update={
        "thermochemistry": None,
        "thermochemistry_warning": "The rotational symmetry number could not be determined."})
    summary = result_summary(result)
    assert summary["warnings"] == ["The rotational symmetry number could not be determined."]


def test_a_failed_result_has_no_methods_paragraph_or_citations(completed_result):
    from qchem_workbench.core.result import Failure

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="no convergence")})
    summary = result_summary(failed)
    assert (summary["methods_paragraph"], summary["citations"], summary["warnings"]) == (
        None, [], [])
    assert summary["failure"]["reason"] == "scf_not_converged"
```

`tests/unit/test_cli_run.py`:

```python
import json
from pathlib import Path

import jsonschema
from typer.testing import CliRunner

from qchem_workbench.cli import common, job_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import ServiceUnavailable
from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.jobs.approval import ApprovalLimits

EXAMPLE = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"
SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"
runner = CliRunner()


def _run(tmp_path, *extra):
    return runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path / "results"),
                                   *extra])


def test_run_submits_through_the_service_waits_and_exits_0(cli_env, tmp_path):
    result = _run(tmp_path, "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["schema"] == "qcw.run.v1"
    [job] = document["jobs"]
    assert (job["molecule"], job["status"], job["phase"]) == ("water", "completed", "gas")
    assert job["energy_hartree"] == -76.41888582246563 and job["methods_paragraph"]
    assert (Path(job["directory"]) / "bundle.json").is_file()
    projects = cli_env.client.get("/api/v1/projects", headers=cli_env.auth()).json()
    assert (tmp_path / "results").resolve() in [Path(p["path"]) for p in projects]


def test_run_output_validates_against_its_published_schema(cli_env, tmp_path):
    schema = json.loads((SCHEMAS / "qcw.run.v1.json").read_text(encoding="utf-8"))
    jsonschema.validate(json.loads(_run(tmp_path, "--json").stdout), schema)


def test_a_failed_calculation_exits_3_with_its_reason(cli_env, tmp_path, completed_result):
    from qchem_workbench.core.result import Failure

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="SCF did not converge.")})
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(job_id, failed)
    result = _run(tmp_path, "--json")
    [job] = json.loads(result.stdout)["jobs"]
    assert result.exit_code == 3
    assert (job["status"], job["failure"]["reason"]) == ("failed", "scf_not_converged")


def test_an_engine_that_stopped_without_a_result_is_reported_as_engine_crashed(cli_env,
                                                                              tmp_path):
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(
        job_id, None, ExecutionState.FAILED)
    result = _run(tmp_path, "--json")
    [job] = json.loads(result.stdout)["jobs"]
    assert result.exit_code == 3 and job["failure"]["reason"] == "engine_crashed"


def test_run_records_the_actor_label_from_qcw_actor(cli_env, tmp_path, monkeypatch):
    monkeypatch.setenv("QCW_ACTOR", "claude-code")
    [job] = json.loads(_run(tmp_path, "--json").stdout)["jobs"]
    assert cli_env.ctx.storage.spec(job["job_id"]).actor == "claude-code"


def test_run_above_the_approval_limits_waits_and_times_out_with_exit_6(cli_env, tmp_path):
    cli_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = _run(tmp_path, "--timeout", "0.3", "--json")
    assert result.exit_code == 6
    assert "wait for the researcher's approval" in result.stderr
    document = json.loads(result.stdout)
    assert document["jobs"][0]["status"] == "waiting"
    assert document["error"]["code"] == 6


def test_run_with_an_unreachable_engine_cancels_its_jobs_and_exits_4(cli_env, tmp_path,
                                                                     monkeypatch):
    monkeypatch.setattr(job_cmds, "UNAVAILABLE_GRACE", 0.0)
    cli_env.executor.reachable = False
    result = _run(tmp_path, "--json")
    assert result.exit_code == 4
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and "Docker Desktop is not running" in error["error"]
    jobs = cli_env.client.get("/api/v1/jobs", headers=cli_env.auth()).json()
    assert [j["state"] for j in jobs] == ["cancelled"]


def test_run_with_the_service_unavailable_exits_5(monkeypatch, tmp_path):
    def unavailable(actor, autostart=True):
        raise ServiceUnavailable("the workbench service did not start within 30 s")
    monkeypatch.setattr(common, "CLIENT_FACTORY", unavailable)
    result = _run(tmp_path, "--json")
    assert result.exit_code == 5 and json.loads(result.stdout)["code"] == 5


def test_run_text_output_prints_the_energy_and_the_gas_phase_note(cli_env, tmp_path):
    result = _run(tmp_path)
    assert result.exit_code == 0
    assert "completed: E = -76.4188858225 hartree" in result.stdout
    assert "All results are gas-phase values." in result.stdout
```

`tests/unit/test_cli_jobs.py`:

```python
import json
from datetime import datetime

from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.executors.base import ExecutionState

runner = CliRunner()


def _input(tmp_path, n=1):
    molecules = "".join(f'[[molecule]]\nname = "water-{i + 1}"\nxyz = """\n3\nwater\n'
                        'O 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n"""\n'
                        for i in range(n))
    path = tmp_path / "job.toml"
    path.write_text('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    'device = "cpu"\n' + molecules, encoding="utf-8")
    return path


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _submit(tmp_path, *extra, n=1):
    code, body = _invoke("submit", str(_input(tmp_path, n)), "--project", "Test", *extra)
    assert code == 0, body
    return body


def test_submit_returns_the_queued_jobs_without_waiting(cli_client, tmp_path):
    body = _submit(tmp_path, n=2)
    assert body["schema"] == "qcw.submit.v1" and body["set_id"] is not None
    assert [j["state"] for j in body["jobs"]] == ["queued", "queued"]


def test_submit_with_a_local_start_time_stores_it_with_the_computers_time_zone(cli_client,
                                                                               tmp_path):
    body = _submit(tmp_path, "--start-at", "2026-11-24T20:00")
    expected = datetime(2026, 11, 24, 20, 0).astimezone()
    assert datetime.fromisoformat(body["jobs"][0]["not_before"]) == expected


def test_a_start_time_that_cannot_be_read_exits_2(cli_client, tmp_path):
    code, body = _invoke("submit", str(_input(tmp_path)), "--project", "Test",
                         "--start-at", "tonight")
    assert code == 2 and "--start-at" in body["error"]


def test_submit_after_a_job_records_the_dependency(cli_client, tmp_path):
    first = _submit(tmp_path)["jobs"][0]["job_id"]
    second = _submit(tmp_path, "--after", first)["jobs"][0]
    assert second["depends_on"] == [first]


def test_jobs_list_filters_by_state(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    cli_client.tick()
    code, body = _invoke("jobs", "list", "--state", "submitted")
    assert code == 0 and [j["job_id"] for j in body["jobs"]] == ids[:1]


def test_jobs_show_includes_why_a_job_waits(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    cli_client.tick()
    code, body = _invoke("jobs", "show", ids[1])
    assert body["job"]["holds"][0]["code"] == "target_full"


def test_jobs_cancel_cancels_each_named_job(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    code, body = _invoke("jobs", "cancel", *ids)
    assert code == 0 and [j["state"] for j in body["jobs"]] == ["cancelled", "cancelled"]


def test_jobs_priority_and_move_change_the_queue(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=3)["jobs"]]
    assert _invoke("jobs", "priority", ids[1], "4")[1]["job"]["priority"] == 4
    moved = _invoke("jobs", "move", ids[2], "--top")[1]["job"]
    assert moved["priority"] == 4


def test_jobs_reschedule_now_clears_the_start_time(cli_client, tmp_path):
    job_id = _submit(tmp_path, "--start-at", "2030-01-01T00:00")["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "reschedule", job_id, "--now")
    assert code == 0 and body["job"]["not_before"] is None


def test_jobs_wait_exits_0_when_every_job_completed(cli_env, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    code, body = _invoke("jobs", "wait", *ids, "--timeout", "30")
    assert code == 0 and body["timed_out"] is False
    assert [j["state"] for j in body["jobs"]] == ["finished", "finished"]


def test_jobs_wait_exits_3_when_a_job_failed(cli_env, tmp_path):
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(
        job_id, None, ExecutionState.FAILED)
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "wait", job_id, "--timeout", "30")
    assert code == 3 and body["jobs"][0]["failure"]["reason"] == "engine_crashed"


def test_jobs_wait_times_out_with_exit_6(cli_client, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "wait", job_id, "--timeout", "0.1")
    assert code == 6 and body["timed_out"] is True


def test_jobs_result_prints_the_summary_and_the_full_result(cli_env, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    code, body = _invoke("jobs", "result", job_id)
    assert code == 0 and body["summary"]["status"] == "completed"
    assert body["result"]["phase"] == "gas"


def test_jobs_rerun_creates_a_new_job_that_names_the_original(cli_client, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "rerun", job_id)
    assert code == 0 and body["jobs"][0]["rerun_of"] == job_id


def test_sets_show_and_cancel_act_on_every_job_in_the_set(cli_client, tmp_path):
    set_id = _submit(tmp_path, n=2)["set_id"]
    assert len(_invoke("sets", "show", set_id)[1]["set"]["jobs"]) == 2
    code, body = _invoke("sets", "cancel", set_id)
    assert [j["state"] for j in body["set"]["jobs"]] == ["cancelled", "cancelled"]


def test_an_unknown_job_exits_2_with_the_services_message(cli_client):
    code, body = _invoke("jobs", "show", "nope")
    assert code == 2 and body["error"] == "no job has the identifier nope"
```

- [ ] **Step 4: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_cli_jobs.py tests/unit/test_cli_run.py tests/unit/test_summary.py -v`
Expected: `test_summary.py` passes (the summary exists since Task 6); the others FAIL with `ImportError: cannot import name 'job_cmds'`.

- [ ] **Step 5: Write** `src/qchem_workbench/cli/job_cmds.py`

```python
"""qcw submit, qcw jobs ... and qcw sets ...: jobs through the workbench service."""

import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError

from ..chem.materialise import build_molecules
from ..core.basis import check_basis_covers
from ..core.calculation import resolve
from ..core.errors import InputError, SettingError
from ..core.inputfile import load_job_input, referenced_files
from ..core.methods import METHODS
from . import common
from .client import ApiError, ServiceClient
from .common import (
    EXIT_FAILED,
    EXIT_HELP,
    EXIT_INPUT,
    EXIT_OK,
    EXIT_TIMEOUT,
    ActorOption,
    DeviceChoice,
    JsonOption,
    api,
    emit,
    fail,
)
from .documents import document

POLL_SECONDS = 1.0
UNAVAILABLE_GRACE = 10.0  # seconds every unfinished job must wait on an unreachable target
TERMINAL = {"finished", "failed", "cancelled"}

jobs_app = typer.Typer(no_args_is_help=True, help="List, follow and change jobs. " + EXIT_HELP)
sets_app = typer.Typer(no_args_is_help=True,
                       help="Show, cancel and reschedule job sets. " + EXIT_HELP)


def validation_message(source: Path, exc: ValidationError) -> str:
    details = "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors())
    return f"{source}: {details}"


def read_input(path: Path, as_json: bool, device: str | None = None) -> tuple[str, dict]:
    """Check a job input and the XYZ files it names on this computer, so that errors name the
    local files, and return its text and those files for the service."""
    try:
        job = load_job_input(path)
        request = job.calculation
        if device is not None:
            request = request.model_copy(update={"device": device})
        calc = resolve(request)
        molecules = build_molecules(job)
        fixed = METHODS[calc.value("method")].basis_fixed
        for molecule in molecules:
            try:
                check_basis_covers(calc.value("basis"), molecule.elements, strict=not fixed)
            except SettingError as exc:
                raise SettingError(f"molecule {molecule.name!r}: {exc}") from exc
        files = {name: (job.base_dir / name).read_text(encoding="utf-8")
                 for name in referenced_files(job)}
        return Path(path).read_text(encoding="utf-8"), files
    except InputError as exc:
        fail(str(exc), EXIT_INPUT, as_json)
    except SettingError as exc:
        fail(f"{path}: {exc}", EXIT_INPUT, as_json)
    except ValidationError as exc:
        fail(validation_message(path, exc), EXIT_INPUT, as_json)


def project_for_folder(client: ServiceClient, folder: Path) -> str:
    """The project in `folder`: registered already, registered now, or created there."""
    folder = Path(folder).resolve()
    for project in client.get("/projects"):
        if Path(project["path"]) == folder:
            return project["project_id"]
    if (folder / "project.json").is_file():
        return client.post("/projects/register", {"path": str(folder)})["project_id"]
    return client.post("/projects", {"name": folder.name, "path": str(folder)})["project_id"]


def when(text: str | None, as_json: bool) -> str | None:
    """--start-at as an ISO time with its zone; a time without a zone is local time."""
    if text is None:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        fail(f"--start-at must be a date and time such as 2026-11-24T20:00, not {text!r}",
             EXIT_INPUT, as_json)
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return moment.isoformat()


def wait_for(client: ServiceClient, ids: list[str], *, timeout: float | None = None,
             stop_when_unavailable: bool = False) -> tuple[list[dict], str]:
    deadline = None if timeout is None else time.monotonic() + timeout
    blocked_since = None
    while True:
        jobs = [client.get(f"/jobs/{job_id}") for job_id in ids]
        unfinished = [j for j in jobs if j["state"] not in TERMINAL]
        if not unfinished:
            return jobs, "done"
        if stop_when_unavailable:
            blocked = all(j["state"] == "queued" and any(h["code"] == "target_unavailable"
                                                         for h in j["holds"])
                          for j in unfinished)
            if blocked:
                blocked_since = blocked_since or time.monotonic()
                if time.monotonic() - blocked_since >= UNAVAILABLE_GRACE:
                    return jobs, "engine_unavailable"
            else:
                blocked_since = None
        if deadline is not None and time.monotonic() >= deadline:
            return jobs, "timeout"
        time.sleep(POLL_SECONDS)


def run_entry(client: ServiceClient, job: dict) -> dict:
    """One qcw.run.v1 entry, with the same fields as Plan 1's."""
    entry: dict[str, Any] = {"job_id": job["job_id"], "molecule": job["name"],
                             "directory": job["bundle_dir"], "phase": "gas",
                             "provisional_defaults": job["provisional_defaults"]}
    if job["state"] == "finished":
        try:
            entry.update(client.get(f"/jobs/{job['job_id']}/result")["summary"])
            return entry
        except ApiError as exc:
            status, reason, message = "failed", "result_unreadable", exc.message
    elif job["state"] == "cancelled":
        status, reason, message = "cancelled", "cancelled", "The job was cancelled."
    elif job["state"] == "failed":
        failure = job["failure"]
        status = "failed"
        reason = "engine_error" if failure["reason"] == "submission_failed" else failure["reason"]
        message = failure["message"]
    else:
        status, reason = "waiting", "waiting"
        message = "; ".join(h["message"] for h in job["holds"]) or f"the job is {job['state']}"
    entry.update(status=status, energy_hartree=None, is_minimum=None, imaginary_count=None,
                 warnings=[], device=None, thermochemistry=None, methods_paragraph=None,
                 citations=[], failure={"reason": reason, "message": message,
                                        "suggestions": [], "last_energy_hartree": None})
    return entry


def job_line(job: dict) -> str:
    line = f"{job['job_id'][:8]}  {job['state']:<9}  {job['name']}  ({job['task']}, " \
           f"{job['method']}, target {job['target']})"
    if job["outcome"] == "failed":
        line += "  calculation failed"
    if job["failure"]:
        line += f"  {job['failure']['reason']}: {job['failure']['message']}"
    for hold in job["holds"]:
        line += f"\n    waiting: {hold['message']}"
    if job["late_start"]:
        line += f"\n    started late: {job['late_start']['reason']}"
    if not job["confirmed_current"]:
        line += f"\n    last confirmed {job['last_confirmed_at']}"
    return line


def _print_jobs(jobs: list[dict]) -> None:
    for job in jobs:
        typer.echo(job_line(job))


def _print_submission(sub: dict) -> None:
    _print_jobs(sub["jobs"])
    if sub["approval_required"]:
        typer.echo("These jobs wait for the researcher's approval in the workbench window "
                   f"(qcw open): {'; '.join(sub['approval_reasons'])}")


def submit(
    input_file: Annotated[Path, typer.Argument(help="TOML job input")],
    project: Annotated[str | None, typer.Option(help="Project name or ID")] = None,
    out: Annotated[Path | None, typer.Option(help="Project folder, created and registered when "
                                                  "new (default: ./results)")] = None,
    target: Annotated[str, typer.Option(help="Compute target")] = "local",
    device: Annotated[DeviceChoice | None, typer.Option(help="Where to run")] = None,
    start_at: Annotated[str | None, typer.Option("--start-at", help="Earliest start, for "
                        "example 2026-11-24T20:00 (local time unless a zone is given)")] = None,
    after: Annotated[list[str] | None, typer.Option("--after", help="A job or job-set ID to "
                     "wait for; repeat for several")] = None,
    priority: Annotated[int, typer.Option(help="Higher starts first")] = 0,
    set_name: Annotated[str | None, typer.Option("--set-name", help="Name of the job set")] = None,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    if project is not None and out is not None:
        fail("give --project or --out, not both", EXIT_INPUT, as_json)
    text, files = read_input(input_file, as_json, device.value if device else None)
    client = common.service(actor, as_json)
    project_ref = project or api(as_json, lambda: project_for_folder(client,
                                                                     out or Path("results")))
    body = {"project": project_ref, "input_toml": text, "files": files, "target": target,
            "device": device.value if device else None, "not_before": when(start_at, as_json),
            "after": after or [], "priority": priority, "set_name": set_name}
    sub = api(as_json, lambda: client.post("/submissions", body))
    emit(document("qcw.submit.v1", **sub), as_json, lambda: _print_submission(sub))


@jobs_app.command("list", help="List jobs, newest last. Example: qcw jobs list --state running "
                  "--json")
def list_jobs(
    project: Annotated[str | None, typer.Option(help="Project name or ID")] = None,
    state: Annotated[list[str] | None, typer.Option("--state", help="queued, submitted, "
                     "running, finished, failed or cancelled; repeat for several")] = None,
    set_id: Annotated[str | None, typer.Option("--set", help="Job-set ID")] = None,
    target: Annotated[str | None, typer.Option(help="Compute target")] = None,
    limit: Annotated[int, typer.Option(help="At most this many jobs")] = 200,
    as_json: JsonOption = False,
) -> None:
    client = common.service(None, as_json)
    params = {k: v for k, v in {"project": project, "state": state or None, "set_id": set_id,
                                "target": target, "limit": limit}.items() if v is not None}
    jobs = api(as_json, lambda: client.get("/jobs", **params))
    emit(document("qcw.jobs.v1", jobs=jobs), as_json, lambda: _print_jobs(jobs))


@jobs_app.command("show", help="Show one job, why it waits, and when its state was last "
                  "confirmed. Example: qcw jobs show 1f0c...")
def show(job_id: Annotated[str, typer.Argument(help="Job ID")],
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    job = api(as_json, lambda: client.get(f"/jobs/{job_id}"))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


@jobs_app.command("wait", help="Wait until every named job has ended. Exits 0 when all "
                  "completed, 3 when one failed or was cancelled, 6 on --timeout. Progress goes "
                  "to stderr. Example: qcw jobs wait ID1 ID2 --timeout 3600 --json")
def wait(job_ids: Annotated[list[str], typer.Argument(help="Job IDs")],
         timeout: Annotated[float | None, typer.Option(help="Give up after this many "
                                                            "seconds")] = None,
         as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    jobs, outcome = api(as_json, lambda: wait_for(client, job_ids, timeout=timeout))
    timed_out = outcome == "timeout"
    emit(document("qcw.wait.v1", jobs=jobs, timed_out=timed_out), as_json,
         lambda: _print_jobs(jobs))
    if timed_out:
        raise typer.Exit(EXIT_TIMEOUT)
    ok = all(j["state"] == "finished" and j["outcome"] == "completed" for j in jobs)
    raise typer.Exit(EXIT_OK if ok else EXIT_FAILED)


@jobs_app.command("cancel", help="Cancel jobs. A running job's container is removed; the cancel "
                  "is kept and retried if the target cannot be reached. Example: qcw jobs "
                  "cancel ID")
def cancel(job_ids: Annotated[list[str], typer.Argument(help="Job IDs")],
           actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    jobs = [api(as_json, lambda j=j: client.post(f"/jobs/{j}/cancel")) for j in job_ids]
    emit(document("qcw.jobs.v1", jobs=jobs), as_json, lambda: _print_jobs(jobs))


@jobs_app.command("priority", help="Set a queued job's priority; higher starts first. Example: "
                  "qcw jobs priority ID 5")
def priority(job_id: Annotated[str, typer.Argument(help="Job ID")],
             value: Annotated[int, typer.Argument(help="New priority")],
             actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    job = api(as_json, lambda: client.post(f"/jobs/{job_id}/priority", {"priority": value}))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


@jobs_app.command("move", help="Move a queued job in its target's queue. Example: qcw jobs move "
                  "ID --top")
def move(job_id: Annotated[str, typer.Argument(help="Job ID")],
         before: Annotated[str | None, typer.Option(help="Place it just ahead of this job")] = None,
         after: Annotated[str | None, typer.Option(help="Place it just after this job")] = None,
         top: Annotated[bool, typer.Option("--top", help="First in the queue")] = False,
         bottom: Annotated[bool, typer.Option("--bottom", help="Last in the queue")] = False,
         actor: ActorOption = None, as_json: JsonOption = False) -> None:
    choices = [c for c in (before and "before", after and "after", top and "top",
                           bottom and "bottom") if c]
    if len(choices) != 1:
        fail("give exactly one of --before, --after, --top or --bottom", EXIT_INPUT, as_json)
    body = {"before": before, "after": after,
            "to": "top" if top else "bottom" if bottom else None}
    client = common.service(actor, as_json)
    job = api(as_json, lambda: client.post(f"/jobs/{job_id}/move", body))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


@jobs_app.command("reschedule", help="Change when a queued job may start. Example: qcw jobs "
                  "reschedule ID --start-at 2026-11-24T20:00")
def reschedule(job_id: Annotated[str, typer.Argument(help="Job ID")],
               start_at: Annotated[str | None, typer.Option("--start-at", help="New earliest "
                                                            "start")] = None,
               now: Annotated[bool, typer.Option("--now", help="Remove the start time")] = False,
               actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if (start_at is None) == (not now):
        fail("give --start-at or --now", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    job = api(as_json, lambda: client.post(f"/jobs/{job_id}/reschedule",
                                           {"not_before": when(start_at, as_json)}))
    emit(document("qcw.job.v1", job=job), as_json, lambda: _print_jobs([job]))


@jobs_app.command("rerun", help="Run a job again as a new job; the original and its result stay. "
                  "Example: qcw jobs rerun ID")
def rerun(job_id: Annotated[str, typer.Argument(help="Job ID")],
          target: Annotated[str | None, typer.Option(help="Another compute target")] = None,
          actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    sub = api(as_json, lambda: client.post(f"/jobs/{job_id}/rerun", {"target": target}))
    emit(document("qcw.submit.v1", **sub), as_json, lambda: _print_submission(sub))


@jobs_app.command("result", help="Print a finished job's result with its warnings, minimum "
                  "marking, gas-phase label and methods paragraph. Example: qcw jobs result ID "
                  "--json")
def result(job_id: Annotated[str, typer.Argument(help="Job ID")],
           as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(f"/jobs/{job_id}/result"))

    def text() -> None:
        summary = body["summary"]
        typer.echo(f"{summary['status']}: E = {summary['energy_hartree']} hartree "
                   f"({summary['phase']} phase)")
        for warning in summary["warnings"]:
            typer.echo(f"  warning: {warning}")
        if summary["methods_paragraph"]:
            typer.echo(summary["methods_paragraph"])
    emit(document("qcw.result.v1", **body), as_json, text)


def _print_set(job_set: dict) -> None:
    typer.echo(f"{job_set['name']}  {job_set['set_id']}")
    _print_jobs(job_set["jobs"])


@sets_app.command("list", help="List a project's job sets. Example: qcw sets list --project "
                  "Tautomers")
def list_sets(project: Annotated[str, typer.Option(help="Project name or ID")],
              as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    sets = api(as_json, lambda: client.get("/sets", project=project))
    emit(document("qcw.sets.v1", sets=sets), as_json, lambda: [_print_set(s) for s in sets])


@sets_app.command("show", help="Show a job set and its jobs. Example: qcw sets show SET")
def show_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
             as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.get(f"/sets/{set_id}"))
    emit(document("qcw.set.v1", set=body), as_json, lambda: _print_set(body))


@sets_app.command("cancel", help="Cancel every unfinished job in a set. Example: qcw sets "
                  "cancel SET")
def cancel_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
               actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    body = api(as_json, lambda: client.post(f"/sets/{set_id}/cancel"))
    emit(document("qcw.set.v1", set=body), as_json, lambda: _print_set(body))


@sets_app.command("reschedule", help="Change when every queued job of a set may start. "
                  "Example: qcw sets reschedule SET --start-at 2026-11-24T20:00")
def reschedule_set(set_id: Annotated[str, typer.Argument(help="Job-set ID")],
                   start_at: Annotated[str | None, typer.Option("--start-at")] = None,
                   now: Annotated[bool, typer.Option("--now")] = False,
                   actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if (start_at is None) == (not now):
        fail("give --start-at or --now", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    body = api(as_json, lambda: client.post(f"/sets/{set_id}/reschedule",
                                            {"not_before": when(start_at, as_json)}))
    emit(document("qcw.set.v1", set=body), as_json, lambda: _print_set(body))


def register(app: typer.Typer) -> None:
    app.command("submit", help="Submit every molecule in INPUT_FILE as queued jobs and return at "
                "once. Several molecules form a job set. " + EXIT_HELP + " Example: qcw submit "
                "isomers.toml --project Tautomers --start-at 2026-11-24T20:00 --json")(submit)
    app.add_typer(jobs_app, name="jobs")
    app.add_typer(sets_app, name="sets")
```

- [ ] **Step 6: Replace `qcw run` in** `src/qchem_workbench/cli/main.py`

Delete `_failed_entry`, `_first_line`, `_execute`, `_slug`, `_validation_message` and the old `run` function, and the imports they alone used (`build_molecules`, `OUTPUT_DIR`, `RESULT_FILE`, `JobBundle`, `resolve`, `InputError`, `SettingError`, `new_id`, `load_job_input`, `methods_paragraph`, `citations_for`, `read_result`, `ExecutionState`, `SubmissionFailed`, `check_basis_covers`, `ValidationError`, `UTC`, `datetime`), keeping `_sigterm_as_interrupt` and `_print_job`. Add `from . import job_cmds` to the `from . import ...` line, add `EXIT_SERVICE` and `EXIT_TIMEOUT` to the `.common` import, add `from .client import ApiError, ServiceUnavailable`, and register the groups after `project_cmds.register(app)`:

```python
job_cmds.register(app)
```

Then add the new `run`:

```python
@app.command(help=(
    "Submit every molecule in INPUT_FILE through the workbench service, wait for the jobs and "
    "print their results. Jobs go to the project in --out (created and registered when new) or "
    "to --project. Each job gets a new folder, so an earlier result is never overwritten. "
    "Jobs above the approval limits wait for the researcher's approval in the workbench window. "
    + EXIT_HELP + " Example: qcw run examples/water-opt-freq.toml --out results --json"))
def run(
    input_file: Annotated[Path, typer.Argument(help="TOML job input, for example "
                                               "examples/water-opt-freq.toml")],
    out: Annotated[Path, typer.Option(help="Project folder for the jobs")] = Path("results"),
    project: Annotated[str | None, typer.Option(help="Project name or ID, instead of "
                                                     "--out")] = None,
    device: Annotated[DeviceChoice | None, typer.Option(help="Where to run: auto, cpu, gpu")
                      ] = None,
    target: Annotated[str, typer.Option(help="Compute target")] = "local",
    timeout: Annotated[float | None, typer.Option(help="Stop waiting after this many seconds; "
                                                       "the jobs stay queued")] = None,
    actor: Annotated[str | None, typer.Option("--actor", envvar="QCW_ACTOR",
                                              help="Label for who submitted the job, for "
                                                   "example an agent name (also QCW_ACTOR)")
                     ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON (schema qcw.run.v1)")] = False,
) -> None:
    text, files = job_cmds.read_input(input_file, as_json, device.value if device else None)
    client = common.service(actor, as_json)
    project_ref = project or common.api(as_json,
                                        lambda: job_cmds.project_for_folder(client, out))
    body = {"project": project_ref, "input_toml": text, "files": files, "target": target,
            "device": device.value if device else None}
    sub = common.api(as_json, lambda: client.post("/submissions", body))
    ids = [job["job_id"] for job in sub["jobs"]]
    if sub["approval_required"]:
        typer.echo("qcw: these jobs wait for the researcher's approval in the workbench window "
                   f"(open it with qcw open): {'; '.join(sub['approval_reasons'])}", err=True)
    error: tuple[str, int] | None = None
    with _sigterm_as_interrupt():
        try:
            jobs, outcome = common.api(as_json, lambda: job_cmds.wait_for(
                client, ids, timeout=timeout, stop_when_unavailable=True))
        except KeyboardInterrupt:
            outcome, jobs = "interrupted", []
    unavailable = sorted({h["message"] for job in jobs for h in job["holds"]
                          if h["code"] == "target_unavailable"})
    if outcome in ("interrupted", "engine_unavailable"):
        for job_id in ids:
            try:
                client.post(f"/jobs/{job_id}/cancel")
            except (ApiError, ServiceUnavailable):
                pass
        jobs = [common.api(as_json, lambda j=j: client.get(f"/jobs/{j}")) for j in ids]
    entries = [job_cmds.run_entry(client, job) for job in jobs]
    if outcome == "interrupted":
        error = ("Interrupted; the unfinished jobs were cancelled.", EXIT_INTERRUPTED)
    elif outcome == "engine_unavailable":
        error = (f"The engine is unavailable ({'; '.join(unavailable)}); the jobs were "
                 "cancelled.", EXIT_ENGINE)
    elif outcome == "timeout":
        error = (f"Stopped waiting after {timeout:g} s; the unfinished jobs stay queued.",
                 EXIT_TIMEOUT)
    if error is not None and not any(e["status"] in ("completed", "failed") for e in entries) \
            and outcome == "engine_unavailable":
        _fail(error[0], error[1], as_json)
    if as_json:
        doc = {"jobs": entries}
        if error is not None:
            doc["error"] = _error_document(*error)
        typer.echo(json.dumps(document("qcw.run.v1", **doc), indent=2))
    else:
        for entry in entries:
            typer.echo(f"{entry['molecule']} in {entry['directory']}")
            _print_job(entry)
        if error is not None:
            typer.echo(f"error: {error[0]}", err=True)
        if entries:
            typer.echo("All results are gas-phase values. Provisional defaults (pending expert "
                       f"review): {', '.join(entries[0]['provisional_defaults'])}.")
    if error is not None:
        raise typer.Exit(error[1])
    raise typer.Exit(EXIT_FAILED if any(e["status"] != "completed" for e in entries)
                     else EXIT_OK)
```

Add `from . import common` and `from .documents import document` to the imports of `main.py`, then run `python -m uv run ruff check . --fix` to drop the imports that only the deleted code used, and `python -m uv run ruff check .` to confirm it reports nothing.

- [ ] **Step 7: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass (9 in `test_cli_run.py`, 16 in `test_cli_jobs.py`, 4 in `test_summary.py`).

- [ ] **Step 8: Regenerate the published schemas** (the run entry now allows `waiting`)

Run: `python -m uv run --extra app python -c "from qchem_workbench.cli.documents import write_schemas; write_schemas('docs/schemas')"` and `python -m uv run --extra app pytest tests/unit/test_schemas.py -q`
Expected: 2 passed.

- [ ] **Step 9: Update the README**

Replace the two `qcw run` lines in "Development setup" with these, one line each:

```markdown
- Run the example with `uv run qcw run examples/water-opt-freq.toml`; it starts the workbench service when it is not running, submits the job through it and waits.
- Print the result as JSON with `uv run qcw run examples/water-opt-freq.toml --json`, which writes the `qcw.run.v1` schema; `uv run qcw schemas` lists every published schema.
- Submit without waiting with `uv run qcw submit examples/water-opt-freq.toml --start-at 2026-11-24T20:00`, and follow the jobs with `uv run qcw jobs list` and `uv run qcw jobs wait <job id>`.
```

- [ ] **Step 10: Commit**

```bash
git add src/qchem_workbench/cli docs/schemas tests README.md
git commit -m "Submit, follow and change jobs and job sets from the command line, and run qcw run through the service with the same qcw.run.v1 document"
```

---

### Task 14: Targets, settings, approvals, the index, the browser, the agent guide and schemas

**Files:**
- Create: `src/qchem_workbench/cli/admin_cmds.py`, `src/qchem_workbench/cli/guide.md`, `src/qchem_workbench/cli/coverage.py`, `tests/unit/test_cli_admin.py`
- Modify: `src/qchem_workbench/cli/main.py` (registration)

**Interfaces:**
- Produces: `qcw targets list|show|set`, `qcw settings show|set|email|email-off|email-password`, `qcw approvals list`, `qcw index rebuild`, `qcw open`, `qcw guide`, `qcw schemas`; `cli.coverage.CLI_FOR` (every API operation and its command) and `cli.coverage.BROWSER_ONLY`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_cli_admin.py`

```python
import json
import re
from pathlib import Path

from typer.testing import CliRunner

from qchem_workbench.cli import admin_cmds
from qchem_workbench.cli import main as cli
from qchem_workbench.jobs.approval import ApprovalLimits

runner = CliRunner()
GUIDE = Path(admin_cmds.__file__).with_name("guide.md")


def _invoke(*args, **kwargs):
    result = runner.invoke(cli.app, [*args, "--json"], **kwargs)
    return result.exit_code, json.loads(result.stdout)


def test_targets_set_changes_the_limit_and_the_run_windows(cli_client):
    code, body = _invoke("targets", "set", "local", "--max-concurrent", "2",
                         "--window", "mon-fri 20:00-07:00", "--window", "sat,sun 00:00-24:00")
    assert code == 0
    assert body["target"]["config"]["max_concurrent"] == 2
    assert body["target"]["config"]["run_windows"] == ["mon-fri 20:00-07:00",
                                                       "sat,sun 00:00-24:00"]


def test_targets_set_all_cpus_returns_to_the_default(cli_client):
    _invoke("targets", "set", "local", "--cpus-per-job", "4")
    code, body = _invoke("targets", "set", "local", "--all-cpus")
    assert body["target"]["config"]["cpus_per_job"] is None


def test_targets_list_shows_whether_each_target_can_be_reached(cli_client):
    code, body = _invoke("targets", "list")
    assert [(t["name"], t["available"]) for t in body["targets"]] == [("local", True)]


def test_settings_set_changes_the_engine_image(cli_client):
    code, body = _invoke("settings", "set", "--engine-image", "qcw-engine:custom")
    assert code == 0 and body["settings"]["engine_image"] == "qcw-engine:custom"


def test_settings_email_then_email_password_from_the_environment(cli_client, monkeypatch):
    stored = {}

    class Notifier:
        def store_password(self, username, password):
            stored[username] = password

        def status(self):
            return "notifications by desktop and email"

    cli_client.ctx.notifier = Notifier()
    code, body = _invoke("settings", "email", "--smtp-host", "smtp.example.org", "--username",
                         "lab@example.org", "--from-address", "lab@example.org",
                         "--to-address", "me@example.org")
    assert body["settings"]["notifications"]["email"]["smtp_host"] == "smtp.example.org"
    monkeypatch.setenv("QCW_SMTP_PASSWORD", "s3cret-pass")
    code, body = _invoke("settings", "email-password", "--from-env", "QCW_SMTP_PASSWORD")
    assert code == 0 and stored == {"lab@example.org": "s3cret-pass"}
    assert "s3cret-pass" not in json.dumps(body)


def test_email_password_from_an_unset_variable_exits_2(cli_client, monkeypatch):
    monkeypatch.delenv("QCW_SMTP_PASSWORD", raising=False)
    code, body = _invoke("settings", "email-password", "--from-env", "QCW_SMTP_PASSWORD")
    assert code == 2 and "QCW_SMTP_PASSWORD is not set" in body["error"]


def test_approvals_list_shows_the_waiting_jobs_and_where_to_approve_them(cli_client):
    cli_client.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    cli_client.submit(2)
    code, body = _invoke("approvals", "list")
    assert len(body["jobs"]) == 2
    assert body["approve_in"] == ("the workbench window: run qcw open, or open "
                                  "http://127.0.0.1:8765/approvals")


def test_index_rebuild_reports_the_projects_and_jobs_it_found(cli_client):
    cli_client.submit(1)
    code, body = _invoke("index", "rebuild")
    assert (code, body["projects"], body["jobs"]) == (0, 1, 1)


def test_open_opens_the_sign_in_file_in_the_browser_without_a_code_on_its_command_line(cli_client,
                                                                        monkeypatch):
    opened = []
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: opened.append(url) or True)
    code, body = _invoke("open")
    assert code == 0 and body == {"schema": "qcw.open.v1", "opened": True, "url": None}
    assert opened[0].startswith("file:///") and opened[0].endswith(".html")
    assert "code=" not in opened[0]


def test_open_print_url_prints_the_sign_in_files_url_instead(cli_client, monkeypatch):
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: (_ for _ in ()).throw(
        AssertionError("the browser must not open")))
    code, body = _invoke("open", "--print-url")
    assert body["opened"] is False and body["url"].startswith("file:///")
    assert "code=" not in body["url"]


def test_the_guide_covers_the_spec_workflows_and_the_data_handling_notice():
    code, body = _invoke("guide")
    text = body["text"]
    for heading in ("Run an optimisation then frequencies", "Compare isomers",
                    "Schedule a batch overnight", "Approval", "Data handling"):
        assert heading in text
    assert "QCW_ACTOR" in text and "model provider" in text


def test_every_command_in_the_guide_exists():
    commands = re.findall(r"^qcw ([a-z-]+(?: [a-z-]+)?)", GUIDE.read_text(encoding="utf-8"),
                          re.MULTILINE)
    assert commands
    for command in commands:
        words = command.split()
        result = runner.invoke(cli.app, [*words, "--help"])
        if result.exit_code != 0:  # a one-word command followed by an argument
            result = runner.invoke(cli.app, [words[0], "--help"])
        assert result.exit_code == 0, command


def test_schemas_lists_every_published_document(cli_client):
    code, body = _invoke("schemas")
    assert "qcw.run.v1" in body["schemas"] and "records/result" in body["schemas"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_cli_admin.py -v`
Expected: FAIL with `ImportError: cannot import name 'admin_cmds'`.

- [ ] **Step 3: Write** `src/qchem_workbench/cli/admin_cmds.py`

```python
"""qcw targets, settings, approvals, index, open, guide and schemas."""

import json
import os
import webbrowser
from importlib import resources
from pathlib import Path
from typing import Annotated

import typer

from . import common
from .common import EXIT_HELP, EXIT_INPUT, ActorOption, JsonOption, api, emit, fail
from .documents import document, json_schemas, write_schemas

targets_app = typer.Typer(no_args_is_help=True, help="Show and change compute targets. "
                          + EXIT_HELP)
settings_app = typer.Typer(no_args_is_help=True, help="Show and change settings. Approval limits "
                           "change only in the workbench window (qcw open). " + EXIT_HELP)
approvals_app = typer.Typer(no_args_is_help=True, help="List jobs that wait for approval. "
                            + EXIT_HELP)
index_app = typer.Typer(no_args_is_help=True, help="The search index. " + EXIT_HELP)


def _print_target(t: dict) -> None:
    c = t["config"]
    state = "reachable" if t["available"] else f"cannot be reached: {t['unavailable_reason']}"
    windows = ", ".join(c["run_windows"]) or "any time"
    typer.echo(f"{t['name']}: {state}; {t['running']} running, {t['queued']} queued; at most "
               f"{c['max_concurrent']} at once; runs {windows}")


@targets_app.command("list", help="List compute targets. Example: qcw targets list --json")
def list_targets(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    targets = api(as_json, lambda: client.get("/targets"))
    emit(document("qcw.targets.v1", targets=targets), as_json,
         lambda: [_print_target(t) for t in targets])


@targets_app.command("show", help="Show one compute target. Example: qcw targets show local")
def show_target(name: Annotated[str, typer.Argument(help="Target name")],
                as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    targets = api(as_json, lambda: client.get("/targets"))
    target = next((t for t in targets if t["name"] == name), None)
    if target is None:
        fail(f"there is no compute target named {name!r}", EXIT_INPUT, as_json)
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


@targets_app.command("set", help="Change a compute target. Example: qcw targets set local "
                     "--max-concurrent 2 --window \"mon-fri 20:00-07:00\"")
def set_target(
    name: Annotated[str, typer.Argument(help="Target name")],
    max_concurrent: Annotated[int | None, typer.Option(help="Jobs at once")] = None,
    cpus_per_job: Annotated[int | None, typer.Option(help="CPU threads per job")] = None,
    all_cpus: Annotated[bool, typer.Option("--all-cpus", help="Share every CPU among the jobs "
                                                              "(the default)")] = False,
    gpu_devices: Annotated[str | None, typer.Option(help="GPU indices to use, for example "
                                                         "0,1")] = None,
    all_gpus: Annotated[bool, typer.Option("--all-gpus", help="Use every GPU (the default)")
                        ] = False,
    window: Annotated[list[str] | None, typer.Option("--window", help="A run window such as "
                      "'mon-fri 20:00-07:00'; repeat for several")] = None,
    no_windows: Annotated[bool, typer.Option("--no-windows", help="Allow starts at any time")
                          ] = False,
    min_free_disk_mb: Annotated[int | None, typer.Option(help="Hold new jobs below this much "
                                                              "free disk")] = None,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    body: dict = {"clear": []}
    if max_concurrent is not None:
        body["max_concurrent"] = max_concurrent
    if cpus_per_job is not None:
        body["cpus_per_job"] = cpus_per_job
    if all_cpus:
        body["clear"].append("cpus_per_job")
    if gpu_devices is not None:
        body["gpu_devices"] = [d.strip() for d in gpu_devices.split(",") if d.strip()]
    if all_gpus:
        body["clear"].append("gpu_devices")
    if window:
        body["run_windows"] = window
    if no_windows:
        body["run_windows"] = []
    if min_free_disk_mb is not None:
        body["min_free_disk_mb"] = min_free_disk_mb
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.patch(f"/targets/{name}", body))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


def _print_settings(s: dict) -> None:
    typer.echo(json.dumps(s, indent=2))


@settings_app.command("show", help="Show the settings. Example: qcw settings show --json")
def show_settings(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    settings = api(as_json, lambda: client.get("/settings"))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


@settings_app.command("set", help="Change settings. Example: qcw settings set --engine-image "
                      "qcw-engine:0.1.0.dev0")
def set_settings(
    engine_image: Annotated[str | None, typer.Option(help="Engine image tag")] = None,
    projects_root: Annotated[Path | None, typer.Option(help="Folder for new projects")] = None,
    port: Annotated[int | None, typer.Option(help="Service port, used from the next "
                                                  "start")] = None,
    desktop: Annotated[str | None, typer.Option("--desktop",
                                                help="Desktop notifications: on or off")] = None,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    client = common.service(actor, as_json)
    body: dict = {}
    if engine_image is not None:
        body["engine_image"] = engine_image
    if projects_root is not None:
        body["projects_root"] = str(projects_root.resolve())
    if port is not None:
        body["port"] = port
    if desktop is not None:
        if desktop not in ("on", "off"):
            fail("--desktop must be on or off", EXIT_INPUT, as_json)
        current = api(as_json, lambda: client.get("/settings"))["notifications"]
        body["notifications"] = {**current, "desktop": desktop == "on"}
    settings = api(as_json, lambda: client.patch("/settings", body))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


@settings_app.command("email", help="Send notifications by email as well. Store the password "
                      "with qcw settings email-password. Example: qcw settings email --smtp-host "
                      "smtp.example.org --username me@example.org --from-address me@example.org "
                      "--to-address me@example.org")
def set_email(
    smtp_host: Annotated[str, typer.Option(help="SMTP server")],
    username: Annotated[str, typer.Option(help="SMTP user name")],
    from_address: Annotated[str, typer.Option(help="Sender address")],
    to_address: Annotated[str, typer.Option(help="Recipient address")],
    smtp_port: Annotated[int, typer.Option(help="SMTP port")] = 587,
    security: Annotated[str, typer.Option(help="starttls or ssl")] = "starttls",
    include_names: Annotated[bool, typer.Option("--include-names/--no-include-names",
                             help="Name molecules and job sets in emails. Off by default: "
                                  "some institutions restrict sending unpublished compound "
                                  "names by email, so check your institution's rules first")
                             ] = False,
    actor: ActorOption = None, as_json: JsonOption = False,
) -> None:
    client = common.service(actor, as_json)
    current = api(as_json, lambda: client.get("/settings"))["notifications"]
    email = {"smtp_host": smtp_host, "smtp_port": smtp_port, "security": security,
             "username": username, "from_address": from_address, "to_address": to_address,
             "include_names": include_names}
    settings = api(as_json, lambda: client.patch("/settings",
                                                 {"notifications": {**current, "email": email}}))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


@settings_app.command("email-off", help="Stop sending email. Example: qcw settings email-off")
def email_off(actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = common.service(actor, as_json)
    current = api(as_json, lambda: client.get("/settings"))["notifications"]
    settings = api(as_json, lambda: client.patch("/settings",
                                                 {"notifications": {**current, "email": None}}))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: _print_settings(settings))


@settings_app.command("email-password", help="Store the SMTP password in the operating system's "
                      "keyring, read from an environment variable so that it never appears on "
                      "the command line. Example: qcw settings email-password --from-env "
                      "QCW_SMTP_PASSWORD")
def email_password(from_env: Annotated[str, typer.Option("--from-env", help="Name of the "
                   "environment variable that holds the password")],
                   actor: ActorOption = None, as_json: JsonOption = False) -> None:
    password = os.environ.get(from_env)
    if not password:
        fail(f"the environment variable {from_env} is not set", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    api(as_json, lambda: client.put("/settings/email-password", {"password": password}))
    settings = api(as_json, lambda: client.get("/settings"))
    emit(document("qcw.settings.v1", settings=settings), as_json,
         lambda: typer.echo("the SMTP password is stored in the keyring"))


@approvals_app.command("list", help="List jobs that wait for the researcher's approval. Only the "
                       "workbench window can approve them. Example: qcw approvals list --json")
def list_approvals(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    jobs = api(as_json, lambda: client.get("/approvals"))
    url = api(as_json, lambda: client.get("/service"))["url"]
    where = f"the workbench window: run qcw open, or open {url}/approvals"
    emit(document("qcw.approvals.v1", jobs=jobs, approve_in=where), as_json,
         lambda: typer.echo(f"{len(jobs)} job(s) wait for approval in {where}"))


@index_app.command("rebuild", help="Rebuild the search index from the project folders. No data "
                   "is lost; the folders hold every record. Example: qcw index rebuild")
def rebuild(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    body = api(as_json, lambda: client.post("/index/rebuild"))
    emit(document("qcw.index-rebuild.v1", **body), as_json,
         lambda: typer.echo(f"{body['projects']} projects, {body['jobs']} jobs, "
                            f"{body['sets']} sets; {len(body['problems'])} problems"))


def open_window(print_url: Annotated[bool, typer.Option("--print-url", help="Print the one-time "
                "sign-in page's file URL instead of opening a browser, for example over remote desktop")
                ] = False,
                as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    # The service wrote a sign-in file that only the researcher can read; its code is inside the
    # file, so the browser's command line and this command's output show a path and no secret.
    path = api(as_json, lambda: client.post("/auth/browser-code"))["path"]
    url = Path(path).as_uri()
    opened = False if print_url else bool(webbrowser.open(url))
    emit(document("qcw.open.v1", opened=opened, url=url if print_url else None), as_json,
         lambda: typer.echo(url if print_url else "opened the workbench window"))


def guide(as_json: JsonOption = False) -> None:
    text = resources.files(__package__).joinpath("guide.md").read_text(encoding="utf-8")
    emit(document("qcw.guide.v1", text=text), as_json, lambda: typer.echo(text))


def schemas(name: Annotated[str | None, typer.Argument(help="One schema, for example "
                                                            "qcw.run.v1")] = None,
            write: Annotated[Path | None, typer.Option(help="Write every schema to this "
                                                            "folder")] = None,
            as_json: JsonOption = False) -> None:
    every = json_schemas()
    if write is not None:
        write_schemas(write)
    if name is not None:
        if name not in every:
            fail(f"no schema is named {name}; qcw schemas lists them", EXIT_INPUT, as_json)
        every = {name: every[name]}
    emit(document("qcw.schemas.v1", schemas=every), as_json,
         lambda: [typer.echo(n) for n in every])


def register(app: typer.Typer) -> None:
    app.add_typer(targets_app, name="targets")
    app.add_typer(settings_app, name="settings")
    app.add_typer(approvals_app, name="approvals")
    app.add_typer(index_app, name="index")
    app.command("open", help="Open the workbench window in the browser, signed in. Approvals "
                "and approval limits are changed there. Example: qcw open")(open_window)
    app.command("guide", help="Print the guide for agents and scripts: workflows, --json, exit "
                "codes, approvals and data handling. Example: qcw guide")(guide)
    app.command("schemas", help="List or print the published JSON Schemas of every --json "
                "document and stored record. Example: qcw schemas qcw.run.v1 --json")(schemas)
```

- [ ] **Step 4: Write** `src/qchem_workbench/cli/guide.md`

````markdown
# Using qchem-workbench from an agent or a script

The `qcw` command line covers every operation of the workbench. Every command accepts `--json` and then prints exactly one JSON document whose schema `qcw schemas` lists. No command waits for terminal input: a missing input is an error that names the missing option. Exit codes: 0 success, 1 internal error, 2 input or usage error, 3 a job failed, 4 engine unavailable, 5 workbench service unavailable, 6 timed out, 130 interrupted.

Set `QCW_ACTOR` to your name before you start, for example `QCW_ACTOR=claude-code`. Every job and edit records it, and the methods paragraph states that an agent submitted the work.

The commands start the workbench service when it is not running. Check it with:

```
qcw service status --json
```

## Run an optimisation then frequencies

Write a TOML input with `task = "opt-freq"`, which optimises and then computes frequencies in one job, and run it:

```
qcw run water.toml --out results/water --json
```

Read `jobs[0].is_minimum` and `jobs[0].warnings` before you use the result. A structure that is not a minimum, or not at a stationary point, carries a warning and no thermochemistry. To run the two steps as separate jobs, submit the optimisation, then submit the frequency job with `--after <job id>`:

```
qcw submit opt.toml --project Water --json
qcw submit freq.toml --project Water --after JOB_ID --json
```

## Compare isomers

Put every isomer in one input as separate `[[molecule]]` entries. They form one job set:

```
qcw submit isomers.toml --project Tautomers --set-name keto-enol --json
qcw sets show SET_ID --json
qcw jobs result JOB_ID --json
```

Relative energies use `summary.energy_hartree`, or `summary.thermochemistry.gibbs_hartree` when every isomer is a minimum. All results are gas-phase values.

## Schedule a batch overnight

Give a start time in local time, or set a run window on the target:

```
qcw submit batch.toml --project Batch --start-at 2026-11-24T20:00 --json
qcw targets set local --window "mon-fri 20:00-07:00"
qcw jobs wait JOB_ID --timeout 43200 --json
```

The service keeps the computer awake while jobs are queued or running. A job whose start time passed while the computer was off starts when the service resumes, and `late_start.reason` in its record says why it started late.

## Approval

A command-line submission above the researcher's limits waits for approval: `approval_required` is true and each job's `holds` include `awaiting_approval`. Tell the researcher, and let them approve in the workbench window:

```
qcw approvals list --json
```

Do not approve jobs yourself. The command line cannot approve jobs or change the limits; only the researcher's browser session can.

## Results and provenance

`qcw jobs result JOB_ID --json` prints the summary (status, energy, minimum marking, warnings, methods paragraph and citations) and the full result with its provenance. Results are never changed after they are written; to repeat a calculation, use:

```
qcw jobs rerun JOB_ID --json
```

Molecule editing commands arrive with the 3D editor, and project export arrives with the interface.

## Data handling

A cloud-hosted agent sends the molecules and results it reads to its model provider. Researchers with unpublished or restricted work can use an agent that runs a local model instead.
````

- [ ] **Step 5: Write** `src/qchem_workbench/cli/coverage.py`

```python
"""Which command covers each HTTP API operation (spec section 4: every operation in the
interface has a command). tests/invariants checks that every operation in the OpenAPI document
is listed here or in BROWSER_ONLY, and that each listed command exists."""

CLI_FOR = {
    "GET /api/v1/health": "qcw service status",
    "GET /api/v1/service": "qcw service status",
    "POST /api/v1/service/stop": "qcw service stop",
    "POST /api/v1/auth/browser-code": "qcw open",
    "GET /api/v1/projects": "qcw project list",
    "POST /api/v1/projects": "qcw project create",
    "POST /api/v1/projects/register": "qcw project register",
    "GET /api/v1/projects/{project}": "qcw project show",
    "POST /api/v1/submissions": "qcw submit",
    "GET /api/v1/jobs": "qcw jobs list",
    "GET /api/v1/jobs/{job_id}": "qcw jobs show",
    "GET /api/v1/jobs/{job_id}/result": "qcw jobs result",
    "POST /api/v1/jobs/{job_id}/cancel": "qcw jobs cancel",
    "POST /api/v1/jobs/{job_id}/priority": "qcw jobs priority",
    "POST /api/v1/jobs/{job_id}/move": "qcw jobs move",
    "POST /api/v1/jobs/{job_id}/reschedule": "qcw jobs reschedule",
    "POST /api/v1/jobs/{job_id}/rerun": "qcw jobs rerun",
    "GET /api/v1/sets": "qcw sets list",
    "GET /api/v1/sets/{set_id}": "qcw sets show",
    "POST /api/v1/sets/{set_id}/cancel": "qcw sets cancel",
    "POST /api/v1/sets/{set_id}/reschedule": "qcw sets reschedule",
    "GET /api/v1/targets": "qcw targets list",
    "PATCH /api/v1/targets/{name}": "qcw targets set",
    "GET /api/v1/settings": "qcw settings show",
    "PATCH /api/v1/settings": "qcw settings set",
    "PUT /api/v1/settings/email-password": "qcw settings email-password",
    "GET /api/v1/approvals": "qcw approvals list",
    "POST /api/v1/index/rebuild": "qcw index rebuild",
    "GET /api/v1/events": "qcw jobs wait",
}

# Spec section 4: jobs above the approval limits wait for the researcher's approval in the
# interface, so the command line deliberately has no equivalent.
BROWSER_ONLY = {
    "POST /api/v1/approvals/{job_id}/approve",
    "POST /api/v1/approvals/{job_id}/reject",
    "PUT /api/v1/settings/approval",
}
```

- [ ] **Step 6: Register the commands**

In `src/qchem_workbench/cli/main.py`, add `admin_cmds` to the `from . import ...` line and `admin_cmds.register(app)` after `job_cmds.register(app)`.

- [ ] **Step 7: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit -q`
Expected: all pass (13 in `test_cli_admin.py`).

- [ ] **Step 8: Commit**

```bash
git add src/qchem_workbench/cli tests/unit/test_cli_admin.py
git commit -m "Add the target, settings, approvals, index, open, guide and schemas commands, and map every API operation to its command"
```

---

### Task 15: Invariants, the service end to end, checks by hand, and close-out

**Files:**
- Create: `tests/docker/test_service_docker.py`, `docs/evidence/plan-2b-manual-checks.md`, `docs/evidence/plan-2b-test-run.md`
- Modify: `tests/invariants/test_invariants.py`, `README.md`, `docs/superpowers/plans/2026-11-23-roadmap.md`, `docs/spec.md` (section 9), `docs/decisions.md`

- [ ] **Step 1: Write the invariant tests**

Append to `tests/invariants/test_invariants.py`:

```python
def _leaf_commands():
    import typer

    from qchem_workbench.cli import main as cli

    def walk(command, path):
        # Typer 0.29 vendors its own copy of click, so groups are recognised by their commands.
        if hasattr(command, "commands"):
            for name, sub in command.commands.items():
                yield from walk(sub, [*path, name])
        else:
            yield " ".join(path), command

    return dict(walk(typer.main.get_command(cli.app), ["qcw"]))


def test_every_api_operation_except_browser_approval_has_a_command_line_equivalent():
    from qchem_workbench.api.app import create_app
    from qchem_workbench.cli.coverage import BROWSER_ONLY, CLI_FOR

    operations = {f"{method.upper()} {path}"
                  for path, item in create_app(None).openapi()["paths"].items()
                  for method in item}
    assert operations == set(CLI_FOR) | BROWSER_ONLY
    commands = _leaf_commands()
    for command in CLI_FOR.values():
        assert command in commands, command


def test_no_command_waits_for_terminal_input():
    import ast
    from pathlib import Path

    import qchem_workbench.cli as cli_package

    banned = {"input", "prompt", "confirm", "getpass", "pause"}
    for path in Path(cli_package.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                assert name not in banned, f"{path.name} calls {name}"
                assert not any(k.arg == "prompt" for k in node.keywords), path.name
    for name, command in _leaf_commands().items():
        for param in command.params:
            assert not getattr(param, "prompt", None), f"{name} --{param.name} prompts"


def test_authentication_prompts_never_appear_on_the_command_line():
    import ast
    from pathlib import Path

    import qchem_workbench.cli as cli_package

    for path in Path(cli_package.__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {alias.name for node in ast.walk(tree)
                    if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
        assert "getpass" not in imported, path.name
    for name, command in _leaf_commands().items():
        for param in command.params:
            assert not getattr(param, "hide_input", False), f"{name} --{param.name}"


def test_every_json_output_validates_against_its_published_schema(cli_env, tmp_path,
                                                                  monkeypatch):
    import json
    from pathlib import Path

    import jsonschema
    from typer.testing import CliRunner

    from qchem_workbench.cli import admin_cmds
    from qchem_workbench.cli import main as cli

    published = Path(__file__).parents[2] / "docs" / "schemas"
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    example = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"
    runner = CliRunner()

    def check(*args):
        result = runner.invoke(cli.app, [*args, "--json"])
        document = json.loads(result.stdout)
        schema = json.loads((published / f"{document['schema']}.json").read_text("utf-8"))
        jsonschema.validate(document, schema)
        return document

    run = check("run", str(example), "--out", str(tmp_path / "r"))
    job_id = run["jobs"][0]["job_id"]
    submitted = check("submit", str(example), "--project", "Test")
    queued = submitted["jobs"][0]["job_id"]
    for args in (("methods",), ("service", "status"), ("project", "list"),
                 ("project", "show", "Test"), ("jobs", "list"), ("jobs", "show", job_id),
                 ("jobs", "wait", job_id), ("jobs", "result", job_id),
                 ("jobs", "rerun", job_id), ("targets", "list"), ("targets", "show", "local"),
                 ("targets", "set", "local", "--max-concurrent", "1"), ("settings", "show"),
                 ("settings", "set", "--desktop", "on"), ("approvals", "list"),
                 ("index", "rebuild"),
                 ("open",), ("guide",), ("schemas", "qcw.run.v1"),
                 ("jobs", "show", "no-such-job"), ("sets", "list", "--project", "Test")):
        check(*args)
    for args in (("jobs", "priority", queued, "2"), ("jobs", "move", queued, "--bottom"),
                 ("jobs", "reschedule", queued, "--now"), ("jobs", "cancel", queued)):
        check(*args)


def test_a_command_line_job_above_the_approval_limits_never_starts_before_the_researcher_approves_it(  # noqa: E501
    api_env,
):
    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    ids = [j["job_id"] for j in api_env.submit(2)["jobs"]]
    for _ in range(10):
        api_env.tick()
    assert api_env.executor.submitted == []
    assert api_env.client.post(f"/api/v1/approvals/{ids[0]}/approve",
                               headers=api_env.auth()).status_code == 403
    api_env.browser().post(f"/api/v1/approvals/{ids[0]}/approve")
    api_env.tick()
    assert [job for job, _ in api_env.executor.submitted] == [ids[0]]


def test_every_job_and_edit_made_through_the_api_records_the_route_of_its_credential(api_env,
                                                                                    tmp_path):
    from qchem_workbench.service.audit import read_changes

    cli_project = api_env.client.post("/api/v1/projects", json={
        "name": "From CLI", "path": str(tmp_path / "a")}, headers=api_env.auth()).json()
    browser = api_env.browser()
    ui_project = browser.post("/api/v1/projects", json={
        "name": "From UI", "path": str(tmp_path / "b")}).json()
    assert (cli_project["route"], ui_project["route"]) == ("cli", "interface")
    body = {"project": "From UI", "input_toml": '[calculation]\ntask = "single-point"\n'
            'method = "hf"\nbasis = "def2-svp"\n[[molecule]]\nname = "h2"\n'
            'xyz = "H 0 0 0\\nH 0 0 0.74"\n'}
    job = browser.post("/api/v1/submissions", json=body).json()["jobs"][0]
    assert job["route"] == "interface"
    api_env.client.patch("/api/v1/targets/local", json={"max_concurrent": 2},
                         headers=api_env.auth())
    browser.patch("/api/v1/targets/local", json={"max_concurrent": 1})
    assert [c["route"] for c in read_changes(api_env.ctx.home.changes)] == ["cli", "interface"]


def test_credentials_are_never_written_to_disk_logs_or_results(api_env, tmp_path,
                                                               completed_result):
    from qchem_workbench.jobs.manager import Notice
    from qchem_workbench.service.notify import EmailSender, Notifier
    from qchem_workbench.service.settings import EmailSettings, NotificationSettings

    secret = "correct-horse-battery-staple"
    keyring = {}

    class SMTP:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def login(self, user, password):
            assert password == secret

        def send_message(self, message):
            pass

    notifier = Notifier(api_env.ctx.settings, desktop=type("D", (), {"send": lambda *a: None})(),
                        email=EmailSender(connect=lambda s: SMTP(), password=keyring.get),
                        submit=lambda fn, *args: fn(*args), password_setter=keyring.__setitem__)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EmailSettings(
        smtp_host="smtp.example.org", username="lab@example.org",
        from_address="lab@example.org", to_address="me@example.org")))
    api_env.client.put("/api/v1/settings/email-password", json={"password": secret},
                       headers=api_env.auth())
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    notifier.send(Notice("job_finished", "Job finished: water-1", "water-1 finished.",
                         api_env.project_id, (job_id,)))
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert secret.encode() not in path.read_bytes(), path
```

Run: `python -m uv run --extra app pytest tests/invariants -v`
Expected: all pass.

- [ ] **Step 2: Write the end-to-end test** `tests/docker/test_service_docker.py`

```python
import json
import os
import threading
import time

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.client import _healthy
from qchem_workbench.service.home import Home
from qchem_workbench.service.host import read_service_file, run_service

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(os.environ.get("QCW_DOCKER_TESTS") != "1",
                       reason="set QCW_DOCKER_TESTS=1 to run Docker tests"),
]


def test_qcw_run_through_the_real_service_and_docker_completes_a_job(tmp_path, monkeypatch,
                                                                    water_xyz):
    home = Home(tmp_path / "home")
    monkeypatch.setenv("QCW_HOME", str(home.root))
    monkeypatch.setenv("QCW_NO_AUTOSTART", "1")
    thread = threading.Thread(target=run_service, args=(home,), daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        info = read_service_file(home)
        if info and _healthy(info["url"]):
            break
        time.sleep(0.2)
    path = tmp_path / "h2o.toml"
    path.write_text('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    'device = "cpu"\n[[molecule]]\nname = "water"\nxyz = """\n' + water_xyz
                    + '"""\n', encoding="utf-8")
    result = CliRunner().invoke(cli.app, ["run", str(path), "--out", str(tmp_path / "proj"),
                                          "--json", "--timeout", "600"])
    assert result.exit_code == 0, result.output
    [job] = json.loads(result.stdout)["jobs"]
    assert job["status"] == "completed" and job["phase"] == "gas"
    stop = CliRunner().invoke(cli.app, ["service", "stop", "--json"])
    assert stop.exit_code == 0
    thread.join(timeout=60)
    assert read_service_file(home) is None
```

Run: `python -m uv run --extra app qcw engine build` and `QCW_DOCKER_TESTS=1 python -m uv run --extra app pytest tests/docker -v`
Expected: 6 passed (Plan 1's executor test, Plan 2a's four manager tests and this one).

- [ ] **Step 3: Check autostart, sleep prevention and notifications by hand, and record them**

On the development machine (Windows 11), run each check and record the date, the command, what was seen, and pass or fail in `docs/evidence/plan-2b-manual-checks.md`:

1. `python -m uv run --extra app qcw service install --json`, then `reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v qchem-workbench`. Expected: the value runs `pythonw.exe -m qchem_workbench.service run --home ...`.
2. Sign out of Windows and sign in again, then `python -m uv run --extra app qcw service status --json`. Expected: `"running": true`, and no console window opened at sign-in.
3. Submit the r2SCAN-3c water example (about 73 s), and while it runs, in an administrator PowerShell, `powercfg /requests`. Expected: a `SYSTEM` entry for the service's `pythonw.exe` or `python.exe`. After the job ends, `powercfg /requests` shows no entry for it, and `qcw service status` reports that sleep is allowed.
4. When that job finishes, a Windows notification titled "Job finished: water" appears.
5. Submit a job with `--start-at` two minutes ahead, put the computer to sleep for five minutes, wake it, and run `qcw jobs show <id> --json`. Expected: the job started after waking, and `late_start.reason` says that the computer was asleep or the service was paused.
6. `python -m uv run --extra app qcw open`. Expected: the browser opens the approvals page signed in; the sign-in file in the data folder is gone afterwards, and a second use of the same link (copied from the address bar history) shows "This sign-in link has expired".
7. `python -m uv run --extra app qcw service uninstall --json`, then the `reg query` of check 1. Expected: the value is gone.
8. Boot mode, from an administrator terminal: `python -m uv run --extra app qcw service install --at-boot --json`, then `schtasks /Query /TN qchem-workbench /XML`. Expected: a task with a `BootTrigger`, the researcher's account and logon type S4U. From a non-administrator terminal the same command exits 5 with "this needs administrator rights".
9. Restart Windows and do not log in for five minutes; then log in and read `logs/service.log` in the data folder. Expected: the service started before the login, and jobs held as "target unavailable" until Docker Desktop started at the login.
10. `qcw service uninstall --at-boot` from an administrator terminal; `schtasks /Query /TN qchem-workbench` then reports that the task does not exist.

Record the macOS and Linux checks as not yet run, with the commands for each, for a run on those systems before the first release, in both start modes (boot mode: `sudo qcw service install --at-boot`, then `launchctl print system/qchem-workbench.service` or `systemctl status qchem-workbench.service`, and a reboot without a login): macOS `launchctl print gui/$(id -u)/qchem-workbench.service`, `pmset -g assertions` (expect `PreventUserIdleSystemSleep` held by `caffeinate`) and a Notification Center banner, noting that desktop-notifier needs a signed Python such as the python.org installer's; Linux `systemctl --user status qchem-workbench.service`, `systemd-inhibit --list` (expect `qchem-workbench` with `sleep:idle`, `block`) and a desktop notification. The WSL2 Ubuntu on the development machine runs systemd when `/etc/wsl.conf` enables it, so the Linux unit and inhibitor checks can also run there; record which system ran them.

- [ ] **Step 4: Run every suite and record the evidence**

Run, in order: `python -m uv run --extra app pytest tests/unit tests/invariants`, `python -m uv run ruff check .`, `bash scripts/engine-tests.sh -v`, `python -m uv run --extra app qcw engine build --json`, `QCW_DOCKER_TESTS=1 python -m uv run --extra app pytest tests/docker -v`.
Expected: every suite passes. Write `docs/evidence/plan-2b-test-run.md` in the form of `docs/evidence/plan-1-test-run.md`: the date, the commit, the image IDs, and one row per suite with its command and its pass, skip and time summary.

- [ ] **Step 5: Update the README, the spec, the roadmap and the decisions**

Add to the README's "Development setup", one line each:

```markdown
- Start the background service with `uv run qcw service start`, make it start at login with `uv run qcw service install`, and check it with `uv run qcw service status`.
- Open the workbench window, where jobs above the approval limits are approved, with `uv run qcw open`.
- Agents and scripts start with `uv run qcw guide`, which covers the workflows, `--json`, exit codes, approvals and data handling.
- The checks of autostart, sleep prevention and notifications by hand are in docs/evidence/plan-2b-manual-checks.md.
```

In `docs/spec.md` section 9, add one paragraph stating that the service, the HTTP API and the command line were tested on the development machine, naming `docs/evidence/plan-2b-test-run.md` and `docs/evidence/plan-2b-manual-checks.md`, and stating only what those runs showed.

In the roadmap, end the "Delivers" cell of the Plan 2a row and of the Plan 2b row with "Done on YYYY-MM-DD.", taking each date from `git log -1 --format=%cs` of that plan's close-out commit.

Append to `docs/decisions.md`:

```markdown
## The background service, autostart, sleep prevention and notifications

Decided 2026-11-24 by Claude for the project lead (spec section 3, Scheduling; section 4, component service).

- One process hosts the job manager, a scheduler thread that runs a pass every 5 seconds, and uvicorn serving the HTTP API on 127.0.0.1. Its port is chosen once and kept in `settings.json`, and the service moves to a new port, and records it, when another program holds the kept one. `service.lock` allows one service per data folder. Engine containers run detached from the service, so stopping or restarting it never stops a job, and the next start reconciles every job before showing it as current.
- Start mode, decided 2026-11-24 by the project lead ("where there are caveats but the user can choose, let the user choose, with notes about the caveats of each choice"). `qcw service install` starts the service at login by default, without administrator rights: a `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` value that runs `pythonw.exe` (no console window), a macOS LaunchAgent with `RunAtLoad` and `KeepAlive` on failure, and a Linux systemd user unit with `Restart=on-failure`. `qcw service install --at-boot` starts it at boot without a login, for machines that must resume after an unattended reboot: a Windows scheduled task with a boot trigger that runs as the researcher with the S4U logon type and restarts on failure, a macOS LaunchDaemon with `UserName` set to the researcher, and a Linux systemd system unit with `User=` set to the researcher. Boot mode needs administrator rights, and on Windows and macOS Docker Desktop still starts only at login, so jobs wait, shown as "target unavailable", until someone logs in; with Docker Engine on Linux it works fully. The command's help, its output and the `start_mode` setting state these caveats. Unit tests check the generated registry value, task definition, plists and units; installation and a reboot are checked by hand. Every command that needs the service also starts it when it is not running, which covers a crash in login mode on Windows, where the Run value does not restart the service.
- The service keeps the computer awake while a job runs or waits for anything except approval: `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` from one long-lived thread on Windows, `caffeinate -i -w <service pid>` on macOS, and `systemd-inhibit --what=sleep:idle --mode=block` around a child that exits with the service on Linux. Decided 2026-11-24 by the project lead: each system keeps its normal behaviour, and the difference is documented. Windows and macOS still sleep when the researcher chooses sleep or closes a laptop lid. On Linux, logind also blocks a suspend that the researcher requests from the desktop while the lock is held, and the desktop shows the reason; `systemctl suspend -i` suspends anyway. A missed start time is handled on wake and recorded as a late start.
- Notifications use desktop-notifier, and optional email uses the standard library's SMTP client with STARTTLS or TLS. The SMTP password is kept in the operating system's keyring (`qchem-workbench-smtp`), set from an environment variable by `qcw settings email-password --from-env NAME`, and is never written to the settings file, the logs or the change log. Email content, decided 2026-11-24 by the project lead: by default an email names only the kind of event, the project ID and the job IDs, because email leaves the researcher's machine. The researcher can choose `qcw settings email --include-names`, which adds molecule and job-set names; its help states that some institutions restrict sending unpublished compound names by email. Jobs in a set produce one notice when the set ends.
- Unit tests cover each system's commands and calls with fakes. The real effects (a registry value, a login start, `powercfg /requests`, a notification banner) are checked by hand and recorded in `docs/evidence/plan-2b-manual-checks.md`; the macOS and Linux checks run before the first release.
- Approvals, decided 2026-11-24 by the project lead: approval needs no password. Software running as the researcher can sign in a browser session through `qcw open` or edit the settings file; this stays a documented limit, as spec section 4 states.
- Documented limits: desktop-notifier on macOS needs a signed Python (the python.org installer's is signed; Homebrew's is not); the Linux keyring needs a Secret Service, which headless servers often lack, so email from such a server needs a desktop session; `qcw open` and the token let software running as the researcher sign in a browser session, as spec section 4 already records for agents.
```

- [ ] **Step 6: Commit**

```bash
git add tests docs README.md
git commit -m "Add the command-line, approval, route and credential invariants, test the service end to end with Docker, and record the checks by hand"
```

---

## Self-review notes

**Spec coverage for plan 2b.**

| Spec requirement | Task |
|---|---|
| Background service that hosts jobs and api and runs without the browser (section 4, components) | 8 |
| Start at login (default) or at boot (opt-in, administrator rights), with the caveats stated (the project lead, 2026-11-24) | 3, 10, 12, 15 |
| Starts with the computer (section 3) | 10, 12 (`qcw service install`), 15 (checked by hand) |
| Prevents sleep while jobs are queued or running (section 3) | 9, 8 (ticker), 15 |
| Desktop notifications and optional email when a job or set finishes or fails (section 3) | 11, Plan 2a Task 10 (notices) |
| FastAPI HTTP API with live updates; TypeScript types from its OpenAPI schema (section 4) | 5, 6, 7 (OpenAPI document published for Plan 4) |
| Full command-line coverage, `--json` with published schemas, stable exit codes, no prompts, `--help` with examples, agent guide (section 4, "Use by local agents") | 12, 13, 14, 15 |
| Approval of command-line jobs above the researcher's limits (section 4) | 2, 6, 7, 15 |
| Actor labels and route on every job and edit; methods paragraph states an agent's submission (section 4) | 4, 6, 12, 15 (the methods paragraph already states the actor, Plan 1) |
| Same chemistry checks on the command line (section 4) | 6 (`result_summary`), 13 |
| Data handling notice in the agent guide (section 4) | 14 |
| Invariants: CLI coverage, no terminal input, schemas validate, no authentication prompts, approval limits, route recorded, credentials never written | 15 |
| Carried items: `Provenance.route` for the HTTP API; `schema_version` from the first release | 4, 12 |

**Left to later plans by the roadmap:** the browser interface (Plan 4) replaces the approvals page and uses the OpenAPI document; SSH and Slurm targets, the MFA prompt relay and automation hosts (Plan 3) add executors, target kinds and the "waiting for authentication" state; molecule editing commands (Plan 5); project export (Plan 4); installers and the final agent guide (Plan 7).

**Documented limits introduced here:** a restart signs the browser out; in boot mode on Windows and macOS, jobs wait for Docker Desktop until someone logs in; explicit sleep is honoured on Windows and macOS; desktop notifications on macOS need a signed Python; email needs a keyring backend; software running as the researcher can read the token and sign in a browser session; changing the port takes effect at the next start; an engine-image change applies to jobs that start after it.
