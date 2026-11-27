# Plan 3: Remote executors implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The workbench runs jobs on a remote Linux workstation over SSH and on a Slurm cluster over SSH with Apptainer. It holds one authenticated asyncssh connection per target, relays keyboard-interactive and Duo prompts into the browser, treats a dropped connection as a normal event, reconciles each job from `squeue`, `sacct` and the job folder after reconnecting, polls no more often than every two minutes with backoff, offers Slurm's email notices, and can use an unattended automation host with a restricted key and a command whitelist for jobs that carry no agent label.

**Architecture:** A new `remote` package holds the SSH layer: one asyncio loop thread for the service (`LoopThread`), an `AuthBroker` that turns each login prompt into a pending prompt answered from the browser, a workbench `known_hosts` file, `SshSession` (one asyncssh connection), and `ConnectionHub`, which owns each target's interactive and automation sessions, routes every remote command, and publishes connection state. Pure modules build the remote commands, the batch and launch scripts and the transfer archives, and parse Slurm's output. `SlurmExecutor` and `SshWorkstationExecutor` implement Plan 2a's synchronous executor protocol on top of the hub, so the job manager drives them like the local executor. The service creates the hub and the executors from `targets.json`, and the API gains target creation, connect and disconnect, prompt answers (browser only), automation keys and engine-image provisioning. Every test runs against an in-process asyncssh server with a fake Slurm, fake Apptainer and fake Docker, so no test needs a cluster.

**Tech Stack:** Python 3.12+, asyncssh 2.24 with its `bcrypt` extra (encrypted OpenSSH keys), cryptography, pydantic 2, FastAPI, typer, pytest, ruff, uv; POSIX `sh` for the job scripts, the workstation helper and the command whitelist; Slurm (`sbatch`, `squeue`, `sacct`, `scancel`, `scontrol`), Apptainer and Docker on the remote side.

**Roadmap position:** roadmap plan 3 ([2026-11-23-roadmap.md](2026-11-23-roadmap.md)). It starts after Plans 2a and 2b are merged with their tests passing. Task 16 (the React interface) works in `web/app` from Plan 4a (branch `plan-4a`, to be merged to main) and takes over the remote-target parts of Plan 4b's Tasks 4, 5 and 8 (controller decision, 2026-11-25); every other task needs only Plans 2a and 2b. The containerised Slurm cluster in continuous integration that spec section 7 lists for the integration level is not part of this plan: by the project lead's instruction of 2026-11-25, heavy testing waits, and every flow here runs against the in-process fake cluster. Task 17 records that gap in `docs/decisions.md` so it is not lost.

## Global Constraints

- Everything in the Global Constraints of Plan 2a and Plan 2b applies.
- The workbench holds one authenticated SSH connection per compute target, made with asyncssh, and it never relies on OpenSSH connection multiplexing (spec section 3).
- Login prompts (keyboard-interactive, password, key passphrase, unknown host key) appear only in the browser and as a desktop notification that names the target and never the prompt text. No command-line command prints a prompt, waits for terminal input or accepts an answer (spec section 4, "Authentication stays with the researcher").
- Credentials, prompt answers and private keys are never written to logs, results, bundles, events, `changes.jsonl` or any file except the private key files the researcher asks the workbench to generate, which are created readable by the researcher only (spec section 7).
- A dropped connection is a normal event. It never marks a job as failed; jobs keep running and show their last known state with the time it was last confirmed (spec sections 3 and 7).
- The app polls only the researcher's own jobs, with `squeue -u <user>` and `sacct -j <ids>`, and never more often than every two minutes per target, backing off while nothing changes (spec section 3; Alliance Running jobs page).
- The workbench opens no unattended connection to an interactive login host. It reconnects by itself only to a target whose settings allow it (`auto_reconnect`), and such an attempt never answers a prompt.
- A job whose actor label is set never uses an automation host: not for submission, polling, transfer or cancellation (spec section 3). A job with no actor label is treated as the researcher's own; an agent that does not label itself cannot be detected, which is a documented limit.
- On an automation host the app runs only the commands that `qcw-remote-guard` allows, and the hub checks every command against the same grammar before sending it (spec section 7, invariants).
- Every remote command is a list of words from the character set `A-Z a-z 0-9 _ @ % + = : , . / -`, joined by single spaces, so it reads the same in any login shell and needs no quoting. The only exceptions are the `sh -c` probes and helpers sent over the interactive connection of a host without a guard.
- The engine always runs in its container on the remote side: Apptainer on Slurm targets, Apptainer or Docker on workstations. Apptainer runs with `--net --network none` unless the target's `isolate_network` setting is off, and Docker with `--network none`.
- Remote targets are Linux hosts. The workbench itself runs on Windows, macOS and Linux, and every host test passes on all three.
- The app contains no code specific to one site. Alliance appears only in the setup guide and in sources.
- Chemistry and technical defaults are provisional and record their source. This plan adds technical defaults only; each is marked "provisional" in code and in `docs/decisions.md`.
- Tests are named for one behaviour and its outcome, use visible fixtures with literal expected values, and need no real cluster or network.
- Prose follows the voice rules in `~/.claude/CLAUDE.md`. Commits carry the project lead's identity only, with no co-author trailer and no generated-by footer.

## Sources read for this plan (2026-11-25)

| Source | What this plan relies on |
|---|---|
| asyncssh 2.24.1 source, `asyncssh/client.py`, `server.py`, `connection.py` (installed from PyPI) and [API docs](https://asyncssh.readthedocs.io/en/latest/api.html) | `SSHClient.kbdint_auth_requested` returns `""` to let the server choose; `kbdint_challenge_received(name, instructions, lang, prompts)` may be a coroutine and returns one answer per `(prompt, echo)` pair, or `None` to try another method; `password_auth_requested` may be a coroutine; `validate_host_public_key` is synchronous; `connection_lost(exc)` reports drops; `get_server_host_key(host, port)` fetches a host key before trusting it; `import_known_hosts`, `read_known_hosts`, `match_known_hosts`; `read_private_key(path, passphrase)` raises `KeyEncryptionError` for a wrong or missing passphrase; options `keepalive_interval`, `keepalive_count_max`, `login_timeout`, `preferred_auth`, `agent_path`, `client_keys`, `known_hosts`, `config`; `create_server(server_factory, host, port, server_host_keys=..., process_factory=..., encoding=None)`; server methods `begin_auth`, `public_key_auth_supported`, `validate_public_key`, `kbdint_auth_supported`, `get_kbdint_challenge`, `validate_kbdint_response` (which may return a further challenge); `SSHServerConnection.abort()`. Licence `EPL-2.0 OR GPL-2.0-or-later` (package metadata); requires `cryptography>=48.0.1`. |
| Prototype run on 2026-11-25 on Windows 11, Python 3.13, asyncssh 2.24.1, cryptography 50.0.2 | An in-process asyncssh server and client on 127.0.0.1 completed a password-then-Duo keyboard-interactive login answered by an async callback, a host-key fetch and `known_hosts` check, a binary tar archive sent on stdin, a refused command with exit status 127, and a server-side `abort()` that the client saw as `ConnectionLost`. A server `process_factory` with `encoding=None` must write `bytes`. Task 1 records this in `docs/evidence/2026-11-25-asyncssh-prototype/`. |
| [sbatch](https://slurm.schedmd.com/sbatch.html) (Slurm 26.11) | `--parsable` prints `jobid[;cluster]`; `--begin` accepts `YYYY-MM-DD[THH:MM[:SS]]` and `now+count[units]`, seconds by default; `--mail-type` values `NONE, BEGIN, END, FAIL, REQUEUE, ALL` and `--mail-user`; `#SBATCH` lines are read only before the first executable line; `--output` with `%j`; `--chdir`; `--cpus-per-task`; `--mem`; `--time` formats; `--gres=gpu:N`; `--export` defaults to `ALL`; `SLURM_JOB_ID`; exit code 0 on success. |
| [squeue](https://slurm.schedmd.com/squeue.html) (Slurm 26.11) | `-u`, `-h`, `-o`; `%i`, `%j`, `%T` (extended state), `%r` (reason); with no `-t`, pending, running and completing jobs are listed. |
| [sacct](https://slurm.schedmd.com/sacct.html) (Slurm 26.11) | `-j`, `-X`, `-n`, `-P` (pipe-separated, no trailing delimiter), `-o JobID,JobName,State,ExitCode,Reason`; with `-j` the search starts at the epoch; the state codes BOOT_FAIL, CANCELLED, COMPLETED, DEADLINE, FAILED, NODE_FAIL, OUT_OF_MEMORY, PENDING, PREEMPTED, RUNNING, REQUEUED, RESIZING, REVOKED, SUSPENDED and TIMEOUT; a state may carry a trailing `+`; `ExitCode` is `code:signal`. |
| [apptainer exec/run options](https://apptainer.org/docs/user/latest/cli/apptainer_exec.html) and [networking](https://apptainer.org/docs/user/latest/networking.html) (Apptainer 1.5) | `--nv`, `--containall`, `--cleanenv`, `--bind src:dest`, `--env`; "By default, `none` is the only network configuration that can be used by non-privileged users", with `--net --network none`. |
| Spec section 3, "Alliance rules" (read in a browser by the project on 2026-11-23), and the [Automation page](https://docs.alliancecan.ca/wiki/Automation_in_the_context_of_multifactor_authentication), read again by the controller in a real browser (Playwright) on 2026-11-25 | An accepted automation key carries all three of `restrict`, `from=` and `command=`; `restrict` disables port, agent and X11 forwarding and the PTY, because "these automation nodes are not intended to be used to start long-running or interactive processes". Alliance's wrappers are `/cvmfs/soft.computecanada.ca/custom/bin/computecanada/allowed_commands/transfer_commands.sh` (file transfers such as scp and rsync) and a Slurm wrapper (squeue, scancel, sbatch, scontrol, sq); neither allows tar over exec or sacct. "The automation nodes are designed for predictable workloads. They are not suitable for usage of AI agents." A request should "explain in detail the type of automation you intend to use. Tell us what commands will be executed and what tools or libraries you will be using to manage the automation." Hosts: robot.fir.alliancecan.ca, robot.narval.alliancecan.ca, robot.nibi.alliancecan.ca, robot.rorqual.alliancecan.ca and robot.tamia.ecpia.ca. |

## Decisions this plan makes

Each decision is recorded in `docs/decisions.md` by the task named. The controller settled the open rows on 2026-11-25.

| Decision | Reason | Task |
|---|---|---|
| A job "carries an agent actor label" when its actor label is set at all, and the agent guide and the command line's `--actor` help say that an actor label keeps the job off automation hosts. | The agent guide tells agents to set `QCW_ACTOR`, and a person who sets an actor label loses only the automation host for that job, which keeps Alliance's rule safe by default (controller decision, 2026-11-25). | 2, 14, 17 |
| A Slurm target's `delayed_handover` setting lets the researcher choose: `early` (default) hands a delayed job to Slurm at once with `--begin`, so it starts even while the computer is off or asleep, and it counts against the concurrency limit from handover; `at_start` keeps the job and submits it at its start time, holding no slot early, but the workbench must be running then. | Each choice has a caveat, and the project's rule is that the researcher chooses. Counting an early handover only from its begin time would let more jobs run at once than the limit (spec section 7 invariant), so early handover holds its slot (controller decision, 2026-11-25). | 2, 3, 9, 14, 16 |
| For a target that owns delayed starts, the begin time is the first instant at or after both the job's start time and now at which a run window is open, and the job is handed over as soon as its other conditions hold. | Otherwise a job handed over inside a window with a later start time would begin outside the window (Plan 2a scheduler review). Slurm may still start a job after its window closes if the cluster is busy; run windows gate the earliest start, which is a documented limit. | 2 |
| A Slurm target reports `Capacity(cpus=cpus_per_job × max_concurrent, gpu_devices=())`, so the scheduler's GPU slots do not apply; the job asks Slurm for GPUs with `--gres`. `gpu_devices` is refused in a Slurm target's settings. | The cluster allocates GPUs; the workbench cannot see them. | 2, 3 |
| Remote commands use a fixed vocabulary of single-word arguments with no shell metacharacters. | The same command then works in any login shell, needs no quoting, and can be checked word by word by the guard script. | 4 |
| Files move as tar archives over exec channels (`tar -xf - -C <job folder>`, `tar -cf - -C <job folder> output qcw-state`), not SFTP. | A forced `command=` key replaces subsystem requests, so SFTP cannot be whitelisted command by command; tar works the same on both connections. | 4, 5 |
| Each job's remote folder is `<remote_root>/jobs/<job_id>` and holds `bundle.json`, `job.sh`, `output/` and `qcw-state/`. The job script records the Slurm job ID, start and end times and the runner's exit code in `qcw-state/`, and exits 0 when the runner exits 0 or 2. | Reconciliation can read the folder when `sacct` no longer knows the job, and Slurm reports a calculation that failed cleanly as COMPLETED, as the local executor does. | 5 |
| Polling: one `squeue -u <user>` per target per refresh, then one `sacct -j` for tracked jobs that left the queue, falling back to `scontrol -o show job` when accounting is disabled and to the job folder after that. Refreshes start at least `poll_seconds` (default 120 s, minimum 120 s) apart, double while nothing changes up to `max_poll_seconds` (default 600 s, provisional), and return to the minimum after a change, a submission or a cancel. The last refresh time is saved, so a restart does not poll early. | Spec section 3 and the Alliance Running jobs page. 600 s is the project's own choice: a finished job is noticed within ten minutes. | 9 |
| Delayed starts go to Slurm as `--begin=now+<seconds>`, computed when the job is submitted. | Slurm reads absolute `--begin` times in the cluster's local time zone, which the workbench does not know; a relative time needs none. | 5 |
| Unknown host keys are shown in the browser with their SHA-256 fingerprint and are trusted only when the researcher accepts them; the workbench keeps its own `known_hosts` file and also reads `~/.ssh/known_hosts`. A changed key is refused until the researcher removes the old one in the browser. | Trust on first use needs a person, and a changed key may mean an attack. | 7 |
| Prompts expire after 300 s (provisional). Keepalive is every 30 s with 4 missed replies allowed (provisional), so a dead connection is noticed within about two minutes. | Duo passcodes and pushes take seconds; five minutes allows for finding a phone. | 7 |
| A workstation target runs the engine with Docker or Apptainer, started detached by a small helper script (`qcw-ws.sh`) with `setsid nohup`, and Podman is not supported in version 1. | Podman's GPU access uses CDI device names, which differ from Docker's `--gpus`; supporting it is a separate piece of work. | 10 |
| The automation key is an Ed25519 key that the workbench generates in its data folder, readable only by the researcher, with the `authorized_keys` line `restrict,from="<range>",command="<root>/bin/qcw-remote-guard <root> <user>"`. | Spec section 3 and the Alliance Automation page's three restrictions. | 11 |
| The engine image reaches a cluster as a Docker archive that the workbench uploads and turns into a SIF file with `apptainer build` inside a Slurm job (4 CPUs, 8 GB, 2 h, provisional); on a workstation it is `docker load`ed or built the same way without Slurm. The SIF file is named by the Docker image ID, which is recorded as the image digest, so a result from a cluster names the same image ID as a local result. A SIF file that the researcher supplies is recorded by its SHA-256. | Login nodes are shared, and Alliance asks for heavy work to run in jobs. One image ID across targets keeps provenance comparable. | 12 |
| A Slurm target added through the API is also added to the approval limits' `targets_requiring_approval`. | Spec section 4 names cluster jobs as a reason for approval; adding a target can only tighten the limits. | 13 |
| A remote target with `engine = "stub"` runs a real remote job whose script only sleeps, and the executor writes the stub result locally when it collects the output. | The full remote flow can then be demonstrated against a real host without an engine image (stub engine decision of 2026-11-24). | 5, 9, 10 |

## File structure

```
pyproject.toml                               app extra: asyncssh[bcrypt]; package data: remote/scripts
src/qchem_workbench/
  executors/base.py                          ExecutorDefaults, TargetFailure, NeedsInteractiveLogin, agent_labelled()
  executors/local.py, executors/stub.py      inherit ExecutorDefaults
  executors/slurm.py                         SlurmExecutor
  executors/ssh.py                           SshWorkstationExecutor
  jobs/model.py                              JobFailureReason additions, JobStatus.begin_at
  jobs/statemachine.py                       folds begin_at from the submitted event
  jobs/scheduler.py                          delayed_begin(), Candidate.target_hold, hold "interactive_login"
  jobs/manager.py                            per-job UNKNOWN, confirmed_at, failure detail, stage-out retry, slots
  jobs/targets.py                            kinds ssh and slurm, engine, RemoteConfig, SlurmConfig, MailConfig, AutomationConfig
  remote/__init__.py
  remote/loop.py                             LoopThread
  remote/auth.py                             AuthBroker, AuthPrompt, PromptField, HostKeyInfo, AuthCancelled
  remote/hostkeys.py                         HostKeys
  remote/session.py                          Endpoint, CommandResult, SshSession, SessionClosed, ConnectFailed
  remote/hub.py                              ConnectionHub, LinkSnapshot, RemoteFacts, NotConnected
  remote/commands.py                         command vocabulary, to_command(), allowed_on_automation(), probe
  remote/slurm.py                            SlurmRecord, parse_*(), execution_state(), failure_for()
  remote/jobscript.py                        slurm_script(), workstation_script(), WS_HELPER
  remote/transfer.py                         pack_stage_in(), unpack_stage_out()
  remote/polling.py                          PollGate
  remote/automation.py                       generate_automation_key(), authorized_keys_line(), guard_script()
  remote/images.py                           ImageState, ImageProvisioner
  remote/scripts/qcw-remote-guard            the command= whitelist script (package data)
  remote/scripts/qcw-ws.sh                   the workstation helper (package data)
  service/host.py                            creates the hub and the executors
  service/notify.py                          Notifier.alert() for login prompts (desktop only)
  api/models.py                              target, connection, prompt, key and image models
  api/app.py                                 the new routes and the "target" event
  cli/admin_cmds.py                          qcw targets add|remove|connect|disconnect|automation|image|check
  cli/documents.py                           qcw.target.v1 and qcw.connection.v1 documents
  cli/coverage.py                            CLI_FOR and BROWSER_ONLY additions
  cli/guide.md                               remote targets and the agent rule
docs/guides/alliance-automation-node.md      the Alliance automation-node setup guide
docs/guides/remote-targets.md                setting up SSH and Slurm targets
docs/api/openapi.json                        regenerated
docs/evidence/2026-11-25-asyncssh-prototype/ proto.py and its output
web/app/src/api/{types,port,http}.ts, api/mock/mockApi.ts    (Task 16) the remote operations, events and the mock's hpc target
web/app/src/live/{connection.ts,LiveProvider.tsx,LoginPrompts.tsx}, ui/LoginPrompt.tsx, screens/RemoteTargets.tsx  (Task 16)
tests/
  remote_fakes.py                            FakeCluster: an asyncssh server with fake Slurm, Apptainer and Docker
  conftest.py                                cluster, hub and remote-target fixtures
  unit/test_targets_remote.py  test_scheduler_delayed.py  test_manager_remote.py
  unit/test_remote_commands.py  test_slurm_parsing.py  test_jobscript.py  test_transfer.py
  unit/test_auth_broker.py  test_hostkeys.py  test_remote_session.py  test_hub.py  test_polling.py
  unit/test_slurm_executor.py  test_ssh_executor.py  test_automation.py  test_guard_script.py
  unit/test_remote_images.py  test_api_remote.py  test_cli_remote.py
  invariants/test_invariants.py              the remote guarantees
```

---

### Task 1: asyncssh, its licence and the prototype evidence

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `docs/decisions.md`
- Create: `docs/evidence/2026-11-25-asyncssh-prototype/proto.py`, `docs/evidence/2026-11-25-asyncssh-prototype/README.md`

**Interfaces:**
- Produces: `asyncssh[bcrypt]>=2.24,<3` in the `app` extra, importable on Windows, macOS and Linux.

- [ ] **Step 1: Read the licences from the repositories**

Open `https://github.com/ronf/asyncssh/blob/develop/LICENSE` and confirm it offers EPL-2.0 with GPL-2.0-or-later as a secondary licence. Open `https://github.com/pyca/cryptography/blob/main/LICENSE` (Apache-2.0 or BSD-3-Clause), `https://github.com/pyca/bcrypt/blob/main/LICENSE` (Apache-2.0), `https://github.com/python-cffi/cffi/blob/main/LICENSE` (MIT) and `https://github.com/eliben/pycparser/blob/main/LICENSE` (BSD-3-Clause). If any differs from the value in parentheses, stop and report it.

- [ ] **Step 2: Add the dependency**

In `pyproject.toml`, add `"asyncssh[bcrypt]>=2.24,<3"` to the `app` list under `[project.optional-dependencies]`, then run:

Run: `python -m uv lock` and `python -m uv sync --extra app`
Expected: the lock resolves; `python -m uv run --extra app python -c "import asyncssh, bcrypt; print(asyncssh.__version__)"` prints `2.24.1` or a later 2.x.

- [ ] **Step 3: Record the licences in `docs/decisions.md`**

In the "Dependency licences" table, replace the asyncssh row's "Obligations and notes" cell with:

```markdown
Compatible as an unmodified dependency of an Apache-2.0 project: EPL-2.0 does not reach separate modules that import it. Redistributing it in an image requires keeping its licence file; modified files would stay EPL-2.0. Installed with the `bcrypt` extra so that encrypted OpenSSH private keys can be read (Plan 3, Task 1; licence re-read from the repository on 2026-11-25).
```

Append to the "Installed packages" table one row for each package that `uv.lock` now installs and that neither table lists, in this form (versions from `uv.lock`):

```markdown
| asyncssh (2.24.1) | host | EPL-2.0 OR GPL-2.0-or-later | [LICENSE](https://github.com/ronf/asyncssh/blob/develop/LICENSE), read 2026-11-25 | The SSH layer of the remote executors (see "Executor layer built on asyncssh"). |
| cryptography (50.0.2) | host | Apache-2.0 OR BSD-3-Clause | [LICENSE](https://github.com/pyca/cryptography/blob/main/LICENSE), read 2026-11-25 | Required by asyncssh. Its wheels bundle OpenSSL (Apache-2.0). |
| bcrypt (5.0.0) | host | Apache-2.0 | [LICENSE](https://github.com/pyca/bcrypt/blob/main/LICENSE), read 2026-11-25 | asyncssh's `bcrypt` extra, for encrypted OpenSSH keys. |
| cffi (2.0.0) | host | MIT | [LICENSE](https://github.com/python-cffi/cffi/blob/main/LICENSE), read 2026-11-25 | Required by cryptography. |
| pycparser (2.23) | host | BSD-3-Clause | [LICENSE](https://github.com/eliben/pycparser/blob/main/LICENSE), read 2026-11-25 | Required by cffi. |
```

Leave out any row whose package Plan 2b already recorded (keyring pulls in cryptography on Linux).

- [ ] **Step 4: Save the prototype as evidence**

Create `docs/evidence/2026-11-25-asyncssh-prototype/proto.py` with this content:

```python
"""Prototype of the remote executors' SSH layer, run on 2026-11-25 (Plan 3, Task 1).

An in-process asyncssh server asks for a password and then a Duo-style passcode through
keyboard-interactive authentication; the client answers from an async callback, as the
workbench answers from the browser. The client fetches and trusts the host key, sends a tar
archive on stdin, runs a command the server refuses, and sees the server abort the connection.
"""

import asyncio
import io
import shlex
import sys
import tarfile

import asyncssh

HOST_KEY = asyncssh.generate_private_key("ssh-ed25519")
conns = []


class Server(asyncssh.SSHServer):
    def connection_made(self, conn):
        conns.append(conn)

    def begin_auth(self, username):
        return True

    def kbdint_auth_supported(self):
        return True

    def get_kbdint_challenge(self, username, lang, submethods):
        return ("", "", "", [("Password: ", False)])

    def validate_kbdint_response(self, username, responses):
        if responses == ["pw"]:
            return ("Duo two-factor login", "", "", [("Passcode or option (1-1): ", True)])
        return responses == ["1"]


async def handle(process):
    argv = shlex.split(process.command)
    if argv[:2] == ["tar", "-xf"]:
        data = await process.stdin.read()
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            names = archive.getnames()
        process.stdout.write((" ".join(names) + "\n").encode())
        process.exit(0)
    else:
        process.stderr.write(f"{argv[0]}: command not found\n".encode())
        process.exit(127)


class Client(asyncssh.SSHClient):
    def __init__(self):
        self.seen = []
        self.lost = asyncio.get_running_loop().create_future()

    def kbdint_auth_requested(self):
        return ""

    async def kbdint_challenge_received(self, name, instructions, lang, prompts):
        self.seen.append((name, [p for p, _ in prompts]))
        if not prompts:
            return []
        await asyncio.sleep(0.01)  # stands in for waiting on the browser
        answers = {"Password: ": "pw", "Passcode or option (1-1): ": "1"}
        return [answers[p] for p, _ in prompts]

    def connection_lost(self, exc):
        if not self.lost.done():
            self.lost.set_result(repr(exc))


async def main():
    server = await asyncssh.create_server(Server, "127.0.0.1", 0, server_host_keys=[HOST_KEY],
                                          process_factory=handle, encoding=None)
    port = server.sockets[0].getsockname()[1]
    key = await asyncssh.get_server_host_key("127.0.0.1", port)
    print("fingerprint", key.get_fingerprint())
    known = asyncssh.import_known_hosts(f"[127.0.0.1]:{port} "
                                        + key.export_public_key().decode())
    client = None

    def factory():
        nonlocal client
        client = Client()
        return client

    conn, _ = await asyncssh.create_connection(
        factory, "127.0.0.1", port, username="clg_x", known_hosts=known, client_keys=None,
        preferred_auth="keyboard-interactive", keepalive_interval=1, config=None,
        agent_path=None)
    print("prompts", client.seen)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        info = tarfile.TarInfo("bundle/job.json")
        info.size = 2
        archive.addfile(info, io.BytesIO(b"{}"))
    r = await conn.run("tar -xf - -C /x", input=buf.getvalue(), encoding=None)
    print("tar", r.exit_status, r.stdout)
    r = await conn.run("sbatch x", encoding="utf-8")
    print("sbatch", r.exit_status, r.stderr.strip())
    conns[-1].abort()
    print("lost", await asyncio.wait_for(client.lost, 5))
    server.close()
    await server.wait_closed()


asyncio.run(main())
print(sys.platform)
```

Run it: `python -m uv run --extra app python docs/evidence/2026-11-25-asyncssh-prototype/proto.py`
Expected output (the fingerprint differs on each run):

```
fingerprint SHA256:...
prompts [('', ['Password: ']), ('Duo two-factor login', ['Passcode or option (1-1): '])]
tar 0 b'bundle/job.json\n'
sbatch 127 sbatch: command not found
lost ConnectionLost('Connection lost')
win32
```

Create `docs/evidence/2026-11-25-asyncssh-prototype/README.md` with one paragraph that states the date, the platform, the Python, asyncssh and cryptography versions, the command, and the output above copied from the run.

- [ ] **Step 5: Run the existing suites**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q` and `python -m uv run ruff check .`
Expected: all pass, ruff reports no problems.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock docs/decisions.md docs/evidence/2026-11-25-asyncssh-prototype
git commit -m "Add asyncssh with its bcrypt extra, record the licences of it and its dependencies, and keep the prototype of the SSH layer as evidence"
```

---

### Task 2: The executor protocol, scheduler and job manager for remote targets

This task changes Plan 2a's code so that a remote executor can report a job-scoped unknown state, the time the target last confirmed a state, and the scheduler's reason for a failure; so that a dropped connection while output is being copied never settles a job; so that agent-labelled jobs wait for an interactive login; and so that delayed starts handed to Slurm respect run windows.

**Files:**
- Modify: `src/qchem_workbench/executors/base.py`, `src/qchem_workbench/executors/local.py`, `src/qchem_workbench/executors/stub.py`, `src/qchem_workbench/jobs/model.py`, `src/qchem_workbench/jobs/statemachine.py`, `src/qchem_workbench/jobs/scheduler.py`, `src/qchem_workbench/jobs/manager.py`, `src/qchem_workbench/api/models.py`, `src/qchem_workbench/api/app.py` (`job_out`), `docs/api/openapi.json` (regenerated), `tests/conftest.py`, `docs/decisions.md`
- Create: `tests/unit/test_scheduler_delayed.py`, `tests/unit/test_manager_remote.py`

**Interfaces:**
- Consumes: Plan 2a `Executor`, `JobManager`, `plan()`, `Candidate`, `TargetView`, `JobStatus`, `JobView`; Plan 2b `JobOut`, `job_out()`.
- Produces:
  - `executors.base`: `TargetFailure(reason: str, message: str)`; `NeedsInteractiveLogin(EngineUnavailable)`; `agent_labelled(actor: str | None) -> bool`; `ExecutorDefaults` with `max_poll_seconds` (property returning `min_poll_seconds`), `last_error_scope = "target"`, `confirmed_at(submission) -> datetime | None` (None), `failure(submission) -> TargetFailure | None` (None), `start_hold(actor) -> str | None` (None). The `Executor` protocol gains those five members.
  - `jobs.model`: `JobFailureReason` gains `scheduler_time_limit`, `scheduler_out_of_memory`, `scheduler_node_failure`, `scheduler_preempted`, `scheduler_deadline`, `scheduler_failed`, `remote_record_missing`, `remote_process_vanished`; `JobStatus.begin_at: datetime | None`.
  - `jobs.scheduler`: `HoldCode` gains `interactive_login`; `Candidate.target_hold: str | None = None`; `delayed_begin(not_before, windows, now, tz=None) -> datetime | None`.
  - `jobs.manager`: `JobView.unconfirmed_reason: str | None = None`; the `submitted` state event carries `begin_at`.
  - `api.models`: `JobOut.unconfirmed_reason: str | None`, `JobOut.begin_at: datetime | None`; `HoldCode` and `JobFailureReason` mirror the additions.

- [ ] **Step 1: Write the failing scheduler tests** `tests/unit/test_scheduler_delayed.py`

```python
from datetime import datetime, timedelta, timezone

from qchem_workbench.jobs.scheduler import Candidate, Hold, TargetView, delayed_begin, plan
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.jobs.windows import parse_window

MST = timezone(timedelta(hours=-7))
# 2026-11-24 is a Tuesday.
TUE_20 = datetime(2026, 11, 24, 20, 0, tzinfo=MST)
WED_10 = datetime(2026, 11, 25, 10, 0, tzinfo=MST)
WED_20 = datetime(2026, 11, 25, 20, 0, tzinfo=MST)
NIGHT = (parse_window("daily 20:00-07:00"),)


def _slurm_view(**config):
    return TargetView(config=TargetConfig(name="local", run_windows=("daily 20:00-07:00",),
                                          **config), owns_delayed_start=True)


def _job(job_id="j1", **fields):
    return Candidate(job_id=job_id, target="local", priority=0, position=1.0,
                     created_at=TUE_20 - timedelta(hours=1), **fields)


def test_a_start_time_outside_the_window_begins_at_the_next_window_opening():
    assert delayed_begin(WED_10, NIGHT, TUE_20, MST) == WED_20


def test_a_start_time_inside_the_window_begins_at_the_start_time():
    two_am = datetime(2026, 11, 25, 2, 0, tzinfo=MST)
    assert delayed_begin(two_am, NIGHT, TUE_20, MST) == two_am


def test_no_start_time_and_an_open_window_begins_now():
    assert delayed_begin(None, NIGHT, TUE_20, MST) is None


def test_no_start_time_and_a_closed_window_begins_at_the_next_opening():
    noon = datetime(2026, 11, 24, 12, 0, tzinfo=MST)
    assert delayed_begin(None, NIGHT, noon, MST) == TUE_20


def test_no_run_windows_and_a_future_start_time_begins_at_the_start_time():
    assert delayed_begin(WED_10, (), TUE_20, MST) == WED_10


def test_a_job_for_a_target_that_owns_delayed_starts_is_handed_over_with_the_window_begin():
    result = plan(TUE_20, [_job(not_before=WED_10)], {"local": _slurm_view()}, {}, tz=MST)
    assert [(s.job_id, s.begin_at) for s in result.starts] == [("j1", WED_20)]
    assert result.holds == {}


def test_a_closed_window_does_not_hold_a_job_for_a_target_that_owns_delayed_starts():
    noon = datetime(2026, 11, 24, 12, 0, tzinfo=MST)
    result = plan(noon, [_job()], {"local": _slurm_view()}, {}, tz=MST)
    assert [(s.job_id, s.begin_at) for s in result.starts] == [("j1", TUE_20)]


def test_a_job_that_needs_an_interactive_login_is_held_and_a_later_job_still_starts():
    jobs = [_job("agent", target_hold="job j1 carries the actor label claude-code"),
            _job("own")]
    result = plan(TUE_20, jobs, {"local": _slurm_view(max_concurrent=2)}, {}, tz=MST)
    assert [s.job_id for s in result.starts] == ["own"]
    assert result.holds["agent"] == (
        Hold("interactive_login", "job j1 carries the actor label claude-code"),)
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_scheduler_delayed.py -v`
Expected: FAIL with `ImportError: cannot import name 'delayed_begin'`.

- [ ] **Step 3: Change `src/qchem_workbench/jobs/scheduler.py`**

Replace the `HoldCode` definition with:

```python
HoldCode = Literal["awaiting_approval", "dependency", "start_time", "run_window",
                   "target_unavailable", "disk_low", "target_full", "gpu_busy",
                   "interactive_login"]
```

Add the field `target_hold: str | None = None` as the last field of `Candidate`, with the comment `# Why the target cannot take this job now (Executor.start_hold), for example an agent job while only the automation host is connected.`

Add this function after `format_local`:

```python
def delayed_begin(not_before: datetime | None, windows: Sequence[RunWindow], now: datetime,
                  tz: tzinfo | None = None) -> datetime | None:
    """The begin time to give a target that owns delayed starts: the first instant at or after
    both now and not_before at which a run window is open. None means the job may begin now.
    Slurm can still start a job later than this when the cluster is busy, so run windows gate
    the earliest start only (docs/decisions.md, "Delayed starts on Slurm")."""
    moment = max(now, not_before) if not_before is not None else now
    if not window_open(windows, moment, tz):
        moment = next_opening(windows, moment, tz) or moment
    return moment if moment > now else None
```

and add `RunWindow` to the import from `.windows`.

In `_own_holds`, replace the block from `begin_at = None` to the end of the run-window check with:

```python
    begin_at = None
    if view.owns_delayed_start:
        begin_at = delayed_begin(c.not_before, config.windows(), now, tz)
    else:
        if c.not_before is not None and now < c.not_before:
            holds.append(Hold("start_time",
                              f"scheduled to start at {format_local(c.not_before, tz)}"))
        if not is_open:
            opening = next_opening(config.windows(), now, tz)
            when = f"; the next window opens at {format_local(opening, tz)}" if opening else ""
            holds.append(Hold("run_window", f"outside the run windows of target {config.name} "
                                            f"({', '.join(config.run_windows)}){when}"))
    if c.target_hold:
        holds.append(Hold("interactive_login", c.target_hold))
```

- [ ] **Step 4: Run the scheduler tests**

Run: `python -m uv run --extra app pytest tests/unit/test_scheduler_delayed.py tests/unit/test_scheduler.py -v`
Expected: all pass. Plan 2a's test of `owns_delayed_start` still passes, because a target without run windows gives the start time as `begin_at`.

- [ ] **Step 5: Change `src/qchem_workbench/executors/base.py`**

Add `from typing import Literal` to the imports and append:

```python
@dataclass(frozen=True)
class TargetFailure:
    """Why the target says a job stopped without a result, for example a Slurm time limit.
    reason is a JobFailureReason (jobs/model.py)."""

    reason: str
    message: str


class NeedsInteractiveLogin(EngineUnavailable):
    """This job may use only the researcher's interactive login, which is closed."""


def agent_labelled(actor: str | None) -> bool:
    """A job carries an agent actor label when its actor label is set (docs/decisions.md,
    "Agent-labelled jobs and automation hosts"). The agent guide tells agents to set QCW_ACTOR;
    an agent that does not label itself cannot be detected, which is a documented limit."""
    return actor is not None


class ExecutorDefaults:
    """Defaults for executors whose target answers for every job at once (local, stub)."""

    last_error_scope: Literal["target", "job"] = "target"

    @property
    def max_poll_seconds(self) -> float:
        return self.min_poll_seconds  # type: ignore[attr-defined]

    def confirmed_at(self, submission: Submission) -> datetime | None:
        return None  # the manager uses the time of the status call

    def failure(self, submission: Submission) -> TargetFailure | None:
        return None

    def start_hold(self, actor: str | None) -> str | None:
        return None
```

In the `Executor` protocol add, after `last_error: str | None`:

```python
    # Longest gap between two confirmations while the target backs off; the manager allows
    # three of these before it shows a job's state as not current.
    max_poll_seconds: float
    # "job" when UNKNOWN concerns only the job asked about (an agent job while only the
    # automation host is connected); "target" when the target itself could not be asked.
    last_error_scope: Literal["target", "job"]

    def confirmed_at(self, submission: Submission) -> datetime | None: ...
    def failure(self, submission: Submission) -> TargetFailure | None: ...
    def start_hold(self, actor: str | None) -> str | None: ...
```

Make `LocalDockerExecutor` (`executors/local.py`) and `StubExecutor` (`executors/stub.py`) inherit from `ExecutorDefaults`: change `class LocalDockerExecutor:` to `class LocalDockerExecutor(ExecutorDefaults):` and `class StubExecutor:` to `class StubExecutor(ExecutorDefaults):`, and import `ExecutorDefaults` from `.base`. In `tests/conftest.py`, make `FakeExecutor` inherit from `ExecutorDefaults` too, and add to it:

```python
        self.confirmed: dict[str, Any] = {}  # job_id -> datetime the target last confirmed
        self.failures: dict[str, Any] = {}  # job_id -> TargetFailure
        self.holds: dict[str | None, str] = {}  # actor -> start hold message
        self.job_unknown: set[str] = set()  # job IDs whose status is UNKNOWN for the job only
        self.stage_out_unavailable = False
```

at the end of `__init__`, and replace its `status`, `stage_out` methods and add the three overrides:

```python
    def status(self, submission) -> ExecutionState:
        if not self.reachable:
            self.last_error = "docker inspect failed: Cannot connect to the Docker daemon"
            self.last_error_scope = "target"
            return ExecutionState.UNKNOWN
        if submission.job_id in self.job_unknown:
            self.last_error = "this job may use only the interactive login, which is closed"
            self.last_error_scope = "job"
            return ExecutionState.UNKNOWN
        self.last_error, self.last_error_scope = None, "target"
        return self.containers.get(submission.handle, ExecutionState.GONE)

    def stage_out(self, submission, bundle_dir) -> None:
        if self.stage_out_unavailable:
            raise EngineUnavailable("the connection dropped while the output was copied")
        self.containers.pop(submission.handle, None)

    def confirmed_at(self, submission):
        return self.confirmed.get(submission.job_id)

    def failure(self, submission):
        return self.failures.get(submission.job_id)

    def start_hold(self, actor):
        return self.holds.get(actor)
```

- [ ] **Step 6: Change `src/qchem_workbench/jobs/model.py` and `jobs/statemachine.py`**

Replace the `JobFailureReason` definition in `jobs/model.py` with:

```python
JobFailureReason = Literal[
    "submission_failed", "engine_crashed", "container_vanished", "result_unreadable",
    "dependency_failed", "disk_full",
    # Plan 3: remote targets. The scheduler's reasons are read from sacct or scontrol.
    "scheduler_time_limit", "scheduler_out_of_memory", "scheduler_node_failure",
    "scheduler_preempted", "scheduler_deadline", "scheduler_failed",
    "remote_record_missing", "remote_process_vanished"]
```

Add the field `begin_at: datetime | None = None` to `JobStatus`, after `gpu_device`, with the comment `# The begin time a target that owns delayed starts received (sbatch --begin).` In `jobs/statemachine.py`, in `apply_event`, where a `state` event whose new state is `submitted` copies `handle`, `cpus` and `gpu_device` from the event data into the status, also copy `begin_at`:

```python
            begin = data.get("begin_at")
            updates["begin_at"] = datetime.fromisoformat(begin) if begin else None
```

using the same `updates` mapping (or keyword arguments) that the function already passes for `handle`; import `datetime` from `datetime` if the module does not yet.

- [ ] **Step 7: Write the failing manager tests** `tests/unit/test_manager_remote.py`

```python
from datetime import timedelta

from qchem_workbench.executors.base import ExecutionState, TargetFailure
from qchem_workbench.jobs.model import JobState


def _running(env, manager, **request):
    view = manager.submit(env.request(**request))[0]
    env.tick(manager)
    return view.spec.job_id


def test_a_job_scoped_unknown_leaves_the_target_available_and_names_the_reason(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager, actor="claude-code")
    manager_env.executor.job_unknown.add(job_id)
    manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert view.status.state == JobState.SUBMITTED
    assert view.confirmed_current is False
    assert view.unconfirmed_reason == ("this job may use only the interactive login, which is "
                                       "closed")
    assert manager.unavailable_targets() == {}


def test_the_confirmation_time_comes_from_the_target_when_it_reports_one(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    checked = manager_env.clock.now - timedelta(seconds=90)
    manager_env.executor.confirmed[job_id] = checked
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).last_confirmed_at == checked


def test_a_scheduler_kill_fails_the_job_with_the_reason_the_target_gives(manager_env):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    manager_env.executor.failures[job_id] = TargetFailure(
        "scheduler_time_limit", "Slurm stopped job 4242 at its time limit of 24:00:00.")
    manager_env.executor.finish(job_id, None, ExecutionState.FAILED)
    manager_env.tick(manager, seconds=10)
    failure = manager.view(job_id).status.failure
    assert (failure.reason, failure.message) == (
        "scheduler_time_limit", "Slurm stopped job 4242 at its time limit of 24:00:00.")


def test_a_connection_drop_while_copying_the_output_leaves_the_job_unsettled(manager_env,
                                                                            completed_result):
    manager = manager_env.manager()
    job_id = _running(manager_env, manager)
    manager_env.executor.finish(job_id, None, ExecutionState.COMPLETED)
    manager_env.executor.stage_out_unavailable = True
    manager_env.tick(manager, seconds=10)
    view = manager.view(job_id)
    assert view.status.state != JobState.FAILED and not view.status.terminal
    manager_env.executor.stage_out_unavailable = False
    manager_env.executor.finish(job_id, completed_result, ExecutionState.COMPLETED)
    manager_env.tick(manager, seconds=10)
    assert manager.view(job_id).status.state == JobState.FINISHED


def test_a_target_start_hold_keeps_the_job_queued_with_an_interactive_login_hold(manager_env):
    manager = manager_env.manager()
    manager_env.executor.holds["claude-code"] = "reconnect to start jobs from claude-code"
    view = manager.submit(manager_env.request(actor="claude-code"))[0]
    manager_env.tick(manager)
    after = manager.view(view.spec.job_id)
    assert after.status.state == JobState.QUEUED
    assert [(h.code, h.message) for h in after.holds] == [
        ("interactive_login", "reconnect to start jobs from claude-code")]
    assert manager_env.executor.submitted == []


def test_a_delayed_start_is_recorded_with_the_begin_time_the_target_received(manager_env):
    manager_env.executor.owns_delayed_start = True
    manager = manager_env.manager()
    begin = manager_env.clock.now + timedelta(hours=3)
    view = manager.submit(manager_env.request(not_before=begin))[0]
    manager_env.tick(manager)
    status = manager.view(view.spec.job_id).status
    assert (status.state, status.begin_at) == (JobState.SUBMITTED, begin)
```

`completed_result` is Plan 2a's fixture in `tests/conftest.py`.

- [ ] **Step 8: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_manager_remote.py -v`
Expected: FAIL, first with `AttributeError: 'JobView' object has no attribute 'unconfirmed_reason'`.

- [ ] **Step 9: Change `src/qchem_workbench/jobs/manager.py`**

1. Add `NeedsInteractiveLogin` and `TargetFailure` to the import from `..executors.base`.
2. Add the field `unconfirmed_reason: str | None = None` as the last field of `JobView`, with the comment `# Why the state is not current: the target's or this job's last error.`
3. In `__init__`, after `self._unavailable`, add `self._job_unknown: dict[str, str] = {}`.
4. Replace `_poll_seconds` with:

```python
    def _poll_seconds(self, target: str) -> float:
        executor = self.executors.get(target)
        return max(self.tick_seconds, executor.min_poll_seconds if executor else 0.0)

    def _max_poll_seconds(self, target: str) -> float:
        executor = self.executors.get(target)
        return max(self.tick_seconds, executor.max_poll_seconds if executor else 0.0)
```

5. In `_view`, replace the last four lines (from `last = ...` to the `return`) with:

```python
        last = self._confirmed.get(spec.job_id)
        window = timedelta(seconds=3 * self._max_poll_seconds(spec.target))
        reason = self._job_unknown.get(spec.job_id) or self._unavailable.get(spec.target)
        current = (self.reconciled and last is not None and reason is None
                   and now - last <= window)
        return JobView(spec, status, holds, current, last or status.updated_at,
                       None if current else reason)
```

6. In `_poll`, replace the loop `for spec, status, executor in due:` and its body with:

```python
        for spec, status, executor in due:
            submission = Submission(job_id=spec.job_id, handle=status.handle)
            try:
                state, detail = executor.status(submission), executor.last_error
                scope = executor.last_error_scope
            except EngineUnavailable as exc:
                state, detail, scope = ExecutionState.UNKNOWN, str(exc), "target"
            if state == ExecutionState.UNKNOWN:
                # The target, or this job's route to it, cannot be asked. The job keeps its
                # last known state; a dropped connection never fails a job.
                with self._lock:
                    if scope == "job":
                        self._job_unknown[spec.job_id] = (
                            detail or f"job {spec.job_id} cannot be checked now")
                    else:
                        self._unavailable[spec.target] = (
                            detail or f"target {spec.target} cannot be reached")
                continue
            with self._lock:
                self._unavailable.pop(spec.target, None)
                self._job_unknown.pop(spec.job_id, None)
                self._confirmed[spec.job_id] = executor.confirmed_at(submission) or self._clock()
            if state == ExecutionState.QUEUED:
                continue
            if state == ExecutionState.RUNNING:
                with self._lock:
                    self._record_forward(spec.job_id, JobState.RUNNING)
                continue
            if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
                try:
                    executor.stage_out(submission, self.storage.bundle_dir(spec.job_id))
                except EngineUnavailable as exc:
                    # The output could not be copied because the target went away. The job is
                    # settled on a later pass, once the output is here.
                    with self._lock:
                        self._unavailable[spec.target] = str(exc)
                    continue
                except Exception:
                    log.exception("the output of job %s could not be collected", spec.job_id)
            with self._lock:
                self._settle(spec, state, executor.failure(submission))
```

7. Change `_settle`'s signature to `def _settle(self, spec: JobSpec, state: ExecutionState, failure: TargetFailure | None = None) -> None:` and, in its no-result branch, put this first:

```python
        if failure is not None:
            self._fail(spec.job_id, failure.reason, failure.message)
            return
```

before `if state == ExecutionState.GONE:`.

8. In `_start_eligible`, add `target_hold=self._start_hold(s)` to the `Candidate(...)` call, and add this method next to `_cpus`:

```python
    def _start_hold(self, spec: JobSpec) -> str | None:
        executor = self.executors.get(spec.target)
        return executor.start_hold(spec.actor) if executor is not None else None
```

9. In `_start`, catch `NeedsInteractiveLogin` before `EngineUnavailable` in both `try` blocks:

```python
        except NeedsInteractiveLogin as exc:
            with self._lock:
                self._holds[spec.job_id] = (Hold("interactive_login", str(exc)),)
            return
```

10. In `_start`, add `"begin_at": start.begin_at.isoformat() if start.begin_at else None` to the data of the `submitted` state event.

11. In `_target_views`, leave the count of running jobs as it is and add this comment above the `active = ...` line: `# A job handed to a target that owns delayed starts counts from handover, because the target starts it at its begin time whether or not the workbench is running (docs/decisions.md, "Delayed starts on Slurm").`

- [ ] **Step 10: Change the API models and `job_out`**

In `src/qchem_workbench/api/models.py`, if `HoldCode` and `JobFailureReason` are still stand-ins, replace them with the definitions above; if Plan 2b Task 6 replaced them with imports, nothing changes here. Add to `JobOut`, after `last_confirmed_at`:

```python
    # Why the state shown is not current (a target or this job's route to it cannot be asked).
    unconfirmed_reason: str | None
    # The begin time a target that owns delayed starts received (Slurm's --begin).
    begin_at: datetime | None
```

In `job_out()` in `api/app.py` (or wherever Plan 2b defines it), pass `unconfirmed_reason=view.unconfirmed_reason` and `begin_at=view.status.begin_at`.

Run: `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`

- [ ] **Step 11: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass, including the 6 tests in `test_manager_remote.py` and Plan 2b's contract test against the regenerated `openapi.json`.

- [ ] **Step 12: Record the decisions in `docs/decisions.md`**

Append:

```markdown
## Delayed starts on Slurm

Decided 2026-11-25 by Claude for the project lead, from the Plan 2a scheduler review.

- For a target that owns delayed starts, the scheduler hands a job over as soon as its other conditions hold, with a begin time that is the first instant at or after both now and the job's start time at which one of the target's run windows is open (`delayed_begin` in `jobs/scheduler.py`). With the window `daily 20:00-07:00` and a start time of 10:00 tomorrow, the job begins at 20:00 tomorrow. Slurm may start a job later than its begin time when the cluster is busy, possibly after the window has closed, so on Slurm run windows gate the earliest start; this is a documented limit.
- The researcher chooses how a delayed job reaches Slurm with the target's `delayed_handover` setting (Task 3), because each choice has a caveat. With `early` (the default) the job is handed over at once and counts against the target's concurrency limit from handover until it ends, because Slurm starts it at its begin time whether or not the workbench is running; counting it only from its begin time would let more jobs run at once than the limit. With `at_start` the target does not own delayed starts: the workbench keeps the job, holds no slot for it, and submits it at its start time inside a run window, as for the local target, so the workbench must be running then.
- A Slurm target reports no GPU devices to the scheduler, so the scheduler's GPU slots do not apply. The job asks Slurm for GPUs with `--gres`.

## Remote executors report job-scoped unknowns, confirmation times and the scheduler's failure reasons

Decided 2026-11-25 by Claude for the project lead (spec sections 3 and 4).

- An executor can report `UNKNOWN` for one job only (`last_error_scope = "job"`), for example an agent-labelled job while only the automation host is connected. The target stays available, and that job's view states the reason in `unconfirmed_reason`.
- An executor that answers from a cached poll reports when the target last confirmed each state (`confirmed_at`), and the view's freshness window is three times the longest polling interval (`max_poll_seconds`).
- When a job stops without a result, the executor's `failure()` gives the reason, for example `scheduler_time_limit` read from `sacct`, and the manager fails the job with it.
- When copying the output raises `EngineUnavailable` (the connection dropped), the job is not settled; a later pass copies the output and settles it. A dropped connection never fails a job.
- An executor's `start_hold(actor)` keeps a job queued with the hold `interactive_login`, which is how an agent-labelled job waits for the researcher's login.

## Agent-labelled jobs and automation hosts

Decided 2026-11-25 by Claude for the project lead (spec section 3). A job carries an agent actor label when its actor label is set at all (`agent_labelled` in `executors/base.py`). The agent guide tells agents to set `QCW_ACTOR`. A person who sets an actor label on their own job loses only the automation host for that job. An agent that does not label itself cannot be detected; spec section 3 records that limit.
```

- [ ] **Step 13: Commit**

```bash
git add src/qchem_workbench/executors src/qchem_workbench/jobs src/qchem_workbench/api docs/api/openapi.json tests/conftest.py tests/unit/test_scheduler_delayed.py tests/unit/test_manager_remote.py docs/decisions.md
git commit -m "Let remote executors report job-scoped unknowns, confirmation times and scheduler failure reasons, never settle a job whose output copy was cut off, hold agent jobs for an interactive login, and begin delayed Slurm starts inside run windows"
```

---
### Task 3: Target settings for SSH and Slurm targets

**Files:**
- Modify: `src/qchem_workbench/jobs/targets.py`, `docs/decisions.md`
- Create: `tests/unit/test_targets_remote.py`

**Interfaces:**
- Consumes: Plan 2a `TargetConfig`, `load_targets`, `save_targets`.
- Produces:
  - `MailType = Literal["BEGIN", "END", "FAIL", "REQUEUE", "ALL"]`; `MailConfig(user: str, types: tuple[MailType, ...] = ("END", "FAIL"))`.
  - `SlurmConfig(partition=None, account=None, time_limit="24:00:00", mem_per_job=None, gpus_per_job=0, gpu_type=None, mail=None, extra_directives=(), delayed_handover="early")`; `DelayedHandover = Literal["early", "at_start"]`; `DELAYED_HANDOVER_CAVEATS: dict[str, str]`.
  - `AutomationConfig(host, port=22, username=None, identity_file, source_addresses, address_family="any")`.
  - `RemoteConfig(host, port=22, username, identity_file=None, use_agent=True, use_ssh_config=True, remote_root, runtime="apptainer", image=None, modules=(), isolate_network=True, auto_reconnect=False, poll_seconds=120.0, max_poll_seconds=600.0, command_timeout_seconds=60.0, slurm=None, automation=None)`.
  - `TargetKind = Literal["local-docker", "stub", "ssh", "slurm"]` (Plan 2b's two kinds and the remote ones), `TargetConfig.engine: Literal["real", "stub"] = "real"` (for remote kinds; a local demonstration target keeps Plan 2b's kind `stub`), `TargetConfig.remote: RemoteConfig | None = None`.
  - `MIN_POLL_SECONDS = 120.0`, `RESERVED_DIRECTIVES`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_targets_remote.py`

```python
import pytest
from pydantic import ValidationError

from qchem_workbench.jobs.targets import (
    AutomationConfig,
    MailConfig,
    RemoteConfig,
    SlurmConfig,
    TargetConfig,
    load_targets,
    save_targets,
)

HPC = RemoteConfig(host="hpc.example.org", username="clg_test",
                      remote_root="/home/clg_test/qcw", slurm=SlurmConfig(partition="compute"))


def _slurm(**fields):
    fields.setdefault("remote", HPC)
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, **fields)


def test_a_slurm_target_with_its_settings_saves_and_loads_unchanged(tmp_path):
    target = _slurm(remote=HPC.model_copy(update={
        "slurm": SlurmConfig(partition="compute", account="def-lab", time_limit="2-00:00:00",
                             mem_per_job="16G", gpus_per_job=1, gpu_type="a100",
                             mail=MailConfig(user="researcher@example.org"),
                             extra_directives=("--qos=normal",)),
        "automation": AutomationConfig(host="robot.example.org",
                                       identity_file="/keys/qcw-automation",
                                       source_addresses=("203.0.113.*",))}))
    save_targets(tmp_path / "targets.json", {"hpc": target})
    assert load_targets(tmp_path / "targets.json") == {"hpc": target}


def test_a_local_target_has_no_remote_settings_and_the_real_engine():
    local = TargetConfig(name="local")
    assert (local.kind, local.engine, local.remote) == ("local-docker", "real", None)


def test_a_local_target_runs_the_stub_engine_through_its_kind_not_its_engine():
    assert TargetConfig(name="stub", kind="stub").kind == "stub"
    with pytest.raises(ValidationError, match="kind stub, not engine stub"):
        TargetConfig(name="local", engine="stub")


def test_a_slurm_target_hands_delayed_jobs_to_slurm_early_unless_the_researcher_chooses():
    assert SlurmConfig().delayed_handover == "early"
    assert SlurmConfig(delayed_handover="at_start").delayed_handover == "at_start"
    with pytest.raises(ValidationError):
        SlurmConfig(delayed_handover="never")


def test_each_handover_choice_states_its_caveat_in_plain_words():
    from qchem_workbench.jobs.targets import DELAYED_HANDOVER_CAVEATS

    assert "starts even if this computer is off or asleep" in DELAYED_HANDOVER_CAVEATS["early"]
    assert "counts against this target's limit" in DELAYED_HANDOVER_CAVEATS["early"]
    assert "must be on, awake and running the workbench" in DELAYED_HANDOVER_CAVEATS["at_start"]


def test_a_remote_target_without_remote_settings_is_rejected():
    with pytest.raises(ValidationError, match="needs its remote settings"):
        TargetConfig(name="hpc", kind="slurm", cpus_per_job=8)


def test_a_slurm_target_without_slurm_settings_is_rejected():
    with pytest.raises(ValidationError, match="needs its Slurm settings"):
        _slurm(remote=HPC.model_copy(update={"slurm": None}))


def test_a_slurm_target_must_set_the_cpus_for_each_job():
    with pytest.raises(ValidationError, match="cpus_per_job"):
        TargetConfig(name="hpc", kind="slurm", remote=HPC)


def test_a_slurm_target_must_run_the_engine_with_apptainer():
    with pytest.raises(ValidationError, match="runs the engine with Apptainer"):
        _slurm(remote=HPC.model_copy(update={"runtime": "docker"}))


def test_a_slurm_target_cannot_list_gpu_devices_because_the_cluster_allocates_them():
    with pytest.raises(ValidationError, match="gpus_per_job"):
        _slurm(gpu_devices=("0",))


def test_an_ssh_target_cannot_name_an_automation_host():
    remote = RemoteConfig(host="ws.example.org", username="alex", remote_root="/home/alex/qcw",
                          runtime="docker",
                          automation=AutomationConfig(host="ws.example.org",
                                                      identity_file="/keys/k",
                                                      source_addresses=("203.0.113.7",)))
    with pytest.raises(ValidationError, match="only a Slurm target"):
        TargetConfig(name="ws", kind="ssh", remote=remote)


@pytest.mark.parametrize("root", ["home/clg_test/qcw", "/home/clg test/qcw", "/home/../etc",
                                  "/home/clg_test/qcw/", "~/qcw", "/home/$USER/qcw"])
def test_a_remote_root_must_be_a_plain_absolute_path(root):
    with pytest.raises(ValidationError, match="remote_root"):
        RemoteConfig.model_validate({**HPC.model_dump(), "remote_root": root})


def test_polling_more_often_than_every_two_minutes_is_rejected():
    with pytest.raises(ValidationError, match="greater than or equal to 120"):
        RemoteConfig(host="h", username="u", remote_root="/r", poll_seconds=60)


def test_a_backoff_limit_below_the_polling_interval_is_rejected():
    with pytest.raises(ValidationError, match="max_poll_seconds"):
        RemoteConfig(host="h", username="u", remote_root="/r", poll_seconds=300,
                      max_poll_seconds=200)


@pytest.mark.parametrize("directive", ["--output=/tmp/x", "--begin=now", "--job-name=x",
                                       "--chdir=/tmp", "--wrap=ls", "--export=NONE"])
def test_an_extra_directive_that_the_workbench_sets_itself_is_rejected(directive):
    with pytest.raises(ValidationError, match="the workbench sets"):
        SlurmConfig(extra_directives=(directive,))


@pytest.mark.parametrize("directive", ["--qos normal", "--qos=a;rm", "-q=x", "--qos=a b"])
def test_an_extra_directive_must_be_one_long_option_with_a_plain_value(directive):
    with pytest.raises(ValidationError, match="--name=value"):
        SlurmConfig(extra_directives=(directive,))


@pytest.mark.parametrize("limit", ["30", "4:00:00", "2-00:00:00", "1-12"])
def test_slurm_time_limits_in_sbatch_formats_are_accepted(limit):
    assert SlurmConfig(time_limit=limit).time_limit == limit


def test_a_mail_address_with_a_comma_is_rejected():
    with pytest.raises(ValidationError, match="user"):
        MailConfig(user="a@example.org,b@example.org")
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_targets_remote.py -v`
Expected: FAIL with `ImportError: cannot import name 'AutomationConfig'`.

- [ ] **Step 3: Extend** `src/qchem_workbench/jobs/targets.py`

Replace the module docstring, the imports and the `TargetConfig` model with the code below, and add the new models above `TargetConfig`. Plan 2b's `DEMO_TARGET`, `load_targets`, `save_targets` and `build_executors` stay as they are.

```python
"""Compute-target settings, saved in targets.json in the workbench's data folder.

A target's kind names the executor that runs its jobs: "local-docker" runs the engine image in
Docker on this computer; "stub" runs the stub engine (executors/stub.py), which writes labelled
stand-in results without running a calculation (docs/decisions.md, "The demonstration
target"); "ssh" is a Linux workstation reached over SSH; and "slurm" is a Slurm cluster reached
over SSH whose jobs run the engine with Apptainer (spec section 3). Defaults marked
"provisional" are the project's own technical choices, recorded in docs/decisions.md.
"""

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..storage.files import replace_text
from .windows import RunWindow, parse_window

if TYPE_CHECKING:
    from ..executors.base import Executor

# Spec section 3: the app polls a target no more often than every two minutes.
MIN_POLL_SECONDS = 120.0
# Absolute POSIX paths of plain names, so remote commands need no quoting
# (docs/decisions.md, "Remote commands").
REMOTE_PATH_PATTERN = r"^/(?:[A-Za-z0-9_.+-]+/)*[A-Za-z0-9_.+-]+$"
USERNAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$"
HOST_PATTERN = r"^(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|[0-9A-Fa-f:]{2,39})$"
SLURM_NAME_PATTERN = r"^[A-Za-z0-9_.+-]{1,64}$"
MODULE_PATTERN = r"^[A-Za-z0-9_.+/-]{1,100}$"
# sbatch --time: minutes, minutes:seconds, hours:minutes:seconds, days-hours,
# days-hours:minutes and days-hours:minutes:seconds (sbatch man page, Slurm 26.11).
TIME_LIMIT_PATTERN = r"^(?:\d{1,3}-\d{1,2}(?::\d{2}){0,2}|\d{1,5}(?::\d{2}){0,2})$"
MEMORY_PATTERN = r"^\d{1,7}[KMGT]?$"
# sbatch --mail-user takes "a full email address or a username" (sbatch man page).
MAIL_USER_PATTERN = r"^[A-Za-z0-9_.+-]{1,64}(?:@[A-Za-z0-9.-]{1,253})?$"
SOURCE_ADDRESS_PATTERN = r"^[0-9A-Fa-f.:*/]{1,43}$"
DIRECTIVE_PATTERN = r"^--[a-z][a-z-]{0,40}=[A-Za-z0-9_@%+=:,./-]{1,200}$"
IMAGE_PATTERN = r"^[A-Za-z0-9_@%+=:,./-]{1,1024}$"
# Options the workbench writes into every batch script itself (remote/jobscript.py).
RESERVED_DIRECTIVES = frozenset({
    "--job-name", "--output", "--error", "--chdir", "--begin", "--parsable", "--wrap",
    "--export", "--nodes", "--ntasks", "--cpus-per-task", "--time", "--mem", "--partition",
    "--account", "--gres", "--gpus", "--mail-type", "--mail-user"})

MailType = Literal["BEGIN", "END", "FAIL", "REQUEUE", "ALL"]
DelayedHandover = Literal["early", "at_start"]
# The caveat of each choice, in the words the command line, the targets page and the interface
# show (docs/decisions.md, "Delayed starts on Slurm").
DELAYED_HANDOVER_CAVEATS: dict[str, str] = {
    "early": ("Slurm gets the job at once with its start time, so the job starts even if this "
              "computer is off or asleep then. It counts against this target's limit of jobs at "
              "once from now until it ends, so jobs submitted later may wait behind it."),
    "at_start": ("The workbench keeps the job and hands it to Slurm at its start time, so it "
                 "takes no place in the limit of jobs at once before then. This computer must be "
                 "on, awake and running the workbench at that time, or the job starts late."),
}


class MailConfig(BaseModel):
    """Slurm's own email notices (sbatch --mail-type and --mail-user), offered for researchers
    who want them (spec section 3). Slurm sends these emails; the workbench does not."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user: str = Field(pattern=MAIL_USER_PATTERN)
    types: tuple[MailType, ...] = Field(default=("END", "FAIL"), min_length=1)


class SlurmConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    partition: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    account: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    # Provisional: one day, the project's own choice for molecules of up to about 50 atoms.
    time_limit: str = Field(default="24:00:00", pattern=TIME_LIMIT_PATTERN)
    mem_per_job: str | None = Field(default=None, pattern=MEMORY_PATTERN)
    gpus_per_job: int = Field(default=0, ge=0, le=8)
    gpu_type: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    mail: MailConfig | None = None
    extra_directives: tuple[str, ...] = Field(default=(), max_length=20)
    # How a job with a later start time reaches Slurm; DELAYED_HANDOVER_CAVEATS says what each
    # choice costs. The researcher chooses (the project's rule for options with caveats).
    delayed_handover: DelayedHandover = Field(
        default="early", description=" ".join(f"{k}: {v}" for k, v in
                                              DELAYED_HANDOVER_CAVEATS.items()))

    @field_validator("extra_directives")
    @classmethod
    def _directives(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for directive in value:
            if not re.fullmatch(DIRECTIVE_PATTERN, directive):
                raise ValueError(f"extra directive {directive!r} must have the form "
                                 "--name=value, with a value of letters, digits and _@%+=:,./-")
            if directive.split("=", 1)[0] in RESERVED_DIRECTIVES:
                raise ValueError(f"extra directive {directive!r} sets an option that the "
                                 "workbench sets itself in every batch script")
        return value


class AutomationConfig(BaseModel):
    """An unattended host with a restricted key (spec section 3), such as an Alliance
    automation node. Jobs with an actor label never use it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    host: str = Field(pattern=HOST_PATTERN)
    port: int = Field(default=22, ge=1, le=65535)
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)  # None: the login's
    identity_file: str = Field(min_length=1, max_length=4096)
    # The key's from= restriction: the researcher's fixed public addresses.
    source_addresses: tuple[str, ...] = Field(min_length=1, max_length=8)
    # Connect over IPv4 or IPv6 only, so the address the cluster sees matches from= (the
    # Alliance Automation page describes connections arriving over IPv6 when the key lists an
    # IPv4 range).
    address_family: Literal["any", "ipv4", "ipv6"] = "any"

    @field_validator("source_addresses")
    @classmethod
    def _addresses(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for address in value:
            if not re.fullmatch(SOURCE_ADDRESS_PATTERN, address):
                raise ValueError(f"source address {address!r} must be an IPv4 or IPv6 "
                                 "address, a pattern such as 203.0.113.* or a CIDR range")
        return value


class RemoteConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    host: str = Field(pattern=HOST_PATTERN)
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(pattern=USERNAME_PATTERN)
    identity_file: str | None = Field(default=None, min_length=1, max_length=4096)
    use_agent: bool = True
    use_ssh_config: bool = True  # read ~/.ssh/config, for example for ProxyJump
    remote_root: str = Field(pattern=REMOTE_PATH_PATTERN, max_length=1024)
    runtime: Literal["apptainer", "docker"] = "apptainer"
    # An absolute SIF path (Apptainer) or an image reference (Docker) on the remote host. None:
    # the image that `qcw targets image build` puts under <remote_root>/images.
    image: str | None = Field(default=None, pattern=IMAGE_PATTERN)
    modules: tuple[str, ...] = Field(default=(), max_length=10)  # `module load` before the run
    isolate_network: bool = True  # apptainer --net --network none
    # Reconnect by itself after a drop, never answering a prompt. Off by default: spec section
    # 3 opens no new unattended connections to an interactive login host.
    auto_reconnect: bool = False
    poll_seconds: float = Field(default=MIN_POLL_SECONDS, ge=MIN_POLL_SECONDS, le=3600)
    # Provisional: the longest interval while nothing changes (docs/decisions.md, "Polling").
    max_poll_seconds: float = Field(default=600.0, ge=MIN_POLL_SECONDS, le=7200)
    # Provisional: a remote command that takes longer is treated as a lost connection.
    command_timeout_seconds: float = Field(default=60.0, ge=5, le=600)
    slurm: SlurmConfig | None = None
    automation: AutomationConfig | None = None

    @field_validator("remote_root")
    @classmethod
    def _root(cls, value: str) -> str:
        if any(part in (".", "..") for part in value.split("/")):
            raise ValueError("remote_root must not contain '.' or '..' parts")
        return value

    @field_validator("modules")
    @classmethod
    def _modules(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for module in value:
            if not re.fullmatch(MODULE_PATTERN, module):
                raise ValueError(f"module {module!r} must be a plain module name such as "
                                 "apptainer/1.4.5")
        return value

    @model_validator(mode="after")
    def _backoff(self) -> "RemoteConfig":
        if self.max_poll_seconds < self.poll_seconds:
            raise ValueError("max_poll_seconds must be at least poll_seconds")
        return self


# Plan 2b's kinds ("local-docker", and "stub" for the demonstration target) and Plan 3's
# remote kinds.
TargetKind = Literal["local-docker", "stub", "ssh", "slurm"]


class TargetConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    kind: TargetKind = "local-docker"
    # For an ssh or slurm target, "stub" runs a remote job whose script only sleeps, and the
    # workbench writes the stand-in result (executors/stub.py) when it copies the output back.
    # A local demonstration target uses kind "stub" instead.
    engine: Literal["real", "stub"] = "real"
    max_concurrent: int = Field(default=1, ge=1, le=64)
    # None: the engine's CPU count divided by max_concurrent. Required for a Slurm target.
    cpus_per_job: int | None = Field(default=None, ge=1)
    # None: every GPU the executor finds. Not allowed for a Slurm target.
    gpu_devices: tuple[str, ...] | None = None
    run_windows: tuple[str, ...] = ()
    min_free_disk_mb: int = Field(default=1024, ge=0)
    remote: RemoteConfig | None = None

    @field_validator("run_windows")
    @classmethod
    def _windows_parse(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for text in value:
            parse_window(text)
        return value

    @model_validator(mode="after")
    def _kind_settings(self) -> "TargetConfig":
        if self.kind in ("local-docker", "stub"):
            if self.remote is not None:
                raise ValueError("a local target has no remote settings")
            if self.engine != "real":
                raise ValueError("a local target runs the stub engine with kind stub, not "
                                 "engine stub")
            return self
        if self.remote is None:
            raise ValueError(f"a {self.kind} target needs its remote settings")
        if self.kind == "ssh":
            if self.remote.slurm is not None:
                raise ValueError("an ssh target has no Slurm settings; use kind slurm")
            if self.remote.automation is not None:
                raise ValueError("only a Slurm target can name an automation host")
            return self
        if self.remote.slurm is None:
            raise ValueError("a slurm target needs its Slurm settings")
        if self.remote.runtime != "apptainer":
            raise ValueError("a slurm target runs the engine with Apptainer")
        if self.cpus_per_job is None:
            raise ValueError("a slurm target must set cpus_per_job, the CPUs each job asks for")
        if self.gpu_devices is not None:
            raise ValueError("a slurm target cannot list gpu_devices, because the cluster "
                             "allocates GPUs; set gpus_per_job in its Slurm settings")
        return self

    def windows(self) -> tuple[RunWindow, ...]:
        return tuple(parse_window(text) for text in self.run_windows)


DEFAULT_TARGETS: dict[str, TargetConfig] = {"local": TargetConfig(name="local")}
# The demonstration target (Plan 2b). Stub jobs need no disk space beyond their small result
# files and take a few seconds each, so several run at once and the disk check is off.
DEMO_TARGET = TargetConfig(name="stub", kind="stub", max_concurrent=4, min_free_disk_mb=0)
```

Keep Plan 2b's `load_targets(path, *, demo=False)`, `save_targets(path, targets)` and `build_executors(targets, engine_image)` below the models unchanged; Task 13 extends `build_executors` for the remote kinds. `json`, `Path` and `replace_text` stay imported for them.

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_targets_remote.py tests/unit/test_targets.py -v`
Expected: all pass.

- [ ] **Step 5: Use the real model in the API**

If `src/qchem_workbench/api/models.py` still defines a stand-in `TargetConfig`, replace it with `from ..jobs.targets import TargetConfig`. Then run `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json` and `python -m uv run --extra app pytest tests/unit -q`.
Expected: all pass.

- [ ] **Step 6: Record the settings in `docs/decisions.md`**

Append:

```markdown
## Settings of SSH and Slurm targets

Decided 2026-11-25 by Claude for the project lead (spec section 3).

- A target is `local-docker`, `ssh` (a Linux workstation) or `slurm`. A remote target names its host, port, username, optional key file, whether to use the SSH agent and `~/.ssh/config`, a remote root folder, the container runtime (Apptainer, or Docker on a workstation), an optional image, modules to load, and its polling interval.
- The remote root and every value that reaches a remote command are restricted to letters, digits and `_@%+=:,./-`, so commands need no quoting in any login shell and the guard script can check them word by word.
- Polling is at least every 120 s (spec section 3). The backoff limit of 600 s and the Slurm time limit of 24 hours are provisional, the project's own choices.
- A Slurm target must set `cpus_per_job` and must not set `gpu_devices`; it asks for GPUs with `gpus_per_job` (and `gpu_type`), which become `--gres=gpu[:type]:N`.
- Extra `#SBATCH` directives are one `--name=value` each and may not set an option the workbench writes itself.
- `auto_reconnect` is off by default, so the workbench opens no unattended connection to an interactive login host unless the researcher turns it on for a host that allows it.
- Only a Slurm target can name an automation host. Its `address_family` (`any`, `ipv4` or `ipv6`) makes the workbench connect over one address family, so that the address the cluster sees matches the key's `from=` range.
- A remote target with `engine = "stub"` runs the stand-in engine remotely, for demonstrations; a local demonstration target keeps Plan 2b's kind `stub`.
- A Slurm target's `delayed_handover` decides how a job with a later start time reaches Slurm, and the researcher chooses, because each choice has a caveat. `early` (the default) hands the job to Slurm at once with `--begin`, so it starts even if the researcher's computer is off or asleep, and it counts against the concurrency limit from handover until it ends. `at_start` keeps the job in the workbench and submits it at its start time, as the local executor does, so it holds no slot early, but the workbench must be running then.
```

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/jobs/targets.py src/qchem_workbench/api/models.py docs/api/openapi.json tests/unit/test_targets_remote.py docs/decisions.md
git commit -m "Add settings for SSH workstation and Slurm targets, with Slurm options, Slurm email, an automation host, polling limits and the stub engine"
```

---

### Task 4: The remote command vocabulary and Slurm's output

**Files:**
- Create: `src/qchem_workbench/remote/__init__.py` (empty), `src/qchem_workbench/remote/commands.py`, `src/qchem_workbench/remote/slurm.py`, `tests/unit/test_remote_commands.py`, `tests/unit/test_slurm_parsing.py`, `docs/decisions.md` (append)

**Interfaces:**
- Consumes: `ExecutionState`, `TargetFailure` (Task 2).
- Produces:
  - `remote.commands`: `UnsafeCommand(ValueError)`; patterns `WORD`, `JOB_ID`, `SLURM_ID`; constants `SQUEUE_FORMAT = "%i:%j:%T:%r"`, `SACCT_FIELDS = "JobID,JobName,State,ExitCode,Reason"`, `STATE_DIR = "qcw-state"`, `OUTPUT_DIR = "output"`, `JOB_SCRIPT = "job.sh"`, `WS_HELPER = "qcw-ws.sh"`, `GUARD = "qcw-remote-guard"`; `job_name(job_id)`, `job_dir(root, job_id)`, `mkdir(path)`, `untar_into(directory)`, `tar_out(directory)`, `sbatch(root, job_id)`, `squeue(user)`, `sacct(slurm_ids)`, `scontrol_show(slurm_id)`, `scancel(slurm_id)`, `ws(root, job_id, verb)`, `to_command(argv) -> str`, `allowed_on_automation(argv, root, user) -> bool`, `probe_command(modules, image_path) -> str`, `RemoteFacts(user, cpus, tools, gpus, image_stat=None, image_digest=None)`, `parse_probe(stdout) -> RemoteFacts`.
  - `remote.slurm`: `SlurmRecord(slurm_id, name, state, reason, exit_code, source)`, `parse_sbatch`, `parse_squeue`, `parse_sacct`, `parse_scontrol`, `accounting_disabled(stderr)`, `unknown_job(stderr)`, `execution_state(record)`, `failure_for(record, time_limit)`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_remote_commands.py`

```python
import pytest

from qchem_workbench.remote.commands import (
    RemoteFacts,
    UnsafeCommand,
    allowed_on_automation,
    job_dir,
    parse_probe,
    probe_command,
    sacct,
    sbatch,
    scancel,
    scontrol_show,
    squeue,
    tar_out,
    to_command,
    untar_into,
    ws,
)

ROOT = "/home/clg_test/qcw"
JOB = "0f8fad5b-d9cb-469f-a165-70867728950e"
JOB_DIR = f"{ROOT}/jobs/{JOB}"


def test_each_command_is_the_documented_word_list():
    assert job_dir(ROOT, JOB) == JOB_DIR
    assert sbatch(ROOT, JOB) == ["sbatch", "--parsable", f"{JOB_DIR}/job.sh"]
    assert squeue("clg_test") == ["squeue", "-u", "clg_test", "-h", "-o", "%i:%j:%T:%r"]
    assert sacct(["4242", "4243"]) == ["sacct", "-j", "4242,4243", "-X", "-n", "-P", "-o",
                                       "JobID,JobName,State,ExitCode,Reason"]
    assert scontrol_show("4242") == ["scontrol", "-o", "show", "job", "4242"]
    assert scancel("4242") == ["scancel", "4242"]
    assert untar_into(JOB_DIR) == ["tar", "-xf", "-", "-C", JOB_DIR]
    assert tar_out(JOB_DIR) == ["tar", "-cf", "-", "-C", JOB_DIR, "output", "qcw-state"]
    assert ws(ROOT, JOB, "status") == ["sh", f"{JOB_DIR}/qcw-ws.sh", "status"]


def test_a_command_is_its_words_joined_by_single_spaces():
    assert to_command(squeue("clg_test")) == "squeue -u clg_test -h -o %i:%j:%T:%r"


@pytest.mark.parametrize("word", ["a b", "$(id)", "a;b", "`x`", "a|b", "a'b", "", "~/x"])
def test_a_word_outside_the_safe_set_is_refused_before_it_is_sent(word):
    with pytest.raises(UnsafeCommand):
        to_command(["scancel", word])


def test_a_job_folder_needs_a_job_id_in_uuid_form():
    with pytest.raises(UnsafeCommand, match="job ID"):
        job_dir(ROOT, "../../etc")


ALLOWED = [
    ["mkdir", "-p", JOB_DIR],
    ["tar", "-xf", "-", "-C", JOB_DIR],
    ["tar", "-cf", "-", "-C", JOB_DIR, "output", "qcw-state"],
    ["sbatch", "--parsable", f"{JOB_DIR}/job.sh"],
    ["squeue", "-u", "clg_test", "-h", "-o", "%i:%j:%T:%r"],
    ["sacct", "-j", "4242,4243", "-X", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["scancel", "4242"],
    ["scontrol", "-o", "show", "job", "4242"],
]
REFUSED = [
    ["mkdir", "-p", f"{ROOT}/jobs"],
    ["mkdir", "-p", "/home/clg_test/other/jobs/" + JOB],
    ["tar", "-xf", "-", "-C", ROOT],
    ["tar", "-cf", "-", "-C", JOB_DIR, "output", "qcw-state", "/etc/passwd"],
    ["sbatch", f"{JOB_DIR}/job.sh"],
    ["sbatch", "--parsable", "/tmp/job.sh"],
    ["squeue", "-u", "someone_else", "-h", "-o", "%i:%j:%T:%r"],
    ["squeue"],
    ["sacct", "-j", "4242;rm", "-X", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["sacct", "-a", "-X", "-n", "-P", "-o", "JobID,JobName,State,ExitCode,Reason"],
    ["scancel", "-u", "clg_test"],
    ["scontrol", "update", "JobId=4242", "TimeLimit=99:00:00"],
    ["rm", "-rf", JOB_DIR],
    ["bash", "-lc", "id"],
    ["sh", f"{JOB_DIR}/qcw-ws.sh", "status"],
]


@pytest.mark.parametrize("argv", ALLOWED)
def test_the_automation_grammar_allows_each_command_the_executor_sends(argv):
    assert allowed_on_automation(argv, ROOT, "clg_test") is True


@pytest.mark.parametrize("argv", REFUSED)
def test_the_automation_grammar_refuses_every_other_command(argv):
    assert allowed_on_automation(argv, ROOT, "clg_test") is False


def test_the_probe_is_a_bash_login_command_that_loads_the_modules_first():
    command = probe_command(("apptainer/1.4.5",), f"{ROOT}/images/x.sif")
    assert command.startswith("bash -lc '# qcw-probe 1\nmodule load apptainer/1.4.5 ")
    assert f"stat -c %s:%Y {ROOT}/images/x.sif" in command


def test_the_probe_output_gives_the_user_cpus_tools_gpus_and_image():
    out = ("user=clg_test\ncpus=32\ntool=sbatch\ntool=squeue\ntool=sacct\ntool=tar\n"
           "tool=apptainer\ngpu=0\ngpu=1\nimage_stat=1048576:1764000000\n"
           "image_digest=sha256:" + "a" * 64 + "\n")
    assert parse_probe(out) == RemoteFacts(
        user="clg_test", cpus=32, tools=frozenset({"sbatch", "squeue", "sacct", "tar",
                                                   "apptainer"}),
        gpus=("0", "1"), image_stat="1048576:1764000000", image_digest="sha256:" + "a" * 64)
```

`tests/unit/test_slurm_parsing.py`. The outputs follow the formats in the Slurm 26.11 man pages; Task 17 adds outputs recorded on a real cluster when the project lead runs the manual check.

```python
import pytest

from qchem_workbench.executors.base import ExecutionState, TargetFailure
from qchem_workbench.remote.slurm import (
    SlurmRecord,
    accounting_disabled,
    execution_state,
    failure_for,
    parse_sacct,
    parse_sbatch,
    parse_scontrol,
    parse_squeue,
    unknown_job,
)

NAME = "qcw-0f8fad5b-d9cb-469f-a165-70867728950e"


def test_sbatch_parsable_output_gives_the_job_id_with_or_without_a_cluster_name():
    assert parse_sbatch("4242\n") == "4242"
    assert parse_sbatch("4242;hpc\n") == "4242"


def test_sbatch_output_that_is_not_a_job_id_is_an_error():
    with pytest.raises(ValueError, match="sbatch printed"):
        parse_sbatch("Submitted batch job 4242\n")


def test_squeue_lines_give_each_job_with_its_state_and_reason():
    out = (f"4242:{NAME}:PENDING:BeginTime\n"
           "4243:other-job:RUNNING:None\n"
           f"4244:{NAME}:COMPLETING:launch failed requeued held\n")
    records = parse_squeue(out)
    assert records["4242"] == SlurmRecord("4242", NAME, "PENDING", "BeginTime", None, "squeue")
    assert records["4244"].reason == "launch failed requeued held"
    assert set(records) == {"4242", "4243", "4244"}


def test_sacct_lines_give_state_exit_code_and_reason_and_drop_the_plus_and_canceller():
    out = (f"4242|{NAME}|TIMEOUT|0:15|None\n"
           f"4243|{NAME}|CANCELLED by 3001|0:15|None\n"
           f"4244|{NAME}|OUT_OF_MEMORY+|0:125|None\n")
    records = parse_sacct(out)
    assert records["4242"] == SlurmRecord("4242", NAME, "TIMEOUT", "None", "0:15", "sacct")
    assert records["4243"].state == "CANCELLED"
    assert records["4244"].state == "OUT_OF_MEMORY"


def test_sacct_lines_for_job_steps_are_ignored():
    out = f"4242|{NAME}|COMPLETED|0:0|None\n4242.batch|batch|COMPLETED|0:0|\n"
    assert set(parse_sacct(out)) == {"4242"}


def test_scontrol_one_line_output_gives_the_record():
    out = (f"JobId=4242 JobName={NAME} UserId=clg_test(3001) JobState=TIMEOUT "
           "Reason=TimeLimit Dependency=(null) ExitCode=0:15 RunTime=1-00:00:12\n")
    assert parse_scontrol(out) == SlurmRecord("4242", NAME, "TIMEOUT", "TimeLimit", "0:15",
                                              "scontrol")


def test_disabled_accounting_and_an_unknown_job_are_recognised_from_stderr():
    assert accounting_disabled("sacct: error: Slurm accounting storage is disabled\n")
    assert unknown_job("slurm_load_jobs error: Invalid job id specified\n")


@pytest.mark.parametrize("state, expected", [
    ("PENDING", ExecutionState.QUEUED), ("CONFIGURING", ExecutionState.QUEUED),
    ("REQUEUED", ExecutionState.QUEUED), ("REQUEUE_HOLD", ExecutionState.QUEUED),
    ("RUNNING", ExecutionState.RUNNING), ("COMPLETING", ExecutionState.RUNNING),
    ("SUSPENDED", ExecutionState.RUNNING), ("STAGE_OUT", ExecutionState.RUNNING),
    ("COMPLETED", ExecutionState.COMPLETED), ("CANCELLED", ExecutionState.CANCELLED),
    ("FAILED", ExecutionState.FAILED), ("TIMEOUT", ExecutionState.FAILED),
    ("OUT_OF_MEMORY", ExecutionState.FAILED), ("NODE_FAIL", ExecutionState.FAILED),
    ("BOOT_FAIL", ExecutionState.FAILED), ("PREEMPTED", ExecutionState.FAILED),
    ("DEADLINE", ExecutionState.FAILED), ("REVOKED", ExecutionState.FAILED),
    ("SOMETHING_NEW", ExecutionState.UNKNOWN),
])
def test_each_slurm_state_maps_to_one_execution_state(state, expected):
    assert execution_state(SlurmRecord("1", NAME, state, "None", None, "sacct")) == expected


def test_a_time_limit_kill_names_the_limit():
    record = SlurmRecord("4242", NAME, "TIMEOUT", "None", "0:15", "sacct")
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_time_limit",
        "Slurm stopped job 4242 at its time limit (24:00:00) before the engine wrote a result. "
        "Re-run it with a longer time_limit for this target.")


def test_an_out_of_memory_kill_suggests_more_memory():
    record = SlurmRecord("4242", NAME, "OUT_OF_MEMORY", "None", "0:125", "sacct")
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_out_of_memory",
        "Slurm stopped job 4242 because it ran out of memory. Re-run it with a larger "
        "mem_per_job for this target, or a smaller basis set.")


def test_a_failed_job_script_names_the_exit_code_and_the_log():
    record = SlurmRecord("4242", NAME, "FAILED", "NonZeroExitCode", "127:0", "sacct")
    assert failure_for(record, "24:00:00") == TargetFailure(
        "scheduler_failed",
        "Slurm reports job 4242 as FAILED with exit code 127:0 (NonZeroExitCode). The job "
        "script's output is in qcw-state/slurm-4242.out in the job folder.")


def test_a_completed_or_cancelled_job_has_no_scheduler_failure():
    for state in ("COMPLETED", "CANCELLED", "RUNNING"):
        assert failure_for(SlurmRecord("1", NAME, state, "None", "0:0", "sacct"), "1:00") is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_remote_commands.py tests/unit/test_slurm_parsing.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.remote'`.

- [ ] **Step 3: Write** `src/qchem_workbench/remote/commands.py`

```python
"""The remote command vocabulary (docs/decisions.md, "Remote commands").

Every command the executors send is a list of words from a small character set, joined by
single spaces. No word needs quoting in any login shell, and the guard script on an automation
host (remote/scripts/qcw-remote-guard) checks the words one by one. allowed_on_automation() is
the same grammar in Python: the hub refuses to send any other command to an automation host,
and tests/unit/test_guard_script.py checks that the script and this function agree.
"""

import re
import shlex
from collections.abc import Sequence
from dataclasses import dataclass

WORD = re.compile(r"^[A-Za-z0-9_@%+=:,./-]+$")
JOB_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SLURM_ID = re.compile(r"^[0-9]{1,12}$")
SLURM_IDS = re.compile(r"^[0-9]{1,12}(?:,[0-9]{1,12}){0,999}$")
SQUEUE_FORMAT = "%i:%j:%T:%r"
SACCT_FIELDS = "JobID,JobName,State,ExitCode,Reason"
STATE_DIR = "qcw-state"
OUTPUT_DIR = "output"
JOB_SCRIPT = "job.sh"
WS_HELPER = "qcw-ws.sh"
GUARD = "qcw-remote-guard"


class UnsafeCommand(ValueError):
    """A command word is outside the safe character set, or a value has the wrong form."""


def _word(value: str) -> str:
    if not WORD.fullmatch(value):
        raise UnsafeCommand(f"{value!r} is not a plain command word (letters, digits and "
                            "_@%+=:,./- only)")
    return value


def job_name(job_id: str) -> str:
    return f"qcw-{job_id}"


def job_dir(root: str, job_id: str) -> str:
    if not JOB_ID.fullmatch(job_id):
        raise UnsafeCommand(f"{job_id!r} is not a job ID in UUID form")
    return f"{_word(root)}/jobs/{job_id}"


def mkdir(path: str) -> list[str]:
    return ["mkdir", "-p", _word(path)]


def untar_into(directory: str) -> list[str]:
    return ["tar", "-xf", "-", "-C", _word(directory)]


def tar_out(directory: str) -> list[str]:
    return ["tar", "-cf", "-", "-C", _word(directory), OUTPUT_DIR, STATE_DIR]


def sbatch(root: str, job_id: str) -> list[str]:
    return ["sbatch", "--parsable", f"{job_dir(root, job_id)}/{JOB_SCRIPT}"]


def squeue(user: str) -> list[str]:
    return ["squeue", "-u", _word(user), "-h", "-o", SQUEUE_FORMAT]


def sacct(slurm_ids: Sequence[str]) -> list[str]:
    ids = ",".join(slurm_ids)
    if not SLURM_IDS.fullmatch(ids):
        raise UnsafeCommand(f"{ids!r} is not a list of Slurm job IDs")
    return ["sacct", "-j", ids, "-X", "-n", "-P", "-o", SACCT_FIELDS]


def _slurm_id(value: str) -> str:
    if not SLURM_ID.fullmatch(value):
        raise UnsafeCommand(f"{value!r} is not a Slurm job ID")
    return value


def scontrol_show(slurm_id: str) -> list[str]:
    return ["scontrol", "-o", "show", "job", _slurm_id(slurm_id)]


def scancel(slurm_id: str) -> list[str]:
    return ["scancel", _slurm_id(slurm_id)]


def ws(root: str, job_id: str, verb: str) -> list[str]:
    """The workstation helper in the job's folder (remote/scripts/qcw-ws.sh)."""
    if verb not in ("start", "status", "cancel"):
        raise UnsafeCommand(f"{verb!r} is not a verb of {WS_HELPER}")
    return ["sh", f"{job_dir(root, job_id)}/{WS_HELPER}", verb]


def to_command(argv: Sequence[str]) -> str:
    return " ".join(_word(word) for word in argv)


def _is_job_dir(path: str, root: str) -> bool:
    prefix = f"{root}/jobs/"
    return path.startswith(prefix) and bool(JOB_ID.fullmatch(path[len(prefix):]))


def allowed_on_automation(argv: Sequence[str], root: str, user: str) -> bool:
    """True only for the commands that qcw-remote-guard allows (spec section 3)."""
    if not argv or not all(WORD.fullmatch(w) for w in argv):
        return False
    match list(argv):
        case ["mkdir", "-p", path]:
            return _is_job_dir(path, root)
        case ["tar", "-xf", "-", "-C", path]:
            return _is_job_dir(path, root)
        case ["tar", "-cf", "-", "-C", path, "output", "qcw-state"]:
            return _is_job_dir(path, root)
        case ["sbatch", "--parsable", script]:
            suffix = "/" + JOB_SCRIPT
            return script.endswith(suffix) and _is_job_dir(script[: -len(suffix)], root)
        case ["squeue", "-u", who, "-h", "-o", fmt]:
            return who == user and fmt == SQUEUE_FORMAT
        case ["sacct", "-j", ids, "-X", "-n", "-P", "-o", fields]:
            return bool(SLURM_IDS.fullmatch(ids)) and fields == SACCT_FIELDS
        case ["scancel", slurm_id]:
            return bool(SLURM_ID.fullmatch(slurm_id))
        case ["scontrol", "-o", "show", "job", slurm_id]:
            return bool(SLURM_ID.fullmatch(slurm_id))
    return False


@dataclass(frozen=True)
class RemoteFacts:
    """What the probe found over the interactive login (remote/hub.py runs it on connect)."""

    user: str
    cpus: int
    tools: frozenset[str]
    gpus: tuple[str, ...]
    image_stat: str | None = None  # "<size>:<mtime>" of the SIF file, when there is one
    image_digest: str | None = None  # the content of "<sif>.digest", when there is one


_TOOLS = ("sbatch", "squeue", "sacct", "scancel", "scontrol", "tar", "apptainer", "docker",
          "setsid", "nvidia-smi")


def probe_command(modules: Sequence[str], image_path: str | None) -> str:
    """A bash login command that reports the user, CPUs, tools, GPUs and the image file. It is
    sent only over the interactive login, never to an automation host."""
    lines = ["# qcw-probe 1"]
    lines += [f"module load {_word(m)} >/dev/null 2>&1" for m in modules]
    lines += [
        "printf 'user=%s\\n' \"$(id -un)\"",
        "printf 'cpus=%s\\n' \"$(nproc 2>/dev/null || echo 0)\"",
        f"for c in {' '.join(_TOOLS)}; do",
        "  if command -v \"$c\" >/dev/null 2>&1; then printf 'tool=%s\\n' \"$c\"; fi",
        "done",
        "if command -v nvidia-smi >/dev/null 2>&1; then",
        "  nvidia-smi --query-gpu=index --format=csv,noheader 2>/dev/null | sed 's/^/gpu=/'",
        "fi",
    ]
    if image_path is not None:
        path = _word(image_path)
        lines += [
            f"if [ -f {path} ]; then printf 'image_stat=%s\\n' \"$(stat -c %s:%Y {path})\"; fi",
            f"if [ -f {path}.digest ]; then printf 'image_digest=%s\\n' "
            f"\"$(cat {path}.digest)\"; fi",
        ]
    return "bash -lc " + shlex.quote("\n".join(lines))


def parse_probe(stdout: str) -> RemoteFacts:
    values: dict[str, list[str]] = {}
    for line in stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values.setdefault(key.strip(), []).append(value.strip())
    cpus = values.get("cpus", ["0"])[0]
    return RemoteFacts(
        user=values.get("user", [""])[0], cpus=int(cpus) if cpus.isdigit() else 0,
        tools=frozenset(values.get("tool", [])), gpus=tuple(values.get("gpu", [])),
        image_stat=values.get("image_stat", [None])[0],
        image_digest=values.get("image_digest", [None])[0])
```

- [ ] **Step 4: Write** `src/qchem_workbench/remote/slurm.py`

```python
"""Reading Slurm's output (sbatch, squeue, sacct and scontrol), and what each state means.

Formats are those of the Slurm 26.11 man pages (sbatch, squeue, sacct), read on 2026-11-25:
sbatch --parsable prints "jobid[;cluster]"; squeue -o "%i:%j:%T:%r" prints the ID, name,
extended state and reason; sacct -X -n -P prints pipe-separated fields with no trailing
delimiter, and a state may carry a trailing "+" or "by <uid>"; scontrol -o prints one line of
Key=Value pairs.
"""

import re
from dataclasses import dataclass

from ..executors.base import ExecutionState, TargetFailure
from .commands import SLURM_ID


@dataclass(frozen=True)
class SlurmRecord:
    slurm_id: str
    name: str
    state: str
    reason: str
    exit_code: str | None
    source: str  # "squeue", "sacct", "scontrol" or "folder"


def parse_sbatch(stdout: str) -> str:
    text = stdout.strip()
    slurm_id = text.splitlines()[0].split(";", 1)[0] if text else ""
    if not SLURM_ID.fullmatch(slurm_id):
        raise ValueError(f"sbatch printed {text!r}, not a job ID")
    return slurm_id


def _state(text: str) -> str:
    return text.split(" ", 1)[0].rstrip("+")


def parse_squeue(stdout: str) -> dict[str, SlurmRecord]:
    records = {}
    for line in stdout.splitlines():
        parts = line.strip().split(":", 3)
        if len(parts) == 4 and SLURM_ID.fullmatch(parts[0]):
            records[parts[0]] = SlurmRecord(parts[0], parts[1], _state(parts[2]), parts[3],
                                            None, "squeue")
    return records


def parse_sacct(stdout: str) -> dict[str, SlurmRecord]:
    records = {}
    for line in stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 5 and SLURM_ID.fullmatch(parts[0]):
            records[parts[0]] = SlurmRecord(parts[0], parts[1], _state(parts[2]), parts[4],
                                            parts[3], "sacct")
    return records


_PAIR = re.compile(r"(\w+)=(\S*)")


def parse_scontrol(stdout: str) -> SlurmRecord | None:
    fields = dict(_PAIR.findall(stdout))
    if not SLURM_ID.fullmatch(fields.get("JobId", "")):
        return None
    return SlurmRecord(fields["JobId"], fields.get("JobName", ""),
                       _state(fields.get("JobState", "")), fields.get("Reason", ""),
                       fields.get("ExitCode"), "scontrol")


def accounting_disabled(stderr: str) -> bool:
    return "accounting storage is disabled" in stderr


def unknown_job(stderr: str) -> bool:
    return "Invalid job id specified" in stderr


_QUEUED = {"PENDING", "CONFIGURING", "REQUEUED", "REQUEUE_HOLD", "REQUEUE_FED",
           "RESV_DEL_HOLD", "SPECIAL_EXIT"}
_RUNNING = {"RUNNING", "COMPLETING", "SUSPENDED", "STOPPED", "RESIZING", "SIGNALING",
            "STAGE_OUT"}
_FAILED = {"FAILED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL", "BOOT_FAIL", "PREEMPTED",
           "DEADLINE", "REVOKED"}


def execution_state(record: SlurmRecord) -> ExecutionState:
    if record.state in _QUEUED:
        return ExecutionState.QUEUED
    if record.state in _RUNNING:
        return ExecutionState.RUNNING
    if record.state == "COMPLETED":
        return ExecutionState.COMPLETED
    if record.state == "CANCELLED":
        return ExecutionState.CANCELLED
    if record.state in _FAILED:
        return ExecutionState.FAILED
    return ExecutionState.UNKNOWN


def failure_for(record: SlurmRecord, time_limit: str) -> TargetFailure | None:
    """The scheduler's reason for a job that stopped without a result (spec section 4, error
    handling: "the job fails with the scheduler's reason, read from sacct")."""
    i = record.slurm_id
    if record.state == "TIMEOUT":
        return TargetFailure("scheduler_time_limit",
                             f"Slurm stopped job {i} at its time limit ({time_limit}) before "
                             "the engine wrote a result. Re-run it with a longer time_limit "
                             "for this target.")
    if record.state == "OUT_OF_MEMORY":
        return TargetFailure("scheduler_out_of_memory",
                             f"Slurm stopped job {i} because it ran out of memory. Re-run it "
                             "with a larger mem_per_job for this target, or a smaller basis "
                             "set.")
    if record.state in ("NODE_FAIL", "BOOT_FAIL"):
        return TargetFailure("scheduler_node_failure",
                             f"Slurm reports that a node of job {i} failed ({record.state}). "
                             "Re-run the job.")
    if record.state == "PREEMPTED":
        return TargetFailure("scheduler_preempted",
                             f"Slurm preempted job {i} for other work. Re-run the job.")
    if record.state == "DEADLINE":
        return TargetFailure("scheduler_deadline",
                             f"Slurm stopped job {i} at its deadline. Re-run the job.")
    if record.state in ("FAILED", "REVOKED"):
        reason = f" ({record.reason})" if record.reason not in ("", "None") else ""
        return TargetFailure("scheduler_failed",
                             f"Slurm reports job {i} as {record.state} with exit code "
                             f"{record.exit_code}{reason}. The job script's output is in "
                             f"qcw-state/slurm-{i}.out in the job folder.")
    return None
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_remote_commands.py tests/unit/test_slurm_parsing.py -v`
Expected: all pass.

- [ ] **Step 6: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Remote commands

Decided 2026-11-25 by Claude for the project lead (spec section 3).

- Every command the remote executors send is a list of words from `A-Z a-z 0-9 _ @ % + = : , . / -`, joined by single spaces (`remote/commands.py`). No word needs quoting, so the command reads the same in bash, sh, csh and the guard script. The only exceptions are the probe (`bash -lc`), the image upload and the workstation helper, which go only over the interactive login of a host that has no guard.
- Files move as tar archives over exec channels: `tar -xf - -C <job folder>` for the bundle and scripts, and `tar -cf - -C <job folder> output qcw-state` for the results. A key with a forced `command=` replaces subsystem requests, so SFTP could not be allowed command by command.
- The Slurm commands are `sbatch --parsable <job folder>/job.sh`, `squeue -u <user> -h -o %i:%j:%T:%r`, `sacct -j <ids> -X -n -P -o JobID,JobName,State,ExitCode,Reason`, `scontrol -o show job <id>` and `scancel <id>` (Slurm 26.11 man pages). squeue and sacct are the only polling commands, as spec section 3 requires; scontrol is used only when sacct reports that accounting is disabled.
- Slurm states map to execution states in `remote/slurm.py`. TIMEOUT, OUT_OF_MEMORY, NODE_FAIL, BOOT_FAIL, PREEMPTED and DEADLINE each give the job a failure reason and message read from sacct (spec section 4, error handling). A job cancelled outside the workbench is recorded as cancelled.
```

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/remote tests/unit/test_remote_commands.py tests/unit/test_slurm_parsing.py docs/decisions.md
git commit -m "Add the remote command vocabulary with its automation grammar, and read sbatch, squeue, sacct and scontrol output into states and scheduler failure reasons"
```

---

### Task 5: Job scripts, the workstation helper and the transfer archives

**Files:**
- Create: `src/qchem_workbench/remote/jobscript.py`, `src/qchem_workbench/remote/transfer.py`, `src/qchem_workbench/remote/scripts/qcw-ws.sh`, `tests/unit/test_jobscript.py`, `tests/unit/test_transfer.py`
- Modify: `.gitattributes` (create it if missing), `pyproject.toml` (only if Plan 2b added an explicit include list for package data)

**Interfaces:**
- Consumes: `remote.commands` (Task 4), `SlurmConfig` (Task 3), `EngineImage`.
- Produces:
  - `RunSpec(job_id, root, cpus, image: EngineImage | None, engine, runtime, modules=(), isolate_network=True, gpu: str | None = None, stub_seconds=5)`, where `gpu` is `None`, `"all"` or a device index.
  - `slurm_script(spec, slurm, *, begin_seconds: int | None, gpus: int, version: str) -> str`.
  - `workstation_script(spec, *, version: str) -> str`.
  - `ws_helper() -> str` (the packaged `qcw-ws.sh`).
  - `pack_stage_in(files: Mapping[str, tuple[bytes, int]]) -> bytes`; `unpack_stage_out(data, bundle_dir, *, max_bytes=MAX_STAGE_OUT_BYTES) -> list[str]`; `read_state(bundle_dir) -> dict[str, str]`; `StageOutRefused(ValueError)`; `MAX_STAGE_OUT_BYTES = 512 * 2**20`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_jobscript.py`

```python
import shutil
import subprocess
import time

import pytest

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.jobs.targets import MailConfig, SlurmConfig
from qchem_workbench.remote.jobscript import RunSpec, slurm_script, workstation_script, ws_helper

JOB = "0f8fad5b-d9cb-469f-a165-70867728950e"
ROOT = "/home/clg_test/qcw"
DIGEST = "sha256:" + "b" * 64
SIF = EngineImage(reference=f"{ROOT}/images/qcw-engine-bbbbbbbbbbbb.sif", digest=DIGEST)
RUN = (f"apptainer run --containall --cleanenv --net --network none --nv "
       f"--bind {ROOT}/jobs/{JOB}:/bundle --bind {ROOT}/cache:/cache --env OMP_NUM_THREADS=8 "
       f"--env QCW_IMAGE_REFERENCE={SIF.reference} --env QCW_IMAGE_DIGEST={DIGEST} "
       f"{SIF.reference} /bundle")
BODY = f"""\
JOB={ROOT}/jobs/{JOB}
STATE="$JOB/qcw-state"
mkdir -p "$STATE" "$JOB/output" {ROOT}/cache
echo "${{SLURM_JOB_ID:-}}" > "$STATE/slurm_job_id"
date -u +%Y-%m-%dT%H:%M:%SZ > "$STATE/started_at"
module load apptainer/1.4.5
{RUN}
rc=$?
echo "$rc" > "$STATE/exit_code"
date -u +%Y-%m-%dT%H:%M:%SZ > "$STATE/finished_at"
# The runner exits 0 for a completed result and 2 for a failed calculation; both mean it
# finished and wrote output/result.json, which the workbench reads.
if [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]; then exit 0; fi
exit "$rc"
"""


def _spec(**fields):
    base = dict(job_id=JOB, root=ROOT, cpus=8, image=SIF, engine="real", runtime="apptainer",
                modules=("apptainer/1.4.5",), gpu="all")
    return RunSpec(**{**base, **fields})


def test_a_slurm_script_has_the_documented_directives_and_body():
    slurm = SlurmConfig(partition="compute", account="def-lab", mem_per_job="16G",
                        gpus_per_job=1, gpu_type="a100",
                        mail=MailConfig(user="researcher@example.org"),
                        extra_directives=("--qos=normal",))
    assert slurm_script(_spec(), slurm, begin_seconds=3600, gpus=1, version="0.1.0") == f"""\
#!/bin/bash
#SBATCH --job-name=qcw-{JOB}
#SBATCH --output={ROOT}/jobs/{JOB}/qcw-state/slurm-%j.out
#SBATCH --chdir={ROOT}/jobs/{JOB}
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --time=24:00:00
#SBATCH --mem=16G
#SBATCH --partition=compute
#SBATCH --account=def-lab
#SBATCH --gres=gpu:a100:1
#SBATCH --begin=now+3600
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=researcher@example.org
#SBATCH --qos=normal
# Written by qchem-workbench 0.1.0 for job {JOB}.
""" + BODY


def test_a_cpu_slurm_job_without_options_has_only_the_required_directives():
    script = slurm_script(_spec(gpu=None, modules=()), SlurmConfig(), begin_seconds=None,
                          gpus=0, version="0.1.0")
    directives = [line for line in script.splitlines() if line.startswith("#SBATCH")]
    assert directives == [f"#SBATCH --job-name=qcw-{JOB}",
                          f"#SBATCH --output={ROOT}/jobs/{JOB}/qcw-state/slurm-%j.out",
                          f"#SBATCH --chdir={ROOT}/jobs/{JOB}", "#SBATCH --nodes=1",
                          "#SBATCH --ntasks=1", "#SBATCH --cpus-per-task=8",
                          "#SBATCH --time=24:00:00"]
    assert " --nv " not in script and "module load" not in script


def test_turning_off_network_isolation_drops_the_network_options():
    script = slurm_script(_spec(isolate_network=False), SlurmConfig(), begin_seconds=None,
                          gpus=1, version="0.1.0")
    assert "--net" not in script


def test_a_stub_job_only_sleeps_and_needs_no_image():
    script = slurm_script(_spec(engine="stub", image=None), SlurmConfig(), begin_seconds=None,
                          gpus=0, version="0.1.0")
    assert "\nsleep 5\nrc=$?\n" in script
    assert "apptainer" not in script and "module load" not in script


def test_a_workstation_docker_script_runs_the_image_by_id_with_one_gpu():
    image = EngineImage(reference="qcw-engine:0.1.0", digest=DIGEST)
    script = workstation_script(_spec(runtime="docker", image=image, modules=(), gpu="1"),
                                version="0.1.0")
    assert script.splitlines()[0] == "#!/bin/sh"
    assert (f"\ndocker run --rm --name qcw-{JOB} --label qcw.job_id={JOB} --network none "
            f"--user \"$(id -u):$(id -g)\" -v {ROOT}/jobs/{JOB}:/bundle "
            "-v qcw-cupy-cache:/cache --cpus 8 -e OMP_NUM_THREADS=8 "
            "-e QCW_IMAGE_REFERENCE=qcw-engine:0.1.0 "
            f"-e QCW_IMAGE_DIGEST={DIGEST} --gpus device=1 {DIGEST} /bundle\n") in script
    assert "SLURM_JOB_ID" not in script


def test_a_workstation_apptainer_script_limits_the_gpu_with_cuda_visible_devices():
    script = workstation_script(_spec(modules=(), gpu="1"), version="0.1.0")
    assert " --nv --env CUDA_VISIBLE_DEVICES=1 " in script


SH = shutil.which("sh")


def _posix(path):
    text = path.as_posix()
    return "/" + text[0].lower() + text[2:] if text[1:2] == ":" else text  # Git for Windows


@pytest.mark.skipif(SH is None, reason="needs a POSIX sh")
@pytest.mark.parametrize("runner_rc, script_rc", [(0, 0), (2, 0), (1, 1), (137, 137)])
def test_the_job_script_records_the_runner_exit_code_and_exits_zero_only_when_it_finished(
        tmp_path, runner_rc, script_rc):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "apptainer"
    fake.write_text(f'#!/bin/sh\necho "$@" > "$(dirname "$0")/args"\nexit {runner_rc}\n',
                    encoding="utf-8", newline="\n")
    fake.chmod(0o755)
    spec = RunSpec(job_id=JOB, root=_posix(tmp_path), cpus=2, image=SIF, engine="real",
                   runtime="apptainer")
    script = tmp_path / "job.sh"
    script.write_text(slurm_script(spec, SlurmConfig(), begin_seconds=None, gpus=0,
                                   version="0.1.0"), encoding="utf-8", newline="\n")
    env = {"PATH": f"{_posix(bin_dir)}:/usr/bin:/bin", "SLURM_JOB_ID": "4242"}
    proc = subprocess.run([SH, str(script)], env=env, capture_output=True, text=True)
    state = tmp_path / "jobs" / JOB / "qcw-state"
    assert proc.returncode == script_rc
    assert (state / "exit_code").read_text().strip() == str(runner_rc)
    assert (state / "slurm_job_id").read_text().strip() == "4242"
    assert (bin_dir / "args").read_text().split()[-1] == "/bundle"


@pytest.mark.skipif(SH is None or shutil.which("setsid") is None,
                    reason="needs a POSIX sh with setsid (Linux)")
def test_the_workstation_helper_starts_reports_and_cancels_a_job(tmp_path):
    job = tmp_path / "jobs" / JOB
    job.mkdir(parents=True)
    (job / "job.sh").write_text("#!/bin/sh\nsleep 30\n", encoding="utf-8", newline="\n")
    helper = job / "qcw-ws.sh"
    helper.write_text(ws_helper(), encoding="utf-8", newline="\n")

    def run(verb):
        return subprocess.run([SH, str(helper), verb], capture_output=True, text=True).stdout

    assert run("start").startswith("started ")
    time.sleep(0.5)
    assert run("status").startswith("running ")
    assert run("cancel").strip() == "cancelled"
    time.sleep(0.5)
    assert run("status").strip() == "cancelled"
```

`tests/unit/test_transfer.py`:

```python
import io
import tarfile

import pytest

from qchem_workbench.remote.transfer import (
    StageOutRefused,
    pack_stage_in,
    read_state,
    unpack_stage_out,
)


def _tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for name, data, kind in members:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            elif kind == "symlink":
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                archive.addfile(info)
            else:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_the_stage_in_archive_holds_the_files_and_the_empty_output_and_state_folders():
    data = pack_stage_in({"bundle.json": (b"{}", 0o644), "job.sh": (b"#!/bin/sh\n", 0o755)})
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        listed = [(m.name, m.type, m.mode) for m in archive.getmembers()]
    assert listed == [("output", tarfile.DIRTYPE, 0o755), ("qcw-state", tarfile.DIRTYPE, 0o755),
                      ("bundle.json", tarfile.REGTYPE, 0o644),
                      ("job.sh", tarfile.REGTYPE, 0o755)]


def test_stage_out_extracts_only_the_output_and_state_folders(tmp_path):
    data = _tar([("output", b"", "dir"), ("output/result.json", b"{}", "file"),
                 ("qcw-state/exit_code", b"0\n", "file"), ("bundle.json", b"x", "file")])
    assert unpack_stage_out(data, tmp_path) == ["output/result.json", "qcw-state/exit_code"]
    assert (tmp_path / "output" / "result.json").read_bytes() == b"{}"
    assert not (tmp_path / "bundle.json").exists()


@pytest.mark.parametrize("member", [("output/../../evil", b"x", "file"),
                                    ("/output/abs", b"x", "file"),
                                    ("output/link", b"", "symlink")])
def test_stage_out_refuses_a_member_that_could_write_outside_the_job_folder(tmp_path, member):
    with pytest.raises(StageOutRefused):
        unpack_stage_out(_tar([member]), tmp_path)


def test_stage_out_refuses_an_archive_larger_than_the_limit(tmp_path):
    data = _tar([("output/big", b"x" * 2048, "file")])
    with pytest.raises(StageOutRefused, match="limit of 1024 bytes"):
        unpack_stage_out(data, tmp_path, max_bytes=1024)


def test_the_state_files_read_as_text_without_their_newlines(tmp_path):
    (tmp_path / "qcw-state").mkdir()
    (tmp_path / "qcw-state" / "exit_code").write_text("2\n", encoding="utf-8")
    (tmp_path / "qcw-state" / "started_at").write_text("2026-11-25T03:00:00Z\n", encoding="utf-8")
    assert read_state(tmp_path) == {"exit_code": "2", "started_at": "2026-11-25T03:00:00Z"}
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_jobscript.py tests/unit/test_transfer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.remote.jobscript'`.

- [ ] **Step 3: Write** `src/qchem_workbench/remote/scripts/qcw-ws.sh`

Add these lines to `.gitattributes` first, so the scripts keep LF line endings on Windows checkouts:

```
src/qchem_workbench/remote/scripts/* text eol=lf
```

```sh
#!/bin/sh
# qcw-ws.sh: starts, checks and cancels one qchem-workbench job on a Linux workstation.
# The job folder is the folder that holds this file. Usage: sh qcw-ws.sh start|status|cancel
JOB=$(cd "$(dirname "$0")" && pwd)
STATE="$JOB/qcw-state"
case "${1:-}" in
start)
  mkdir -p "$STATE" "$JOB/output"
  # setsid makes the job the leader of its own process group, so cancel can stop all of it,
  # and nohup keeps it running after the SSH channel closes.
  setsid nohup sh "$JOB/job.sh" > "$STATE/job.log" 2>&1 < /dev/null &
  echo $! > "$STATE/pid"
  echo "started $!"
  ;;
status)
  if [ -f "$STATE/exit_code" ]; then
    echo "exited $(cat "$STATE/exit_code")"
  elif [ -f "$STATE/cancelled" ]; then
    echo "cancelled"
  elif [ -f "$STATE/pid" ] && kill -0 "$(cat "$STATE/pid")" 2>/dev/null; then
    echo "running $(cat "$STATE/pid")"
  else
    echo "vanished"
  fi
  ;;
cancel)
  touch "$STATE/cancelled"
  if [ -f "$STATE/pid" ]; then
    kill -TERM -- "-$(cat "$STATE/pid")" 2>/dev/null || kill -TERM "$(cat "$STATE/pid")" 2>/dev/null
  fi
  if command -v docker >/dev/null 2>&1; then
    docker rm -f "qcw-$(basename "$JOB")" >/dev/null 2>&1
  fi
  echo "cancelled"
  ;;
*)
  echo "usage: sh qcw-ws.sh start|status|cancel" >&2
  exit 64
  ;;
esac
```

- [ ] **Step 4: Write** `src/qchem_workbench/remote/jobscript.py`

```python
"""The batch script for a Slurm job and the launch script for a workstation job.

Both record in qcw-state/ when the job started and finished and the runner's exit code, so the
workbench can reconcile a job from its folder when the scheduler no longer knows it. Both exit 0
when the runner exits 0 (completed result) or 2 (failed calculation), so Slurm reports a job
that finished as COMPLETED, as the local executor does.
"""

from dataclasses import dataclass
from importlib import resources
from typing import Literal

from ..core.bundle import EngineImage
from ..jobs.targets import SlurmConfig
from .commands import STATE_DIR, job_dir, job_name

STAMP = "date -u +%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class RunSpec:
    job_id: str
    root: str
    cpus: int
    image: EngineImage | None
    engine: Literal["real", "stub"]
    runtime: Literal["apptainer", "docker"]
    modules: tuple[str, ...] = ()
    isolate_network: bool = True
    gpu: str | None = None  # None, "all", or a device index
    stub_seconds: int = 5


def _apptainer(spec: RunSpec, directory: str) -> str:
    assert spec.image is not None
    parts = ["apptainer", "run", "--containall", "--cleanenv"]
    if spec.isolate_network:
        parts += ["--net", "--network", "none"]
    if spec.gpu is not None:
        parts.append("--nv")
        if spec.gpu != "all":
            parts += ["--env", f"CUDA_VISIBLE_DEVICES={spec.gpu}"]
    parts += ["--bind", f"{directory}:/bundle", "--bind", f"{spec.root}/cache:/cache",
              "--env", f"OMP_NUM_THREADS={spec.cpus}",
              "--env", f"QCW_IMAGE_REFERENCE={spec.image.reference}",
              "--env", f"QCW_IMAGE_DIGEST={spec.image.digest}",
              spec.image.reference, "/bundle"]
    return " ".join(parts)


def _docker(spec: RunSpec, directory: str) -> str:
    assert spec.image is not None
    parts = ["docker", "run", "--rm", "--name", job_name(spec.job_id),
             "--label", f"qcw.job_id={spec.job_id}", "--network", "none",
             "--user", '"$(id -u):$(id -g)"', "-v", f"{directory}:/bundle",
             "-v", "qcw-cupy-cache:/cache", "--cpus", str(spec.cpus),
             "-e", f"OMP_NUM_THREADS={spec.cpus}",
             "-e", f"QCW_IMAGE_REFERENCE={spec.image.reference}",
             "-e", f"QCW_IMAGE_DIGEST={spec.image.digest}"]
    if spec.gpu is not None:
        parts += ["--gpus", "all" if spec.gpu == "all" else f"device={spec.gpu}"]
    return " ".join([*parts, spec.image.digest, "/bundle"])


def _body(spec: RunSpec, *, slurm: bool) -> list[str]:
    directory = job_dir(spec.root, spec.job_id)
    real = spec.engine == "real"
    folders = '"$STATE" "$JOB/output"'
    if real and spec.runtime == "apptainer":
        folders += f" {spec.root}/cache"
    lines = [f"JOB={directory}", f'STATE="$JOB/{STATE_DIR}"', f"mkdir -p {folders}"]
    if slurm:
        lines.append('echo "${SLURM_JOB_ID:-}" > "$STATE/slurm_job_id"')
    lines.append(f'{STAMP} > "$STATE/started_at"')
    if real:
        lines += [f"module load {m}" for m in spec.modules]
        lines.append(_apptainer(spec, directory) if spec.runtime == "apptainer"
                     else _docker(spec, directory))
    else:
        lines.append(f"sleep {spec.stub_seconds}")
    lines += [
        "rc=$?",
        'echo "$rc" > "$STATE/exit_code"',
        f'{STAMP} > "$STATE/finished_at"',
        "# The runner exits 0 for a completed result and 2 for a failed calculation; both mean it",
        "# finished and wrote output/result.json, which the workbench reads.",
        'if [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]; then exit 0; fi',
        'exit "$rc"',
    ]
    return lines


def slurm_script(spec: RunSpec, slurm: SlurmConfig, *, begin_seconds: int | None, gpus: int,
                 version: str) -> str:
    directory = job_dir(spec.root, spec.job_id)
    header = ["#!/bin/bash",
              f"#SBATCH --job-name={job_name(spec.job_id)}",
              f"#SBATCH --output={directory}/{STATE_DIR}/slurm-%j.out",
              f"#SBATCH --chdir={directory}",
              "#SBATCH --nodes=1",
              "#SBATCH --ntasks=1",
              f"#SBATCH --cpus-per-task={spec.cpus}",
              f"#SBATCH --time={slurm.time_limit}"]
    if slurm.mem_per_job:
        header.append(f"#SBATCH --mem={slurm.mem_per_job}")
    if slurm.partition:
        header.append(f"#SBATCH --partition={slurm.partition}")
    if slurm.account:
        header.append(f"#SBATCH --account={slurm.account}")
    if gpus:
        kind = f"{slurm.gpu_type}:" if slurm.gpu_type else ""
        header.append(f"#SBATCH --gres=gpu:{kind}{gpus}")
    if begin_seconds:
        # Relative, so the cluster's time zone does not matter (sbatch --begin "now+count").
        header.append(f"#SBATCH --begin=now+{begin_seconds}")
    if slurm.mail is not None:
        header.append(f"#SBATCH --mail-type={','.join(slurm.mail.types)}")
        header.append(f"#SBATCH --mail-user={slurm.mail.user}")
    header += [f"#SBATCH {d}" for d in slurm.extra_directives]
    header.append(f"# Written by qchem-workbench {version} for job {spec.job_id}.")
    return "\n".join([*header, *_body(spec, slurm=True)]) + "\n"


def workstation_script(spec: RunSpec, *, version: str) -> str:
    header = ["#!/bin/sh", f"# Written by qchem-workbench {version} for job {spec.job_id}."]
    return "\n".join([*header, *_body(spec, slurm=False)]) + "\n"


def ws_helper() -> str:
    return (resources.files("qchem_workbench.remote") / "scripts" / "qcw-ws.sh").read_text(
        encoding="utf-8")
```

- [ ] **Step 5: Write** `src/qchem_workbench/remote/transfer.py`

```python
"""The tar archives that carry a job to and from its remote folder (docs/decisions.md, "Remote
commands"). Stage-in sends the bundle and the scripts. Stage-out brings back only output/ and
qcw-state/, as regular files and folders inside the job folder, up to a size limit."""

import io
import tarfile
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from .commands import OUTPUT_DIR, STATE_DIR

# Provisional: results and engine logs are a few megabytes; a larger archive is refused rather
# than extracted.
MAX_STAGE_OUT_BYTES = 512 * 2**20
_KEPT = ((OUTPUT_DIR,), (STATE_DIR,))


class StageOutRefused(ValueError):
    """The archive from the remote host holds something the workbench does not extract."""


def pack_stage_in(files: Mapping[str, tuple[bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for folder in (OUTPUT_DIR, STATE_DIR):
            info = tarfile.TarInfo(folder)
            info.type, info.mode = tarfile.DIRTYPE, 0o755
            archive.addfile(info)
        for name, (data, mode) in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            archive.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def unpack_stage_out(data: bytes, bundle_dir: Path, *,
                     max_bytes: int = MAX_STAGE_OUT_BYTES) -> list[str]:
    if len(data) > max_bytes:
        raise StageOutRefused(f"the output archive has {len(data)} bytes, more than the limit "
                              f"of {max_bytes} bytes")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        kept = []
        for member in archive.getmembers():
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise StageOutRefused(f"archive member {member.name!r} is not a plain "
                                      "relative path")
            if not (member.isfile() or member.isdir()):
                raise StageOutRefused(f"archive member {member.name!r} is not a file or a "
                                      "folder")
            if path.parts[:1] in _KEPT:
                kept.append(member)
        archive.extractall(bundle_dir, members=kept, filter="data")
    return sorted(m.name for m in kept if m.isfile())


def read_state(bundle_dir: Path) -> dict[str, str]:
    """The small state files the job script writes (exit_code, started_at, finished_at,
    slurm_job_id, pid), without the Slurm output log."""
    folder = Path(bundle_dir) / STATE_DIR
    if not folder.is_dir():
        return {}
    return {p.name: p.read_text(encoding="utf-8", errors="replace").strip()
            for p in sorted(folder.iterdir()) if p.is_file() and not p.name.endswith(".out")
            and p.name != "job.log"}
```

- [ ] **Step 6: Check that the scripts are packaged**

Hatch includes every file under `src/qchem_workbench` in the wheel unless Plan 2b added an explicit include list; if it did, add `"src/qchem_workbench/remote/scripts/*"` to it.

Run: `python -m uv build --wheel` and `python -c "import glob, zipfile; print([n for n in zipfile.ZipFile(sorted(glob.glob('dist/*.whl'))[-1]).namelist() if 'remote/scripts' in n])"`
Expected: `['qchem_workbench/remote/scripts/qcw-ws.sh']` (the guard joins it in Task 11).

- [ ] **Step 7: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_jobscript.py tests/unit/test_transfer.py -v`
Expected: all pass on Linux and macOS (the helper test needs `setsid`, which macOS lacks, so it is skipped there). On Windows the script test runs under Git for Windows' `sh` and the helper test is skipped.

- [ ] **Step 8: Commit**

```bash
git add .gitattributes pyproject.toml src/qchem_workbench/remote tests/unit/test_jobscript.py tests/unit/test_transfer.py
git commit -m "Write Slurm batch scripts and workstation launch scripts that record the runner's exit code, add the workstation helper, and move job folders as checked tar archives"
```

---

### Task 6: The loop thread and the fake cluster for tests

**Files:**
- Create: `src/qchem_workbench/remote/loop.py`, `tests/remote_fakes.py`, `tests/unit/test_fake_cluster.py`
- Modify: `tests/conftest.py` (the `cluster` and `workstation` fixtures)

**Interfaces:**
- Produces:
  - `LoopThread(name="qcw-ssh")` with `loop`, `submit(coro) -> concurrent.futures.Future`, `run(coro, timeout=None)`, `call_soon(fn, *args)`, `stop(timeout=5.0)`.
  - In `tests/remote_fakes.py`: `PASSWORD = "correct horse battery"`, `PASSCODE = "1"`, `REMOTE_ROOT = "/home/clg_test/qcw"`, `Call(at, via, command)`, `FakeJob`, and `FakeCluster(base, clock, *, user="clg_test", kind="slurm", duo=True, accounting=True)` with `start() -> int`, `stop()`, `port`, `host_key`, `path(remote) -> Path`, `job_folder(job_id) -> Path`, `calls`, `commands(via=None) -> list[str]`, `logins`, `jobs`, `refuse_logins`, `sbatch_error`, `accounting`, `interactive_keys`, `automation_keys`, `allow_interactive_key_login`, `drop_connections()`, `start_job(slurm_id)`, `finish(slurm_id, state="COMPLETED", *, runner_rc=0, write_result=True, exit_code=None)`, `forget_in_controller(slurm_id)`, `purge(slurm_id)`, `slurm_id_of(job_id) -> str`, `ws_finish(job_id, runner_rc=0, write_result=True)`, `ws_vanish(job_id)`, `probe_extra` (extra probe lines).
  - In `tests/conftest.py`: fixtures `remote_clock` (a `FakeClock`), `cluster` (a started Slurm `FakeCluster`) and `workstation` (a started workstation `FakeCluster` with `duo=False`).

The fake runs in its own `LoopThread`, so it behaves like a separate host: the workbench's hub talks to it over a real TCP connection on 127.0.0.1. Its file system is a folder: the remote path `/home/clg_test/qcw/jobs/x` is `<base>/home/clg_test/qcw/jobs/x`. Commands from an automation login pass through the guard check before they run; Task 11 makes that check run the real `qcw-remote-guard` script where `sh` exists.

- [ ] **Step 1: Write** `src/qchem_workbench/remote/loop.py`

```python
"""One asyncio event loop in a daemon thread.

The job manager and the API call executors from ordinary threads, and asyncssh needs an event
loop. The service runs every SSH connection on this one loop, and synchronous code hands it
coroutines with run(). A timeout cancels the coroutine, so a stalled remote command never
blocks the scheduler for longer than its timeout.
"""

import asyncio
import concurrent.futures
import threading
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class LoopThread:
    def __init__(self, name: str = "qcw-ssh"):
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro: Coroutine[Any, Any, T]) -> "concurrent.futures.Future[T]":
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def run(self, coro: Coroutine[Any, Any, T], timeout: float | None = None) -> T:
        if threading.current_thread() is self._thread:
            coro.close()
            raise RuntimeError("LoopThread.run was called on its own loop; await the coroutine")
        future = self.submit(coro)
        try:
            return future.result(timeout)
        except concurrent.futures.TimeoutError:
            future.cancel()
            raise TimeoutError(f"the operation took longer than {timeout} s") from None

    def call_soon(self, fn: Callable[..., Any], *args: Any) -> None:
        self.loop.call_soon_threadsafe(fn, *args)

    def stop(self, timeout: float = 5.0) -> None:
        if self.loop.is_closed():
            return

        async def cancel_all() -> None:
            tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        try:
            self.run(cancel_all(), timeout)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout)
        if not self._thread.is_alive():
            self.loop.close()
```

- [ ] **Step 2: Write** `tests/remote_fakes.py`

```python
"""A fake remote host for tests: an asyncssh server on 127.0.0.1 that behaves like a Slurm login
node (kind="slurm") or a Linux workstation (kind="ssh").

It accepts a password-then-Duo keyboard-interactive login (PASSWORD, then PASSCODE), public keys
listed in interactive_keys (when allow_interactive_key_login is set or duo is off) and public
keys listed in automation_keys, whose commands pass the automation guard first. It runs fake
mkdir, tar, sbatch, squeue, sacct, scontrol, scancel, the workstation helper and the probe on a
folder that stands for the remote file system, records every command with the test clock's
time, and lets a test start, finish, forget and purge Slurm jobs, drop every connection, and
refuse new logins. Finishing a job with a result writes the stand-in engine's result, so the
whole flow runs without an engine.
"""

import asyncio
import hashlib
import io
import re
import shlex
import tarfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import asyncssh

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle
from qchem_workbench.core.result import write_result
from qchem_workbench.executors.stub import stub_result
from qchem_workbench.remote.commands import (
    SACCT_FIELDS,
    SQUEUE_FORMAT,
    STATE_DIR,
    WS_HELPER,
    allowed_on_automation,
)
from qchem_workbench.remote.loop import LoopThread

PASSWORD = "correct horse battery"
PASSCODE = "1"
REMOTE_ROOT = "/home/clg_test/qcw"
DUO_NAME = "Duo two-factor login for clg_test"
DUO_INSTRUCTIONS = ("Enter a passcode or select one of the following options:\n\n"
                    " 1. Duo Push to XXX-XXX-1234")
DUO_PROMPT = "Passcode or option (1-1): "
_LISTED = {"PENDING", "CONFIGURING", "RUNNING", "COMPLETING", "SUSPENDED"}


@dataclass
class Call:
    at: datetime
    via: str  # "interactive" or "automation"
    command: str


@dataclass
class FakeJob:
    slurm_id: str
    name: str
    folder: str  # remote path of the job folder
    directives: dict[str, str]
    state: str = "PENDING"
    reason: str = "Priority"
    exit_code: str = "0:0"
    in_controller: bool = True
    in_accounting: bool = True


class _Server(asyncssh.SSHServer):
    def __init__(self, cluster: "FakeCluster"):
        self.cluster = cluster
        self.conn = None
        self.via = "interactive"

    def connection_made(self, conn):
        self.conn = conn

    def begin_auth(self, username):
        return True

    def public_key_auth_supported(self):
        return not self.cluster.refuse_logins

    def validate_public_key(self, username, key):
        c = self.cluster
        if key in c.automation_keys:
            self.via = "automation"
            return True
        if key in c.interactive_keys and (c.allow_interactive_key_login or not c.duo):
            self.via = "interactive"
            return True
        return False

    def password_auth_supported(self):
        return False

    def kbdint_auth_supported(self):
        return not self.cluster.refuse_logins

    def get_kbdint_challenge(self, username, lang, submethods):
        return ("", "", "", [("Password: ", False)])

    def validate_kbdint_response(self, username, responses):
        if responses == [PASSWORD]:
            if self.cluster.duo:
                return (DUO_NAME, DUO_INSTRUCTIONS, "", [(DUO_PROMPT, True)])
            return True
        return self.cluster.duo and responses == [PASSCODE]

    def auth_completed(self):
        self.cluster._via[self.conn] = self.via
        self.cluster.logins.append(self.via)


class FakeCluster:
    def __init__(self, base: Path, clock, *, user: str = "clg_test", kind: str = "slurm",
                 duo: bool = True, accounting: bool = True):
        self.base = Path(base)
        self.base.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.user, self.kind, self.duo, self.accounting = user, kind, duo, accounting
        self.host_key = asyncssh.generate_private_key("ssh-ed25519")
        self.interactive_keys: list = []
        self.automation_keys: list = []
        self.allow_interactive_key_login = False
        self.refuse_logins = False
        self.calls: list[Call] = []
        self.logins: list[str] = []
        self.jobs: dict[str, FakeJob] = {}
        self.ws_jobs: dict[str, str] = {}  # remote job folder -> "running" or "cancelled"
        self.probe_extra: list[str] = []
        self.sbatch_error: str | None = None  # set to make sbatch refuse every job
        self.guard_root = REMOTE_ROOT
        self._next_id = 4242
        self._via: dict = {}
        self._loop = LoopThread("fake-cluster")
        self._server = None
        self.port: int | None = None

    # Life cycle ---------------------------------------------------------------------------

    def start(self) -> int:
        async def start():
            self._server = await asyncssh.create_server(
                lambda: _Server(self), "127.0.0.1", 0, server_host_keys=[self.host_key],
                process_factory=self._process, encoding=None)
            return self._server.sockets[0].getsockname()[1]
        self.port = self._loop.run(start(), 10)
        return self.port

    def stop(self) -> None:
        async def stop():
            for conn in list(self._via):
                conn.abort()
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()
        try:
            self._loop.run(stop(), 10)
        finally:
            self._loop.stop()

    def drop_connections(self) -> None:
        """Every open connection breaks, as when a laptop loses its network."""
        async def drop():
            for conn in list(self._via):
                conn.abort()
            self._via.clear()
            await asyncio.sleep(0.05)
        self._loop.run(drop(), 5)

    # Paths and records --------------------------------------------------------------------

    def path(self, remote: str) -> Path:
        return self.base / remote.lstrip("/")

    def job_folder(self, job_id: str) -> Path:
        return self.path(f"{REMOTE_ROOT}/jobs/{job_id}")

    def commands(self, via: str | None = None) -> list[str]:
        return [c.command for c in self.calls if via is None or c.via == via]

    def slurm_id_of(self, job_id: str) -> str:
        return next(j.slurm_id for j in self.jobs.values() if j.name == f"qcw-{job_id}")

    # Slurm control ------------------------------------------------------------------------

    def _state_dir(self, job: FakeJob) -> Path:
        folder = self.path(job.folder) / STATE_DIR
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def start_job(self, slurm_id: str) -> None:
        job = self.jobs[slurm_id]
        job.state, job.reason = "RUNNING", "None"
        state = self._state_dir(job)
        (state / "slurm_job_id").write_text(f"{slurm_id}\n", encoding="utf-8")
        (state / "started_at").write_text(f"{self.clock():%Y-%m-%dT%H:%M:%SZ}\n",
                                          encoding="utf-8")

    def _write_result(self, folder: Path) -> None:
        bundle = JobBundle.read(folder)
        out = folder / OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        write_result(out / RESULT_FILE, stub_result(bundle, self.clock()))

    def finish(self, slurm_id: str, state: str = "COMPLETED", *, runner_rc: int | None = 0,
               write_result: bool = True, exit_code: str | None = None) -> None:
        """End a job in `state`. runner_rc is what the job script recorded (None when Slurm
        killed the script before the runner returned)."""
        job = self.jobs[slurm_id]
        if job.state == "PENDING":
            self.start_job(slurm_id)
        folder = self.path(job.folder)
        if runner_rc is not None:
            (self._state_dir(job) / "exit_code").write_text(f"{runner_rc}\n", encoding="utf-8")
            if write_result and runner_rc in (0, 2):
                self._write_result(folder)
        job.state = state
        job.reason = {"TIMEOUT": "None", "FAILED": "NonZeroExitCode"}.get(state, "None")
        job.exit_code = exit_code or {"COMPLETED": "0:0", "TIMEOUT": "0:15",
                                      "OUT_OF_MEMORY": "0:125"}.get(state, "1:0")

    def forget_in_controller(self, slurm_id: str) -> None:
        """The controller no longer lists the job (after MinJobAge); accounting still has it."""
        self.jobs[slurm_id].in_controller = False

    def purge(self, slurm_id: str) -> None:
        """Neither the controller nor accounting knows the job any more."""
        self.jobs[slurm_id].in_controller = False
        self.jobs[slurm_id].in_accounting = False

    # Workstation control ------------------------------------------------------------------

    def ws_finish(self, job_id: str, runner_rc: int = 0, write_result: bool = True) -> None:
        folder = self.job_folder(job_id)
        (folder / STATE_DIR).mkdir(parents=True, exist_ok=True)
        (folder / STATE_DIR / "exit_code").write_text(f"{runner_rc}\n", encoding="utf-8")
        if write_result and runner_rc in (0, 2):
            self._write_result(folder)
        self.ws_jobs.pop(f"{REMOTE_ROOT}/jobs/{job_id}", None)

    def ws_vanish(self, job_id: str) -> None:
        """The job's process ended without recording an exit code (the machine restarted)."""
        self.ws_jobs.pop(f"{REMOTE_ROOT}/jobs/{job_id}", None)

    # Commands -----------------------------------------------------------------------------

    def guard_allows(self, command: str) -> bool:
        """Task 11 replaces this with a run of the real qcw-remote-guard script where sh
        exists; until then the Python grammar decides."""
        return allowed_on_automation(command.split(" "), self.guard_root, self.user)

    async def _process(self, process) -> None:
        conn = process.get_extra_info("connection")
        via = self._via.get(conn, "interactive")
        command = process.command or ""
        try:
            argv = shlex.split(command)
        except ValueError:
            argv = [command]
        stdin = b""
        if argv[:2] in (["tar", "-xf"], ["sh", "-c"]) or argv[:2] == ["docker", "load"]:
            stdin = await process.stdin.read()
        if via == "automation" and not self.guard_allows(command):
            self.calls.append(Call(self.clock(), via, "REFUSED " + command))
            process.stderr.write(b"qcw-remote-guard: refused: not an allowed command\n")
            process.exit(126)
            return
        self.calls.append(Call(self.clock(), via, command))
        try:
            out, err, rc = self._dispatch(argv, stdin)
        except Exception as exc:  # a bug in the fake shows up as a failed command
            out, err, rc = b"", f"fake cluster error: {type(exc).__name__}: {exc}\n", 70
        process.stdout.write(out)
        process.stderr.write(err.encode())
        process.exit(rc)

    def _dispatch(self, argv: list[str], stdin: bytes) -> tuple[bytes, str, int]:
        match argv:
            case ["mkdir", "-p", path]:
                self.path(path).mkdir(parents=True, exist_ok=True)
                return b"", "", 0
            case ["tar", "-xf", "-", "-C", path]:
                target = self.path(path)
                if not target.is_dir():
                    return b"", f"tar: {path}: Cannot open: No such file or directory\n", 2
                with tarfile.open(fileobj=io.BytesIO(stdin)) as archive:
                    archive.extractall(target, filter="data")
                return b"", "", 0
            case ["tar", "-cf", "-", "-C", path, *members]:
                return self._tar_out(path, members)
            case ["sbatch", "--parsable", script]:
                return self._sbatch(script)
            case ["squeue", "-u", user, "-h", "-o", fmt] if fmt == SQUEUE_FORMAT:
                lines = [f"{j.slurm_id}:{j.name}:{j.state}:{j.reason}\n"
                         for j in self.jobs.values()
                         if j.in_controller and j.state in _LISTED and user == self.user]
                return "".join(lines).encode(), "", 0
            case ["sacct", "-j", ids, "-X", "-n", "-P", "-o", fields] if fields == SACCT_FIELDS:
                if not self.accounting:
                    return b"", "sacct: error: Slurm accounting storage is disabled\n", 1
                lines = [f"{j.slurm_id}|{j.name}|{j.state}|{j.exit_code}|{j.reason}\n"
                         for i in ids.split(",") if (j := self.jobs.get(i)) and j.in_accounting]
                return "".join(lines).encode(), "", 0
            case ["scontrol", "-o", "show", "job", slurm_id]:
                job = self.jobs.get(slurm_id)
                if job is None or not job.in_controller:
                    return b"", "slurm_load_jobs error: Invalid job id specified\n", 1
                return (f"JobId={job.slurm_id} JobName={job.name} UserId={self.user}(3001) "
                        f"JobState={job.state} Reason={job.reason} ExitCode={job.exit_code}\n"
                        ).encode(), "", 0
            case ["scancel", slurm_id]:
                job = self.jobs.get(slurm_id)
                if job is None:
                    return b"", f"scancel: error: Invalid job id {slurm_id}\n", 1
                if job.state in _LISTED:
                    job.state, job.reason = "CANCELLED", "None"
                return b"", "", 0
            case ["sh", helper, verb] if helper.endswith("/" + WS_HELPER):
                return self._ws(helper.rsplit("/", 1)[0], verb)
            case ["bash", "-lc", script] if script.startswith("# qcw-probe"):
                return self._probe(script)
            case ["sha256sum", path]:
                digest = hashlib.sha256(self.path(path).read_bytes()).hexdigest()
                return f"{digest}  {path}\n".encode(), "", 0
        return b"", f"bash: {argv[0] if argv else ''}: command not found\n", 127

    def _tar_out(self, path: str, members: list[str]) -> tuple[bytes, str, int]:
        folder = self.path(path)
        buf, errors = io.BytesIO(), ""
        with tarfile.open(fileobj=buf, mode="w") as archive:
            for member in members:
                if (folder / member).exists():
                    archive.add(folder / member, arcname=member)
                else:
                    errors += f"tar: {member}: Cannot stat: No such file or directory\n"
        return buf.getvalue(), errors, 2 if errors else 0

    def _sbatch(self, script: str) -> tuple[bytes, str, int]:
        if self.sbatch_error is not None:
            return b"", self.sbatch_error, 1
        local = self.path(script)
        if not local.is_file():
            return b"", f"sbatch: error: Unable to open file {script}\n", 1
        directives = {}
        for line in local.read_text(encoding="utf-8").splitlines():
            if line.startswith("#SBATCH --"):
                key, _, value = line[len("#SBATCH "):].partition("=")
                directives[key] = value
        slurm_id = str(self._next_id)
        self._next_id += 1
        self.jobs[slurm_id] = FakeJob(
            slurm_id=slurm_id, name=directives.get("--job-name", "job"),
            folder=script.rsplit("/", 1)[0], directives=directives,
            reason="BeginTime" if "--begin" in directives else "Priority")
        return f"{slurm_id}\n".encode(), "", 0

    def _ws(self, folder: str, verb: str) -> tuple[bytes, str, int]:
        local = self.path(folder)
        if not local.is_dir():
            return b"", f"sh: 0: cannot open {folder}/{WS_HELPER}: No such file\n", 2
        state = local / STATE_DIR
        state.mkdir(exist_ok=True)
        if verb == "start":
            self.ws_jobs[folder] = "running"
            (state / "pid").write_text("777\n", encoding="utf-8")
            return b"started 777\n", "", 0
        if verb == "cancel":
            (state / "cancelled").write_text("", encoding="utf-8")
            self.ws_jobs.pop(folder, None)
            return b"cancelled\n", "", 0
        if (state / "exit_code").is_file():
            code = (state / "exit_code").read_text(encoding="utf-8").strip()
            return f"exited {code}\n".encode(), "", 0
        if (state / "cancelled").is_file():
            return b"cancelled\n", "", 0
        if self.ws_jobs.get(folder) == "running":
            return b"running 777\n", "", 0
        return b"vanished\n", "", 0

    def _probe(self, script: str) -> tuple[bytes, str, int]:
        lines = [f"user={self.user}", "cpus=32"]
        tools = (["sbatch", "squeue", "sacct", "scancel", "scontrol", "tar", "apptainer",
                  "setsid"] if self.kind == "slurm"
                 else ["tar", "docker", "apptainer", "setsid", "nvidia-smi"])
        lines += [f"tool={t}" for t in tools]
        if self.kind == "ssh":
            lines += ["gpu=0", "gpu=1"]
        match = re.search(r"stat -c %s:%Y (\S+)\)", script)
        if match and self.path(match.group(1)).is_file():
            image = self.path(match.group(1))
            lines.append(f"image_stat={image.stat().st_size}:{int(image.stat().st_mtime)}")
            digest_file = image.with_name(image.name + ".digest")
            if digest_file.is_file():
                lines.append(f"image_digest={digest_file.read_text(encoding='utf-8').strip()}")
        lines += self.probe_extra
        return ("\n".join(lines) + "\n").encode(), "", 0
```

- [ ] **Step 3: Add the fixtures to `tests/conftest.py`**

Append:

```python
# Remote-target fixtures (Plan 3) -------------------------------------------------------------

@pytest.fixture
def remote_clock():
    return FakeClock()


@pytest.fixture
def cluster(tmp_path, remote_clock):
    """A started fake Slurm login node with a password-then-Duo login."""
    from remote_fakes import FakeCluster

    fake = FakeCluster(tmp_path / "remote", remote_clock)
    fake.start()
    yield fake
    fake.stop()


@pytest.fixture
def workstation(tmp_path, remote_clock):
    """A started fake Linux workstation with a password login and no Duo."""
    from remote_fakes import FakeCluster

    fake = FakeCluster(tmp_path / "workstation", remote_clock, user="alex", kind="ssh",
                       duo=False)
    fake.start()
    yield fake
    fake.stop()
```

pytest puts the folder of the root `conftest.py` (`tests/`) on `sys.path`, so `from remote_fakes import FakeCluster` works from every test folder.

- [ ] **Step 4: Write the tests of the fake itself** `tests/unit/test_fake_cluster.py`

These few tests pin the fake's behaviour that later tests rely on.

```python
import asyncio

import asyncssh

from remote_fakes import DUO_NAME, PASSCODE, PASSWORD, REMOTE_ROOT


async def _login(cluster, answers):
    seen = []

    class Client(asyncssh.SSHClient):
        def kbdint_auth_requested(self):
            return ""

        def kbdint_challenge_received(self, name, instructions, lang, prompts):
            seen.append(name)
            return [answers[p] for p, _ in prompts] if prompts else []

    conn, _ = await asyncssh.create_connection(
        Client, "127.0.0.1", cluster.port, username=cluster.user,
        known_hosts=([cluster.host_key.convert_to_public()], [], []), client_keys=None,
        agent_path=None, config=None, preferred_auth="keyboard-interactive")
    return conn, seen


def test_the_fake_asks_for_a_password_and_then_a_duo_passcode(cluster):
    async def go():
        conn, seen = await _login(cluster, {"Password: ": PASSWORD,
                                            "Passcode or option (1-1): ": PASSCODE})
        conn.close()
        return seen
    assert asyncio.run(go()) == ["", DUO_NAME]
    assert cluster.logins == ["interactive"]


def test_a_submitted_job_is_listed_as_pending_until_it_finishes(cluster):
    job_dir = f"{REMOTE_ROOT}/jobs/0f8fad5b-d9cb-469f-a165-70867728950e"
    cluster.path(job_dir).mkdir(parents=True)
    (cluster.path(job_dir) / "job.sh").write_text(
        "#!/bin/bash\n#SBATCH --job-name=qcw-0f8fad5b-d9cb-469f-a165-70867728950e\n",
        encoding="utf-8")

    async def go():
        conn, _ = await _login(cluster, {"Password: ": PASSWORD,
                                         "Passcode or option (1-1): ": PASSCODE})
        submitted = await conn.run(f"sbatch --parsable {job_dir}/job.sh")
        listed = await conn.run("squeue -u clg_test -h -o %i:%j:%T:%r")
        conn.close()
        return submitted.stdout, listed.stdout
    out, listed = asyncio.run(go())
    assert out == "4242\n"
    assert listed == "4242:qcw-0f8fad5b-d9cb-469f-a165-70867728950e:PENDING:Priority\n"


def test_a_command_the_fake_does_not_know_exits_with_127(cluster):
    async def go():
        conn, _ = await _login(cluster, {"Password: ": PASSWORD,
                                         "Passcode or option (1-1): ": PASSCODE})
        result = await conn.run("rm -rf /")
        conn.close()
        return result.exit_status
    assert asyncio.run(go()) == 127
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_fake_cluster.py -v`
Expected: 3 passed, on Windows, macOS and Linux.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/remote/loop.py tests/remote_fakes.py tests/conftest.py tests/unit/test_fake_cluster.py
git commit -m "Add the SSH loop thread and a fake Slurm login node and workstation, served by asyncssh on 127.0.0.1, for testing remote targets without a cluster"
```

---

### Task 7: Login prompts, host keys and the SSH session

**Files:**
- Create: `src/qchem_workbench/remote/auth.py`, `src/qchem_workbench/remote/hostkeys.py`, `src/qchem_workbench/remote/session.py`, `tests/unit/test_auth_broker.py`, `tests/unit/test_hostkeys.py`, `tests/unit/test_remote_session.py`

**Interfaces:**
- Consumes: `LoopThread`, `FakeCluster` (Task 6), `utc_now` (`storage/folders.py`), `new_id`.
- Produces:
  - `remote.auth`: `PromptKind = Literal["keyboard_interactive", "password", "passphrase", "host_key"]`; `PromptField(text, echo)`; `HostKeyInfo(host, port, algorithm, fingerprint)`; `AuthPrompt(prompt_id, target, kind, name, instructions, fields, host_key, requested_by, created_at, expires_at)`; `AuthCancelled(Exception)`; `AuthBroker(*, clock=utc_now, timeout_seconds=300.0)` with `ask(...)` (coroutine), `pending(target=None) -> list[AuthPrompt]`, `get(prompt_id) -> AuthPrompt`, `respond(prompt_id, responses)`, `answer_host_key(prompt_id, accept)`, `cancel(prompt_id, reason)`, `cancel_target(target, reason)`, `listeners: list[Callable[[str], None]]`.
  - `remote.hostkeys`: `HostKeys(path, user_known_hosts=None)` with `check(host, port, key) -> "trusted" | "unknown" | "changed"`, `trust(host, port, key)`, `forget(host, port) -> bool`, `fingerprints(host, port) -> list[str]`.
  - `remote.session`: `Endpoint(host, port, username, identity_file=None, use_agent=True, use_ssh_config=True, unattended=False, load_default_keys=True, family="any")`; `CommandResult(exit_status, stdout, stderr, via)` with `text`; `SessionClosed(Exception)`; `ConnectFailed(Exception)`; `SshSession(target, role, endpoint, broker, hostkeys, *, on_change=None, clock=utc_now)` with `state`, `last_error`, `connected_since`, `met_prompt`, `open(requested_by)` (coroutine), `run(command, *, input=None, timeout)` (coroutine), `close()` (coroutine); `KEEPALIVE_SECONDS = 30.0`, `KEEPALIVE_COUNT = 4`, `LOGIN_TIMEOUT_SECONDS = 420.0`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_auth_broker.py`

```python
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.remote.auth import AuthBroker, AuthCancelled, PromptField
from qchem_workbench.remote.loop import LoopThread

NOW = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


@pytest.fixture
def loop():
    thread = LoopThread("test-auth")
    yield thread
    thread.stop()


def _ask(loop, broker, **fields):
    return loop.submit(broker.ask("hpc", "keyboard_interactive", requested_by="interface",
                                  name="Duo two-factor login",
                                  fields=(PromptField("Passcode or option (1-1): ", True),),
                                  **fields))


def _wait_for_prompt(broker):
    for _ in range(200):
        if broker.pending():
            return broker.pending()[0]
        time.sleep(0.01)
    raise AssertionError("no prompt appeared")


def test_a_prompt_waits_for_the_answer_from_another_thread(loop):
    broker = AuthBroker(clock=lambda: NOW)
    future = _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    assert (prompt.target, prompt.kind, prompt.name, prompt.requested_by) == (
        "hpc", "keyboard_interactive", "Duo two-factor login", "interface")
    assert prompt.expires_at == NOW + timedelta(seconds=300)
    threading.Thread(target=broker.respond, args=(prompt.prompt_id, ["1"])).start()
    assert future.result(5) == ["1"]
    assert broker.pending() == []


def test_an_answer_with_the_wrong_number_of_fields_is_refused(loop):
    broker = AuthBroker()
    _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    with pytest.raises(ValueError, match="1 answer"):
        broker.respond(prompt.prompt_id, ["1", "2"])
    broker.cancel(prompt.prompt_id, "test over")


def test_a_cancelled_prompt_raises_auth_cancelled_with_the_reason(loop):
    broker = AuthBroker()
    future = _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    broker.cancel(prompt.prompt_id, "you cancelled the login to hpc")
    with pytest.raises(AuthCancelled, match="you cancelled the login to hpc"):
        future.result(5)


def test_an_unanswered_prompt_expires_after_its_timeout(loop):
    broker = AuthBroker(timeout_seconds=0.2)
    future = _ask(loop, broker)
    with pytest.raises(AuthCancelled, match="was not answered within 0.2 s"):
        future.result(5)
    assert broker.pending() == []


def test_listeners_hear_the_target_when_a_prompt_appears_and_when_it_closes(loop):
    broker = AuthBroker()
    heard = []
    broker.listeners.append(heard.append)
    future = _ask(loop, broker)
    prompt = _wait_for_prompt(broker)
    broker.respond(prompt.prompt_id, ["1"])
    future.result(5)
    assert heard == ["hpc", "hpc"]


def test_answering_an_unknown_prompt_raises_key_error():
    with pytest.raises(KeyError):
        AuthBroker().respond("no-such-prompt", ["x"])
```

`tests/unit/test_hostkeys.py`:

```python
import asyncssh

from qchem_workbench.remote.hostkeys import HostKeys

KEY = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()
OTHER = asyncssh.generate_private_key("ssh-ed25519").convert_to_public()


def test_an_unknown_host_becomes_trusted_after_trust_and_the_file_uses_openssh_format(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    assert keys.check("hpc.example.org", 22, KEY) == "unknown"
    keys.trust("hpc.example.org", 22, KEY)
    assert keys.check("hpc.example.org", 22, KEY) == "trusted"
    line = (tmp_path / "known_hosts").read_text(encoding="utf-8").strip()
    assert line == "hpc.example.org " + " ".join(
        KEY.export_public_key().decode().split()[:2])


def test_a_non_standard_port_is_written_in_brackets(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("127.0.0.1", 2222, KEY)
    assert (tmp_path / "known_hosts").read_text(encoding="utf-8").startswith("[127.0.0.1]:2222 ")


def test_a_different_key_for_a_known_host_is_reported_as_changed(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("hpc.example.org", 22, KEY)
    assert keys.check("hpc.example.org", 22, OTHER) == "changed"


def test_the_researchers_own_known_hosts_file_is_read_but_never_written(tmp_path):
    own = tmp_path / "ssh_known_hosts"
    own.write_text("hpc.example.org " + KEY.export_public_key().decode(), encoding="utf-8")
    before = own.read_bytes()
    keys = HostKeys(tmp_path / "known_hosts", user_known_hosts=own)
    assert keys.check("hpc.example.org", 22, KEY) == "trusted"
    keys.forget("hpc.example.org", 22)
    assert own.read_bytes() == before


def test_forgetting_a_host_removes_only_its_lines(tmp_path):
    keys = HostKeys(tmp_path / "known_hosts")
    keys.trust("hpc.example.org", 22, KEY)
    keys.trust("ws.example.org", 22, OTHER)
    assert keys.forget("hpc.example.org", 22) is True
    assert keys.check("hpc.example.org", 22, KEY) == "unknown"
    assert keys.check("ws.example.org", 22, OTHER) == "trusted"
```

`tests/unit/test_remote_session.py`:

```python
import logging
import threading
import time

import asyncssh
import pytest

from qchem_workbench.remote.auth import AuthBroker
from qchem_workbench.remote.hostkeys import HostKeys
from qchem_workbench.remote.loop import LoopThread
from qchem_workbench.remote.session import Endpoint, SessionClosed, SshSession
from remote_fakes import DUO_NAME, DUO_PROMPT, PASSCODE, PASSWORD


@pytest.fixture
def env(tmp_path, cluster):
    loop = LoopThread("test-session")
    broker = AuthBroker()
    keys = HostKeys(tmp_path / "known_hosts")
    yield loop, broker, keys, cluster
    loop.stop()


def _endpoint(cluster, **fields):
    return Endpoint(host="127.0.0.1", port=cluster.port, username=cluster.user, use_agent=False,
                    use_ssh_config=False, load_default_keys=False, **fields)


def _answer(broker, answers, seen, stop):
    """Answer prompts the way the browser would, recording what each one asked."""
    while not stop.is_set():
        for prompt in broker.pending():
            seen.append((prompt.kind, prompt.name, [f.text for f in prompt.fields]))
            if prompt.kind == "host_key":
                broker.answer_host_key(prompt.prompt_id, answers.get("host_key", True))
            else:
                broker.respond(prompt.prompt_id, [answers[f.text] for f in prompt.fields])
        time.sleep(0.01)


def _open(loop, session, broker, answers):
    seen, stop = [], threading.Event()
    thread = threading.Thread(target=_answer, args=(broker, answers, seen, stop), daemon=True)
    thread.start()
    try:
        loop.run(session.open("interface"), 20)
    finally:
        stop.set()
        thread.join()
    return seen


ANSWERS = {"Password: ": PASSWORD, DUO_PROMPT: PASSCODE}


def test_a_first_login_asks_for_the_host_key_then_the_password_then_duo(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    seen = _open(loop, session, broker, ANSWERS)
    assert [s[0] for s in seen] == ["host_key", "keyboard_interactive", "keyboard_interactive"]
    assert seen[2][1:] == (DUO_NAME, [DUO_PROMPT])
    assert session.state == "open"
    assert keys.check("127.0.0.1", cluster.port, cluster.host_key.convert_to_public()) == "trusted"


def test_a_command_runs_over_the_open_session_and_reports_its_route(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    result = loop.run(session.run("squeue -u clg_test -h -o %i:%j:%T:%r", timeout=10), 15)
    assert (result.exit_status, result.text, result.via) == (0, "", "interactive")


def test_refusing_the_host_key_fails_the_login_and_trusts_nothing(env):
    loop, broker, keys, cluster = env
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, {**ANSWERS, "host_key": False})
    assert session.state == "closed"
    assert session.last_error == ("You did not trust the host key of 127.0.0.1, so the "
                                  "workbench did not connect.")
    assert keys.check("127.0.0.1", cluster.port, cluster.host_key.convert_to_public()) == "unknown"


def test_a_changed_host_key_is_refused_without_asking(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port,
               asyncssh.generate_private_key("ssh-ed25519").convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    seen = _open(loop, session, broker, ANSWERS)
    assert seen == []
    assert session.last_error.startswith("The host key of 127.0.0.1 has changed")


def test_a_wrong_password_fails_the_login_with_a_plain_message(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, {"Password: ": "wrong", DUO_PROMPT: PASSCODE})
    assert session.state == "closed"
    assert session.last_error == "The login to 127.0.0.1 as clg_test was refused."


def test_an_unattended_session_never_answers_a_prompt(env):
    loop, broker, keys, cluster = env
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive", _endpoint(cluster, unattended=True), broker,
                         keys)
    loop.run(session.open("service"), 20)
    assert broker.pending() == [] and session.state == "closed"
    assert session.met_prompt is True


def test_a_dropped_connection_closes_the_session_and_later_commands_raise(env):
    loop, broker, keys, cluster = env
    changes = []
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys,
                         on_change=lambda: changes.append(session.state))
    _open(loop, session, broker, ANSWERS)
    cluster.drop_connections()
    for _ in range(200):
        if session.state == "closed":
            break
        time.sleep(0.01)
    assert session.state == "closed"
    assert session.last_error == "The connection to 127.0.0.1 was lost."
    assert changes[-1] == "closed"
    with pytest.raises(SessionClosed):
        loop.run(session.run("squeue -u clg_test -h -o %i:%j:%T:%r", timeout=5), 10)


def test_an_encrypted_key_asks_for_its_passphrase_and_logs_in(env, tmp_path):
    loop, broker, keys, cluster = env
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "id_ed25519", passphrase="key secret")
    cluster.interactive_keys.append(key.convert_to_public())
    cluster.allow_interactive_key_login = True
    keys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    session = SshSession("hpc", "interactive",
                         _endpoint(cluster, identity_file=str(tmp_path / "id_ed25519")),
                         broker, keys)
    seen = _open(loop, session, broker, {"Passphrase for id_ed25519": "key secret"})
    assert seen == [("passphrase", "", ["Passphrase for id_ed25519"])]
    assert session.state == "open"


def test_no_answer_or_passphrase_is_ever_logged(env, tmp_path, caplog):
    loop, broker, keys, cluster = env
    caplog.set_level(logging.DEBUG)
    session = SshSession("hpc", "interactive", _endpoint(cluster), broker, keys)
    _open(loop, session, broker, ANSWERS)
    assert PASSWORD not in caplog.text
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_auth_broker.py tests/unit/test_hostkeys.py tests/unit/test_remote_session.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.remote.auth'`.

- [ ] **Step 3: Write** `src/qchem_workbench/remote/auth.py`

```python
"""Login prompts relayed to the browser (spec section 3: "the app passes the login prompt (for
example Duo) into the browser interface").

When an SSH login asks a question, the session calls AuthBroker.ask(), which records a pending
prompt and waits. The browser fetches the pending prompts and answers one; the answer goes
straight to the waiting login and is never stored, logged or sent anywhere else. A prompt
expires after timeout_seconds (provisional: 300 s).
"""

import asyncio
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from ..core.ids import new_id
from ..storage.folders import utc_now

PromptKind = Literal["keyboard_interactive", "password", "passphrase", "host_key"]


@dataclass(frozen=True)
class PromptField:
    text: str
    echo: bool  # False for a password: the browser masks what is typed


@dataclass(frozen=True)
class HostKeyInfo:
    host: str
    port: int
    algorithm: str
    fingerprint: str  # "SHA256:..."


@dataclass(frozen=True)
class AuthPrompt:
    prompt_id: str
    target: str
    kind: PromptKind
    name: str
    instructions: str
    fields: tuple[PromptField, ...]
    host_key: HostKeyInfo | None
    requested_by: str  # "interface", "cli" or "service"
    created_at: datetime
    expires_at: datetime


class AuthCancelled(Exception):
    """The prompt was cancelled, timed out, or its target was disconnected."""


class AuthBroker:
    def __init__(self, *, clock: Callable[[], datetime] = utc_now,
                 timeout_seconds: float = 300.0):
        self._clock = clock
        self.timeout_seconds = timeout_seconds
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[AuthPrompt, asyncio.AbstractEventLoop,
                                       asyncio.Future]] = {}
        self.listeners: list[Callable[[str], None]] = []

    async def ask(self, target: str, kind: PromptKind, *, requested_by: str, name: str = "",
                  instructions: str = "", fields: Sequence[PromptField] = (),
                  host_key: HostKeyInfo | None = None) -> list[str] | bool:
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        now = self._clock()
        prompt = AuthPrompt(prompt_id=new_id(), target=target, kind=kind, name=name,
                            instructions=instructions, fields=tuple(fields), host_key=host_key,
                            requested_by=requested_by, created_at=now,
                            expires_at=now + timedelta(seconds=self.timeout_seconds))
        with self._lock:
            self._pending[prompt.prompt_id] = (prompt, loop, future)
        self._announce(target)
        try:
            return await asyncio.wait_for(future, self.timeout_seconds)
        except TimeoutError:
            raise AuthCancelled(f"the login prompt for target {target} was not answered within "
                                f"{self.timeout_seconds:g} s") from None
        finally:
            with self._lock:
                self._pending.pop(prompt.prompt_id, None)
            self._announce(target)

    def pending(self, target: str | None = None) -> list[AuthPrompt]:
        with self._lock:
            prompts = [p for p, _, _ in self._pending.values()]
        return sorted((p for p in prompts if target is None or p.target == target),
                      key=lambda p: p.created_at)

    def get(self, prompt_id: str) -> AuthPrompt:
        with self._lock:
            return self._pending[prompt_id][0]

    def _settle(self, prompt_id: str, *, value=None, error: Exception | None = None) -> None:
        with self._lock:
            _, loop, future = self._pending[prompt_id]

        def settle() -> None:
            if not future.done():
                if error is not None:
                    future.set_exception(error)
                else:
                    future.set_result(value)
        loop.call_soon_threadsafe(settle)

    def respond(self, prompt_id: str, responses: Sequence[str]) -> None:
        prompt = self.get(prompt_id)
        if prompt.kind == "host_key":
            raise ValueError("a host-key prompt is answered by accepting or refusing the key")
        if len(responses) != len(prompt.fields):
            raise ValueError(f"this prompt needs {len(prompt.fields)} answer(s), not "
                             f"{len(responses)}")
        self._settle(prompt_id, value=list(responses))

    def answer_host_key(self, prompt_id: str, accept: bool) -> None:
        if self.get(prompt_id).kind != "host_key":
            raise ValueError("this prompt is not a host-key prompt")
        self._settle(prompt_id, value=bool(accept))

    def cancel(self, prompt_id: str, reason: str) -> None:
        self._settle(prompt_id, error=AuthCancelled(reason))

    def cancel_target(self, target: str, reason: str) -> None:
        for prompt in self.pending(target):
            try:
                self.cancel(prompt.prompt_id, reason)
            except KeyError:
                pass  # answered meanwhile

    def _announce(self, target: str) -> None:
        for listener in list(self.listeners):
            try:
                listener(target)
            except Exception:  # a listener's failure must not break a login
                pass
```

The test `test_an_answer_with_the_wrong_number_of_fields_is_refused` expects the message to contain `1 answer`, which `this prompt needs 1 answer(s)` does.

- [ ] **Step 4: Write** `src/qchem_workbench/remote/hostkeys.py`

```python
"""Trusted SSH host keys.

The workbench keeps its own known_hosts file in its data folder, in OpenSSH format, and also
reads the researcher's ~/.ssh/known_hosts, which it never writes. A key is trusted only after
the researcher accepts its fingerprint in the browser; a key that differs from a trusted one is
refused until the researcher removes the old one (docs/decisions.md, "Host keys").
"""

import threading
from pathlib import Path
from typing import Literal

import asyncssh

from ..storage.files import replace_text

DEFAULT_USER_KNOWN_HOSTS = Path.home() / ".ssh" / "known_hosts"


def _pattern(host: str, port: int) -> str:
    return host if port == 22 else f"[{host}]:{port}"


def _key_text(key: asyncssh.SSHKey) -> str:
    return " ".join(key.export_public_key().decode().split()[:2])


class HostKeys:
    def __init__(self, path: Path, user_known_hosts: Path | None = None):
        self.path = Path(path)
        self.user_known_hosts = user_known_hosts
        self._lock = threading.Lock()

    def _files(self) -> list[str]:
        files = [self.path]
        if self.user_known_hosts is not None:
            files.append(self.user_known_hosts)
        return [str(f) for f in files if f.is_file()]

    def _trusted(self, host: str, port: int) -> list[asyncssh.SSHKey]:
        files = self._files()
        if not files:
            return []
        known = asyncssh.read_known_hosts(files)
        return list(asyncssh.match_known_hosts(known, host, "", port)[0])

    def check(self, host: str, port: int,
              key: asyncssh.SSHKey) -> Literal["trusted", "unknown", "changed"]:
        with self._lock:
            trusted = self._trusted(host, port)
        if key in trusted:
            return "trusted"
        return "changed" if trusted else "unknown"

    def fingerprints(self, host: str, port: int) -> list[str]:
        with self._lock:
            return [k.get_fingerprint("sha256") for k in self._trusted(host, port)]

    def trust(self, host: str, port: int, key: asyncssh.SSHKey) -> None:
        line = f"{_pattern(host, port)} {_key_text(key)}\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)

    def forget(self, host: str, port: int) -> bool:
        """Remove the host's lines from the workbench's own file. The researcher's
        ~/.ssh/known_hosts is never changed."""
        prefix = _pattern(host, port) + " "
        with self._lock:
            if not self.path.is_file():
                return False
            lines = self.path.read_text(encoding="utf-8").splitlines(keepends=True)
            kept = [line for line in lines if not line.startswith(prefix)]
            if len(kept) == len(lines):
                return False
            replace_text(self.path, "".join(kept))
            return True
```

- [ ] **Step 5: Write** `src/qchem_workbench/remote/session.py`

```python
"""One authenticated SSH connection to one host (spec section 3: "The workbench holds one
authenticated SSH connection per compute target").

open() checks the host key (asking the researcher about an unknown key), loads the key file
(asking for its passphrase when it is encrypted), and logs in, relaying keyboard-interactive
and password prompts through the AuthBroker. An unattended session never answers a prompt: an
automation host must log in with its key alone, and an automatic reconnect stops at the first
prompt. Commands run as exec channels on the one connection. A dropped connection closes the
session and calls on_change; nothing here retries.

Prompt answers and passphrases pass through local variables only. They are never logged,
stored or put in an exception message.
"""

import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import asyncssh

from ..storage.folders import utc_now
from .auth import AuthBroker, AuthCancelled, HostKeyInfo, PromptField
from .hostkeys import HostKeys

log = logging.getLogger("qchem_workbench.remote")

# Provisional (docs/decisions.md, "Host keys, prompts and keepalive"): a dead connection is
# noticed after about KEEPALIVE_SECONDS * KEEPALIVE_COUNT = 2 minutes.
KEEPALIVE_SECONDS = 30.0
KEEPALIVE_COUNT = 4
# Longer than a prompt's 300 s, so a researcher who answers just in time still logs in.
LOGIN_TIMEOUT_SECONDS = 420.0
CONNECT_TIMEOUT_SECONDS = 30.0
_FAMILY = {"any": (), "ipv4": socket.AF_INET, "ipv6": socket.AF_INET6}


@dataclass(frozen=True)
class Endpoint:
    host: str
    port: int
    username: str
    identity_file: str | None = None
    use_agent: bool = True
    use_ssh_config: bool = True
    unattended: bool = False  # never answer a prompt
    load_default_keys: bool = True  # offer ~/.ssh/id_* when no identity_file is set
    family: Literal["any", "ipv4", "ipv6"] = "any"


@dataclass(frozen=True)
class CommandResult:
    exit_status: int
    stdout: bytes
    stderr: str
    via: Literal["interactive", "automation"]

    @property
    def text(self) -> str:
        return self.stdout.decode("utf-8", errors="replace")


class SessionClosed(Exception):
    """The session is not open, or the connection was lost during the command."""


class ConnectFailed(Exception):
    """The login did not succeed; the message says why in plain words."""


class _Client(asyncssh.SSHClient):
    def __init__(self, session: "SshSession", requested_by: str):
        self._session = session
        self._requested_by = requested_by

    def kbdint_auth_requested(self):
        # asyncssh calls this only when the server offers keyboard-interactive login.
        if self._session.endpoint.unattended:
            self._session.met_prompt = True
            return None
        return ""

    async def kbdint_challenge_received(self, name, instructions, lang, prompts):
        if not prompts:
            return []  # a message with no question, such as a banner
        if self._session.endpoint.unattended:
            self._session.met_prompt = True
            return None
        return await self._session.broker.ask(
            self._session.target, "keyboard_interactive", requested_by=self._requested_by,
            name=name, instructions=instructions,
            fields=tuple(PromptField(text, echo) for text, echo in prompts))

    async def password_auth_requested(self):
        if self._session.endpoint.unattended:
            self._session.met_prompt = True
            return None
        ep = self._session.endpoint
        answers = await self._session.broker.ask(
            self._session.target, "password", requested_by=self._requested_by,
            fields=(PromptField(f"Password for {ep.username}@{ep.host}", False),))
        return answers[0]

    def connection_lost(self, exc):
        self._session._lost()


class SshSession:
    def __init__(self, target: str, role: Literal["interactive", "automation"],
                 endpoint: Endpoint, broker: AuthBroker, hostkeys: HostKeys, *,
                 on_change: Callable[[], None] | None = None,
                 clock: Callable[[], datetime] = utc_now):
        self.target, self.role, self.endpoint = target, role, endpoint
        self.broker, self.hostkeys = broker, hostkeys
        self._on_change = on_change or (lambda: None)
        self._clock = clock
        self.state: Literal["closed", "connecting", "open"] = "closed"
        self.last_error: str | None = None
        self.connected_since: datetime | None = None
        self.met_prompt = False
        self._conn: asyncssh.SSHClientConnection | None = None
        self._closing = False

    def _set(self, state, error: str | None = None) -> None:
        self.state = state
        if error is not None or state == "open":
            self.last_error = error
        self._on_change()

    def _lost(self) -> None:
        if self.state == "open" and not self._closing:
            log.info("the %s connection of target %s was lost", self.role, self.target)
            self._conn = None
            self.connected_since = None
            self._set("closed", f"The connection to {self.endpoint.host} was lost.")

    async def open(self, requested_by: str) -> None:
        if self.state in ("open", "connecting"):
            return
        self.met_prompt = False
        self._closing = False
        self._set("connecting")
        ep = self.endpoint
        try:
            host_key = await self._host_key(requested_by)
            client_keys = await self._client_keys(requested_by)
            self._conn, _ = await asyncssh.create_connection(
                lambda: _Client(self, requested_by), ep.host, ep.port, username=ep.username,
                known_hosts=([host_key], [], []), client_keys=client_keys,
                agent_path=() if ep.use_agent else None,
                config=() if ep.use_ssh_config else None,
                preferred_auth="publickey,keyboard-interactive,password",
                family=_FAMILY[ep.family],
                keepalive_interval=KEEPALIVE_SECONDS, keepalive_count_max=KEEPALIVE_COUNT,
                connect_timeout=CONNECT_TIMEOUT_SECONDS, login_timeout=LOGIN_TIMEOUT_SECONDS)
        except (ConnectFailed, AuthCancelled) as exc:
            self._set("closed", str(exc))
            return
        except asyncssh.PermissionDenied:
            self._set("closed", f"The login to {ep.host} as {ep.username} was refused.")
            return
        except (OSError, asyncssh.Error, TimeoutError) as exc:
            self._set("closed", f"The workbench could not connect to {ep.host}: "
                                f"{type(exc).__name__}: {exc}")
            return
        self.connected_since = self._clock()
        log.info("the %s connection of target %s is open", self.role, self.target)
        self._set("open")

    async def _host_key(self, requested_by: str) -> asyncssh.SSHKey:
        ep = self.endpoint
        key = await asyncssh.get_server_host_key(
            ep.host, ep.port, family=_FAMILY[ep.family],
            config=() if ep.use_ssh_config else None)
        if key is None:
            raise ConnectFailed(f"{ep.host} sent no host key.")
        verdict = self.hostkeys.check(ep.host, ep.port, key)
        if verdict == "trusted":
            return key
        fingerprint = key.get_fingerprint("sha256")
        if verdict == "changed":
            raise ConnectFailed(
                f"The host key of {ep.host} has changed: it is now {fingerprint}, which differs "
                "from the key the workbench trusts. The workbench refused to connect. If the "
                "host's administrators announced a new key, remove the old one in the "
                "workbench window and connect again.")
        if ep.unattended:
            raise ConnectFailed(f"The host key of {ep.host} is not trusted yet. Connect once "
                                "from the workbench window to check and trust it.")
        accepted = await self.broker.ask(
            self.target, "host_key", requested_by=requested_by,
            host_key=HostKeyInfo(ep.host, ep.port, key.get_algorithm(), fingerprint))
        if not accepted:
            raise ConnectFailed(f"You did not trust the host key of {ep.host}, so the "
                                "workbench did not connect.")
        self.hostkeys.trust(ep.host, ep.port, key)
        return key

    async def _client_keys(self, requested_by: str):
        ep = self.endpoint
        if ep.identity_file is None:
            return () if ep.load_default_keys else None
        path = Path(ep.identity_file).expanduser()
        try:
            return [asyncssh.read_private_key(path)]
        except FileNotFoundError:
            raise ConnectFailed(f"The key file {path} does not exist.") from None
        except asyncssh.KeyImportError as exc:
            if "Passphrase must be specified" not in str(exc):
                raise ConnectFailed(f"The key file {path} could not be read: {exc}") from None
        if ep.unattended:
            raise ConnectFailed(f"The key file {path} is encrypted, and an unattended "
                                "connection cannot ask for its passphrase.")
        answers = await self.broker.ask(
            self.target, "passphrase", requested_by=requested_by,
            fields=(PromptField(f"Passphrase for {path.name}", False),))
        try:
            return [asyncssh.read_private_key(path, answers[0])]
        except (asyncssh.KeyEncryptionError, asyncssh.KeyImportError):
            raise ConnectFailed(f"The passphrase for {path.name} was not accepted.") from None
        finally:
            answers = None

    async def run(self, command: str, *, input: bytes | None = None,
                  timeout: float) -> CommandResult:
        conn = self._conn
        if self.state != "open" or conn is None:
            raise SessionClosed(self.last_error or f"not connected to {self.endpoint.host}")
        try:
            result = await conn.run(command, input=input, encoding=None, timeout=timeout)
        except (asyncssh.ChannelOpenError, asyncssh.ConnectionLost, OSError) as exc:
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        except asyncssh.TimeoutError as exc:
            # A command that hangs usually means a dead link the keepalive has not caught yet.
            conn.abort()
            self._lost()
            raise SessionClosed(f"A command on {self.endpoint.host} took longer than "
                                f"{timeout:g} s, so the connection was closed.") from exc
        stderr = (result.stderr or b"").decode("utf-8", errors="replace")
        return CommandResult(exit_status=result.exit_status if result.exit_status is not None
                             else 255, stdout=result.stdout or b"", stderr=stderr,
                             via=self.role)

    async def close(self) -> None:
        conn, self._conn = self._conn, None
        self._closing = True
        if conn is not None:
            conn.close()
            await conn.wait_closed()
        self.connected_since = None
        if self.state != "closed":
            self._set("closed", None)
```

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_auth_broker.py tests/unit/test_hostkeys.py tests/unit/test_remote_session.py -v`
Expected: all pass on Windows, macOS and Linux. If `asyncssh.PermissionDenied` is not raised for the wrong password with asyncssh 2.24, print the exception type that `create_connection` raises in that test and catch that type instead, keeping the message.

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/remote tests/unit/test_auth_broker.py tests/unit/test_hostkeys.py tests/unit/test_remote_session.py
git commit -m "Relay SSH login prompts, host keys and key passphrases to the browser through a prompt broker, keep the workbench's own known_hosts file, and hold one asyncssh session per host"
```

---

### Task 8: The connection hub

**Files:**
- Create: `src/qchem_workbench/remote/hub.py`, `tests/unit/test_hub.py`
- Modify: `tests/conftest.py` (the `hub` fixture and `answer_prompts` helper), `docs/decisions.md`

**Interfaces:**
- Consumes: `LoopThread`, `AuthBroker`, `HostKeys`, `SshSession`, `Endpoint`, `CommandResult`, `SessionClosed` (Task 7), `to_command`, `allowed_on_automation`, `probe_command`, `parse_probe`, `RemoteFacts` (Task 4), `TargetConfig` (Task 3), `NeedsInteractiveLogin`, `EngineUnavailable` (Task 2), `format_local` (`jobs/scheduler.py`).
- Produces:
  - `NotConnected(EngineUnavailable)`.
  - `LinkSnapshot(target, interactive, automation, summary, message, connected_since, last_error, automation_error, last_checked_at, next_check_at, facts, waiting_prompts)` with `interactive` in `closed | connecting | waiting_for_answer | open`, `automation` in `not_configured | idle | open | failed`, `summary` in `connected | automation_only | connecting | waiting_for_you | disconnected`.
  - `ConnectionHub(data_dir, *, broker=None, clock=utc_now, user_known_hosts=DEFAULT_USER_KNOWN_HOSTS, load_default_keys=True, loop=None, tz=None)` with `broker`, `hostkeys`, `listeners: list[Callable[[str], None]]`, `set_config(config)`, `remove(name)`, `config(name)`, `names()`, `connect(name, *, requested_by) -> LinkSnapshot`, `wait_until_settled(name, timeout) -> LinkSnapshot`, `disconnect(name) -> LinkSnapshot`, `interactive_open(name) -> bool`, `require_reachable(name)` (raises `NotConnected`), `facts(name) -> RemoteFacts | None`, `run(name, command, *, input=None, agent, timeout=None, interactive_only=False) -> CommandResult`, `record_check(name, at, next_at)`, `snapshot(name) -> LinkSnapshot`, `target_dir(name) -> Path`, `image_path(name) -> str | None`, `retry_delays`, `close()`.
  - In `tests/conftest.py`: `slurm_target(cluster, **fields) -> TargetConfig`, `ssh_target(workstation, **fields) -> TargetConfig`, `answer_prompts(broker, answers, stop)`, and the `hub` fixture (a `ConnectionHub` on `remote_clock` that offers no default keys and does not read `~/.ssh`).

The hub is the only object that holds SSH sessions. It routes each remote command: over the interactive login when it is open; otherwise, for a command that the automation grammar allows and a job without an actor label, over the automation host, opening that connection on demand with its key; otherwise it raises `NotConnected` (or `NeedsInteractiveLogin` for an agent job when an automation host exists). It never opens an unattended connection to the interactive host unless the target's `auto_reconnect` is on.

- [ ] **Step 1: Add the test helpers to `tests/conftest.py`**

```python
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig  # noqa: E402


def slurm_target(cluster, name="hpc", **fields):
    remote = RemoteConfig(host="127.0.0.1", port=cluster.port, username=cluster.user,
                          remote_root="/home/clg_test/qcw", use_agent=False,
                          use_ssh_config=False, slurm=SlurmConfig(partition="compute"),
                          **fields.pop("remote_fields", {}))
    return TargetConfig(name=name, kind="slurm", cpus_per_job=8, max_concurrent=4,
                        remote=remote, **fields)


def ssh_target(workstation, name="ws", **fields):
    remote = RemoteConfig(host="127.0.0.1", port=workstation.port, username=workstation.user,
                          remote_root="/home/clg_test/qcw", use_agent=False,
                          use_ssh_config=False, runtime="docker", image="qcw-engine:0.1.0",
                          **fields.pop("remote_fields", {}))
    return TargetConfig(name=name, kind="ssh", max_concurrent=2, remote=remote, **fields)


def answer_prompts(broker, answers, stop):
    """Answer prompts as the browser would until stop is set. answers maps a prompt's field
    text to the answer, and "host_key" to True or False."""
    import time as _time

    while not stop.is_set():
        for prompt in broker.pending():
            try:
                if prompt.kind == "host_key":
                    broker.answer_host_key(prompt.prompt_id, answers.get("host_key", True))
                else:
                    broker.respond(prompt.prompt_id, [answers[f.text] for f in prompt.fields])
            except KeyError:
                pass
        _time.sleep(0.01)


@pytest.fixture
def hub(tmp_path, remote_clock):
    from qchem_workbench.remote.hub import ConnectionHub

    h = ConnectionHub(tmp_path / "home" / "remote", clock=remote_clock, user_known_hosts=None,
                      load_default_keys=False, tz=MST)
    yield h
    h.close()


def login(hub, name, answers=None):
    """Connect `name` through the hub and answer its prompts like the browser."""
    import threading as _threading

    from remote_fakes import DUO_PROMPT, PASSCODE, PASSWORD

    answers = answers or {"Password: ": PASSWORD, DUO_PROMPT: PASSCODE}
    stop = _threading.Event()
    thread = _threading.Thread(target=answer_prompts, args=(hub.broker, answers, stop),
                               daemon=True)
    thread.start()
    try:
        hub.connect(name, requested_by="interface")
        return hub.wait_until_settled(name, 20)
    finally:
        stop.set()
        thread.join()
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_hub.py`

```python
import time

import asyncssh
import pytest

from conftest import login, slurm_target
from qchem_workbench.executors.base import NeedsInteractiveLogin
from qchem_workbench.jobs.targets import AutomationConfig
from qchem_workbench.remote.commands import squeue
from qchem_workbench.remote.hub import NotConnected

JOB_DIR = "/home/clg_test/qcw/jobs/0f8fad5b-d9cb-469f-a165-70867728950e"


def _automation(hub, cluster, tmp_path):
    """An automation key the fake accepts, and its host key already trusted (Task 11 adds the
    browser step that trusts an automation host's key)."""
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    return AutomationConfig(host="127.0.0.1", port=cluster.port,
                            identity_file=str(tmp_path / "automation_key"),
                            source_addresses=("127.0.0.1",))


def _wait_closed(hub, name):
    for _ in range(300):
        if not hub.interactive_open(name):
            return
        time.sleep(0.01)
    raise AssertionError("the hub did not notice the drop")


def test_a_target_starts_disconnected_and_says_what_happens_next(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = hub.snapshot("hpc")
    assert (snap.interactive, snap.automation, snap.summary) == (
        "closed", "not_configured", "disconnected")
    assert snap.message == ("Not connected to 127.0.0.1. Jobs keep running there and show "
                            "their last known state; connect to update them.")


def test_connecting_logs_in_once_and_probes_the_host(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = login(hub, "hpc")
    assert snap.summary == "connected" and snap.facts.user == "clg_test"
    assert "sbatch" in snap.facts.tools
    assert cluster.logins == ["interactive"]
    assert cluster.commands()[0].startswith("bash -lc '# qcw-probe 1")


def test_commands_reuse_the_one_interactive_connection(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    for _ in range(3):
        assert hub.run("hpc", squeue("clg_test"), agent=False).exit_status == 0
    assert cluster.logins == ["interactive"]


def test_without_any_connection_a_command_raises_not_connected(hub, cluster):
    hub.set_config(slurm_target(cluster))
    with pytest.raises(NotConnected, match="Not connected to 127.0.0.1"):
        hub.run("hpc", squeue("clg_test"), agent=False)
    assert cluster.logins == []


def test_a_drop_closes_the_link_and_the_hub_opens_no_new_interactive_connection(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    cluster.drop_connections()
    _wait_closed(hub, "hpc")
    with pytest.raises(NotConnected):
        hub.run("hpc", squeue("clg_test"), agent=False)
    time.sleep(0.3)
    assert cluster.logins == ["interactive"]
    assert hub.snapshot("hpc").last_error == "The connection to 127.0.0.1 was lost."


def test_with_the_login_closed_a_job_without_a_label_goes_through_the_automation_host(
        hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    result = hub.run("hpc", squeue("clg_test"), agent=False)
    assert (result.exit_status, result.via) == (0, "automation")
    assert cluster.logins == ["automation"]
    assert hub.snapshot("hpc").summary == "automation_only"


def test_an_agent_job_never_goes_through_the_automation_host(hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    with pytest.raises(NeedsInteractiveLogin, match="actor label"):
        hub.run("hpc", ["scancel", "4242"], agent=True)
    assert cluster.logins == []


def test_a_command_outside_the_automation_grammar_is_never_sent_to_the_automation_host(
        hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    with pytest.raises(NotConnected, match="needs your interactive login"):
        hub.run("hpc", ["rm", "-rf", JOB_DIR], agent=False)
    assert cluster.commands("automation") == []


def test_an_interactive_only_command_needs_the_interactive_login(hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    with pytest.raises(NotConnected, match="needs your interactive login"):
        hub.run("hpc", ["mkdir", "-p", JOB_DIR], agent=False, interactive_only=True)


def test_while_a_prompt_waits_the_snapshot_says_it_waits_for_you(hub, cluster):
    hub.set_config(slurm_target(cluster))
    hub.connect("hpc", requested_by="cli")
    for _ in range(300):
        if hub.broker.pending("hpc"):
            break
        time.sleep(0.01)
    snap = hub.snapshot("hpc")
    assert (snap.interactive, snap.summary, snap.waiting_prompts) == (
        "waiting_for_answer", "waiting_for_you", 1)
    assert snap.message == ("The login to 127.0.0.1 waits for your answer in the workbench "
                            "window. Jobs keep running on the host meanwhile.")
    hub.disconnect("hpc")
    assert hub.broker.pending("hpc") == []


def test_listeners_hear_each_change_of_a_link(hub, cluster):
    heard = []
    hub.listeners.append(heard.append)
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    assert "hpc" in heard


def test_auto_reconnect_reopens_a_key_login_after_a_drop_without_any_prompt(
        hub, cluster, tmp_path):
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "id_ed25519")
    cluster.interactive_keys.append(key.convert_to_public())
    cluster.allow_interactive_key_login = True
    hub.retry_delays = (0.05,)
    hub.set_config(slurm_target(cluster, remote_fields={
        "identity_file": str(tmp_path / "id_ed25519"), "auto_reconnect": True}))
    login(hub, "hpc")
    cluster.drop_connections()
    for _ in range(500):
        if len(cluster.logins) == 2 and hub.interactive_open("hpc"):
            break
        time.sleep(0.01)
    assert cluster.logins == ["interactive", "interactive"]
    assert hub.broker.pending() == []


def test_auto_reconnect_stops_at_a_password_prompt_and_waits_for_you(hub, cluster):
    hub.retry_delays = (0.05,)
    hub.set_config(slurm_target(cluster, remote_fields={"auto_reconnect": True}))
    login(hub, "hpc")
    cluster.drop_connections()
    time.sleep(0.5)
    assert hub.broker.pending() == []
    assert not hub.interactive_open("hpc")
    assert hub.snapshot("hpc").last_error == (
        "The login to 127.0.0.1 asks for a password or code, so the workbench did not "
        "reconnect by itself. Connect from the workbench window.")
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_hub.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.remote.hub'`.

- [ ] **Step 4: Write** `src/qchem_workbench/remote/hub.py`

```python
"""The connection hub: every SSH session of every remote target, and the routing of every
remote command (spec section 3).

Each target has one interactive session, which the researcher opens and approves once, and,
for a Slurm target with an automation host, one automation session that the hub opens with the
restricted key when it needs it. run() sends a command over the interactive session when it is
open. Otherwise it uses the automation session, but only for a command that the guard grammar
allows and only for work that carries no actor label; anything else raises NotConnected or
NeedsInteractiveLogin. The hub never opens an unattended connection to the interactive host
unless the target's auto_reconnect setting is on, and such an attempt stops at the first prompt.
"""

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Literal

from ..executors.base import EngineUnavailable, NeedsInteractiveLogin
from ..jobs.scheduler import format_local
from ..jobs.targets import TargetConfig
from ..storage.folders import utc_now
from .auth import AuthBroker
from .commands import RemoteFacts, allowed_on_automation, parse_probe, probe_command, to_command
from .hostkeys import DEFAULT_USER_KNOWN_HOSTS, HostKeys
from .loop import LoopThread
from .session import CommandResult, Endpoint, SessionClosed, SshSession

log = logging.getLogger("qchem_workbench.remote")

# Provisional: waits between automatic reconnect attempts (docs/decisions.md).
RETRY_DELAYS = (30.0, 60.0, 120.0, 300.0, 600.0)
PROBE_TIMEOUT_SECONDS = 60.0


class NotConnected(EngineUnavailable):
    """No connection can carry this command now; the message says what to do."""


def _login(config: TargetConfig) -> tuple:
    """The settings an open session depends on; other changes (polling, image, Slurm options)
    keep the sessions open."""
    r = config.remote
    return (r.host, r.port, r.username, r.identity_file, r.use_agent, r.use_ssh_config,
            r.automation)


@dataclass(frozen=True)
class LinkSnapshot:
    target: str
    interactive: Literal["closed", "connecting", "waiting_for_answer", "open"]
    automation: Literal["not_configured", "idle", "open", "failed"]
    summary: Literal["connected", "automation_only", "connecting", "waiting_for_you",
                     "disconnected"]
    message: str
    connected_since: datetime | None
    last_error: str | None
    automation_error: str | None
    last_checked_at: datetime | None
    next_check_at: datetime | None
    facts: RemoteFacts | None
    waiting_prompts: int


@dataclass
class _Link:
    interactive: SshSession | None = None
    automation: SshSession | None = None
    facts: RemoteFacts | None = None
    last_error: str | None = None
    last_checked_at: datetime | None = None
    next_check_at: datetime | None = None
    manual_close: bool = False
    retry: int = 0
    tasks: list = field(default_factory=list)


class ConnectionHub:
    def __init__(self, data_dir: Path, *, broker: AuthBroker | None = None,
                 clock: Callable[[], datetime] = utc_now,
                 user_known_hosts: Path | None = DEFAULT_USER_KNOWN_HOSTS,
                 load_default_keys: bool = True, loop: LoopThread | None = None,
                 tz: tzinfo | None = None):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.loop = loop or LoopThread()
        self.broker = broker or AuthBroker(clock=clock)
        self.hostkeys = HostKeys(self.data_dir / "known_hosts", user_known_hosts)
        self._clock = clock
        self._tz = tz
        self._load_default_keys = load_default_keys
        self._configs: dict[str, TargetConfig] = {}
        self._links: dict[str, _Link] = {}
        self._lock = threading.RLock()
        self.listeners: list[Callable[[str], None]] = []
        self.retry_delays: Sequence[float] = RETRY_DELAYS
        self.broker.listeners.append(self._announce)

    # Settings -------------------------------------------------------------------------------

    def set_config(self, config: TargetConfig) -> None:
        if config.remote is None:
            return
        with self._lock:
            old = self._configs.get(config.name)
            self._configs[config.name] = config
            link = self._links.setdefault(config.name, _Link())
        if old is not None and _login(old) != _login(config):
            # The host, user, key or automation settings changed: the old sessions no longer
            # match. Jobs keep running; the researcher connects again.
            self._close_sessions(config.name, link)
        self._announce(config.name)

    def remove(self, name: str) -> None:
        with self._lock:
            self._configs.pop(name, None)
            link = self._links.pop(name, None)
        if link is not None:
            self._close_sessions(name, link)

    def config(self, name: str) -> TargetConfig:
        with self._lock:
            return self._configs[name]

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._configs)

    def target_dir(self, name: str) -> Path:
        path = self.data_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    # Sessions -------------------------------------------------------------------------------

    def _endpoint(self, config: TargetConfig, *, automation: bool,
                  unattended: bool) -> Endpoint:
        remote = config.remote
        assert remote is not None
        if automation:
            auto = remote.automation
            assert auto is not None
            return Endpoint(host=auto.host, port=auto.port,
                            username=auto.username or remote.username,
                            identity_file=auto.identity_file, use_agent=False,
                            use_ssh_config=remote.use_ssh_config, unattended=True,
                            load_default_keys=False, family=auto.address_family)
        return Endpoint(host=remote.host, port=remote.port, username=remote.username,
                        identity_file=remote.identity_file, use_agent=remote.use_agent,
                        use_ssh_config=remote.use_ssh_config, unattended=unattended,
                        load_default_keys=self._load_default_keys)

    def _new_session(self, name: str, role: str, endpoint: Endpoint) -> SshSession:
        return SshSession(name, role, endpoint, self.broker, self.hostkeys,
                          on_change=lambda: self._session_changed(name, role),
                          clock=self._clock)

    def connect(self, name: str, *, requested_by: str) -> LinkSnapshot:
        config = self.config(name)
        with self._lock:
            link = self._links.setdefault(name, _Link())
            link.manual_close = False
            if link.interactive is not None and link.interactive.state in ("open",
                                                                           "connecting"):
                return self.snapshot(name)
            link.interactive = self._new_session(
                name, "interactive", self._endpoint(config, automation=False, unattended=False))
            session = link.interactive
        link.tasks.append(self.loop.submit(self._open_and_probe(name, session, requested_by)))
        self._announce(name)
        return self.snapshot(name)

    async def _open_and_probe(self, name: str, session: SshSession, requested_by: str) -> None:
        await session.open(requested_by)
        if session.state != "open":
            with self._lock:
                link = self._links.get(name)
                if link is not None and session.met_prompt:
                    link.last_error = (
                        f"The login to {session.endpoint.host} asks for a password or code, "
                        "so the workbench did not reconnect by itself. Connect from the "
                        "workbench window.")
                elif link is not None:
                    link.last_error = session.last_error
            self._announce(name)
            return
        with self._lock:
            link = self._links.get(name)
            if link is not None:
                link.retry = 0
                link.last_error = None
        await self._probe(name, session)
        self._announce(name)

    async def _probe(self, name: str, session: SshSession) -> None:
        config = self.config(name)
        remote = config.remote
        assert remote is not None
        image = self.image_path(name)
        try:
            result = await session.run(probe_command(remote.modules, image),
                                       timeout=PROBE_TIMEOUT_SECONDS)
        except SessionClosed:
            return
        with self._lock:
            link = self._links.get(name)
            if link is not None:
                link.facts = parse_probe(result.text)

    def image_path(self, name: str) -> str | None:
        """The SIF file the probe checks. Task 12 adds the image the workbench builds."""
        remote = self.config(name).remote
        assert remote is not None
        return remote.image if remote.runtime == "apptainer" else None

    def wait_until_settled(self, name: str, timeout: float) -> LinkSnapshot:
        """Wait until the interactive login is open or closed (tests and `qcw targets connect
        --wait`)."""
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            snap = self.snapshot(name)
            with self._lock:
                link = self._links.get(name)
                busy = any(not t.done() for t in link.tasks) if link else False
            if snap.interactive in ("open", "closed") and not busy:
                return snap
            time.sleep(0.02)
        return self.snapshot(name)

    def disconnect(self, name: str) -> LinkSnapshot:
        with self._lock:
            link = self._links.get(name)
        if link is not None:
            link.manual_close = True
            self.broker.cancel_target(name, f"the login to target {name} was cancelled")
            self._close_sessions(name, link)
        self._announce(name)
        return self.snapshot(name)

    def _close_sessions(self, name: str, link: _Link) -> None:
        for session in (link.interactive, link.automation):
            if session is not None and session.state != "closed":
                try:
                    self.loop.run(session.close(), 10)
                except Exception:
                    log.exception("closing a session of target %s failed", name)
        link.interactive = link.automation = None
        link.facts = None

    def _session_changed(self, name: str, role: str) -> None:
        with self._lock:
            link = self._links.get(name)
            config = self._configs.get(name)
        if link is None or config is None:
            return
        session = link.interactive if role == "interactive" else link.automation
        if (role == "interactive" and session is not None and session.state == "closed"
                and session.last_error and "was lost" in session.last_error):
            link.last_error = session.last_error
            if config.remote.auto_reconnect and not link.manual_close:
                self._schedule_reconnect(name, link)
        self._announce(name)

    def _schedule_reconnect(self, name: str, link: _Link) -> None:
        delay = self.retry_delays[min(link.retry, len(self.retry_delays) - 1)]
        link.retry += 1

        async def later() -> None:
            import asyncio

            await asyncio.sleep(delay)
            with self._lock:
                current = self._links.get(name)
                if current is not link or link.manual_close:
                    return
                if link.interactive is not None and link.interactive.state != "closed":
                    return
                link.interactive = self._new_session(
                    name, "interactive",
                    self._endpoint(self.config(name), automation=False, unattended=True))
                session = link.interactive
            await self._open_and_probe(name, session, "service")
        link.tasks.append(self.loop.submit(later()))

    def require_reachable(self, name: str) -> None:
        """Raise NotConnected when no connection could carry a command now: the interactive
        login is closed and the target has no automation host. Executors call it from
        capacity() and image_reference(), which the scheduler uses to see whether a target can
        take jobs."""
        remote = self.config(name).remote
        if self.interactive_open(name) or remote.automation is not None:
            return
        with self._lock:
            link = self._links.get(name)
        raise NotConnected(self._closed_message(remote.host, link.last_error if link else None))

    def interactive_open(self, name: str) -> bool:
        with self._lock:
            link = self._links.get(name)
            return bool(link and link.interactive and link.interactive.state == "open")

    def facts(self, name: str) -> RemoteFacts | None:
        with self._lock:
            link = self._links.get(name)
            return link.facts if link else None

    # Commands -------------------------------------------------------------------------------

    def run(self, name: str, command: Sequence[str] | str, *, input: bytes | None = None,
            agent: bool, timeout: float | None = None,
            interactive_only: bool = False) -> CommandResult:
        config = self.config(name)
        remote = config.remote
        assert remote is not None
        text = command if isinstance(command, str) else to_command(command)
        limit = timeout or remote.command_timeout_seconds
        session = self._route(name, config, command, agent=agent,
                              interactive_only=interactive_only)
        try:
            return self.loop.run(session.run(text, input=input, timeout=limit), limit + 10)
        except (SessionClosed, TimeoutError) as exc:
            self._announce(name)
            raise NotConnected(str(exc)) from exc

    def _route(self, name: str, config: TargetConfig, command: Sequence[str] | str, *,
               agent: bool, interactive_only: bool) -> SshSession:
        remote = config.remote
        assert remote is not None
        with self._lock:
            link = self._links.setdefault(name, _Link())
            if link.interactive is not None and link.interactive.state == "open":
                return link.interactive
        host = remote.host
        auto = remote.automation
        if auto is None:
            raise NotConnected(self._closed_message(remote.host, link.last_error))
        if agent:
            raise NeedsInteractiveLogin(
                f"This job carries an actor label, so it uses only your interactive login to "
                f"{host}, never the automation host (docs/decisions.md, \"Agent-labelled jobs "
                "and automation hosts\"). Connect from the workbench window.")
        user = auto.username or remote.username
        if (interactive_only or isinstance(command, str)
                or not allowed_on_automation(command, remote.remote_root, user)):
            raise NotConnected(f"This operation needs your interactive login to {host}. "
                               "Connect from the workbench window.")
        with self._lock:
            if link.automation is None or link.automation.state == "closed":
                link.automation = self._new_session(
                    name, "automation", self._endpoint(config, automation=True,
                                                       unattended=True))
            session = link.automation
        if session.state != "open":
            self.loop.run(session.open("service"), 60)
            if session.state != "open":
                raise NotConnected(f"The automation host {auto.host} could not be reached: "
                                   f"{session.last_error}")
        return session

    def record_check(self, name: str, at: datetime, next_at: datetime | None) -> None:
        with self._lock:
            link = self._links.setdefault(name, _Link())
            link.last_checked_at, link.next_check_at = at, next_at
        self._announce(name)

    # State ----------------------------------------------------------------------------------

    def _closed_message(self, host: str, error: str | None) -> str:
        text = (f"Not connected to {host}. Jobs keep running there and show their last known "
                "state; connect to update them.")
        return f"{text} {error}" if error else text

    def snapshot(self, name: str) -> LinkSnapshot:
        config = self.config(name)
        remote = config.remote
        assert remote is not None
        with self._lock:
            link = self._links.setdefault(name, _Link())
            inter, auto = link.interactive, link.automation
        waiting = len(self.broker.pending(name))
        if inter is not None and inter.state == "open":
            interactive = "open"
        elif inter is not None and inter.state == "connecting":
            interactive = "waiting_for_answer" if waiting else "connecting"
        else:
            interactive = "closed"
        if remote.automation is None:
            automation = "not_configured"
        elif auto is not None and auto.state == "open":
            automation = "open"
        elif auto is not None and auto.last_error:
            automation = "failed"
        else:
            automation = "idle"
        host = remote.host
        if interactive == "open":
            summary = "connected"
            since = format_local(inter.connected_since, self._tz) if inter.connected_since \
                else "now"
            message = (f"Connected to {host} as {remote.username} since {since}. The workbench "
                       f"checks this target's jobs at most every "
                       f"{int(remote.poll_seconds // 60)} minutes.")
        elif interactive == "waiting_for_answer":
            summary = "waiting_for_you"
            message = (f"The login to {host} waits for your answer in the workbench window. "
                       "Jobs keep running on the host meanwhile.")
        elif interactive == "connecting":
            summary, message = "connecting", f"Connecting to {host}."
        elif automation in ("idle", "open"):
            summary = "automation_only"
            message = (f"Your login to {host} is closed. The workbench submits and checks jobs "
                       f"without an actor label through the automation host "
                       f"{remote.automation.host}. Jobs with an actor label, such as jobs from "
                       "an agent, wait until you connect.")
        else:
            summary = "disconnected"
            message = self._closed_message(host, None)
            if automation == "failed":
                message += (f" The automation host {remote.automation.host} could not be "
                            f"reached: {auto.last_error}")
        return LinkSnapshot(
            target=name, interactive=interactive, automation=automation, summary=summary,
            message=message, connected_since=inter.connected_since if inter else None,
            last_error=link.last_error or (inter.last_error if inter else None),
            automation_error=auto.last_error if auto else None,
            last_checked_at=link.last_checked_at, next_check_at=link.next_check_at,
            facts=link.facts, waiting_prompts=waiting)

    def _announce(self, name: str) -> None:
        for listener in list(self.listeners):
            try:
                listener(name)
            except Exception:
                log.exception("a connection listener failed")

    def close(self) -> None:
        """Close every session (jobs keep running on the hosts) and stop the loop."""
        with self._lock:
            links = list(self._links.items())
        for name, link in links:
            link.manual_close = True
            self.broker.cancel_target(name, "the workbench service is stopping")
            self._close_sessions(name, link)
        self.loop.stop()
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_hub.py -v`
Expected: all pass.

- [ ] **Step 6: Record the decisions in `docs/decisions.md`**

Append:

```markdown
## Host keys, prompts and keepalive

Decided 2026-11-25 by Claude for the project lead (spec section 3).

- The workbench keeps its own `known_hosts` file in its data folder and also reads `~/.ssh/known_hosts`, which it never writes. An unknown host key is shown in the browser with its algorithm and SHA-256 fingerprint and is trusted only when the researcher accepts it. A key that differs from a trusted one is refused, and the researcher removes the old key in the browser after checking the change with the host's administrators.
- Keyboard-interactive and password prompts, and the passphrase of an encrypted key file, are relayed to the browser through the prompt broker (`remote/auth.py`). Answers go straight to the waiting login and are never stored or logged. A prompt expires after 300 s (provisional).
- Keepalive runs every 30 s and allows 4 missed replies (provisional), so a dead connection is noticed within about two minutes; a login may take up to 420 s, longer than one prompt.
- The hub (`remote/hub.py`) holds every session and routes every remote command: the interactive login when it is open; otherwise the automation host for an allowed command of a job with no actor label; otherwise the command waits for the researcher. After a drop, the hub reconnects by itself only when the target's `auto_reconnect` is on, with waits of 30 s, 60 s, 120 s, 300 s and then 600 s (provisional), and an automatic attempt stops at the first prompt.
```

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/remote/hub.py tests/unit/test_hub.py tests/conftest.py docs/decisions.md
git commit -m "Add the connection hub: one interactive login per target, the automation host for unlabelled jobs only, connection snapshots that say what happens next, and reconnects only where the researcher allows them"
```

---

### Task 9: Polling, the engine image reference and the Slurm executor

**Files:**
- Create: `src/qchem_workbench/remote/polling.py`, `src/qchem_workbench/remote/images.py`, `src/qchem_workbench/executors/slurm.py`, `tests/unit/test_polling.py`, `tests/unit/test_slurm_executor.py`, `tests/unit/test_slurm_handover.py`
- Modify: `tests/conftest.py` (`make_bundle`, `remote_world`), `tests/invariants/test_invariants.py`, `docs/decisions.md`

**Interfaces:**
- Consumes: `ConnectionHub`, `NotConnected` (Task 8), `remote.commands`, `remote.slurm` (Task 4), `RunSpec`, `slurm_script`, `pack_stage_in`, `unpack_stage_out`, `read_state` (Task 5), `ExecutorDefaults`, `TargetFailure`, `NeedsInteractiveLogin`, `agent_labelled` (Task 2), `calculation_wants_gpu` (`core/gpu.py`), `can_fall_back_to_cpu` (`executors/local.py`), `StubExecutor`, `stub_result`, `write_result`.
- Produces:
  - `PollGate(min_seconds, max_seconds, clock, state_file=None)` with `due() -> bool`, `next_at -> datetime | None`, `interval`, `last`, `started()`, `finished(changed: bool)`, `nudge()`, `set_limits(min_seconds, max_seconds)`.
  - `remote.images.engine_image(hub, name) -> EngineImage`, `IMAGE_CACHE = "image.json"`.
  - `SlurmExecutor(name, hub, bundle_dir_of, *, clock=utc_now)` implementing the full executor protocol, with `owns_delayed_start` true only when the target's `delayed_handover` is `early`, handles of the form `slurm:<id>`, and `gate`.
  - In `tests/conftest.py`: `JOB_A`, `JOB_B` (fixed UUIDs), `make_bundle(directory, job_id=JOB_A, actor=None, target="hpc", device="cpu")`, and the `remote_world` fixture (a fake cluster and a hub on `manager_env`'s clock).

**Requirements from the Task 2 review (2026-11-25).** The executor protocol changed after this task was written; the brief for this task includes each point, with a test for each:

- `reschedule(submission, begin_at)` changes the begin time of a pending job that was handed over early, with `scontrol update JobId=<id> StartTime=now+<seconds>` (relative, for the same reason as `--begin`), or `StartTime=now` when `begin_at` is None. The job manager calls it only for a `submitted` job whose `begin_at` is still ahead, and it records the new begin time that `delayed_begin()` gives. A job that Slurm has started, or no longer knows, raises `EditUnsupported` with a message that says so.
- `set_priority(submission, priority)` changes the order of pending jobs that were handed over early, with `scontrol update JobId=<id> Nice=<n>`. Any positive Nice value lowers the job against every other user's jobs, and a user without operator rights may not set a negative one, so the executor maps priority p to `Nice=min(NICE_LIMIT, max(0, -p))` with `NICE_LIMIT = 10000` (provisional): a job at priority 0 or above keeps Slurm's normal priority, and a job with a negative priority waits behind the researcher's other jobs. Raising a job above priority 0 cannot move it ahead on Slurm; that is a documented limit, and the job's view still shows the workbench's priority.
- Task 4's command vocabulary and the automation grammar gain these two `scontrol update` forms. The characters `=` and `+` are already in the allowed set.
- `cancel()` succeeds without error for a job that has already ended or that Slurm no longer knows (`Invalid job id`). The manager now asks `status()` before it cancels, and settles a job that has ended: from its result when the runner finished before the cancel was asked for, and as cancelled otherwise.
- `stage_out()` raises `EngineUnavailable` for every transport failure, including an archive cut off by a dropped connection. The manager leaves a `COMPLETED` job unsettled after any `stage_out` error, retries on later passes, and reports a copy that has failed `COPY_ATTEMPTS_REPORTED` (10) times in the job's view. It never fails the job for it, so `SubmissionFailed` for an unreadable folder no longer settles a completed job.
- `find_submission()` fills `Submission.begin_at` from squeue's start time (`%S`) for a pending job handed over with `--begin`, so an adopted job keeps its begin time.
- `confirmed_at()` returns the time of the poll that produced the answer. The manager ignores a `GONE` whose `confirmed_at` is earlier than the job's `submitted` event, and never moves a job's confirmation time backward.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_polling.py`

```python
from datetime import UTC, datetime, timedelta

from qchem_workbench.remote.polling import PollGate

T0 = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


def test_a_new_gate_is_due_and_after_a_poll_waits_the_minimum_interval():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    assert gate.due() is True
    gate.started()
    gate.finished(changed=True)
    clock.now = T0 + timedelta(seconds=119)
    assert gate.due() is False
    clock.now = T0 + timedelta(seconds=120)
    assert gate.due() is True


def test_the_interval_doubles_while_nothing_changes_up_to_the_maximum():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    intervals = []
    for _ in range(5):
        gate.started()
        gate.finished(changed=False)
        intervals.append(gate.interval)
        clock.now = gate.next_at
    assert intervals == [240, 480, 600, 600, 600]


def test_a_change_returns_the_interval_to_the_minimum():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    for changed in (False, False, True):
        gate.started()
        gate.finished(changed=changed)
        clock.now = gate.next_at
    assert gate.interval == 120


def test_a_nudge_shortens_the_wait_but_never_below_the_minimum_since_the_last_poll():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    gate.started()
    gate.finished(changed=False)
    gate.started()
    gate.finished(changed=False)  # interval 480 from T0
    clock.now = T0 + timedelta(seconds=30)
    gate.nudge()
    assert gate.next_at == T0 + timedelta(seconds=120)
    assert gate.due() is False


def test_the_last_poll_time_survives_a_restart(tmp_path):
    clock = Clock()
    gate = PollGate(120, 600, clock, state_file=tmp_path / "poll.json")
    gate.started()
    gate.finished(changed=False)
    again = PollGate(120, 600, clock, state_file=tmp_path / "poll.json")
    clock.now = T0 + timedelta(seconds=60)
    assert (again.last, again.interval, again.due()) == (T0, 240, False)
```

`tests/unit/test_slurm_executor.py`:

```python
import time
from datetime import timedelta

import pytest

from conftest import JOB_A, JOB_B, login, make_bundle, slurm_target
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import is_stub, read_result
from qchem_workbench.executors.base import (
    Allocation,
    ExecutionState,
    Submission,
    SubmissionFailed,
    TargetFailure,
)
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.remote.hub import NotConnected

ROOT = "/home/clg_test/qcw"


@pytest.fixture
def slurm(hub, cluster, tmp_path, remote_clock):
    """A connected stub-engine Slurm target and its executor; bundles live in tmp/bundles."""
    hub.set_config(slurm_target(cluster, engine="stub"))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    return executor, bundles


def _submit(executor, bundles, job_id=JOB_A, **fields):
    allocation = fields.pop("allocation", Allocation(cpus=8))
    begin_at = fields.pop("begin_at", None)
    make_bundle(bundles / job_id, job_id=job_id, **fields)
    return executor.submit(bundles / job_id, allocation=allocation, begin_at=begin_at)


def _later(clock, seconds=120):
    clock.advance(seconds=seconds)


def test_submit_sends_the_bundle_and_script_then_runs_sbatch(slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    assert submission == Submission(job_id=JOB_A, handle="slurm:4242")
    folder = cluster.job_folder(JOB_A)
    assert (folder / "bundle.json").is_file() and (folder / "job.sh").is_file()
    assert cluster.commands()[1:] == [
        f"mkdir -p {ROOT}/jobs/{JOB_A}",
        f"tar -xf - -C {ROOT}/jobs/{JOB_A}",
        f"sbatch --parsable {ROOT}/jobs/{JOB_A}/job.sh"]
    assert cluster.jobs["4242"].directives["--cpus-per-task"] == "8"
    assert cluster.jobs["4242"].directives["--partition"] == "compute"


def test_a_delayed_start_goes_to_slurm_as_a_relative_begin_time(slurm, cluster, remote_clock):
    executor, bundles = slurm
    _submit(executor, bundles, begin_at=remote_clock.now + timedelta(hours=1))
    assert cluster.jobs["4242"].directives["--begin"] == "now+3600"


def test_a_submitted_job_reports_queued_until_the_next_poll(slurm, cluster):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    assert executor.status(submission) == ExecutionState.QUEUED
    assert not any(c.startswith("squeue") for c in cluster.commands())


def test_one_squeue_answers_for_every_job_of_the_target(slurm, cluster, remote_clock):
    executor, bundles = slurm
    a, b = _submit(executor, bundles, JOB_A), _submit(executor, bundles, JOB_B)
    cluster.start_job("4242")
    _later(remote_clock)
    assert executor.status(a) == ExecutionState.RUNNING
    assert executor.status(b) == ExecutionState.QUEUED
    assert [c for c in cluster.commands() if c.startswith(("squeue", "sacct"))] == [
        "squeue -u clg_test -h -o %i:%j:%T:%r"]


def test_a_status_within_the_interval_answers_from_the_last_poll_with_its_time(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    _later(remote_clock)
    executor.status(submission)
    polled_at = remote_clock.now
    _later(remote_clock, 60)
    cluster.start_job("4242")
    assert executor.status(submission) == ExecutionState.QUEUED
    assert executor.confirmed_at(submission) == polled_at
    assert sum(c.startswith("squeue") for c in cluster.commands()) == 1


def test_a_finished_job_is_read_from_sacct_and_its_output_is_copied_back(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED
    assert ("sacct -j 4242 -X -n -P -o JobID,JobName,State,ExitCode,Reason"
            in cluster.commands())
    executor.stage_out(submission, bundles / JOB_A)
    result = read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE)
    assert result.job_id == JOB_A


def test_a_stub_target_writes_the_stub_result_when_it_copies_the_output(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242", write_result=False)  # the stub job script only sleeps
    _later(remote_clock)
    executor.status(submission)
    executor.stage_out(submission, bundles / JOB_A)
    result = read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE)
    assert is_stub(result) and result.provenance.target == "hpc"


def test_a_time_limit_kill_fails_with_the_reason_from_sacct(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242", "TIMEOUT", runner_rc=None)
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.FAILED
    assert executor.failure(submission) == TargetFailure(
        "scheduler_time_limit",
        "Slurm stopped job 4242 at its time limit (24:00:00) before the engine wrote a result. "
        "Re-run it with a longer time_limit for this target.")


def test_without_accounting_the_state_comes_from_scontrol(slurm, cluster, remote_clock):
    executor, bundles = slurm
    cluster.accounting = False
    submission = _submit(executor, bundles)
    cluster.finish("4242", "OUT_OF_MEMORY", runner_rc=None)
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.FAILED
    assert "scontrol -o show job 4242" in cluster.commands()
    assert executor.failure(submission).reason == "scheduler_out_of_memory"


def test_a_job_that_slurm_no_longer_knows_is_read_from_its_folder(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.finish("4242")
    cluster.purge("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED


def test_a_job_with_no_record_and_no_exit_code_is_gone_with_a_reason(
        slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.start_job("4242")
    cluster.purge("4242")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.GONE
    assert executor.failure(submission).reason == "remote_record_missing"


def test_after_a_drop_the_target_is_unknown_and_after_reconnecting_the_job_is_reconciled(
        slurm, hub, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    cluster.drop_connections()
    _later(remote_clock)
    for _ in range(300):
        if not hub.interactive_open("hpc"):
            break
        time.sleep(0.01)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    assert (executor.last_error_scope, executor.last_error.startswith("Not connected")) == (
        "target", True)
    cluster.finish("4242")
    login(hub, "hpc")
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.COMPLETED


def test_cancel_runs_scancel_and_the_next_poll_reports_cancelled(slurm, cluster, remote_clock):
    executor, bundles = slurm
    submission = _submit(executor, bundles)
    executor.cancel(submission)
    assert "scancel 4242" in cluster.commands()
    _later(remote_clock)
    assert executor.status(submission) == ExecutionState.CANCELLED


def test_after_a_restart_find_submission_finds_the_job_by_its_name_in_the_queue(
        slurm, hub, cluster, remote_clock, tmp_path):
    executor, bundles = slurm
    _submit(executor, bundles)
    _later(remote_clock)
    fresh = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    assert fresh.find_submission(JOB_A) == Submission(job_id=JOB_A, handle="slurm:4242")


def test_sbatch_refusing_the_job_fails_the_submission_with_its_message(slurm, cluster):
    executor, bundles = slurm
    cluster.sbatch_error = "sbatch: error: invalid partition specified: compute\n"
    with pytest.raises(SubmissionFailed, match="invalid partition specified: compute"):
        _submit(executor, bundles)


def test_submitting_with_no_connection_raises_not_connected(slurm, hub, cluster):
    executor, bundles = slurm
    hub.disconnect("hpc")
    with pytest.raises(NotConnected):
        _submit(executor, bundles)


def test_a_slurm_target_reports_its_cpus_and_no_gpu_devices(slurm):
    executor, _ = slurm
    capacity = executor.capacity()
    assert (capacity.cpus, capacity.gpu_devices) == (32, ())
```

The capacity of `slurm_target` is 8 CPUs per job × 4 jobs at once = 32.

- [ ] **Step 2: Add the bundle helper and the `remote_world` fixture to `tests/conftest.py`**

```python
JOB_A = "0f8fad5b-d9cb-469f-a165-70867728950e"
JOB_B = "7c9e6679-7425-40de-944b-e07fc1f90ae7"


def make_bundle(directory, job_id=JOB_A, actor=None, target="hpc", device="cpu"):
    bundle = JobBundle(
        job_id=job_id, created_at=FIXED_TIME,
        molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
        calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf",
                                               basis="def2-svp", device=device)),
        image=EngineImage(reference="qcw-stub-engine", digest="sha256:" + "0" * 64),
        target=target, route="cli", actor=actor)
    bundle.write(directory)
    return directory


@pytest.fixture
def remote_world(manager_env, tmp_path):
    """A fake cluster and a hub that share manager_env's clock, for manager-level tests."""
    from qchem_workbench.remote.hub import ConnectionHub
    from remote_fakes import FakeCluster

    fake = FakeCluster(tmp_path / "remote", manager_env.clock)
    fake.start()
    h = ConnectionHub(tmp_path / "home" / "remote", clock=manager_env.clock,
                      user_known_hosts=None, load_default_keys=False, tz=MST)
    yield fake, h
    h.close()
    fake.stop()
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_polling.py tests/unit/test_slurm_executor.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.remote.polling'`.

- [ ] **Step 4: Write** `src/qchem_workbench/remote/polling.py`

```python
"""When a remote target may be polled next (spec section 3: no more often than every two
minutes, backing off while nothing changes).

A poll is one refresh of a target: one squeue, and at most one sacct (or the scontrol and
job-folder fallbacks) for the jobs that left the queue. started() records the poll's start
before any command is sent, so a failed or cut-off poll also counts. The interval doubles after
a poll that found no change, up to max_seconds, and returns to min_seconds after a change, a
submission or a cancel; it is never shorter than min_seconds after the last poll. The last
poll time is saved, so a restart of the service does not poll early.
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from ..storage.files import replace_text


class PollGate:
    def __init__(self, min_seconds: float, max_seconds: float, clock: Callable[[], datetime],
                 state_file: Path | None = None):
        self.min_seconds, self.max_seconds = float(min_seconds), float(max_seconds)
        self._clock = clock
        self._file = state_file
        self.last: datetime | None = None
        self.interval = self.min_seconds
        self._load()

    def _load(self) -> None:
        if self._file is None:
            return
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            self.last = datetime.fromisoformat(data["last"])
            self.interval = min(max(float(data["interval"]), self.min_seconds),
                                self.max_seconds)
        except (FileNotFoundError, KeyError, ValueError, TypeError):
            pass

    def _save(self) -> None:
        if self._file is not None and self.last is not None:
            replace_text(self._file, json.dumps({"last": self.last.isoformat(),
                                                 "interval": self.interval}))

    def set_limits(self, min_seconds: float, max_seconds: float) -> None:
        self.min_seconds, self.max_seconds = float(min_seconds), float(max_seconds)
        self.interval = min(max(self.interval, self.min_seconds), self.max_seconds)

    @property
    def next_at(self) -> datetime | None:
        if self.last is None:
            return None
        return self.last + timedelta(seconds=self.interval)

    def due(self) -> bool:
        return self.last is None or self._clock() >= self.next_at

    def started(self) -> None:
        self.last = self._clock()
        self._save()

    def finished(self, changed: bool) -> None:
        self.interval = (self.min_seconds if changed
                         else min(self.interval * 2, self.max_seconds))
        self._save()

    def nudge(self) -> None:
        """Something changed on the workbench's side (a submission or a cancel): check again
        after the minimum interval from the last poll."""
        self.interval = self.min_seconds
        self._save()
```

- [ ] **Step 5: Write** `src/qchem_workbench/remote/images.py`

```python
"""The engine image a remote target runs, and its digest for provenance.

An Apptainer target runs a SIF file: the one named in the target's settings, or the one that
`qcw targets image build` made (Task 12). Its digest is the content of "<sif>.digest" when the
workbench built it (the Docker image ID it was built from), or otherwise the SHA-256 of the
file, computed once over the interactive login and kept in image.json in the target's folder
together with the file's size and modification time. A Docker workstation runs an image
reference, and its digest is the image ID that `docker image inspect` reports there.

Over the automation host the workbench cannot run sha256sum, so it uses the digest it last
recorded; a target never checked over the interactive login has none.
"""

import json

from ..core.bundle import DIGEST_PATTERN, EngineImage
from ..executors.base import EngineUnavailable
from ..storage.files import replace_text

IMAGE_CACHE = "image.json"
SHA256_TIMEOUT_SECONDS = 600.0


def _cache_path(hub, name):
    return hub.target_dir(name) / IMAGE_CACHE


def _load(hub, name) -> dict:
    try:
        return json.loads(_cache_path(hub, name).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _save(hub, name, data: dict) -> None:
    replace_text(_cache_path(hub, name), json.dumps(data, indent=2))


def engine_image(hub, name: str) -> EngineImage:
    from ..executors.stub import StubExecutor

    config = hub.config(name)
    remote = config.remote
    if config.engine == "stub":
        return StubExecutor().image_reference()
    if remote.runtime == "docker":
        return _docker_image(hub, name, remote.image)
    path = hub.image_path(name)
    if path is None:
        raise EngineUnavailable(f"Target {name} has no engine image. Build one with: "
                                f"qcw targets image build {name}")
    cache = _load(hub, name)
    facts = hub.facts(name)
    if facts is None:
        if cache.get("path") == path and DIGEST_PATTERN.fullmatch(cache.get("digest", "")):
            return EngineImage(reference=path, digest=cache["digest"])
        raise EngineUnavailable(f"The workbench has not checked the engine image on "
                                f"{remote.host} yet. Connect once from the workbench window.")
    if facts.image_stat is None:
        raise EngineUnavailable(f"The engine image {path} does not exist on {remote.host}. "
                                f"Build it with: qcw targets image build {name}")
    if facts.image_digest and DIGEST_PATTERN.fullmatch(facts.image_digest):
        digest = facts.image_digest
    elif cache.get("path") == path and cache.get("stat") == facts.image_stat:
        digest = cache["digest"]
    else:
        result = hub.run(name, ["sha256sum", path], agent=False, interactive_only=True,
                         timeout=SHA256_TIMEOUT_SECONDS)
        if result.exit_status != 0:
            raise EngineUnavailable(f"sha256sum {path} failed on {remote.host}: "
                                    f"{result.stderr.strip()}")
        digest = "sha256:" + result.text.split()[0]
    _save(hub, name, {"path": path, "stat": facts.image_stat, "digest": digest})
    return EngineImage(reference=path, digest=digest)


def _docker_image(hub, name: str, image: str | None) -> EngineImage:
    remote = hub.config(name).remote
    if image is None:
        raise EngineUnavailable(f"Target {name} names no Docker image. Load one with: "
                                f"qcw targets image build {name}")
    cache = _load(hub, name)
    if hub.facts(name) is None:
        if cache.get("path") == image and DIGEST_PATTERN.fullmatch(cache.get("digest", "")):
            return EngineImage(reference=image, digest=cache["digest"])
        raise EngineUnavailable(f"Not connected to {remote.host}; connect to check the image.")
    result = hub.run(name, f"docker image inspect --format '{{{{.Id}}}}' {image}", agent=False,
                     interactive_only=True)
    digest = result.text.strip()
    if result.exit_status != 0 or not DIGEST_PATTERN.fullmatch(digest):
        raise EngineUnavailable(f"The engine image {image} was not found on {remote.host} "
                                f"({result.stderr.strip() or digest}). Load it with: "
                                f"qcw targets image build {name}")
    _save(hub, name, {"path": image, "stat": None, "digest": digest})
    return EngineImage(reference=image, digest=digest)
```

- [ ] **Step 6: Write** `src/qchem_workbench/executors/slurm.py`

```python
"""The Slurm-over-SSH executor (spec section 3).

submit() copies the bundle and a batch script into the job's folder on the cluster and runs
sbatch; a delayed start goes to Slurm as --begin, so the cluster starts the job while the
researcher's computer is off. status() answers from the target's last poll. A poll is one
squeue -u for every tracked job, then one sacct -j for the jobs that left the queue; when
accounting is disabled, scontrol -o show job; when Slurm no longer knows a job, its folder's
qcw-state/. Polls run no more often than PollGate allows. A dropped connection gives UNKNOWN,
never FAILED, and the next poll after reconnecting reconciles every job.

Jobs with an actor label use only the interactive login (spec section 3): they are never
submitted, polled, copied or cancelled through the automation host, and while only the
automation host is connected their status is UNKNOWN for that job alone.
"""

import math
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .. import __version__
from ..core.bundle import BUNDLE_FILE, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from ..core.gpu import calculation_wants_gpu
from ..core.result import write_result
from ..remote import commands as rc
from ..remote.hub import ConnectionHub, NotConnected
from ..remote.images import engine_image
from ..remote.jobscript import RunSpec, slurm_script
from ..remote.polling import PollGate
from ..remote.slurm import (
    SlurmRecord,
    accounting_disabled,
    execution_state,
    failure_for,
    parse_sacct,
    parse_sbatch,
    parse_scontrol,
    parse_squeue,
    unknown_job,
)
from ..remote.transfer import pack_stage_in, read_state, unpack_stage_out
from ..storage.folders import utc_now
from .base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    ExecutorDefaults,
    NeedsInteractiveLogin,
    Submission,
    SubmissionFailed,
    TargetFailure,
    agent_labelled,
)
from .local import can_fall_back_to_cpu
from .stub import stub_result

TRANSFER_TIMEOUT_SECONDS = 600.0
MISSING = "MISSING"  # neither Slurm nor the job folder says how the job ended


@dataclass(frozen=True)
class _Tracked:
    slurm_id: str
    agent: bool


class SlurmExecutor(ExecutorDefaults):
    def __init__(self, name: str, hub: ConnectionHub, bundle_dir_of: Callable[[str], Path], *,
                 clock: Callable[[], datetime] = utc_now):
        self.name = name
        self.hub = hub
        self._bundle_dir_of = bundle_dir_of
        self._clock = clock
        self.last_error: str | None = None
        self.last_error_scope = "target"
        self._lock = threading.RLock()
        self._tracked: dict[str, _Tracked] = {}
        self._records: dict[str, SlurmRecord] = {}
        self._confirmed: dict[str, datetime] = {}
        self._queue_names: dict[str, str] = {}  # job name -> Slurm ID, from the last squeue
        self._poll_error: str | None = None  # why the last poll failed, or None
        self._polled: set[str] = set()  # job IDs the last successful poll covered
        remote = self.config.remote
        self.gate = PollGate(remote.poll_seconds, remote.max_poll_seconds, clock,
                             state_file=hub.target_dir(name) / "poll.json")

    # Settings ------------------------------------------------------------------------------

    @property
    def config(self):
        return self.hub.config(self.name)

    @property
    def owns_delayed_start(self) -> bool:
        """True for delayed_handover "early": Slurm gets the job at once with --begin. For
        "at_start" the scheduler keeps the job and submits it at its start time."""
        return self.config.remote.slurm.delayed_handover == "early"

    @property
    def min_poll_seconds(self) -> float:
        return self.config.remote.poll_seconds

    @property
    def max_poll_seconds(self) -> float:
        return self.config.remote.max_poll_seconds

    def _user(self) -> str:
        return self.config.remote.username

    def _dir(self, job_id: str) -> str:
        return rc.job_dir(self.config.remote.remote_root, job_id)

    # Protocol: target ---------------------------------------------------------------------

    def image_reference(self) -> EngineImage:
        self.hub.require_reachable(self.name)
        return engine_image(self.hub, self.name)

    def capacity(self) -> Capacity:
        # The scheduler learns from this whether the target can take jobs now; the cluster
        # allocates GPUs itself, so no GPU devices are listed (docs/decisions.md).
        self.hub.require_reachable(self.name)
        config = self.config
        return Capacity(cpus=config.cpus_per_job * config.max_concurrent, gpu_devices=())

    def start_hold(self, actor: str | None) -> str | None:
        remote = self.config.remote
        if (agent_labelled(actor) and remote.automation is not None
                and not self.hub.interactive_open(self.name)):
            return (f"This job carries the actor label {actor!r}, so it starts only over your "
                    f"interactive login to {remote.host}, which is closed. Connect from the "
                    "workbench window to start it.")
        return None

    def stage_in(self, bundle_dir: Path) -> None:
        return None  # submit() sends the bundle with the batch script

    # Protocol: jobs -----------------------------------------------------------------------

    def _run(self, command, *, agent: bool, input: bytes | None = None,
             timeout: float | None = None):
        return self.hub.run(self.name, command, input=input, agent=agent, timeout=timeout)

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        bundle_dir = Path(bundle_dir)
        bundle = JobBundle.read(bundle_dir)
        config = self.config
        remote, slurm = config.remote, config.remote.slurm
        agent = agent_labelled(bundle.actor)
        wants = calculation_wants_gpu(bundle.calculation)
        if wants and slurm.gpus_per_job == 0 and not can_fall_back_to_cpu(bundle):
            raise SubmissionFailed(
                f"This job needs a GPU, but target {self.name} asks Slurm for no GPUs. Set "
                "gpus_per_job in the target's Slurm settings, or choose a device and method "
                "that run on the CPU.")
        gpus = slurm.gpus_per_job if wants else 0
        cpus = allocation.cpus if allocation is not None else config.cpus_per_job
        image = self.image_reference() if config.engine == "real" else None
        spec = RunSpec(job_id=bundle.job_id, root=remote.remote_root, cpus=cpus, image=image,
                       engine=config.engine, runtime="apptainer", modules=remote.modules,
                       isolate_network=remote.isolate_network, gpu="all" if gpus else None)
        now = self._clock()
        begin = (math.ceil((begin_at - now).total_seconds())
                 if begin_at is not None and begin_at > now else None)
        script = slurm_script(spec, slurm, begin_seconds=begin, gpus=gpus, version=__version__)
        archive = pack_stage_in({BUNDLE_FILE: ((bundle_dir / BUNDLE_FILE).read_bytes(), 0o644),
                                 rc.JOB_SCRIPT: (script.encode(), 0o755)})
        directory = self._dir(bundle.job_id)
        for command, data in ((rc.mkdir(directory), None), (rc.untar_into(directory), archive)):
            result = self._run(command, agent=agent, input=data,
                               timeout=TRANSFER_TIMEOUT_SECONDS)
            if result.exit_status != 0:
                raise SubmissionFailed(f"{command[0]} failed on {remote.host} (exit "
                                       f"{result.exit_status}): {result.stderr.strip()}")
        result = self._run(rc.sbatch(remote.remote_root, bundle.job_id), agent=agent)
        if result.exit_status != 0:
            raise SubmissionFailed(f"sbatch refused the job: {result.stderr.strip()}")
        try:
            slurm_id = parse_sbatch(result.text)
        except ValueError as exc:
            raise SubmissionFailed(str(exc)) from None
        with self._lock:
            self._tracked[bundle.job_id] = _Tracked(slurm_id, agent)
            self._records[bundle.job_id] = SlurmRecord(slurm_id, rc.job_name(bundle.job_id),
                                                       "PENDING", "Submitted", None, "sbatch")
            self._confirmed[bundle.job_id] = now
        self.gate.nudge()
        return Submission(job_id=bundle.job_id, handle=f"slurm:{slurm_id}")

    def _track(self, submission: Submission) -> _Tracked:
        with self._lock:
            tracked = self._tracked.get(submission.job_id)
            if tracked is not None:
                return tracked
        slurm_id = submission.handle.removeprefix("slurm:")
        try:
            actor = JobBundle.read(self._bundle_dir_of(submission.job_id)).actor
        except FileNotFoundError:
            actor = "unknown"  # without its bundle, treat the job as an agent's: interactive only
        tracked = _Tracked(slurm_id, agent_labelled(actor))
        with self._lock:
            self._tracked[submission.job_id] = tracked
        return tracked

    def status(self, submission: Submission) -> ExecutionState:
        tracked = self._track(submission)
        self._refresh()
        job_id = submission.job_id
        with self._lock:
            record = self._records.get(job_id)
            covered = job_id in self._polled
            error = self._poll_error
        host = self.config.remote.host
        if tracked.agent and not self.hub.interactive_open(self.name):
            # Never answered from the automation host, even from a cached record.
            self.last_error = (f"This job carries an actor label, so the workbench checks it "
                               f"only over your interactive login to {host}, which is closed. "
                               "Connect to update it.")
            self.last_error_scope = "job"
            return ExecutionState.UNKNOWN
        if error is not None:
            self.last_error, self.last_error_scope = error, "target"
            return ExecutionState.UNKNOWN
        if record is None or (not covered and record.source != "sbatch"):
            self.last_error = f"The workbench has not checked this job on {host} yet."
            self.last_error_scope = "job"
            return ExecutionState.UNKNOWN
        self.last_error, self.last_error_scope = None, "target"
        if record.state == MISSING:
            return ExecutionState.GONE
        return execution_state(record)

    def _refresh(self) -> None:
        with self._lock:
            tracked = dict(self._tracked)
        if not tracked or not self.gate.due():
            return
        interactive = self.hub.interactive_open(self.name)
        pollable = {j: t for j, t in tracked.items() if interactive or not t.agent}
        if not pollable:
            return  # only agent jobs, and only the automation host could be used
        self.gate.started()
        now = self._clock()
        try:
            found, via = self._poll(pollable)
        except (NotConnected, NeedsInteractiveLogin, EngineUnavailable) as exc:
            with self._lock:
                self._poll_error = str(exc)
                self._polled = set()
            self.gate.finished(changed=False)
            self.hub.record_check(self.name, now, self.gate.next_at)
            return
        covered = pollable if via == "interactive" else {
            j: t for j, t in pollable.items() if not t.agent}
        with self._lock:
            changed = any(self._records.get(j) is None or self._records[j].state != r.state
                          for j, r in found.items())
            for job_id in covered:
                if job_id in found:
                    self._records[job_id] = found[job_id]
                    self._confirmed[job_id] = now
            self._polled = set(covered)
            self._poll_error = None
        self.gate.finished(changed)
        self.hub.record_check(self.name, now, self.gate.next_at)

    def _poll(self, pollable: dict[str, _Tracked]) -> tuple[dict[str, SlurmRecord], str]:
        queue = self._run(rc.squeue(self._user()), agent=False)
        if queue.exit_status != 0:
            raise EngineUnavailable(f"squeue failed on {self.config.remote.host}: "
                                    f"{queue.stderr.strip()}")
        via = queue.via
        covered = {j: t for j, t in pollable.items() if via == "interactive" or not t.agent}
        listed = parse_squeue(queue.text)
        with self._lock:
            self._queue_names = {r.name: r.slurm_id for r in listed.values()}
        found: dict[str, SlurmRecord] = {}
        by_id = {t.slurm_id: j for j, t in covered.items()}
        for slurm_id, record in listed.items():
            if slurm_id in by_id:
                found[by_id[slurm_id]] = record
        missing = [j for j in covered if j not in found]
        if missing:
            ids = [covered[j].slurm_id for j in missing]
            records = self._accounting(ids)
            for job_id in missing:
                record = records.get(covered[job_id].slurm_id)
                found[job_id] = record or self._from_folder(job_id, covered[job_id])
        return found, via

    def _accounting(self, ids: list[str]) -> dict[str, SlurmRecord]:
        result = self._run(rc.sacct(ids), agent=False)
        if result.exit_status == 0:
            return parse_sacct(result.text)
        if not accounting_disabled(result.stderr):
            raise EngineUnavailable(f"sacct failed on {self.config.remote.host}: "
                                    f"{result.stderr.strip()}")
        records = {}
        for slurm_id in ids:
            shown = self._run(rc.scontrol_show(slurm_id), agent=False)
            if shown.exit_status == 0 and (record := parse_scontrol(shown.text)):
                records[slurm_id] = record
            elif shown.exit_status != 0 and not unknown_job(shown.stderr):
                raise EngineUnavailable(f"scontrol failed on {self.config.remote.host}: "
                                        f"{shown.stderr.strip()}")
        return records

    def _remote_state(self, job_id: str, agent: bool) -> dict[str, str] | None:
        """The job folder's qcw-state/ files, or None when the folder does not exist."""
        result = self._run(rc.tar_out(self._dir(job_id)), agent=agent,
                           timeout=TRANSFER_TIMEOUT_SECONDS)
        if result.exit_status not in (0, 2) or not result.stdout:
            return None
        with tempfile.TemporaryDirectory() as scratch:
            unpack_stage_out(result.stdout, Path(scratch))
            return read_state(Path(scratch))

    def _from_folder(self, job_id: str, tracked: _Tracked) -> SlurmRecord:
        state = self._remote_state(job_id, tracked.agent) or {}
        code = state.get("exit_code")
        name = rc.job_name(job_id)
        if code is None or not code.lstrip("-").isdigit():
            return SlurmRecord(tracked.slurm_id, name, MISSING, "", None, "folder")
        finished = int(code) in (0, 2)
        return SlurmRecord(tracked.slurm_id, name, "COMPLETED" if finished else "FAILED",
                           "", f"{code}:0", "folder")

    def find_submission(self, job_id: str) -> Submission | None:
        """Find a job that a crash left unrecorded: by its name in the last squeue, or by the
        Slurm ID its script wrote when it started. Until a poll is allowed, it raises
        EngineUnavailable rather than guess, because a wrong None would submit the job twice."""
        name = rc.job_name(job_id)
        with self._lock:
            slurm_id = self._queue_names.get(name)
        if slurm_id is None and self.gate.due():
            self.gate.started()
            queue = self._run(rc.squeue(self._user()), agent=False)
            self.gate.finished(changed=True)
            if queue.exit_status != 0:
                raise EngineUnavailable(f"squeue failed: {queue.stderr.strip()}")
            listed = parse_squeue(queue.text)
            with self._lock:
                self._queue_names = {r.name: r.slurm_id for r in listed.values()}
                slurm_id = self._queue_names.get(name)
        elif slurm_id is None:
            raise EngineUnavailable(
                f"The workbench checks {self.config.remote.host} at most every "
                f"{int(self.min_poll_seconds)} s; job {job_id} is looked up at the next check.")
        if slurm_id is None:
            state = self._remote_state(job_id, agent=False) or {}
            slurm_id = state.get("slurm_job_id") or None
        if slurm_id is None:
            return None
        with self._lock:
            self._tracked.setdefault(job_id, _Tracked(slurm_id, False))
        return Submission(job_id=job_id, handle=f"slurm:{slurm_id}")

    def cancel(self, submission: Submission) -> None:
        tracked = self._track(submission)
        result = self._run(rc.scancel(tracked.slurm_id), agent=tracked.agent)
        if result.exit_status != 0 and "Invalid job id" not in result.stderr:
            raise EngineUnavailable(f"scancel failed on {self.config.remote.host}: "
                                    f"{result.stderr.strip()}")
        self.gate.nudge()

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        tracked = self._track(submission)
        result = self._run(rc.tar_out(self._dir(submission.job_id)), agent=tracked.agent,
                           timeout=TRANSFER_TIMEOUT_SECONDS)
        if result.exit_status not in (0, 2) or not result.stdout:
            raise SubmissionFailed(f"the job folder on {self.config.remote.host} could not be "
                                   f"read: {result.stderr.strip()}")
        bundle_dir = Path(bundle_dir)
        unpack_stage_out(result.stdout, bundle_dir)
        self._write_stub_result(bundle_dir)

    def _write_stub_result(self, bundle_dir: Path) -> None:
        if self.config.engine != "stub":
            return
        out = bundle_dir / OUTPUT_DIR / RESULT_FILE
        state = read_state(bundle_dir)
        if out.exists() or state.get("exit_code") != "0":
            return
        try:
            started = datetime.fromisoformat(state["started_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            started = datetime.now(UTC)
        out.parent.mkdir(parents=True, exist_ok=True)
        write_result(out, stub_result(JobBundle.read(bundle_dir), started))

    def failure(self, submission: Submission) -> TargetFailure | None:
        with self._lock:
            record = self._records.get(submission.job_id)
        if record is None:
            return None
        host = self.config.remote.host
        if record.state == MISSING:
            return TargetFailure(
                "remote_record_missing",
                f"Slurm no longer has a record of job {record.slurm_id}, and its folder on "
                f"{host} holds no exit code, so the workbench cannot tell how it ended. "
                "Re-run the job.")
        if record.source == "folder" and record.state == "FAILED":
            return TargetFailure(
                "scheduler_failed",
                f"The job script of Slurm job {record.slurm_id} recorded exit code "
                f"{record.exit_code.split(':')[0]}. Its output is in qcw-state/ in the job "
                "folder.")
        return failure_for(record, self.config.remote.slurm.time_limit)

    def confirmed_at(self, submission: Submission) -> datetime | None:
        with self._lock:
            return self._confirmed.get(submission.job_id)

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 120.0
                          ) -> ExecutionState:
        submission = self.submit(bundle_dir)
        while (state := self.status(submission)) in (ExecutionState.QUEUED,
                                                      ExecutionState.RUNNING,
                                                      ExecutionState.UNKNOWN):
            time.sleep(max(poll_seconds, self.min_poll_seconds))
        if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
            self.stage_out(submission, bundle_dir)
        return state
```

`stage_out` raises `EngineUnavailable` for a transport failure and `SubmissionFailed` for a folder that is there but unreadable. For a `COMPLETED` job the manager retries either on later passes and never settles the job from a failed copy; for a `FAILED` job it logs a `SubmissionFailed` and settles the job from whatever reason exists (Task 2 review).

- [ ] **Step 7: Run the unit tests**

Run: `python -m uv run --extra app pytest tests/unit/test_polling.py tests/unit/test_slurm_executor.py -v`
Expected: all pass.

- [ ] **Step 8: Write the invariant tests**

Append to `tests/invariants/test_invariants.py`, and add `from conftest import MST` to its imports if Plan 2a's invariants do not import it:

```python
def _slurm_manager(manager_env, remote_world, **target):
    from conftest import login, slurm_target
    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.jobs.manager import JobManager

    cluster, hub = remote_world
    config = slurm_target(cluster, engine="stub", **target)
    hub.set_config(config)
    login(hub, "hpc")
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    return cluster, hub, manager


def test_a_dropped_connection_never_marks_a_job_as_failed(manager_env, remote_world):
    from conftest import login
    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager = _slurm_manager(manager_env, remote_world)
    job_id = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    manager_env.tick(manager)
    cluster.start_job(cluster.slurm_id_of(job_id))
    cluster.drop_connections()
    for _ in range(24):  # twelve minutes without a connection
        manager_env.tick(manager, seconds=30)
        view = manager.view(job_id)
        assert view.status.state not in (JobState.FAILED, JobState.CANCELLED)
    assert view.confirmed_current is False and view.unconfirmed_reason.startswith("Not connected")
    cluster.finish(cluster.slurm_id_of(job_id), write_result=False)
    login(hub, "hpc")
    for _ in range(15):  # the next poll the backoff allows, at most ten minutes away
        manager_env.tick(manager, seconds=60)
    assert manager.view(job_id).status.state == JobState.FINISHED


def test_polling_never_runs_more_often_than_every_two_minutes(manager_env, remote_world):
    cluster, hub, manager = _slurm_manager(manager_env, remote_world)
    first = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    for step in range(360):  # three hours in 30-second passes
        manager_env.tick(manager, seconds=30)
        if step == 20:
            cluster.start_job(cluster.slurm_id_of(first))
        if step == 40:
            manager.submit(manager_env.request(target="hpc"))
        if step == 120:
            cluster.finish(cluster.slurm_id_of(first), write_result=False)
    squeues = [c.at for c in cluster.calls if c.command.startswith("squeue")]
    saccts = [c.at for c in cluster.calls if c.command.startswith("sacct")]
    gaps = [(b - a).total_seconds() for a, b in zip(squeues, squeues[1:])]
    assert len(squeues) >= 10 and min(gaps) >= 120
    assert set(saccts) <= set(squeues)  # every sacct belongs to a poll that ran squeue
```

Run: `python -m uv run --extra app pytest tests/invariants -v -k "dropped_connection or two_minutes"`
Expected: 2 passed.

- [ ] **Step 8b: Test both handover choices and the concurrency limit under each**

Create `tests/unit/test_slurm_handover.py`:

```python
from datetime import timedelta

from conftest import MST, login, slurm_target
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.jobs.manager import JobManager
from qchem_workbench.jobs.model import JobState
from qchem_workbench.jobs.targets import SlurmConfig


def _manager(manager_env, remote_world, handover):
    cluster, hub = remote_world
    config = slurm_target(cluster, engine="stub", remote_fields={"slurm": SlurmConfig(
        partition="compute", delayed_handover=handover)})
    hub.set_config(config)
    login(hub, "hpc")
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    return cluster, executor, manager


def test_early_handover_gives_slurm_the_job_at_once_with_its_begin_time(manager_env,
                                                                          remote_world):
    cluster, executor, manager = _manager(manager_env, remote_world, "early")
    assert executor.owns_delayed_start is True
    begin = manager_env.clock.now + timedelta(hours=3)
    job_id = manager.submit(manager_env.request(target="hpc", not_before=begin))[0].spec.job_id
    manager_env.tick(manager)
    job = cluster.jobs[cluster.slurm_id_of(job_id)]
    assert job.directives["--begin"] == "now+10795"  # three hours less the 5-second tick
    assert manager.view(job_id).status.state == JobState.SUBMITTED


def test_at_start_handover_keeps_the_job_until_its_start_time_then_submits_it(manager_env,
                                                                               remote_world):
    cluster, executor, manager = _manager(manager_env, remote_world, "at_start")
    assert executor.owns_delayed_start is False
    begin = manager_env.clock.now + timedelta(hours=3)
    job_id = manager.submit(manager_env.request(target="hpc", not_before=begin))[0].spec.job_id
    manager_env.tick(manager)
    view = manager.view(job_id)
    assert view.status.state == JobState.QUEUED
    assert [h.code for h in view.holds] == ["start_time"]
    assert not any(c.startswith("sbatch") for c in cluster.commands())
    manager_env.tick(manager, seconds=3 * 3600)
    job = cluster.jobs[cluster.slurm_id_of(job_id)]
    assert "--begin" not in job.directives
```

The begin offset is computed when the job is submitted: the manager's tick advances the clock 5 s before it hands the job over, so 3 h becomes 10,795 s.

Append to `tests/invariants/test_invariants.py`:

```python
@pytest.mark.parametrize("handover", ["early", "at_start"])
def test_a_slurm_target_never_has_more_jobs_at_once_than_its_limit_in_either_handover_mode(
        manager_env, remote_world, handover):
    from conftest import login, slurm_target
    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.model import JobState
    from qchem_workbench.jobs.targets import SlurmConfig

    cluster, hub = remote_world
    config = slurm_target(cluster, engine="stub", max_concurrent=2, remote_fields={
        "slurm": SlurmConfig(partition="compute", delayed_handover=handover)})
    hub.set_config(config)
    login(hub, "hpc")
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    now = manager_env.clock.now
    starts = [None, now + timedelta(hours=1), None, now + timedelta(hours=2), None]
    ids = [manager.submit(manager_env.request(target="hpc", not_before=t))[0].spec.job_id
           for t in starts]
    active = ("PENDING", "RUNNING")
    for step in range(720):  # six hours in 30-second passes
        manager_env.tick(manager, seconds=30)
        handed = [j for j in cluster.jobs.values() if j.state in active]
        assert len(handed) <= 2
        if step % 20 == 19 and handed:  # every ten minutes the oldest job on the cluster ends
            oldest = min(handed, key=lambda j: int(j.slurm_id))
            cluster.finish(oldest.slurm_id, write_result=False)
    assert [manager.view(j).status.state for j in ids] == [JobState.FINISHED] * 5
```

Add `import pytest`, `from datetime import timedelta` and `from conftest import MST` to the invariants module's imports if they are not there. A fake job finishes regardless of its begin time; the invariant concerns how many jobs Slurm holds at once, which counts pending jobs that wait for their begin time.

Run: `python -m uv run --extra app pytest tests/unit/test_slurm_handover.py tests/invariants -v -k "handover or limit_in_either"`
Expected: 4 passed.

- [ ] **Step 9: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Polling Slurm and reconciling after a drop

Decided 2026-11-25 by Claude for the project lead (spec section 3; Alliance Running jobs page: "Do not run sq or squeue from a script or program at high frequency").

- A poll of a Slurm target is one `squeue -u <user>` for every job the workbench tracks there, then one `sacct -j <ids>` for the jobs that have left the queue. When sacct reports that accounting is disabled, `scontrol -o show job <id>` replaces it; when neither knows a job, the workbench reads the job folder's `qcw-state/` (the runner's exit code). A job with no record anywhere and no exit code fails with `remote_record_missing`.
- Polls start at least `poll_seconds` (120 s by default and at minimum) apart. The interval doubles after a poll that found no change, up to `max_poll_seconds` (600 s, provisional), and returns to the minimum after a change, a submission or a cancel. The last poll time is saved in the target's folder, so a restart does not poll early. A failed poll counts as a poll.
- `status()` answers from the last poll and reports when Slurm last confirmed the state, so the interface shows the real age of each state.
- A dropped connection makes the target's jobs UNKNOWN until the next poll after reconnecting, which reconciles them all from squeue, sacct or the job folder. A finished job's output is copied back before the job is settled; a copy cut off by a drop is retried.
- After a crash between `sbatch` and recording its job ID, the workbench finds the job by its name (`qcw-<job id>`) in the next squeue, or by the Slurm job ID its script wrote. Until a poll is allowed it waits rather than guess, because a wrong answer would submit the job twice.
- A Slurm target with `engine = "stub"` runs a job whose script only sleeps, and the workbench writes the stand-in result when it copies the output back.
- The target's `delayed_handover` decides whether the Slurm target owns delayed starts: `early` gives Slurm the job at once with `--begin`, and `at_start` leaves it to the scheduler, which submits it at its start time. `tests/invariants` checks the concurrency limit under both.
```

- [ ] **Step 10: Commit**

```bash
git add src/qchem_workbench/remote src/qchem_workbench/executors/slurm.py tests/conftest.py tests/unit/test_polling.py tests/unit/test_slurm_executor.py tests/unit/test_slurm_handover.py tests/invariants/test_invariants.py docs/decisions.md
git commit -m "Add the Slurm executor: submission with sbatch and --begin, one squeue and sacct per poll at most every two minutes with backoff, reconciliation from scontrol and the job folder, scheduler failure reasons, and the stub engine on clusters"
```

---

### Task 10: The SSH workstation executor

**Files:**
- Create: `src/qchem_workbench/executors/ssh.py`, `tests/unit/test_ssh_executor.py`
- Modify: `docs/decisions.md`

**Interfaces:**
- Consumes: as Task 9, plus `workstation_script`, `ws_helper` (Task 5) and `rc.ws` (Task 4).
- Produces: `SshWorkstationExecutor(name, hub, bundle_dir_of, *, clock=utc_now)` implementing the executor protocol with `owns_delayed_start = False`, handles of the form `ws:<job_id>`, `capacity()` from the probe (CPUs and GPU indices), and `gate`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_ssh_executor.py`

```python
import pytest

from conftest import JOB_A, JOB_B, login, make_bundle, ssh_target
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import read_result
from qchem_workbench.executors.base import Allocation, Capacity, ExecutionState, Submission
from qchem_workbench.executors.ssh import SshWorkstationExecutor
from remote_fakes import PASSWORD

ROOT = "/home/clg_test/qcw"


@pytest.fixture
def ws(hub, workstation, tmp_path, remote_clock):
    hub.set_config(ssh_target(workstation, engine="stub"))
    login(hub, "ws", {"Password: ": PASSWORD})
    bundles = tmp_path / "bundles"
    return SshWorkstationExecutor("ws", hub, lambda j: bundles / j, clock=remote_clock), bundles


def _submit(executor, bundles, job_id=JOB_A, gpu=None):
    make_bundle(bundles / job_id, job_id=job_id, target="ws")
    return executor.submit(bundles / job_id, allocation=Allocation(cpus=16, gpu_device=gpu))


def test_submit_sends_the_job_and_starts_it_with_the_helper(ws, workstation):
    executor, bundles = ws
    assert _submit(executor, bundles) == Submission(job_id=JOB_A, handle=f"ws:{JOB_A}")
    folder = workstation.job_folder(JOB_A)
    assert {p.name for p in folder.iterdir()} >= {"bundle.json", "job.sh", "qcw-ws.sh"}
    assert workstation.commands()[-1] == f"sh {ROOT}/jobs/{JOB_A}/qcw-ws.sh start"


def test_the_workstation_reports_its_cpus_and_gpus_from_the_probe(ws):
    executor, _ = ws
    assert executor.capacity() == Capacity(cpus=32, gpu_devices=("0", "1"))


def test_a_running_job_then_a_finished_job_is_reported_and_its_output_copied(
        ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.RUNNING
    workstation.ws_finish(JOB_A)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.COMPLETED
    executor.stage_out(submission, bundles / JOB_A)
    assert read_result(bundles / JOB_A / OUTPUT_DIR / RESULT_FILE).job_id == JOB_A


def test_a_runner_crash_is_failed_with_the_exit_code(ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.ws_finish(JOB_A, runner_rc=139, write_result=False)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.FAILED
    failure = executor.failure(submission)
    assert (failure.reason, failure.message) == (
        "engine_crashed",
        "The engine on 127.0.0.1 exited with code 139 without a result. Its output is in "
        "qcw-state/job.log in the job folder.")


def test_a_job_whose_process_vanished_is_failed_with_that_reason(ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    workstation.ws_vanish(JOB_A)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.FAILED
    assert executor.failure(submission).reason == "remote_process_vanished"


def test_a_removed_job_folder_is_gone(ws, workstation, remote_clock):
    import shutil

    executor, bundles = ws
    submission = _submit(executor, bundles)
    shutil.rmtree(workstation.job_folder(JOB_A))
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.GONE


def test_cancel_runs_the_helper_and_the_job_reports_cancelled(ws, workstation, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    executor.cancel(submission)
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.CANCELLED


def test_two_jobs_are_checked_in_one_poll_no_more_often_than_every_two_minutes(
        ws, workstation, remote_clock):
    executor, bundles = ws
    a, b = _submit(executor, bundles, JOB_A), _submit(executor, bundles, JOB_B, gpu="1")
    remote_clock.advance(seconds=120)
    executor.status(a)
    executor.status(b)
    remote_clock.advance(seconds=60)
    executor.status(a)
    statuses = [c for c in workstation.commands() if c.endswith("qcw-ws.sh status")]
    assert len(statuses) == 2


def test_without_a_connection_the_status_is_unknown_and_nothing_fails(ws, hub, remote_clock):
    executor, bundles = ws
    submission = _submit(executor, bundles)
    hub.disconnect("ws")
    remote_clock.advance(seconds=120)
    assert executor.status(submission) == ExecutionState.UNKNOWN
    assert executor.last_error_scope == "target"
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_ssh_executor.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.executors.ssh'`.

- [ ] **Step 3: Write** `src/qchem_workbench/executors/ssh.py`

```python
"""The SSH workstation executor (spec section 3: "a remote workstation reached over SSH").

The workstation is a Linux machine with Docker or Apptainer. submit() copies the bundle, the
launch script and the helper qcw-ws.sh into the job's folder and starts the job detached with
setsid nohup, so it keeps running when the connection drops. A poll runs the helper's status
for each tracked job, at most every poll_seconds (120 s by default), backing off while nothing
changes. The workbench does not own delayed starts on a workstation; the scheduler starts a
job at its start time.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .. import __version__
from ..core.bundle import BUNDLE_FILE, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from ..core.gpu import calculation_wants_gpu
from ..core.result import write_result
from ..remote import commands as rc
from ..remote.hub import ConnectionHub, NotConnected
from ..remote.images import engine_image
from ..remote.jobscript import RunSpec, workstation_script, ws_helper
from ..remote.polling import PollGate
from ..remote.transfer import pack_stage_in, read_state, unpack_stage_out
from ..storage.folders import utc_now
from .base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    ExecutorDefaults,
    Submission,
    SubmissionFailed,
    TargetFailure,
)
from .stub import stub_result

TRANSFER_TIMEOUT_SECONDS = 600.0


@dataclass(frozen=True)
class _Seen:
    word: str  # running, exited, cancelled, vanished or missing
    value: str


class SshWorkstationExecutor(ExecutorDefaults):
    owns_delayed_start = False

    def __init__(self, name: str, hub: ConnectionHub, bundle_dir_of: Callable[[str], Path], *,
                 clock: Callable[[], datetime] = utc_now):
        self.name, self.hub = name, hub
        self._bundle_dir_of = bundle_dir_of
        self._clock = clock
        self.last_error: str | None = None
        self.last_error_scope = "target"
        self._lock = threading.RLock()
        self._tracked: set[str] = set()
        self._seen: dict[str, _Seen] = {}
        self._confirmed: dict[str, datetime] = {}
        self._poll_error: str | None = None
        remote = self.config.remote
        self.gate = PollGate(remote.poll_seconds, remote.max_poll_seconds, clock,
                             state_file=hub.target_dir(name) / "poll.json")

    @property
    def config(self):
        return self.hub.config(self.name)

    @property
    def min_poll_seconds(self) -> float:
        return self.config.remote.poll_seconds

    @property
    def max_poll_seconds(self) -> float:
        return self.config.remote.max_poll_seconds

    def _dir(self, job_id: str) -> str:
        return rc.job_dir(self.config.remote.remote_root, job_id)

    def _run(self, command, *, input=None, timeout=None):
        return self.hub.run(self.name, command, input=input, agent=False, timeout=timeout)

    def image_reference(self) -> EngineImage:
        self.hub.require_reachable(self.name)
        return engine_image(self.hub, self.name)

    def capacity(self) -> Capacity:
        facts = self.hub.facts(self.name)
        if facts is None:
            raise NotConnected(f"Not connected to {self.config.remote.host}.")
        return Capacity(cpus=max(facts.cpus, 1), gpu_devices=facts.gpus)

    def stage_in(self, bundle_dir: Path) -> None:
        return None

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        if begin_at is not None:
            raise ValueError("a workstation target does not own delayed starts")
        bundle_dir = Path(bundle_dir)
        bundle = JobBundle.read(bundle_dir)
        config = self.config
        remote = config.remote
        cpus = allocation.cpus if allocation is not None else self.capacity().cpus
        gpu = None
        if calculation_wants_gpu(bundle.calculation):
            gpu = allocation.gpu_device if allocation is not None else "all"
        image = self.image_reference() if config.engine == "real" else None
        spec = RunSpec(job_id=bundle.job_id, root=remote.remote_root, cpus=cpus, image=image,
                       engine=config.engine, runtime=remote.runtime, modules=remote.modules,
                       isolate_network=remote.isolate_network, gpu=gpu)
        archive = pack_stage_in({
            BUNDLE_FILE: ((bundle_dir / BUNDLE_FILE).read_bytes(), 0o644),
            rc.JOB_SCRIPT: (workstation_script(spec, version=__version__).encode(), 0o755),
            rc.WS_HELPER: (ws_helper().encode(), 0o755)})
        directory = self._dir(bundle.job_id)
        steps = ((rc.mkdir(directory), None), (rc.untar_into(directory), archive),
                 (rc.ws(remote.remote_root, bundle.job_id, "start"), None))
        for command, data in steps:
            result = self._run(command, input=data, timeout=TRANSFER_TIMEOUT_SECONDS)
            if result.exit_status != 0:
                raise SubmissionFailed(f"{' '.join(command[:2])} failed on {remote.host} "
                                       f"(exit {result.exit_status}): {result.stderr.strip()}")
        with self._lock:
            self._tracked.add(bundle.job_id)
            self._seen[bundle.job_id] = _Seen("running", "")
            self._confirmed[bundle.job_id] = self._clock()
        self.gate.nudge()
        return Submission(job_id=bundle.job_id, handle=f"ws:{bundle.job_id}")

    def _refresh(self) -> None:
        with self._lock:
            tracked = sorted(self._tracked)
        if not tracked or not self.gate.due():
            return
        self.gate.started()
        now = self._clock()
        seen: dict[str, _Seen] = {}
        try:
            for job_id in tracked:
                result = self._run(rc.ws(self.config.remote.remote_root, job_id, "status"))
                if result.exit_status != 0:
                    if "No such file" in result.stderr or "cannot open" in result.stderr:
                        seen[job_id] = _Seen("missing", "")
                        continue
                    raise EngineUnavailable(f"the job helper failed on "
                                            f"{self.config.remote.host}: {result.stderr.strip()}")
                word, _, value = result.text.strip().partition(" ")
                seen[job_id] = _Seen(word, value)
        except EngineUnavailable as exc:
            with self._lock:
                self._poll_error = str(exc)
            self.gate.finished(changed=False)
            self.hub.record_check(self.name, now, self.gate.next_at)
            return
        with self._lock:
            changed = any(self._seen.get(j) != s for j, s in seen.items())
            self._seen.update(seen)
            for job_id in seen:
                self._confirmed[job_id] = now
            self._poll_error = None
        self.gate.finished(changed)
        self.hub.record_check(self.name, now, self.gate.next_at)

    def status(self, submission: Submission) -> ExecutionState:
        with self._lock:
            self._tracked.add(submission.job_id)
        self._refresh()
        with self._lock:
            error = self._poll_error
            seen = self._seen.get(submission.job_id)
        if error is not None or seen is None:
            self.last_error = error or "The workbench has not checked this job yet."
            self.last_error_scope = "target" if error else "job"
            return ExecutionState.UNKNOWN
        self.last_error, self.last_error_scope = None, "target"
        if seen.word == "running":
            return ExecutionState.RUNNING
        if seen.word == "cancelled":
            return ExecutionState.CANCELLED
        if seen.word == "missing":
            return ExecutionState.GONE
        if seen.word == "exited" and seen.value in ("0", "2"):
            return ExecutionState.COMPLETED
        return ExecutionState.FAILED

    def failure(self, submission: Submission) -> TargetFailure | None:
        with self._lock:
            seen = self._seen.get(submission.job_id)
        host = self.config.remote.host
        if seen is None:
            return None
        if seen.word == "vanished":
            return TargetFailure(
                "remote_process_vanished",
                f"The job's process on {host} stopped without recording an exit code, for "
                "example because the workstation restarted. Re-run the job.")
        if seen.word == "missing":
            return TargetFailure("remote_record_missing",
                                 f"The job's folder on {host} no longer exists. Re-run the job.")
        if seen.word == "exited" and seen.value not in ("0", "2"):
            return TargetFailure(
                "engine_crashed",
                f"The engine on {host} exited with code {seen.value} without a result. Its "
                "output is in qcw-state/job.log in the job folder.")
        return None

    def confirmed_at(self, submission: Submission) -> datetime | None:
        with self._lock:
            return self._confirmed.get(submission.job_id)

    def find_submission(self, job_id: str) -> Submission | None:
        result = self._run(rc.tar_out(self._dir(job_id)), timeout=TRANSFER_TIMEOUT_SECONDS)
        if result.exit_status not in (0, 2) or not result.stdout:
            return None
        import tempfile

        with tempfile.TemporaryDirectory() as scratch:
            unpack_stage_out(result.stdout, Path(scratch))
            started = "pid" in read_state(Path(scratch))
        if not started:
            return None
        with self._lock:
            self._tracked.add(job_id)
        return Submission(job_id=job_id, handle=f"ws:{job_id}")

    def cancel(self, submission: Submission) -> None:
        result = self._run(rc.ws(self.config.remote.remote_root, submission.job_id, "cancel"))
        if result.exit_status != 0 and "No such file" not in result.stderr:
            raise EngineUnavailable(f"cancel failed on {self.config.remote.host}: "
                                    f"{result.stderr.strip()}")
        self.gate.nudge()

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        result = self._run(rc.tar_out(self._dir(submission.job_id)),
                           timeout=TRANSFER_TIMEOUT_SECONDS)
        if result.exit_status not in (0, 2) or not result.stdout:
            raise SubmissionFailed(f"the job folder on {self.config.remote.host} could not be "
                                   f"read: {result.stderr.strip()}")
        bundle_dir = Path(bundle_dir)
        unpack_stage_out(result.stdout, bundle_dir)
        if self.config.engine == "stub":
            out, state = bundle_dir / OUTPUT_DIR / RESULT_FILE, read_state(bundle_dir)
            if not out.exists() and state.get("exit_code") == "0":
                out.parent.mkdir(parents=True, exist_ok=True)
                started = datetime.now(UTC)
                write_result(out, stub_result(JobBundle.read(bundle_dir), started))

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 120.0
                          ) -> ExecutionState:
        import time

        submission = self.submit(bundle_dir)
        while (state := self.status(submission)) in (ExecutionState.RUNNING,
                                                      ExecutionState.UNKNOWN):
            time.sleep(max(poll_seconds, self.min_poll_seconds))
        if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
            self.stage_out(submission, bundle_dir)
        return state
```

- [ ] **Step 4: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_ssh_executor.py -v`
Expected: all pass.

- [ ] **Step 5: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Remote workstations

Decided 2026-11-25 by Claude for the project lead (spec section 3).

- A workstation target is a Linux machine reached over SSH that runs the engine with Docker (by image ID, with `--network none`, the researcher's UID and the `qcw-cupy-cache` volume, as the local executor does) or Apptainer. Podman is not supported in version 1, because its GPU access uses CDI device names that differ from Docker's `--gpus`.
- Each job is started detached by the helper `qcw-ws.sh` with `setsid nohup`, so it keeps running when the connection drops, and the helper reports `running`, `exited <code>`, `cancelled` or `vanished` (no exit code and no process, for example after a restart, which fails the job with `remote_process_vanished`).
- The workstation's CPUs and GPU indices come from the probe the hub runs at each login, and GPU allocation follows the local executor's rules (`--gpus device=K`, or `CUDA_VISIBLE_DEVICES` with Apptainer).
- Polling follows the same two-minute rule and backoff as Slurm targets.
```

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/executors/ssh.py tests/unit/test_ssh_executor.py docs/decisions.md
git commit -m "Add the SSH workstation executor: detached jobs started by a helper, polled at most every two minutes, with exit codes, vanished processes and the stub engine"
```

---

### Task 11: Automation hosts: the guard script, the restricted key and the agent rule

**Files:**
- Create: `src/qchem_workbench/remote/scripts/qcw-remote-guard`, `src/qchem_workbench/remote/automation.py`, `tests/unit/test_guard_script.py`, `tests/unit/test_automation.py`
- Modify: `src/qchem_workbench/remote/session.py` (`check_host_key`), `src/qchem_workbench/remote/hub.py` (`check_automation`, `install_guard`), `tests/remote_fakes.py` (`guard_allows` runs the real script where `sh` exists), `tests/invariants/test_invariants.py`, `docs/decisions.md`

**Interfaces:**
- Consumes: `allowed_on_automation`, `GUARD` (Task 4), `ConnectionHub` (Task 8), `SlurmExecutor` (Task 9), `write_private_file` (Plan 2b `service/auth.py`).
- Produces:
  - `remote.automation`: `guard_script() -> str`, `guard_path(root) -> str`, `KEY_NAME = "automation_ed25519"`, `generate_automation_key(path, *, comment="qchem-workbench automation") -> str` (the public key line), `public_key_line(path) -> str`, `fingerprint(path) -> str`, `authorized_keys_line(public_key, *, root, user, source_addresses) -> str`.
  - `SshSession.check_host_key(requested_by)` (coroutine): the host-key step of `open()` on its own.
  - `ConnectionHub.check_automation(name, *, requested_by) -> LinkSnapshot` (starts in the background: trusts the automation host's key through the browser if it is new, then logs in with the key and runs one `squeue`), `ConnectionHub.install_guard(name) -> str` (installs the guard script over the interactive login and returns its remote path).

- [ ] **Step 1: Write** `src/qchem_workbench/remote/scripts/qcw-remote-guard`

```sh
#!/bin/sh
# qcw-remote-guard: the command= script of a qchem-workbench automation key.
#
# The key's line in ~/.ssh/authorized_keys (one line; the workbench prints it for you):
#   restrict,from="203.0.113.*",command="/home/u/qcw/bin/qcw-remote-guard /home/u/qcw u" ssh-ed25519 AAAA...
#
# sshd runs this script instead of the command the client sent, and puts that command in
# SSH_ORIGINAL_COMMAND (sshd(8), AUTHORIZED_KEYS FILE FORMAT, command="command"). The script
# runs it only when it is exactly one of the commands qchem-workbench sends to an automation
# host, checked word by word, and refuses everything else with exit status 126. The first
# argument is the workbench's folder on this cluster, and the second is the cluster user.
set -f
ROOT=$1
USER_NAME=$2
refuse() {
  echo "qcw-remote-guard: refused: $1" >&2
  exit 126
}
[ -n "$ROOT" ] && [ -n "$USER_NAME" ] || refuse "the key's command= must name the folder and user"
CMD=${SSH_ORIGINAL_COMMAND:-}
[ -n "$CMD" ] || refuse "no command"
case $CMD in
  *[!A-Za-z0-9_@%+=:,./\ -]*) refuse "a character outside the allowed set" ;;
esac
H='[0-9a-f]'
is_uuid() {
  case $1 in
    $H$H$H$H$H$H$H$H-$H$H$H$H-$H$H$H$H-$H$H$H$H-$H$H$H$H$H$H$H$H$H$H$H$H) return 0 ;;
  esac
  return 1
}
is_job_dir() {
  case $1 in
    "$ROOT"/jobs/*) is_uuid "${1#"$ROOT"/jobs/}" ;;
    *) return 1 ;;
  esac
}
is_number() {
  case $1 in
    ''|*[!0-9]*) return 1 ;;
  esac
  [ ${#1} -le 12 ]
}
is_numbers() {
  case $1 in
    ''|*[!0-9,]*|,*|*,|*,,*) return 1 ;;
  esac
  return 0
}
# Split on spaces. set -f keeps any * or ? literal, although the check above already refused them.
set -- $CMD
case "$#:$1" in
  3:mkdir)
    [ "$2" = -p ] && is_job_dir "$3" && exec mkdir -p "$3" ;;
  5:tar)
    [ "$2" = -xf ] && [ "$3" = - ] && [ "$4" = -C ] && is_job_dir "$5" \
      && exec tar -xf - -C "$5" ;;
  7:tar)
    [ "$2" = -cf ] && [ "$3" = - ] && [ "$4" = -C ] && is_job_dir "$5" \
      && [ "$6" = output ] && [ "$7" = qcw-state ] && exec tar -cf - -C "$5" output qcw-state ;;
  3:sbatch)
    [ "$2" = --parsable ] && [ "$3" = "${3%/job.sh}/job.sh" ] && is_job_dir "${3%/job.sh}" \
      && exec sbatch --parsable "$3" ;;
  4:sbatch)
    # Review fix round: a delayed start's relative begin time, computed just before sbatch.
    [ "$2" = --parsable ] && [ "$3" = "--begin=now+${3#--begin=now+}" ] \
      && is_number "${3#--begin=now+}" && [ ${#3} -le 21 ] \
      && [ "$4" = "${4%/job.sh}/job.sh" ] && is_job_dir "${4%/job.sh}" \
      && exec sbatch --parsable "$3" "$4" ;;
  6:squeue)
    [ "$2" = -u ] && [ "$3" = "$USER_NAME" ] && [ "$4" = -h ] && [ "$5" = -o ] \
      && [ "$6" = %i:%j:%T:%r ] && exec squeue -u "$3" -h -o %i:%j:%T:%r ;;
  8:sacct)
    [ "$2" = -j ] && is_numbers "$3" && [ "$4" = -X ] && [ "$5" = -n ] && [ "$6" = -P ] \
      && [ "$7" = -o ] && [ "$8" = JobID,JobName,State,ExitCode,Reason ] \
      && exec sacct -j "$3" -X -n -P -o JobID,JobName,State,ExitCode,Reason ;;
  2:scancel)
    is_number "$2" && exec scancel "$2" ;;
  5:scontrol)
    [ "$2" = -o ] && [ "$3" = show ] && [ "$4" = job ] && is_number "$5" \
      && exec scontrol -o show job "$5" ;;
  4:scontrol)
    # Task 9: move a pending job's begin time (relative) or set its Nice value (0 to 10000).
    [ "$2" = update ] && [ "$3" = "JobId=${3#JobId=}" ] && is_number "${3#JobId=}" \
      && case $4 in
           StartTime=now) true ;;
           StartTime=now+*) is_number "${4#StartTime=now+}" && [ ${#4} -le 23 ] ;;
           Nice=*) is_number "${4#Nice=}" && [ ${#4} -le 10 ] && [ "${4#Nice=}" -le 10000 ] ;;
           *) false ;;
         esac && exec scontrol update "$3" "$4" ;;
esac
refuse "not an allowed command"
```

The `.gitattributes` line from Task 5 keeps this file's LF line endings.

- [ ] **Step 2: Write the failing tests** `tests/unit/test_guard_script.py`

```python
import shutil
import subprocess

import pytest

from qchem_workbench.remote.automation import guard_script
from qchem_workbench.remote.commands import allowed_on_automation
from test_remote_commands import ALLOWED, JOB_DIR, REFUSED, ROOT

SH = shutil.which("sh")
pytestmark = pytest.mark.skipif(SH is None, reason="needs a POSIX sh")
STUBS = ("mkdir", "tar", "sbatch", "squeue", "sacct", "scancel", "scontrol", "rm", "bash", "id")
INJECTIONS = [
    "scancel 4242; rm -rf ~",
    "squeue -u clg_test -h -o %i:%j:%T:%r && id",
    f"mkdir -p {ROOT}/jobs/*",
    f"tar -xf - -C {ROOT}/jobs/../../x",
    "scancel $(id)",
    "scancel 4242\nid",
    "",
]


def _posix(path):
    text = path.as_posix()
    return "/" + text[0].lower() + text[2:] if text[1:2] == ":" else text


@pytest.fixture
def guard(tmp_path):
    script = tmp_path / "qcw-remote-guard"
    script.write_text(guard_script(), encoding="utf-8", newline="\n")
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name in STUBS:
        stub = stubs / name
        stub.write_text('#!/bin/sh\necho "QCW-RAN ${0##*/} $*"\n', encoding="utf-8",
                        newline="\n")
        stub.chmod(0o755)

    def run(command):
        env = {"PATH": _posix(stubs), "SSH_ORIGINAL_COMMAND": command}
        proc = subprocess.run([SH, str(script), ROOT, "clg_test"], env=env,
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr
    return run


@pytest.mark.parametrize("argv", ALLOWED)
def test_the_guard_runs_each_command_the_executor_sends_unchanged(guard, argv):
    code, out, _ = guard(" ".join(argv))
    assert code == 0
    assert out.strip() == "QCW-RAN " + " ".join(argv)


@pytest.mark.parametrize("argv", REFUSED)
def test_the_guard_refuses_every_command_the_grammar_refuses(guard, argv):
    code, out, err = guard(" ".join(argv))
    assert (code, out) == (126, "")
    assert err.startswith("qcw-remote-guard: refused:")


@pytest.mark.parametrize("command", INJECTIONS)
def test_the_guard_refuses_shell_syntax_globs_and_empty_commands(guard, command):
    code, out, _ = guard(command)
    assert (code, out) == (126, "")
    assert allowed_on_automation(command.split(" "), ROOT, "clg_test") is False


def test_the_guard_refuses_a_job_folder_of_another_root(guard):
    code, _, _ = guard(f"mkdir -p /home/other/qcw/jobs/{JOB_DIR.rsplit('/', 1)[1]}")
    assert code == 126
```

`tests/unit/test_automation.py`:

```python
import time

import asyncssh
import pytest

from conftest import login, slurm_target
from qchem_workbench.jobs.targets import AutomationConfig
from qchem_workbench.remote.automation import (
    authorized_keys_line,
    fingerprint,
    generate_automation_key,
    guard_path,
    public_key_line,
)

ROOT = "/home/clg_test/qcw"


def test_a_generated_key_reads_back_and_its_line_carries_the_three_restrictions(tmp_path):
    public = generate_automation_key(tmp_path / "automation_ed25519")
    assert public == public_key_line(tmp_path / "automation_ed25519")
    assert public.startswith("ssh-ed25519 ") and public.endswith(" qchem-workbench automation")
    line = authorized_keys_line(public, root=ROOT, user="clg_test",
                                source_addresses=("203.0.113.*", "2001:db8::/64"))
    assert line == (f'restrict,from="203.0.113.*,2001:db8::/64",command="{ROOT}/bin/'
                    f'qcw-remote-guard {ROOT} clg_test" {public}')
    assert fingerprint(tmp_path / "automation_ed25519").startswith("SHA256:")


def test_generating_a_key_refuses_to_overwrite_an_existing_one(tmp_path):
    generate_automation_key(tmp_path / "automation_ed25519")
    with pytest.raises(FileExistsError):
        generate_automation_key(tmp_path / "automation_ed25519")


def test_the_guard_is_installed_over_the_interactive_login_as_an_executable(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    assert hub.install_guard("hpc") == guard_path(ROOT)
    installed = cluster.path(guard_path(ROOT))
    assert installed.read_text(encoding="utf-8").startswith("#!/bin/sh\n# qcw-remote-guard")


def test_checking_the_automation_host_asks_about_its_key_then_logs_in_with_the_key(
        hub, cluster, tmp_path):
    import threading

    from conftest import answer_prompts

    generate_automation_key(tmp_path / "automation_ed25519")
    cluster.automation_keys.append(
        asyncssh.read_private_key(tmp_path / "automation_ed25519").convert_to_public())
    hub.set_config(slurm_target(cluster, remote_fields={"automation": AutomationConfig(
        host="127.0.0.1", port=cluster.port, identity_file=str(tmp_path / "automation_ed25519"),
        source_addresses=("127.0.0.1",))}))
    stop = threading.Event()
    thread = threading.Thread(target=answer_prompts, args=(hub.broker, {"host_key": True}, stop),
                              daemon=True)
    thread.start()
    hub.check_automation("hpc", requested_by="interface")
    for _ in range(500):
        if hub.snapshot("hpc").automation == "open":
            break
        time.sleep(0.01)
    stop.set()
    thread.join()
    assert hub.snapshot("hpc").automation == "open"
    assert cluster.logins == ["automation"]
    assert cluster.commands("automation") == ["squeue -u clg_test -h -o %i:%j:%T:%r"]
```

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_guard_script.py tests/unit/test_automation.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.remote.automation'`.

- [ ] **Step 4: Write** `src/qchem_workbench/remote/automation.py`

```python
"""The automation key and its command whitelist (spec section 3).

The key is an Ed25519 key that the workbench generates in its data folder, readable only by
the researcher. Its line in the cluster's authorized_keys carries the three restrictions the
Alliance Automation page asks for: restrict, from= (the researcher's fixed public addresses)
and command= (qcw-remote-guard, which allows exactly the commands the workbench sends to an
automation host; remote/commands.py holds the same grammar in Python).
"""

from importlib import resources
from pathlib import Path

import asyncssh

from ..service.auth import write_private_file
from .commands import GUARD

KEY_NAME = "automation_ed25519"


def guard_script() -> str:
    return (resources.files("qchem_workbench.remote") / "scripts" / GUARD).read_text(
        encoding="utf-8")


def guard_path(root: str) -> str:
    return f"{root}/bin/{GUARD}"


def generate_automation_key(path: Path, *, comment: str = "qchem-workbench automation") -> str:
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} already exists; remove it first to make a new key")
    key = asyncssh.generate_private_key("ssh-ed25519", comment=comment)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_private_file(path, key.export_private_key().decode("ascii"))
    return public_key_line(path)


def public_key_line(path: Path) -> str:
    key = asyncssh.read_private_key(Path(path))
    return key.export_public_key().decode("ascii").strip()


def fingerprint(path: Path) -> str:
    return asyncssh.read_private_key(Path(path)).get_fingerprint("sha256")


def authorized_keys_line(public_key: str, *, root: str, user: str,
                         source_addresses: tuple[str, ...]) -> str:
    return (f'restrict,from="{",".join(source_addresses)}",'
            f'command="{guard_path(root)} {root} {user}" {public_key}')
```

If `export_public_key` drops the comment, append it: the test expects the line to end with ` qchem-workbench automation`. asyncssh keeps a key's comment in `export_public_key` for OpenSSH format; check the generated line once and adjust `public_key_line` to add `key.get_comment()` if it is missing.

- [ ] **Step 5: Add the host-key check to the session and the automation steps to the hub**

In `src/qchem_workbench/remote/session.py`, add to `SshSession`:

```python
    async def check_host_key(self, requested_by: str) -> None:
        """The host-key step of open() on its own, so the researcher can trust an automation
        host's key from the browser before the unattended session first logs in."""
        await self._host_key(requested_by)
```

In `src/qchem_workbench/remote/hub.py`, add `import dataclasses` to the imports and these methods to `ConnectionHub`:

```python
    def check_automation(self, name: str, *, requested_by: str) -> LinkSnapshot:
        """Trust the automation host's key through the browser if it is new, then log in with
        the restricted key and run one squeue, in the background."""
        config = self.config(name)
        auto = config.remote.automation
        if auto is None:
            raise NotConnected(f"Target {name} has no automation host.")
        attended = dataclasses.replace(self._endpoint(config, automation=True, unattended=True),
                                       unattended=False)
        checker = self._new_session(name, "automation", attended)

        async def check() -> None:
            from .auth import AuthCancelled
            from .session import ConnectFailed

            try:
                await checker.check_host_key(requested_by)
            except (ConnectFailed, AuthCancelled) as exc:
                with self._lock:
                    link = self._links.setdefault(name, _Link())
                    link.automation = checker
                checker.last_error = str(exc)
                self._announce(name)
                return
            with self._lock:
                link = self._links.setdefault(name, _Link())
                link.automation = self._new_session(
                    name, "automation", self._endpoint(config, automation=True,
                                                       unattended=True))
                session = link.automation
            await session.open("service")
            if session.state == "open":
                remote = config.remote
                await session.run(to_command(["squeue", "-u", auto.username or remote.username,
                                              "-h", "-o", "%i:%j:%T:%r"]),
                                  timeout=remote.command_timeout_seconds)
            self._announce(name)

        with self._lock:
            self._links.setdefault(name, _Link()).tasks.append(self.loop.submit(check()))
        return self.snapshot(name)

    def install_guard(self, name: str) -> str:
        """Copy qcw-remote-guard to <remote_root>/bin over the interactive login."""
        from .automation import guard_path, guard_script
        from .commands import GUARD, mkdir, untar_into
        from .transfer import pack_stage_in

        remote = self.config(name).remote
        folder = f"{remote.remote_root}/bin"
        archive = pack_stage_in({GUARD: (guard_script().encode(), 0o755)}, folders=False)
        for command, data in ((mkdir(folder), None), (untar_into(folder), archive)):
            result = self.run(name, command, input=data, agent=False, interactive_only=True)
            if result.exit_status != 0:
                raise NotConnected(f"{command[0]} failed on {remote.host}: "
                                   f"{result.stderr.strip()}")
        return guard_path(remote.remote_root)
```

In `src/qchem_workbench/remote/transfer.py`, give `pack_stage_in` the keyword `folders: bool = True` and add the empty `output` and `qcw-state` folders only when it is true, so the guard's folder holds only the guard (Task 5's test uses the default and still passes).

- [ ] **Step 6: Make the fake run the real guard where `sh` exists**

In `tests/remote_fakes.py`, replace `guard_allows` with:

```python
    def guard_allows(self, command: str) -> bool:
        """Run the real qcw-remote-guard with stub programs on PATH where a POSIX sh exists,
        and fall back to the Python grammar elsewhere. Both must agree
        (tests/unit/test_guard_script.py)."""
        import shutil
        import subprocess

        from qchem_workbench.remote.automation import guard_script

        sh = shutil.which("sh")
        if sh is None:
            return allowed_on_automation(command.split(" "), self.guard_root, self.user)
        work = self.base / ".guard"
        if not work.is_dir():
            (work / "stubs").mkdir(parents=True)
            (work / "qcw-remote-guard").write_text(guard_script(), encoding="utf-8",
                                                   newline="\n")
            for name in ("mkdir", "tar", "sbatch", "squeue", "sacct", "scancel", "scontrol"):
                stub = work / "stubs" / name
                stub.write_text('#!/bin/sh\necho "QCW-RAN ${0##*/} $*"\n', encoding="utf-8",
                                newline="\n")
                stub.chmod(0o755)
        stubs = (work / "stubs").as_posix()
        if stubs[1:2] == ":":  # Git for Windows' sh reads /c/... paths
            stubs = "/" + stubs[0].lower() + stubs[2:]
        proc = subprocess.run([sh, str(work / "qcw-remote-guard"), self.guard_root, self.user],
                              env={"PATH": stubs, "SSH_ORIGINAL_COMMAND": command},
                              capture_output=True, text=True)
        return proc.returncode == 0 and proc.stdout.startswith("QCW-RAN ")
```

- [ ] **Step 7: Write the invariant tests**

Append to `tests/invariants/test_invariants.py`:

```python
def _automation_world(manager_env, remote_world, tmp_path):
    import asyncssh

    from conftest import login, slurm_target
    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.targets import AutomationConfig

    cluster, hub = remote_world
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    config = slurm_target(cluster, engine="stub", remote_fields={
        "automation": AutomationConfig(host="127.0.0.1", port=cluster.port,
                                       identity_file=str(tmp_path / "automation_key"),
                                       source_addresses=("127.0.0.1",))})
    hub.set_config(config)
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    return cluster, hub, manager, login


def test_a_job_with_an_agent_actor_label_never_runs_through_an_automation_host(
        manager_env, remote_world, tmp_path):
    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager, login = _automation_world(manager_env, remote_world, tmp_path)
    # One agent job submitted while the researcher is logged in, which then logs out...
    login(hub, "hpc")
    early = manager.submit(manager_env.request(target="hpc", actor="claude-code"))[0]
    manager_env.tick(manager)
    agent_slurm_id = cluster.slurm_id_of(early.spec.job_id)
    hub.disconnect("hpc")
    # ...one agent job and one job of the researcher's own submitted while logged out.
    late = manager.submit(manager_env.request(target="hpc", actor="claude-code"))[0]
    own = manager.submit(manager_env.request(target="hpc"))[0]
    for _ in range(40):
        manager_env.tick(manager, seconds=30)
    automation = cluster.commands("automation")
    assert any(c.startswith("sbatch") and own.spec.job_id in c for c in automation)
    for agent_job in (early.spec.job_id, late.spec.job_id):
        assert not any(agent_job in c for c in automation)
    assert not any(c == f"scancel {agent_slurm_id}" or f"-j {agent_slurm_id}" in c
                   for c in automation)
    late_view = manager.view(late.spec.job_id)
    assert late_view.status.state == JobState.QUEUED
    assert [h.code for h in late_view.holds] == ["interactive_login"]
    assert manager.view(early.spec.job_id).unconfirmed_reason.startswith(
        "This job carries an actor label")


def test_the_app_runs_only_whitelisted_commands_on_an_automation_host(
        manager_env, remote_world, tmp_path):
    from qchem_workbench.remote.commands import allowed_on_automation

    cluster, hub, manager, _ = _automation_world(manager_env, remote_world, tmp_path)
    first = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    for step in range(30):
        manager_env.tick(manager, seconds=60)
        if step == 3:
            cluster.finish(cluster.slurm_id_of(first), write_result=False)
        if step == 10:
            second = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
        if step == 14:
            manager.cancel(second, route="interface")
    automation = cluster.commands("automation")
    assert automation and not any(c.startswith("REFUSED") for c in automation)
    assert all(allowed_on_automation(c.split(" "), "/home/clg_test/qcw", "clg_test")
               for c in automation)
```

- [ ] **Step 8: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_guard_script.py tests/unit/test_automation.py tests/unit/test_hub.py tests/invariants -v`
Expected: all pass. On a host without `sh`, `test_guard_script.py` is skipped and the fake uses the Python grammar; Windows CI runners have Git for Windows' `sh`, so the script runs there too.

- [ ] **Step 9: Record the decisions in `docs/decisions.md`**

Append:

```markdown
## Automation hosts

Decided 2026-11-25 by Claude for the project lead (spec section 3; the Alliance Automation page as the controller read it on 2026-11-25).

- A Slurm target can name an automation host with its own key. The workbench generates the key on request (`automation_ed25519` in the target's folder in the data folder, Ed25519, readable only by the researcher) and prints its `authorized_keys` line with the three restrictions: `restrict`, `from="<the researcher's fixed public addresses>"` and `command="<remote root>/bin/qcw-remote-guard <remote root> <user>"`.
- `qcw-remote-guard` (`remote/scripts/`) is a POSIX sh script that runs the command in `SSH_ORIGINAL_COMMAND` only when it is exactly one of the workbench's automation commands, checked word by word: `mkdir -p`, `tar -xf - -C` and `tar -cf - -C ... output qcw-state` on a job folder under the remote root, `sbatch --parsable [--begin=now+<seconds>] <job folder>/job.sh`, `squeue -u <user> -h -o %i:%j:%T:%r`, `sacct -j <ids> -X -n -P -o JobID,JobName,State,ExitCode,Reason`, `scancel <id>`, `scontrol -o show job <id>`, and `scontrol update JobId=<id>` with `StartTime=now`, `StartTime=now+<seconds>` or `Nice=<0 to 10000>` (Task 9). Any other command, any character outside `A-Za-z0-9_@%+=:,./-` and space, and an empty command exit with status 126. The workbench installs it over the interactive login.
- The hub checks every command against the same grammar in Python before it sends it to an automation host (`allowed_on_automation`), and `tests/unit/test_guard_script.py` checks that the script and the grammar agree.
- The automation host's key is trusted through the browser, as the interactive host's is; an unattended session never accepts an unknown key.
- Alliance's own `command=` wrappers (`transfer_commands.sh` for scp and rsync, and a Slurm wrapper for squeue, scancel, sbatch, scontrol and sq) allow neither tar over exec nor `sacct`, so the workbench asks Alliance to accept its own guard script. If a site declines it, that cluster has no unattended polling or transfer: jobs keep running while the login is closed, but their states and results wait for the researcher's next login (`docs/guides/alliance-automation-node.md`).
- The workbench uses the automation host only while the interactive login is closed, and only for jobs with no actor label. An agent-labelled job waits with the hold `interactive_login`, and a running one keeps its last known state with the reason shown, until the researcher connects (spec section 3).
- Tar extraction on the cluster relies on GNU tar's own handling of member names (it strips a leading `/` and refuses `..` members by default). Task 17 confirms this from the GNU tar manual (`https://www.gnu.org/software/tar/manual/html_node/absolute.html`), which returned HTTP 429 when this plan was written; the workbench itself only ever sends regular files and folders.
```

- [ ] **Step 10: Commit**

```bash
git add src/qchem_workbench/remote tests/remote_fakes.py tests/unit/test_guard_script.py tests/unit/test_automation.py tests/invariants/test_invariants.py docs/decisions.md
git commit -m "Add automation hosts: a generated restricted key, the qcw-remote-guard command whitelist and its Python twin, a browser-approved host-key check, and the rule that agent-labelled jobs never use the automation host"
```

---

### Task 12: The engine image on remote targets

**Files:**
- Create: `tests/unit/test_remote_images.py`
- Modify: `src/qchem_workbench/remote/images.py` (`ImageState`, `ImageProvisioner`, `managed_sif`, `build_state`), `src/qchem_workbench/remote/session.py` (`stream_in`), `src/qchem_workbench/remote/hub.py` (`stream_in`, `image_path` reads the build state), `tests/remote_fakes.py` (`cat >`, `cat`, `docker load`, `docker image inspect`, `nohup`, `complete_image_build`), `docs/decisions.md`

**Interfaces:**
- Consumes: `ConnectionHub`, `SshSession`, `engine_image` (Task 9), `slurm` settings (Task 3).
- Produces:
  - `ImageState(state, reference, digest, message, updated_at)` with `state` in `unknown | missing | uploading | building | ready | failed`; `build_state(hub, name) -> ImageState`; `managed_sif(root, image_id) -> str` (`<root>/images/qcw-engine-<12 hex>.sif`); `BUILD_STATE = "image-build.json"`.
  - `ImageProvisioner(hub, *, run=subprocess.run, popen=subprocess.Popen, docker="docker", clock=utc_now, check_seconds=120.0, wait=time.sleep, on_ready=None)` with `start(name, local_image, *, background=True) -> ImageState`, `listeners: list[Callable[[str], None]]`. `on_ready(name, reference)` is called when a Docker workstation has loaded the image, so the service can record `remote.image`.
  - `SshSession.stream_in(command, chunks, *, timeout, progress=None) -> CommandResult` (coroutine) and `ConnectionHub.stream_in(name, command, chunks, *, timeout, progress=None) -> CommandResult` (interactive login only) and `ConnectionHub.refresh_facts(name)` (runs the probe again).

- [ ] **Step 1: Extend the fake** in `tests/remote_fakes.py`

Add to `FakeCluster.__init__`: `self.docker_images: dict[str, str] = {}  # reference -> image ID` and `self.image_builds: list[str] = []`. Add these cases to `_dispatch`, before the final `return`:

```python
            case ["sh", "-c", script] if script.startswith("cat > "):
                self.path(script[len("cat > "):]).write_bytes(stdin)
                return b"", "", 0
            case ["sh", "-c", script] if script.startswith("nohup sh "):
                self.image_builds.append(script)
                return b"", "", 0
            case ["cat", path]:
                local = self.path(path)
                if not local.is_file():
                    return b"", f"cat: {path}: No such file or directory\n", 1
                return local.read_bytes(), "", 0
            case ["docker", "load"]:
                reference = stdin.decode("utf-8", errors="replace").split("|", 1)[0]
                self.docker_images[reference] = "sha256:" + hashlib.sha256(stdin).hexdigest()
                return f"Loaded image: {reference}\n".encode(), "", 0
            case ["docker", "image", "inspect", "--format", "{{.Id}}", reference]:
                if reference not in self.docker_images:
                    return b"", f"Error: No such image: {reference}\n", 1
                return f"{self.docker_images[reference]}\n".encode(), "", 0
```

and add `["docker", "load"]` to the commands whose stdin `_process` reads (it is already listed). Add the method:

```python
    def complete_image_build(self, sif: str, image_id: str, rc: int = 0) -> None:
        """Finish an image build the way the build script does."""
        stem = sif.rsplit("/", 1)[1].removesuffix(".sif").removeprefix("qcw-engine-")
        images = self.path(sif).parent
        if rc == 0:
            self.path(sif).write_bytes(b"SIF image")
            self.path(sif + ".digest").write_text(image_id + "\n", encoding="utf-8")
        (images / f"build-{stem}.exit").write_text(f"{rc}\n", encoding="utf-8")
```

- [ ] **Step 2: Write the failing tests** `tests/unit/test_remote_images.py`

```python
import io
import subprocess

from conftest import login, slurm_target, ssh_target
from qchem_workbench.remote.images import ImageProvisioner, build_state, engine_image, managed_sif
from remote_fakes import PASSWORD

IMAGE_ID = "sha256:" + "c" * 64
ROOT = "/home/clg_test/qcw"
SIF = f"{ROOT}/images/qcw-engine-cccccccccccc.sif"


def _local_docker(archive: bytes):
    """Stand-ins for the local docker CLI: inspect gives IMAGE_ID; save streams `archive`."""
    def run(args, **kwargs):
        assert args[1:3] == ["image", "inspect"]
        return subprocess.CompletedProcess(args, 0, stdout=IMAGE_ID + "\n", stderr="")

    class Save:
        def __init__(self, args, stdout=None, stderr=None):
            assert args[1] == "save"
            self.stdout = io.BytesIO(archive)
            self.returncode = 0

        def wait(self, timeout=None):
            return 0

    return run, Save


def test_a_cluster_image_is_uploaded_built_in_a_slurm_job_and_recorded_by_image_id(
        hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    run, popen = _local_docker(b"docker archive bytes")
    provisioner = ImageProvisioner(hub, run=run, popen=popen, check_seconds=0,
                                   wait=lambda s: cluster.complete_image_build(SIF, IMAGE_ID))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", SIF, IMAGE_ID)
    tar = cluster.path(f"{ROOT}/images/qcw-engine-cccccccccccc.tar")
    assert tar.read_bytes() == b"docker archive bytes"
    build = next(j for j in cluster.jobs.values() if j.name == "qcw-image-cccccccccccc")
    assert (build.directives["--cpus-per-task"], build.directives["--mem"],
            build.directives["--time"]) == ("4", "8G", "2:00:00")
    image = engine_image(hub, "hpc")  # the provisioner probed again when the build ended
    assert (image.reference, image.digest) == (SIF, IMAGE_ID)


def test_a_failed_build_reports_the_exit_code_and_its_log(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    run, popen = _local_docker(b"x")
    provisioner = ImageProvisioner(
        hub, run=run, popen=popen, check_seconds=0,
        wait=lambda s: cluster.complete_image_build(SIF, IMAGE_ID, rc=255))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed"
    assert state.message == (f"apptainer build exited with code 255 on 127.0.0.1. Its output "
                             f"is in {ROOT}/images/build-cccccccccccc.out.")
    assert build_state(hub, "hpc").state == "failed"


def test_a_docker_workstation_loads_the_image_and_records_its_reference(hub, workstation):
    hub.set_config(ssh_target(workstation))
    login(hub, "ws", {"Password: ": PASSWORD})
    run, popen = _local_docker(b"qcw-engine:0.1.0|layers")
    ready = []
    provisioner = ImageProvisioner(hub, run=run, popen=popen, check_seconds=0,
                                   on_ready=lambda name, ref: ready.append((name, ref)))
    state = provisioner.start("ws", "qcw-engine:0.1.0", background=False)
    assert state.state == "ready" and ready == [("ws", "qcw-engine:0.1.0")]
    assert "qcw-engine:0.1.0" in workstation.docker_images


def test_building_needs_the_interactive_login(hub, cluster):
    hub.set_config(slurm_target(cluster))
    run, popen = _local_docker(b"x")
    state = ImageProvisioner(hub, run=run, popen=popen).start("hpc", "qcw-engine:0.1.0",
                                                              background=False)
    assert state.state == "failed"
    assert state.message.startswith("Not connected to 127.0.0.1")


def test_the_managed_sif_is_named_by_the_first_twelve_hex_digits_of_the_image_id():
    assert managed_sif(ROOT, IMAGE_ID) == SIF
```

The fake's `docker load` takes the reference from the archive's first field; the test archive `qcw-engine:0.1.0|layers` stands in for the tag that `docker save qcw-engine:0.1.0` records in a real archive.

- [ ] **Step 3: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_remote_images.py -v`
Expected: FAIL with `ImportError: cannot import name 'ImageProvisioner'`.

- [ ] **Step 4: Add streaming to the session and the hub**

In `src/qchem_workbench/remote/session.py`, add `import asyncio` to the imports and add to `SshSession`:

```python
    async def stream_in(self, command: str, chunks, *, timeout: float,
                        progress=None) -> CommandResult:
        """Run `command` with stdin fed from the blocking iterator `chunks` (read in a worker
        thread, so the loop never blocks), for uploads too large to hold in memory."""
        conn = self._conn
        if self.state != "open" or conn is None:
            raise SessionClosed(self.last_error or f"not connected to {self.endpoint.host}")
        loop = asyncio.get_running_loop()
        try:
            process = await conn.create_process(command, encoding=None)
            sent = 0
            while chunk := await loop.run_in_executor(None, next, chunks, b""):
                process.stdin.write(chunk)
                await process.stdin.drain()
                sent += len(chunk)
                if progress is not None:
                    progress(sent)
            process.stdin.write_eof()
            completed = await asyncio.wait_for(process.wait(), timeout)
        except (asyncssh.ChannelOpenError, asyncssh.ConnectionLost, OSError) as exc:
            self._lost()
            raise SessionClosed(f"The connection to {self.endpoint.host} was lost.") from exc
        stderr = (completed.stderr or b"").decode("utf-8", errors="replace")
        return CommandResult(completed.exit_status if completed.exit_status is not None
                             else 255, completed.stdout or b"", stderr, self.role)
```

In `src/qchem_workbench/remote/hub.py`, add:

```python
    def stream_in(self, name: str, command: str, chunks, *, timeout: float,
                  progress=None) -> CommandResult:
        if not self.interactive_open(name):
            raise NotConnected(self._closed_message(self.config(name).remote.host, None))
        with self._lock:
            session = self._links[name].interactive
        try:
            return self.loop.run(session.stream_in(command, chunks, timeout=timeout,
                                                   progress=progress), timeout + 30)
        except (SessionClosed, TimeoutError) as exc:
            self._announce(name)
            raise NotConnected(str(exc)) from exc
```

add `refresh_facts`, which runs the probe again over the open login:

```python
    def refresh_facts(self, name: str) -> None:
        if not self.interactive_open(name):
            raise NotConnected(self._closed_message(self.config(name).remote.host, None))
        with self._lock:
            session = self._links[name].interactive
        self.loop.run(self._probe(name, session), PROBE_TIMEOUT_SECONDS + 10)
        self._announce(name)
```

and replace `image_path` with:

```python
    def image_path(self, name: str) -> str | None:
        """The SIF file an Apptainer target runs: the one in its settings, or the one the
        workbench built (remote/images.py)."""
        from .images import build_state

        remote = self.config(name).remote
        if remote.runtime != "apptainer":
            return None
        if remote.image is not None:
            return remote.image
        state = build_state(self, name)
        return state.reference if state.state == "ready" else None
```

- [ ] **Step 5: Add the provisioner to** `src/qchem_workbench/remote/images.py`

Append:

```python
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal

from ..storage.folders import utc_now
from .commands import mkdir, untar_into
from .transfer import pack_stage_in

BUILD_STATE = "image-build.json"
# Provisional (docs/decisions.md, "Engine images on remote targets").
BUILD_CPUS, BUILD_MEMORY, BUILD_TIME = 4, "8G", "2:00:00"
UPLOAD_TIMEOUT_SECONDS = 4 * 3600.0
CHUNK_BYTES = 1 << 20

ImageStateName = Literal["unknown", "missing", "uploading", "building", "ready", "failed"]


@dataclass(frozen=True)
class ImageState:
    state: ImageStateName
    reference: str | None
    digest: str | None
    message: str
    updated_at: datetime | None


def managed_sif(root: str, image_id: str) -> str:
    return f"{root}/images/qcw-engine-{image_id.removeprefix('sha256:')[:12]}.sif"


def build_state(hub, name: str) -> ImageState:
    path = hub.target_dir(name) / BUILD_STATE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        return ImageState(**data)
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        remote = hub.config(name).remote
        if remote.image is not None:
            return ImageState("unknown", remote.image, None,
                              f"The target runs {remote.image}; the workbench checks it when "
                              "you connect.", None)
        return ImageState("missing", None, None,
                          f"No engine image yet. Build one with: qcw targets image build {name}",
                          None)


def _build_script(root: str, stem: str, image_id: str, tar: str, sif: str, slurm,
                  modules) -> str:
    lines = ["#!/bin/bash", f"#SBATCH --job-name=qcw-image-{stem}",
             f"#SBATCH --output={root}/images/build-{stem}.out",
             f"#SBATCH --cpus-per-task={BUILD_CPUS}", f"#SBATCH --mem={BUILD_MEMORY}",
             f"#SBATCH --time={BUILD_TIME}"]
    if slurm is not None and slurm.partition:
        lines.append(f"#SBATCH --partition={slurm.partition}")
    if slurm is not None and slurm.account:
        lines.append(f"#SBATCH --account={slurm.account}")
    lines += [f"module load {m}" for m in modules]
    lines += [
        f"apptainer build --force {sif}.partial docker-archive://{tar}",
        "rc=$?",
        'if [ "$rc" -eq 0 ]; then',
        f"  mv {sif}.partial {sif} && echo {image_id} > {sif}.digest && rm -f {tar}",
        "  rc=$?",
        "fi",
        f'echo "$rc" > {root}/images/build-{stem}.exit',
        'exit "$rc"',
    ]
    return "\n".join(lines) + "\n"


class ImageProvisioner:
    """Puts the workbench's engine image on a remote target: `docker load` on a Docker
    workstation, or an upload of `docker save` and an `apptainer build` (in a Slurm job on a
    cluster, detached on a workstation) for Apptainer. Everything runs over the interactive
    login; the result is recorded in image-build.json in the target's folder."""

    def __init__(self, hub, *, run=subprocess.run, popen=subprocess.Popen,
                 docker: str = "docker", clock: Callable[[], datetime] = utc_now,
                 check_seconds: float = 120.0, wait: Callable[[float], None] = time.sleep,
                 on_ready: Callable[[str, str], None] | None = None):
        self.hub, self._run, self._popen, self._docker = hub, run, popen, docker
        self._clock, self._check, self._wait = clock, check_seconds, wait
        self._on_ready = on_ready
        self.listeners: list[Callable[[str], None]] = []

    def _set(self, name: str, state: ImageStateName, message: str, *, reference=None,
             digest=None) -> ImageState:
        value = ImageState(state, reference, digest, message, self._clock())
        data = {**asdict(value), "updated_at": value.updated_at.isoformat()}
        replace_text(self.hub.target_dir(name) / BUILD_STATE, json.dumps(data, indent=2))
        for listener in list(self.listeners):
            listener(name)
        return value

    def start(self, name: str, local_image: str, *, background: bool = True) -> ImageState:
        state = self._set(name, "uploading", f"Uploading {local_image} to "
                                             f"{self.hub.config(name).remote.host}.")
        if background:
            threading.Thread(target=self._provision, args=(name, local_image), daemon=True,
                             name=f"qcw-image-{name}").start()
            return state
        return self._provision(name, local_image)

    def _provision(self, name: str, local_image: str) -> ImageState:
        try:
            return self._provision_or_raise(name, local_image)
        except Exception as exc:  # every failure ends as a recorded "failed" state
            return self._set(name, "failed", str(exc))

    def _chunks(self, local_image: str):
        proc = self._popen([self._docker, "save", local_image], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL)
        yield from iter(lambda: proc.stdout.read(CHUNK_BYTES), b"")
        if proc.wait() != 0:
            raise RuntimeError(f"docker save {local_image} failed")

    def _provision_or_raise(self, name: str, local_image: str) -> ImageState:
        inspect = self._run([self._docker, "image", "inspect", "--format", "{{.Id}}",
                             local_image], capture_output=True, text=True)
        image_id = inspect.stdout.strip()
        if inspect.returncode != 0 or not DIGEST_PATTERN.fullmatch(image_id):
            raise RuntimeError(f"The local engine image {local_image} was not found. Build it "
                               "with: qcw engine build")
        config = self.hub.config(name)
        remote = config.remote
        host, root = remote.host, remote.remote_root

        def progress(sent: int) -> None:
            self._set(name, "uploading", f"Uploaded {sent / 2**20:.0f} MB of {local_image} to "
                                         f"{host}.")

        if remote.runtime == "docker":
            result = self.hub.stream_in(name, "docker load", self._chunks(local_image),
                                        timeout=UPLOAD_TIMEOUT_SECONDS, progress=progress)
            if result.exit_status != 0:
                raise RuntimeError(f"docker load failed on {host}: {result.stderr.strip()}")
            if self._on_ready is not None:
                self._on_ready(name, local_image)
            return self._set(name, "ready", f"{local_image} is loaded on {host}.",
                             reference=local_image, digest=image_id)
        stem = image_id.removeprefix("sha256:")[:12]
        images = f"{root}/images"
        tar, sif = f"{images}/qcw-engine-{stem}.tar", managed_sif(root, image_id)
        self.hub.run(name, mkdir(images), agent=False, interactive_only=True)
        result = self.hub.stream_in(name, f"sh -c 'cat > {tar}'", self._chunks(local_image),
                                    timeout=UPLOAD_TIMEOUT_SECONDS, progress=progress)
        if result.exit_status != 0:
            raise RuntimeError(f"The upload to {host} failed: {result.stderr.strip()}")
        script = _build_script(root, stem, image_id, tar, sif, remote.slurm, remote.modules)
        archive = pack_stage_in({f"build-{stem}.sh": (script.encode(), 0o755)}, folders=False)
        self.hub.run(name, untar_into(images), input=archive, agent=False,
                     interactive_only=True)
        script_path = f"{images}/build-{stem}.sh"
        if config.kind == "slurm":
            started = self.hub.run(name, ["sbatch", "--parsable", script_path], agent=False,
                                   interactive_only=True)
        else:
            started = self.hub.run(
                name, f"sh -c 'nohup sh {script_path} > {images}/build-{stem}.out 2>&1 &'",
                agent=False, interactive_only=True)
        if started.exit_status != 0:
            raise RuntimeError(f"The image build could not start on {host}: "
                               f"{started.stderr.strip()}")
        self._set(name, "building", f"Building {sif} on {host}.", reference=sif)
        return self._await_build(name, host, images, stem, sif, image_id)

    def _await_build(self, name, host, images, stem, sif, image_id) -> ImageState:
        from .hub import NotConnected

        while True:
            self._wait(self._check)
            try:
                result = self.hub.run(name, ["cat", f"{images}/build-{stem}.exit"],
                                      agent=False, interactive_only=True)
            except NotConnected:
                self._set(name, "building", f"Building {sif} on {host}; the workbench checks "
                                            "the build again when you connect.", reference=sif)
                continue
            if result.exit_status != 0:
                continue  # the build has not finished
            code = result.text.strip()
            if code == "0":
                state = self._set(name, "ready", f"{sif} is ready on {host}.", reference=sif,
                                  digest=image_id)
                try:
                    self.hub.refresh_facts(name)  # the probe now finds the SIF and its digest
                except NotConnected:
                    pass
                return state
            return self._set(name, "failed",
                             f"apptainer build exited with code {code} on {host}. Its output "
                             f"is in {images}/build-{stem}.out.", reference=sif)
```

Move the new imports to the top of the module.

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/test_remote_images.py tests/unit/test_slurm_executor.py tests/unit/test_ssh_executor.py -v`
Expected: all pass.

- [ ] **Step 7: Record the decision in `docs/decisions.md`**

Append:

```markdown
## Engine images on remote targets

Decided 2026-11-25 by Claude for the project lead (spec sections 3 and 8).

- `qcw targets image build <target>` puts the local engine image on a remote target over the interactive login. On a Docker workstation it streams `docker save` into `docker load`. For Apptainer it streams `docker save` to `<remote root>/images/qcw-engine-<12 hex>.tar` and runs `apptainer build --force <sif>.partial docker-archive://<tar>`: on a cluster inside a Slurm job (4 CPUs, 8 GB, 2 hours, provisional), because login nodes are shared, and on a workstation detached with `nohup`. The workbench checks the build's exit file every 120 s.
- The built SIF file is named by the Docker image ID it came from, and `<sif>.digest` holds that ID, which every result then records as the image digest. A result from a cluster therefore names the same image ID as a local result from the same image. A SIF file the researcher supplies through `remote.image` is recorded by its SHA-256 instead, computed once over the interactive login and kept with the file's size and modification time.
- Whether the project publishes built images is still decided before the first release (spec section 8); this path needs none.
```

- [ ] **Step 8: Commit**

```bash
git add src/qchem_workbench/remote tests/remote_fakes.py tests/unit/test_remote_images.py docs/decisions.md
git commit -m "Put the engine image on remote targets: docker load on workstations, and an upload with apptainer build in a Slurm job on clusters, recorded by the Docker image ID"
```

---

### Task 13: The service and the HTTP API for remote targets

**Files:**
- Create: `src/qchem_workbench/remote/services.py`, `tests/unit/test_api_remote.py`
- Modify: `src/qchem_workbench/jobs/targets.py` (`build_executor`, `build_executors` for remote kinds), `src/qchem_workbench/jobs/manager.py` (`add_target`, `remove_target`), `src/qchem_workbench/api/context.py` (`remote`), `src/qchem_workbench/api/models.py`, `src/qchem_workbench/api/app.py`, `src/qchem_workbench/service/host.py`, `src/qchem_workbench/service/notify.py` (`Notifier.alert`), `tests/conftest.py` (`api_remote`, `browser_login`), `docs/api/openapi.json` (regenerated), `docs/decisions.md`

**Interfaces:**
- Consumes: everything in Tasks 2 to 12; Plan 2b `ApiContext`, `router`, `errors()`, `browser_errors()`, `Ctx`, `Who`, `Browser`, `_target_out`, `save_targets`, `record_change`, `SettingsStore.update`, `EventBus.publish`, `build_service`, `run_service`, `Notifier`.
- Produces:
  - `jobs.targets`: `build_executor(config, engine_image, *, hub=None, bundle_dir_of=None)` and Plan 2b's `build_executors(targets, engine_image, *, hub=None, bundle_dir_of=None) -> dict[str, Executor]`, extended for the `ssh` and `slurm` kinds.
  - `remote.services`: `RemoteServices(hub: ConnectionHub, images: ImageProvisioner)`.
  - `JobManager.add_target(config, executor)`, `JobManager.remove_target(name)`.
  - `ApiContext.remote: RemoteServices | None = None`.
  - `Notifier.alert(title, message)`: a desktop notification only, never email.
  - `api.app.start_target_events(ctx) -> TargetEvents` with `notify(name)` and `stop()`.

**Threading rule (review of Tasks 7 to 9, 2026-11-25).** The hub's and the prompt broker's listeners run on the SSH loop thread, often while a session holds its state. A listener must never take the job manager's lock, call the manager, or wait for anything: the manager calls executors that wait on the loop thread, so a listener that waited for the manager would deadlock the two threads. Every listener only puts the target's name on a queue (`TargetEvents.notify`), and a separate thread reads the queue and does the work (publishing the target event, the desktop alert, any manager call). Any other code in this task that reacts to hub or broker events follows the same rule, and `test_api_remote.py` includes a test that a listener returns while the manager's lock is held by another thread.
  - API models and routes, listed below as additions to the contract.

**Additions to the API contract (`docs/api/openapi.json`):**

| Operation | Credential | Body | Response | Errors |
|---|---|---|---|---|
| `POST /api/v1/targets` | any | `TargetConfig` | 201 `TargetOut` | 403, 409 (name taken), 413, 422, 503 (no remote services), 507 |
| `DELETE /api/v1/targets/{name}` | any | none | 204 | 403, 404, 409 (local target, or queued or running jobs), 507 |
| `PATCH /api/v1/targets/{name}` (extended) | any | `TargetPatch` with `engine` and `remote` | `TargetOut` | as before |
| `POST /api/v1/targets/{name}/connect` | any, without an actor label | none | 202 `TargetOut` | 403 (the request carries `X-QCW-Actor`), 404, 409 (local target) |
| `POST /api/v1/targets/{name}/disconnect` | any | none | `TargetOut` | 403, 404, 409 |
| `GET /api/v1/auth/prompts` | browser only | none | `list[AuthPromptOut]` | 403 |
| `POST /api/v1/auth/prompts/{prompt_id}/answer` | browser only | `AuthAnswerIn` | 204 | 403, 404 (answered or expired), 413, 422 (wrong number of answers, or no decision for a host key) |
| `POST /api/v1/auth/prompts/{prompt_id}/cancel` | browser only | none | 204 | 403, 404 |
| `DELETE /api/v1/targets/{name}/host-key` | browser only | none | `TargetOut` | 403, 404, 409 |
| `POST /api/v1/targets/{name}/automation/key` | any | `AutomationKeyIn` | `AutomationSetupOut` | 403, 404, 409 (not a Slurm target), 413, 422 |
| `POST /api/v1/targets/{name}/automation/guard` | any | none | `AutomationSetupOut` | 403, 404, 409, 503 (no interactive login) |
| `POST /api/v1/targets/{name}/automation/check` | any | none | 202 `TargetOut` | 403, 404, 409 |
| `POST /api/v1/targets/{name}/image` | any | `ImageBuildIn` | 202 `TargetOut` | 403, 404, 409 (stub engine or local target), 413 |
| `GET /api/v1/events` (extended) | any | none | adds `event: target` messages whose data is a `TargetOut` | as before |

A connect request that carries an actor label (`X-QCW-Actor`) is refused with 403 and the reason "A request with an actor label cannot start a login, because a login may put a password or Duo prompt in front of the researcher. Connect from the workbench window or the command line without an actor label." (controller decision, 2026-11-25), so an agent can never put a login prompt in front of the researcher. `TargetOut` gains `connection: ConnectionOut | None` and `image: ImageStateOut | None` (both `None` for the local target). `JobOut` gained `unconfirmed_reason` and `begin_at` in Task 2. `HoldCode` gained `interactive_login` and `JobFailureReason` gained the Plan 3 reasons in Task 2. Prompt text appears only in the browser-only `GET /api/v1/auth/prompts`; `ConnectionOut` and the event stream, which the command line also reads, carry only `waiting_prompts` (a count) and the plain `message`.

- [ ] **Step 1: Add the models to** `src/qchem_workbench/api/models.py`

Add `SecretStr` to the pydantic import, import `AutomationConfig`, `RemoteConfig` and `TargetConfig` from `..jobs.targets`, and add, in the "Targets, settings and the service" section:

```python
class PromptFieldOut(BaseModel):
    text: str
    echo: bool = Field(description="False for a secret: the browser masks what is typed")


class HostKeyOut(BaseModel):
    host: str
    port: int
    algorithm: str
    fingerprint: str = Field(description="SHA256:... as ssh-keygen -l prints it")


class AuthPromptOut(BaseModel):
    """A login prompt waiting for the researcher's answer in the browser. Only a browser
    session can read or answer it (spec section 4: authentication stays with the
    researcher)."""

    prompt_id: str
    target: str
    kind: Literal["keyboard_interactive", "password", "passphrase", "host_key"]
    name: str
    instructions: str
    fields: list[PromptFieldOut]
    host_key: HostKeyOut | None
    requested_by: Literal["interface", "cli", "service"]
    created_at: datetime
    expires_at: datetime


class AuthAnswerIn(BaseModel):
    """The answer to one prompt. For a host-key prompt, accept_host_key decides; for every
    other prompt, responses holds one answer per field. Answers go straight to the waiting
    login and are never stored or logged."""

    model_config = ConfigDict(extra="forbid")

    responses: list[Annotated[SecretStr, Field(max_length=MAX_PASSWORD_CHARS)]] = Field(
        default_factory=list, max_length=16)
    accept_host_key: bool | None = None


class RemoteFactsOut(BaseModel):
    user: str
    cpus: int
    tools: list[str]
    gpus: list[str]


class ConnectionOut(BaseModel):
    """The connection state of a remote target (spec section 3, interface requirements). The
    interface shows summary with a colour, an icon and a label, and message as the tooltip
    that says what happens next."""

    interactive: Literal["closed", "connecting", "waiting_for_answer", "open"]
    automation: Literal["not_configured", "idle", "open", "failed"]
    summary: Literal["connected", "automation_only", "connecting", "waiting_for_you",
                     "disconnected"]
    message: str
    connected_since: datetime | None
    last_error: str | None
    automation_error: str | None
    last_checked_at: datetime | None = Field(description="When the workbench last polled the "
                                                         "target's jobs")
    next_check_at: datetime | None
    waiting_prompts: int = Field(description="Login prompts waiting in the browser; their text "
                                             "is read with GET /api/v1/auth/prompts")
    facts: RemoteFactsOut | None
    host_key_fingerprints: list[str]


class ImageStateOut(BaseModel):
    state: Literal["unknown", "missing", "uploading", "building", "ready", "failed"]
    reference: str | None
    digest: str | None
    message: str
    updated_at: datetime | None


class AutomationKeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # AutomationConfig checks the full value when the route builds it.
    host: str = Field(pattern=r"^[A-Za-z0-9.:-]{1,253}$")
    port: int = Field(default=22, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=64)
    source_addresses: list[Annotated[str, Field(min_length=1, max_length=43)]] = Field(
        min_length=1, max_length=8)
    address_family: Literal["any", "ipv4", "ipv6"] = "any"
    regenerate: bool = False


class AutomationSetupOut(BaseModel):
    key_path: str
    public_key: str
    fingerprint: str
    authorized_keys_line: str = Field(description="The line to add to ~/.ssh/authorized_keys on "
                                                  "the cluster, with restrict, from= and "
                                                  "command=")
    guard_path: str
    guard_installed: bool


class ImageBuildIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image: str | None = Field(default=None, min_length=1, max_length=MAX_IMAGE_CHARS,
                              description="The local engine image; default: the engine_image "
                                          "setting")
```

Extend `TargetOut` and `TargetPatch`:

```python
class TargetOut(BaseModel):
    name: str
    config: TargetConfig
    available: bool
    unavailable_reason: str | None
    running: int
    queued: int
    connection: ConnectionOut | None = Field(description="None for the local target")
    image: ImageStateOut | None = Field(description="None for the local target")
```

and add to `TargetPatch`:

```python
    engine: Literal["real", "stub"] | None = None
    # The whole remote settings of an SSH or Slurm target; the kind cannot change.
    remote: RemoteConfig | None = None
```

Add the event message and extend the union:

```python
class TargetMessage(BaseModel):
    """An "event: target" message, sent when a target's connection, prompts, polling or image
    state changes. Its data line holds a TargetOut as JSON."""

    event: Literal["target"]
    id: str
    data: TargetOut


class EventMessage(RootModel[Annotated[JobMessage | ResyncMessage | TargetMessage,
                                       Field(discriminator="event")]]):
    ...  # docstring unchanged
```

- [ ] **Step 2: Write the remote services, the executors for the remote kinds and the manager methods**

`src/qchem_workbench/remote/services.py`:

```python
from dataclasses import dataclass

from .hub import ConnectionHub
from .images import ImageProvisioner


@dataclass
class RemoteServices:
    """The service's remote-target machinery: the connection hub and the image provisioner."""

    hub: ConnectionHub
    images: ImageProvisioner
```

In `src/qchem_workbench/jobs/targets.py`, replace Plan 2b's `build_executors` with:

```python
def build_executor(config: TargetConfig, engine_image: str, *, hub=None,
                   bundle_dir_of=None) -> "Executor":
    """The executor for one target, chosen by its kind. A remote kind needs the service's
    connection hub (remote/hub.py) and the function that names a job's bundle folder."""
    from ..executors.local import LocalDockerExecutor
    from ..executors.stub import StubExecutor

    if config.kind == "stub":
        return StubExecutor()
    if config.kind == "local-docker":
        return LocalDockerExecutor(engine_image)
    if hub is None or bundle_dir_of is None:
        raise ValueError(f"target {config.name} is a {config.kind} target; the service needs "
                         "its connection hub to run it")
    from ..executors.slurm import SlurmExecutor
    from ..executors.ssh import SshWorkstationExecutor

    hub.set_config(config)
    kind = SlurmExecutor if config.kind == "slurm" else SshWorkstationExecutor
    return kind(config.name, hub, bundle_dir_of)


def build_executors(targets: dict[str, TargetConfig], engine_image: str, *, hub=None,
                    bundle_dir_of=None) -> dict[str, "Executor"]:
    """One executor for each target, chosen by the target's kind."""
    return {name: build_executor(config, engine_image, hub=hub, bundle_dir_of=bundle_dir_of)
            for name, config in targets.items()}
```

Plan 2b's existing calls `build_executors(targets, engine_image)` keep working for local targets.

In `src/qchem_workbench/jobs/manager.py`, add after `set_target`:

```python
    def add_target(self, config: TargetConfig, executor: Executor) -> None:
        with self._lock:
            self.targets[config.name] = config
            self.executors[config.name] = executor

    def remove_target(self, name: str) -> None:
        with self._lock:
            self.targets.pop(name, None)
            self.executors.pop(name, None)
            self._unavailable.pop(name, None)
```

In `src/qchem_workbench/api/context.py`, add the field `remote: Any = None  # RemoteServices (remote/services.py); None in tests without remote targets` to `ApiContext`, after `startup_report`.

In `src/qchem_workbench/service/notify.py`, add to `Notifier`:

```python
    def alert(self, title: str, message: str) -> None:
        """A desktop notification only, for a login prompt. It is never emailed, and it names
        the target, never the prompt's text."""
        if self._settings.load().notifications.desktop:
            self._submit(self._alert, title, message)

    def _alert(self, title: str, message: str) -> None:
        try:
            self._desktop.send(title, message)
        except Exception as exc:
            log.warning("desktop notification failed (%s: %s)", type(exc).__name__, exc)
```

- [ ] **Step 3: Add the fixtures to `tests/conftest.py`**

```python
@pytest.fixture
def api_remote(api_env, tmp_path):
    """api_env with remote services: a fake cluster and a hub on api_env's clock."""
    from qchem_workbench.api.app import start_target_events
    from qchem_workbench.remote.hub import ConnectionHub
    from qchem_workbench.remote.images import ImageProvisioner
    from qchem_workbench.remote.services import RemoteServices
    from remote_fakes import FakeCluster

    fake = FakeCluster(tmp_path / "remote", api_env.clock)
    fake.start()
    h = ConnectionHub(api_env.ctx.home.root / "remote", clock=api_env.clock,
                      user_known_hosts=None, load_default_keys=False, tz=MST)
    api_env.ctx.remote = RemoteServices(hub=h, images=ImageProvisioner(h, clock=api_env.clock))
    published = []
    publish = api_env.ctx.bus.publish
    api_env.ctx.bus.publish = lambda kind, payload: (published.append((kind, payload)),
                                                     publish(kind, payload))[1]
    events = start_target_events(api_env.ctx)
    api_env.published = published
    yield api_env, fake
    events.stop()
    h.close()
    fake.stop()


def hpc_body(cluster, **fields):
    """The POST /api/v1/targets body of a stub-engine Slurm target on the fake cluster."""
    body = slurm_target(cluster, engine="stub", **fields).model_dump(mode="json")
    return body


def browser_login(browser, name, answers=None, timeout=20.0):
    """Answer every login prompt of target `name` through the browser-only routes, until the
    target is connected or the time runs out. Returns the kinds of prompt answered."""
    import time as _time

    from remote_fakes import DUO_PROMPT, PASSCODE, PASSWORD

    answers = answers or {"Password: ": PASSWORD, DUO_PROMPT: PASSCODE}
    kinds, deadline = [], _time.monotonic() + timeout
    while _time.monotonic() < deadline:
        for prompt in browser.get("/api/v1/auth/prompts").json():
            if prompt["target"] != name:
                continue
            if prompt["kind"] == "host_key":
                body = {"accept_host_key": True}
            else:
                body = {"responses": [answers[f["text"]] for f in prompt["fields"]]}
            r = browser.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/answer", json=body)
            if r.status_code == 204:
                kinds.append(prompt["kind"])
        target = next(t for t in browser.get("/api/v1/targets").json() if t["name"] == name)
        if target["connection"]["summary"] == "connected":
            return kinds
        _time.sleep(0.02)
    raise AssertionError(f"target {name} did not connect")
```

- [ ] **Step 4: Write the failing tests** `tests/unit/test_api_remote.py`

```python
from pathlib import Path

from conftest import browser_login, hpc_body
from remote_fakes import PASSWORD


def _target(env, name="hpc", headers=None):
    r = env.client.get("/api/v1/targets", headers=headers or env.auth())
    return next(t for t in r.json() if t["name"] == name)


def test_creating_a_slurm_target_saves_it_and_makes_its_command_line_jobs_need_approval(
        api_remote):
    env, cluster = api_remote
    r = env.client.post("/api/v1/targets", json=hpc_body(cluster),
                        headers=env.auth("agent-1"))
    assert r.status_code == 201
    assert r.json()["connection"]["summary"] == "disconnected"
    assert "hpc" in env.ctx.settings.load().approval.targets_requiring_approval
    saved = (env.ctx.home.targets).read_text(encoding="utf-8")
    assert '"name": "hpc"' in saved


def test_a_second_target_with_the_same_name_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    assert r.status_code == 409


def test_connecting_from_the_command_line_puts_every_prompt_in_the_browser_only(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    assert r.status_code == 202
    assert env.client.get("/api/v1/auth/prompts", headers=env.auth()).status_code == 403
    kinds = browser_login(env.browser(), "hpc")
    assert kinds == ["host_key", "keyboard_interactive", "keyboard_interactive"]
    connection = _target(env)["connection"]
    assert (connection["summary"], connection["facts"]["user"]) == ("connected", "clg_test")
    assert len(connection["host_key_fingerprints"]) == 1


def test_a_connect_request_with_an_actor_label_is_refused_and_starts_no_login(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/connect", headers=env.auth("agent-1"))
    assert r.status_code == 403
    assert r.json()["detail"].startswith("A request with an actor label cannot start a login")
    assert env.ctx.remote.hub.broker.pending() == [] and cluster.logins == []
    assert _target(env)["connection"]["summary"] == "disconnected"


def test_while_a_prompt_waits_the_command_line_sees_a_count_and_no_prompt_text(api_remote):
    import time

    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    for _ in range(300):
        if _target(env)["connection"]["waiting_prompts"]:
            break
        time.sleep(0.01)
    connection = _target(env)["connection"]
    assert connection["summary"] == "waiting_for_you"
    assert "SHA256" not in str(connection) and "Password" not in str(connection)


def test_a_prompt_answer_with_the_wrong_number_of_answers_is_refused(api_remote):
    import time

    env, cluster = api_remote
    browser = env.browser()
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    browser.post("/api/v1/targets/hpc/connect")
    for _ in range(300):
        prompts = browser.get("/api/v1/auth/prompts").json()
        if prompts:
            break
        time.sleep(0.01)
    r = browser.post(f"/api/v1/auth/prompts/{prompts[0]['prompt_id']}/answer",
                     json={"responses": ["a", "b"]})
    assert r.status_code == 422


def test_answering_a_prompt_that_no_longer_waits_is_not_found(api_remote):
    env, _ = api_remote
    r = env.browser().post("/api/v1/auth/prompts/no-such-prompt/answer",
                           json={"responses": ["x"]})
    assert r.status_code == 404


def test_target_events_carry_the_connection_state(api_remote):
    import time

    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    browser_login(env.browser(), "hpc")
    for _ in range(200):
        summaries = [p["connection"]["summary"] for kind, p in env.published if kind == "target"]
        if "connected" in summaries:
            break
        time.sleep(0.01)
    assert "waiting_for_you" in summaries and summaries[-1] == "connected"


def test_a_job_on_a_stub_slurm_target_runs_through_the_api_to_its_result(api_remote):
    env, cluster = api_remote
    browser = env.browser()
    browser.post("/api/v1/targets", json=hpc_body(cluster))
    browser.post("/api/v1/targets/hpc/connect")
    browser_login(browser, "hpc")
    job_id = env.submit(target="hpc")["jobs"][0]["job_id"]
    browser.post(f"/api/v1/approvals/{job_id}/approve")
    env.tick()
    slurm_id = cluster.slurm_id_of(job_id)
    cluster.finish(slurm_id, write_result=False)
    for _ in range(10):
        env.tick(seconds=120)
    job = env.client.get(f"/api/v1/jobs/{job_id}", headers=env.auth()).json()
    assert (job["state"], job["outcome"], job["target"]) == ("finished", "completed", "hpc")
    assert env.client.get(f"/api/v1/jobs/{job_id}/result",
                          headers=env.auth()).status_code == 200


def test_removing_a_target_with_queued_jobs_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.submit(target="hpc")
    r = env.client.delete("/api/v1/targets/hpc", headers=env.auth())
    assert r.status_code == 409


def test_the_local_target_cannot_be_removed(api_remote):
    env, _ = api_remote
    assert env.client.delete("/api/v1/targets/local", headers=env.auth()).status_code == 409


def test_the_automation_key_route_generates_the_key_and_gives_the_restricted_line(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["203.0.113.*"]})
    assert r.status_code == 200
    body = r.json()
    root = "/home/clg_test/qcw"
    assert body["authorized_keys_line"].startswith(
        f'restrict,from="203.0.113.*",command="{root}/bin/qcw-remote-guard {root} clg_test" '
        "ssh-ed25519 ")
    assert Path(body["key_path"]).is_file()
    assert _target(env)["config"]["remote"]["automation"]["host"] == "robot.example.org"


def test_no_login_answer_reaches_the_change_log_the_service_log_or_any_event(api_remote):
    env, cluster = api_remote
    browser = env.browser()
    browser.post("/api/v1/targets", json=hpc_body(cluster))
    browser.post("/api/v1/targets/hpc/connect")
    browser_login(browser, "hpc")
    home = env.ctx.home.root
    for path in home.rglob("*"):
        if path.is_file():
            assert PASSWORD.encode() not in path.read_bytes(), path
    assert PASSWORD not in str(env.published)
```

- [ ] **Step 5: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_api_remote.py -v`
Expected: FAIL, first with `ImportError: cannot import name 'start_target_events'`.

- [ ] **Step 6: Add the routes and the target events to** `src/qchem_workbench/api/app.py`

Add the imports:

```python
import queue as _queue
import threading

from fastapi import HTTPException

from ..core.ids import new_id  # only if not already imported
from ..jobs.targets import build_executor
from ..remote.automation import (
    KEY_NAME,
    authorized_keys_line,
    fingerprint,
    generate_automation_key,
    guard_path,
    public_key_line,
)
from ..remote.images import build_state
from .models import (
    AuthAnswerIn,
    AuthPromptOut,
    AutomationKeyIn,
    AutomationSetupOut,
    ConnectionOut,
    HostKeyOut,
    ImageBuildIn,
    ImageStateOut,
    PromptFieldOut,
    RemoteFactsOut,
)
```

Replace `_target_out` with:

```python
def _connection_out(ctx: ApiContext, name: str) -> ConnectionOut | None:
    config = ctx.manager.targets[name]
    if config.remote is None or ctx.remote is None:
        return None
    hub = ctx.remote.hub
    snap = hub.snapshot(name)
    facts = snap.facts
    return ConnectionOut(
        interactive=snap.interactive, automation=snap.automation, summary=snap.summary,
        message=snap.message, connected_since=snap.connected_since, last_error=snap.last_error,
        automation_error=snap.automation_error, last_checked_at=snap.last_checked_at,
        next_check_at=snap.next_check_at, waiting_prompts=snap.waiting_prompts,
        facts=None if facts is None else RemoteFactsOut(user=facts.user, cpus=facts.cpus,
                                                        tools=sorted(facts.tools),
                                                        gpus=list(facts.gpus)),
        host_key_fingerprints=hub.hostkeys.fingerprints(config.remote.host,
                                                        config.remote.port))


def _image_out(ctx: ApiContext, name: str) -> ImageStateOut | None:
    config = ctx.manager.targets[name]
    if config.remote is None or ctx.remote is None:
        return None
    state = build_state(ctx.remote.hub, name)
    return ImageStateOut(state=state.state, reference=state.reference, digest=state.digest,
                         message=state.message, updated_at=state.updated_at)


def _target_out(ctx: ApiContext, name: str) -> TargetOut:
    config = ctx.manager.targets.get(name)
    if config is None:
        raise NotFound(f"there is no compute target named {name!r}")
    unavailable = ctx.manager.unavailable_targets()
    rows = ctx.storage.jobs(target=name, states=[JobState.QUEUED, *ACTIVE_STATES])
    return TargetOut(name=name, config=config, available=name not in unavailable,
                     unavailable_reason=unavailable.get(name),
                     running=sum(1 for _, st in rows if st.state in ACTIVE_STATES),
                     queued=sum(1 for _, st in rows if st.state == JobState.QUEUED),
                     connection=_connection_out(ctx, name), image=_image_out(ctx, name))


def _remote_target(ctx: ApiContext, name: str):
    config = ctx.manager.targets.get(name)
    if config is None:
        raise NotFound(f"there is no compute target named {name!r}")
    if config.remote is None:
        raise InvalidOperation(f"target {name} is the local engine; it has no connection")
    if ctx.remote is None:
        raise EngineUnavailable("remote targets are not available in this service")
    return config, ctx.remote.hub


def _save_target(ctx: ApiContext, config, who, data: dict) -> None:
    save_targets(ctx.home.targets, {**ctx.manager.targets, config.name: config})
    ctx.manager.set_target(config)
    if config.remote is not None and ctx.remote is not None:
        ctx.remote.hub.set_config(config)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": config.name, **data})


def _prompt_out(prompt) -> AuthPromptOut:
    host_key = prompt.host_key
    return AuthPromptOut(
        prompt_id=prompt.prompt_id, target=prompt.target, kind=prompt.kind, name=prompt.name,
        instructions=prompt.instructions,
        fields=[PromptFieldOut(text=f.text, echo=f.echo) for f in prompt.fields],
        host_key=None if host_key is None else HostKeyOut(
            host=host_key.host, port=host_key.port, algorithm=host_key.algorithm,
            fingerprint=host_key.fingerprint),
        requested_by=prompt.requested_by, created_at=prompt.created_at,
        expires_at=prompt.expires_at)


def _automation_out(ctx: ApiContext, name: str, *, guard_installed: bool) -> AutomationSetupOut:
    config = ctx.manager.targets[name]
    remote, auto = config.remote, config.remote.automation
    key = Path(auto.identity_file)
    public = public_key_line(key)
    return AutomationSetupOut(
        key_path=str(key), public_key=public, fingerprint=fingerprint(key),
        authorized_keys_line=authorized_keys_line(public, root=remote.remote_root,
                                                  user=auto.username or remote.username,
                                                  source_addresses=auto.source_addresses),
        guard_path=guard_path(remote.remote_root), guard_installed=guard_installed)
```

Extend `patch_target` so that `engine` and `remote` pass through `TargetConfig.model_validate` with the other fields (they are part of `body.model_dump(exclude_unset=True, exclude={"clear"})` already) and so that the hub hears the change: replace its last four statements before `return` with a call to `_save_target(ctx, config, who, {**changes, "clear": list(body.clear)})`.

Add the routes after `patch_target`:

```python
@router.post("/targets", response_model=TargetOut, status_code=201,
             responses=errors(403, 409, 413, 422, 503, 507))
def create_target(body: TargetConfig, ctx: Ctx, who: Who) -> TargetOut:
    if body.name in ctx.manager.targets:
        raise InvalidOperation(f"a target named {body.name!r} already exists")
    if body.kind in ("ssh", "slurm") and ctx.remote is None:
        raise EngineUnavailable("remote targets are not available in this service")
    executor = build_executor(body, ctx.settings.load().engine_image,
                              hub=ctx.remote.hub if ctx.remote else None,
                              bundle_dir_of=ctx.storage.bundle_dir)
    save_targets(ctx.home.targets, {**ctx.manager.targets, body.name: body})
    ctx.manager.add_target(body, executor)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": body.name, "created": body.model_dump(mode="json")})
    if body.kind == "slurm":
        # Spec section 4 names cluster jobs as a reason for approval; adding a target only
        # tightens the limits, so any credential may do it.
        limits = ctx.settings.load().approval
        if body.name not in limits.targets_requiring_approval:
            ctx.settings.update(approval=limits.model_copy(update={
                "targets_requiring_approval": (*limits.targets_requiring_approval,
                                               body.name)}))
    return _target_out(ctx, body.name)


@router.delete("/targets/{name}", status_code=204, responses=errors(403, 404, 409, 507))
def delete_target(name: str, ctx: Ctx, who: Who) -> Response:
    if name not in ctx.manager.targets:
        raise NotFound(f"there is no compute target named {name!r}")
    if name == "local":
        raise InvalidOperation("the local target cannot be removed")
    open_jobs = ctx.storage.jobs(target=name, states=[JobState.QUEUED, *ACTIVE_STATES])
    if open_jobs:
        raise InvalidOperation(f"target {name} has {len(open_jobs)} queued or running job(s); "
                               "cancel them or let them finish first")
    remaining = {n: c for n, c in ctx.manager.targets.items() if n != name}
    save_targets(ctx.home.targets, remaining)
    ctx.manager.remove_target(name)
    if ctx.remote is not None:
        ctx.remote.hub.remove(name)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "removed": True})
    return Response(status_code=204)


CONNECT_WITH_ACTOR = ("A request with an actor label cannot start a login, because a login may "
                      "put a password or Duo prompt in front of the researcher. Connect from the "
                      "workbench window or the command line without an actor label.")


@router.post("/targets/{name}/connect", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, 503))
def connect_target(name: str, ctx: Ctx, who: Who) -> TargetOut:
    if who.actor is not None:
        # An agent must never put a login prompt in front of the researcher (controller
        # decision, 2026-11-25).
        raise HTTPException(403, CONNECT_WITH_ACTOR)
    _, hub = _remote_target(ctx, name)
    hub.connect(name, requested_by=who.route)
    return _target_out(ctx, name)


@router.post("/targets/{name}/disconnect", response_model=TargetOut,
             responses=errors(403, 404, 409, 503))
def disconnect_target(name: str, ctx: Ctx, who: Who) -> TargetOut:
    _, hub = _remote_target(ctx, name)
    hub.disconnect(name)
    return _target_out(ctx, name)


@router.get("/auth/prompts", response_model=list[AuthPromptOut], responses=browser_errors())
def list_prompts(ctx: Ctx, who: Browser) -> list[AuthPromptOut]:
    if ctx.remote is None:
        return []
    return [_prompt_out(p) for p in ctx.remote.hub.broker.pending()]


@router.post("/auth/prompts/{prompt_id}/answer", status_code=204,
             responses=browser_errors(404, 413, 422))
def answer_prompt(prompt_id: str, body: AuthAnswerIn, ctx: Ctx, who: Browser) -> Response:
    broker = ctx.remote.hub.broker if ctx.remote else None
    try:
        prompt = broker.get(prompt_id) if broker else None
    except KeyError:
        prompt = None
    if prompt is None:
        raise NotFound("this login prompt was answered or has expired")
    try:
        if prompt.kind == "host_key":
            if body.accept_host_key is None:
                raise HTTPException(422, "a host-key prompt needs accept_host_key")
            broker.answer_host_key(prompt_id, body.accept_host_key)
        else:
            broker.respond(prompt_id, [r.get_secret_value() for r in body.responses])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except KeyError:
        raise NotFound("this login prompt was answered or has expired") from None
    return Response(status_code=204)


@router.post("/auth/prompts/{prompt_id}/cancel", status_code=204,
             responses=browser_errors(404))
def cancel_prompt(prompt_id: str, ctx: Ctx, who: Browser) -> Response:
    try:
        ctx.remote.hub.broker.cancel(prompt_id, "you cancelled the login in the workbench "
                                                "window")
    except (KeyError, AttributeError):
        raise NotFound("this login prompt was answered or has expired") from None
    return Response(status_code=204)


@router.delete("/targets/{name}/host-key", response_model=TargetOut,
               responses=browser_errors(404, 409))
def forget_host_key(name: str, ctx: Ctx, who: Browser) -> TargetOut:
    config, hub = _remote_target(ctx, name)
    hub.hostkeys.forget(config.remote.host, config.remote.port)
    if config.remote.automation is not None:
        auto = config.remote.automation
        hub.hostkeys.forget(auto.host, auto.port)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="host_key",
                  data={"name": name, "forgotten": True})
    return _target_out(ctx, name)


@router.post("/targets/{name}/automation/key", response_model=AutomationSetupOut,
             responses=errors(403, 404, 409, 413, 422))
def automation_key(name: str, body: AutomationKeyIn, ctx: Ctx, who: Who) -> AutomationSetupOut:
    config, hub = _remote_target(ctx, name)
    if config.kind != "slurm":
        raise InvalidOperation("only a Slurm target can have an automation host")
    key = hub.target_dir(name) / KEY_NAME
    if body.regenerate and key.exists():
        key.unlink()
    if not key.exists():
        generate_automation_key(key)
    automation = AutomationConfig(host=body.host, port=body.port, username=body.username,
                                  identity_file=str(key),
                                  source_addresses=tuple(body.source_addresses),
                                  address_family=body.address_family)
    updated = config.model_copy(update={"remote": config.remote.model_copy(
        update={"automation": automation})})
    updated = TargetConfig.model_validate(updated.model_dump())
    _save_target(ctx, updated, who, {"automation": automation.model_dump(mode="json")})
    return _automation_out(ctx, name, guard_installed=False)


@router.post("/targets/{name}/automation/guard", response_model=AutomationSetupOut,
             responses=errors(403, 404, 409, 503))
def automation_guard(name: str, ctx: Ctx, who: Who) -> AutomationSetupOut:
    config, hub = _remote_target(ctx, name)
    if config.remote.automation is None:
        raise InvalidOperation(f"target {name} has no automation host; create its key first")
    hub.install_guard(name)
    return _automation_out(ctx, name, guard_installed=True)


@router.post("/targets/{name}/automation/check", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, 503))
def automation_check(name: str, ctx: Ctx, who: Who) -> TargetOut:
    config, hub = _remote_target(ctx, name)
    if config.remote.automation is None:
        raise InvalidOperation(f"target {name} has no automation host; create its key first")
    hub.check_automation(name, requested_by=who.route)
    return _target_out(ctx, name)


@router.post("/targets/{name}/image", response_model=TargetOut, status_code=202,
             responses=errors(403, 404, 409, 413, 503))
def build_image(name: str, body: ImageBuildIn, ctx: Ctx, who: Who) -> TargetOut:
    config, _ = _remote_target(ctx, name)
    if config.engine == "stub":
        raise InvalidOperation(f"target {name} runs the stub engine, which needs no image")
    ctx.remote.images.start(name, body.image or ctx.settings.load().engine_image)
    record_change(ctx.home.changes, route=who.route, actor=who.actor, kind="target",
                  data={"name": name, "image_build": body.image})
    return _target_out(ctx, name)


class TargetEvents:
    """Publishes an "event: target" message whenever a target's connection, prompts, polling
    or image changes, and sends a desktop notification when a new login prompt appears. The
    hub and the prompt broker call notify() from the SSH loop thread; the work runs on this
    thread, so a listener never waits for the job manager's lock."""

    def __init__(self, ctx: ApiContext):
        self.ctx = ctx
        self._queue: _queue.Queue = _queue.Queue()
        self._alerted: set[str] = set()
        self._thread = threading.Thread(target=self._run, daemon=True, name="qcw-targets")
        self._thread.start()

    def notify(self, name: str) -> None:
        self._queue.put(name)

    def stop(self) -> None:
        self._queue.put(None)
        self._thread.join(5)

    def _run(self) -> None:
        while (name := self._queue.get()) is not None:
            try:
                if name not in self.ctx.manager.targets:
                    continue
                out = _target_out(self.ctx, name)
                self.ctx.bus.publish("target", out.model_dump(mode="json"))
                self._alert(name)
            except Exception:
                log.exception("the change of target %s could not be published", name)

    def _alert(self, name: str) -> None:
        alert = getattr(self.ctx.notifier, "alert", None)
        if alert is None or self.ctx.remote is None:
            return
        for prompt in self.ctx.remote.hub.broker.pending(name):
            if prompt.prompt_id not in self._alerted:
                self._alerted.add(prompt.prompt_id)
                host = self.ctx.manager.targets[name].remote.host
                alert(f"Login needed for {name}",
                      f"The workbench window asks for your answer to log in to {host}.")


def start_target_events(ctx: ApiContext) -> TargetEvents:
    events = TargetEvents(ctx)
    if ctx.remote is not None:
        ctx.remote.hub.listeners.append(events.notify)
        ctx.remote.images.listeners.append(events.notify)
    return events
```

Import `AutomationConfig` and `TargetConfig` from `..jobs.targets`, `EngineUnavailable` from `..executors.base` and `log = logging.getLogger("qchem_workbench.api")` if `app.py` does not have them yet.

- [ ] **Step 7: Wire the service** in `src/qchem_workbench/service/host.py`

In `build_service`, create the hub before the executors and pass it to Plan 2b's `build_executors` call:

```python
    from ..remote.hub import ConnectionHub
    from ..remote.images import ImageProvisioner
    from ..remote.services import RemoteServices

    hub = ConnectionHub(home.root / "remote")
    if executors is None:
        executors = build_executors(targets, settings.engine_image, hub=hub,
                                    bundle_dir_of=storage.bundle_dir)
```

After `ctx` is created, add:

```python
    def image_loaded(name: str, reference: str) -> None:
        # A Docker workstation loaded the image: record it as the target's image.
        config = ctx.manager.targets[name]
        updated = config.model_copy(update={"remote": config.remote.model_copy(
            update={"image": reference})})
        save_targets(home.targets, {**ctx.manager.targets, name: updated})
        ctx.manager.set_target(updated)
        hub.set_config(updated)

    ctx.remote = RemoteServices(hub=hub, images=ImageProvisioner(hub, on_ready=image_loaded))
    ctx.target_events = start_target_events(ctx)
```

with `from ..api.app import start_target_events` and `from ..jobs.targets import save_targets` among the imports. In `run_service`, in the block that runs on stop (where it releases sleep and marks the index clean), add first:

```python
        if ctx.remote is not None:
            ctx.target_events.stop()
            ctx.remote.hub.close()  # closes every SSH session; jobs keep running on the hosts
```

Give `ApiContext` the field `target_events: Any = None` beside `remote`.

- [ ] **Step 8: Regenerate the contract and run the tests**

Run: `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`, then `python -m uv run --extra app pytest tests/unit -q`
Expected: all pass, including the 13 tests in `test_api_remote.py` and Plan 2b's contract test. The invariant `test_every_api_operation_except_browser_approval_has_a_command_line_equivalent` fails from this task until Task 14 adds the commands, so this task runs `tests/unit` only.

- [ ] **Step 9: Record the decision in `docs/decisions.md`**

Append:

```markdown
## The API for remote targets and login prompts

Decided 2026-11-25 by Claude for the project lead (spec sections 3 and 4).

- Targets are created with `POST /api/v1/targets` and removed with `DELETE /api/v1/targets/{name}` (refused for the local target and for a target with queued or running jobs). A new Slurm target is added to the approval limits' `targets_requiring_approval`, because spec section 4 names cluster jobs as a reason for approval; adding a target only tightens the limits.
- Any credential can ask a target to connect or disconnect, so the command line and agents can start a login. Only a browser session can read login prompts (`GET /api/v1/auth/prompts`), answer them, cancel them, or remove a trusted host key. The command line sees only the count of waiting prompts and the plain message, never the prompt text (spec section 4: "Password and Duo prompts appear in the workbench window and as a desktop notification, and never on the command line").
- A new prompt also sends a desktop notification that names the target and never the prompt's text, and never goes by email.
- Answers are `SecretStr` values that go straight to the waiting login; they are not stored, logged or published, and the request log of the service does not hold bodies.
- `event: target` messages on the event stream carry the target's state, so the interface updates without polling.
- The engine image is built on a target with `POST /api/v1/targets/{name}/image`, and the automation host is set up with the `automation/key`, `automation/guard` and `automation/check` routes.
```

- [ ] **Step 10: Commit**

```bash
git add src/qchem_workbench docs/api/openapi.json tests/conftest.py tests/unit/test_api_remote.py docs/decisions.md
git commit -m "Serve remote targets through the API: create and remove targets, connect and disconnect, answer login prompts from the browser only, set up the automation host, build the engine image, and publish target events"
```

---

### Task 14: The command line for remote targets

**Files:**
- Modify: `src/qchem_workbench/cli/admin_cmds.py`, `src/qchem_workbench/cli/client.py` (`ServiceClient.delete`), `src/qchem_workbench/cli/documents.py`, `src/qchem_workbench/cli/coverage.py`, `docs/schemas/` (regenerated), `tests/unit/test_cli_admin.py`
- Create: `tests/unit/test_cli_remote.py`

**Interfaces:**
- Consumes: the routes of Task 13; Plan 2b `common.service`, `api`, `emit`, `fail`, `document`, `JsonOption`, `EXIT_INPUT`, the exit code 6 for a wait that timed out.
- Produces:
  - `qcw targets add-slurm NAME --host H --user U --root PATH [--port N] [--key FILE] [--no-agent] [--no-ssh-config] [--cpus-per-job 8] [--max-concurrent 4] [--partition P] [--account A] [--time-limit T] [--mem M] [--gpus N] [--gpu-type T] [--module M]... [--mail USER] [--mail-type TYPE]... [--directive --name=value]... [--image SIF] [--stub] [--auto-reconnect] [--poll-seconds S] [--delayed-handover early|at-start]`; its help states the caveat of each handover choice.
  - The help of Plan 2b's `--actor` option (`ActorOption` in `cli/common.py`) says that an actor label keeps the job off automation hosts.
  - `qcw targets add-ssh NAME --host H --user U --root PATH [--runtime docker|apptainer] [--image REF] [--port N] [--key FILE] [--no-agent] [--no-ssh-config] [--module M]... [--max-concurrent 1] [--stub] [--auto-reconnect]`.
  - `qcw targets remove NAME`, `qcw targets connect NAME [--wait SECONDS]`, `qcw targets disconnect NAME`. `qcw targets connect` refuses, before it calls the service and with the input exit code, when `QCW_ACTOR` or `--actor` is set, with the message "qcw targets connect does not run with an actor label: a login may put a password or Duo prompt in front of the researcher. Run it without QCW_ACTOR or --actor." (controller decision, 2026-11-25). The service refuses such a request too (Task 13).
  - `qcw targets automation key NAME --host H --source ADDR... [--port N] [--user U] [--ipv4|--ipv6] [--regenerate]`, `qcw targets automation guard NAME`, `qcw targets automation check NAME`.
  - `qcw targets image build NAME [--image REF]` and `qcw targets image cancel NAME` (Task 13's `POST /api/v1/targets/{name}/image/cancel`). A build that is already running is refused by the service with 409; the command prints that message and exits with the code Plan 2b's `api()` gives a 409.
  - `qcw targets automation check` refuses, before it calls the service and with the input exit code, when `QCW_ACTOR` or `--actor` is set, as `qcw targets connect` does, because the check may ask the researcher to trust the automation host's key; the service refuses such a request too (Task 13).
  - `qcw targets set NAME --engine real|stub` and `--remote-file PATH` (a JSON `RemoteConfig`), added to Plan 2b's command.
  - Documents `qcw.automation.v1` (`automation: AutomationSetupOut`) and `qcw.target-removed.v1` (`name: str`); `qcw.target.v1` now carries the connection and image state.
  - `ServiceClient.delete(path) -> Any`.

- [ ] **Step 1: Write the failing tests** `tests/unit/test_cli_remote.py`

```python
import json

import pytest
from typer.testing import CliRunner

from conftest import browser_login
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.common import EXIT_INPUT

runner = CliRunner()


@pytest.fixture
def cli_remote(api_remote, monkeypatch):
    from fastapi.testclient import TestClient

    from qchem_workbench.cli import common
    from qchem_workbench.cli.client import ServiceClient

    env, cluster = api_remote

    def factory(actor, autostart=True):
        http = TestClient(env.client.app, base_url="http://127.0.0.1:8765", headers=env.auth())
        return ServiceClient(http, actor)

    monkeypatch.setattr(common, "CLIENT_FACTORY", factory)
    return env, cluster


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _add(cluster, *extra):
    return _invoke("targets", "add-slurm", "hpc", "--host", "127.0.0.1", "--port",
                   str(cluster.port), "--user", "clg_test", "--root", "/home/clg_test/qcw",
                   "--no-agent", "--no-ssh-config", "--partition", "compute", "--stub", *extra)


def test_add_slurm_creates_the_target_with_its_slurm_options(cli_remote):
    env, cluster = cli_remote
    code, body = _add(cluster, "--mail", "researcher@example.org", "--mail-type", "END",
                      "--gpus", "1", "--directive", "--qos=normal")
    assert code == 0
    remote = body["target"]["config"]["remote"]
    assert (remote["slurm"]["mail"], remote["slurm"]["gpus_per_job"],
            remote["slurm"]["extra_directives"], remote["slurm"]["delayed_handover"]) == (
        {"user": "researcher@example.org", "types": ["END"]}, 1, ["--qos=normal"], "early")
    assert body["target"]["config"]["cpus_per_job"] == 8


def test_add_slurm_records_the_at_start_handover_choice(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster, "--delayed-handover", "at-start")
    assert code == 0
    assert body["target"]["config"]["remote"]["slurm"]["delayed_handover"] == "at_start"


def test_the_add_slurm_help_states_the_caveat_of_each_handover_choice():
    result = runner.invoke(cli.app, ["targets", "add-slurm", "--help"])
    text = " ".join(result.stdout.split())
    assert "starts even if this computer is off or asleep" in text
    assert "must be on, awake and running the workbench" in text


def test_the_actor_help_says_an_actor_label_keeps_the_job_off_automation_hosts():
    result = runner.invoke(cli.app, ["submit", "--help"])
    assert "never uses a cluster's automation host" in " ".join(result.stdout.split())


def test_connect_waits_for_the_browser_login_and_never_prints_a_prompt(cli_remote):
    import threading

    env, cluster = cli_remote
    _add(cluster)
    browser = env.browser()
    threading.Thread(target=browser_login, args=(browser, "hpc"), daemon=True).start()
    code, body = _invoke("targets", "connect", "hpc", "--wait", "20")
    assert code == 0
    assert body["target"]["connection"]["summary"] == "connected"
    text = json.dumps(body)
    assert "Passcode" not in text and "Password" not in text


def test_connect_with_an_actor_label_is_refused_before_the_service_is_asked(cli_remote,
                                                                          monkeypatch):
    env, cluster = cli_remote
    _add(cluster)
    monkeypatch.setenv("QCW_ACTOR", "agent-1")
    result = runner.invoke(cli.app, ["targets", "connect", "hpc"])
    assert result.exit_code == EXIT_INPUT
    assert "does not run with an actor label" in result.stdout + result.stderr
    assert env.ctx.remote.hub.broker.pending() == [] and cluster.logins == []


def test_connect_that_is_not_answered_in_time_exits_with_the_timeout_code(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    result = runner.invoke(cli.app, ["targets", "connect", "hpc", "--wait", "1"])
    assert result.exit_code == 6
    assert "waiting for your answer to a login prompt for hpc in the workbench window" in (
        result.stdout + result.stderr)


def test_remove_deletes_a_target_without_jobs(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "remove", "hpc")
    assert (code, body["name"]) == (0, "hpc")


def test_automation_key_prints_the_restricted_authorized_keys_line(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "automation", "key", "hpc", "--host",
                         "robot.example.org", "--source", "203.0.113.*", "--ipv4")
    assert code == 0
    assert body["automation"]["authorized_keys_line"].startswith('restrict,from="203.0.113.*"')


def test_no_targets_command_reads_from_the_terminal(cli_remote):
    _, cluster = cli_remote
    result = runner.invoke(cli.app, ["targets", "add-slurm", "hpc", "--host", "127.0.0.1",
                                     "--user", "clg_test", "--json"], input="")
    assert result.exit_code == 2
    assert "--root" in result.stdout + result.stderr
```

- [ ] **Step 2: Run them to see them fail**

Run: `python -m uv run --extra app pytest tests/unit/test_cli_remote.py -v`
Expected: FAIL with `No such command 'add-slurm'`.

- [ ] **Step 3: Add `delete` to** `src/qchem_workbench/cli/client.py`

```python
    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)
```

- [ ] **Step 4: Add the documents to** `src/qchem_workbench/cli/documents.py`

Add to the `DOCUMENTS` list (importing `AutomationSetupOut` from `..api.models`):

```python
    _document("qcw.automation.v1", automation=(AutomationSetupOut, ...)),
    _document("qcw.target-removed.v1", name=(str, ...)),
```

- [ ] **Step 5: Add the commands to** `src/qchem_workbench/cli/admin_cmds.py`

Add `from ..jobs.targets import DELAYED_HANDOVER_CAVEATS` to the module's imports, then add:

```python
automation_app = typer.Typer(no_args_is_help=True, help="Set up a Slurm target's automation "
                             "host (docs/guides/alliance-automation-node.md). " + EXIT_HELP)
image_app = typer.Typer(no_args_is_help=True, help="Put the engine image on a remote target. "
                        + EXIT_HELP)
EXIT_TIMEOUT = 6

HostOption = Annotated[str, typer.Option("--host", help="Host name or address")]
UserOption = Annotated[str, typer.Option("--user", help="Your user name on the host")]
RootOption = Annotated[str, typer.Option("--root", help="The workbench's folder on the host, "
                                                        "an absolute path such as "
                                                        "/home/you/scratch/qcw")]


def _remote(host, port, user, root, key, no_agent, no_ssh_config, modules, image, auto_reconnect,
            poll_seconds, runtime="apptainer", slurm=None) -> dict:
    remote = {"host": host, "port": port, "username": user, "remote_root": root,
              "identity_file": key, "use_agent": not no_agent,
              "use_ssh_config": not no_ssh_config, "modules": modules or [], "image": image,
              "auto_reconnect": auto_reconnect, "runtime": runtime, "slurm": slurm}
    if poll_seconds is not None:
        remote["poll_seconds"] = poll_seconds
    return remote


def _created(as_json: bool, body: dict) -> None:
    client = common.service(None, as_json)
    target = api(as_json, lambda: client.post("/targets", body))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_remote(target))


def _print_remote(t: dict) -> None:
    _print_target(t)
    if t.get("connection"):
        typer.echo(t["connection"]["message"])


@targets_app.command("add-slurm", help="Add a Slurm cluster reached over SSH. Example: qcw "
                     "targets add-slurm hpc --host hpc.example.org --user clg_x --root "
                     "/home/clg_x/scratch/qcw --partition compute --module <apptainer module>")
def add_slurm(
    name: Annotated[str, typer.Argument(help="Target name")],
    host: HostOption, user: UserOption, root: RootOption,
    port: Annotated[int, typer.Option(help="SSH port")] = 22,
    key: Annotated[str | None, typer.Option("--key", help="Private key file")] = None,
    no_agent: Annotated[bool, typer.Option("--no-agent", help="Do not use the SSH agent")] = False,
    no_ssh_config: Annotated[bool, typer.Option("--no-ssh-config",
                                                help="Do not read ~/.ssh/config")] = False,
    cpus_per_job: Annotated[int, typer.Option(help="CPUs each job asks for")] = 8,
    max_concurrent: Annotated[int, typer.Option(help="Jobs at once")] = 4,
    partition: Annotated[str | None, typer.Option(help="Slurm partition")] = None,
    account: Annotated[str | None, typer.Option(help="Slurm account")] = None,
    time_limit: Annotated[str, typer.Option(help="sbatch --time, for example 24:00:00 "
                                                 "(provisional default)")] = "24:00:00",
    mem: Annotated[str | None, typer.Option("--mem", help="sbatch --mem, for example 16G")] = None,
    gpus: Annotated[int, typer.Option("--gpus", help="GPUs each GPU job asks for")] = 0,
    gpu_type: Annotated[str | None, typer.Option(help="GPU type for --gres, for example "
                                                      "a100")] = None,
    module: Annotated[list[str] | None, typer.Option("--module", help="A module to load before "
                                                     "Apptainer; repeat for several")] = None,
    mail: Annotated[str | None, typer.Option("--mail", help="Slurm's own email notices to this "
                                                            "address")] = None,
    mail_type: Annotated[list[str] | None, typer.Option("--mail-type", help="BEGIN, END, FAIL, "
                                                        "REQUEUE or ALL (default END and FAIL)")
                         ] = None,
    directive: Annotated[list[str] | None, typer.Option("--directive", help="An extra #SBATCH "
                                                        "option such as --qos=normal")] = None,
    image: Annotated[str | None, typer.Option(help="An absolute SIF path on the cluster")
                     ] = None,
    stub: Annotated[bool, typer.Option("--stub", help="Run the stand-in engine (demonstrations)")
                    ] = False,
    auto_reconnect: Annotated[bool, typer.Option("--auto-reconnect", help="Reconnect by itself "
                              "after a drop when the host allows a login with the key alone")
                              ] = False,
    poll_seconds: Annotated[float | None, typer.Option(help="Seconds between checks, at least "
                                                            "120")] = None,
    delayed_handover: Annotated[str, typer.Option(
        "--delayed-handover", help="How a job with a later start time reaches Slurm. early (the "
        "default): " + DELAYED_HANDOVER_CAVEATS["early"] + " at-start: "
        + DELAYED_HANDOVER_CAVEATS["at_start"])] = "early",
    as_json: JsonOption = False, actor: ActorOption = None,
) -> None:
    if delayed_handover not in ("early", "at-start"):
        fail("--delayed-handover is early or at-start", EXIT_INPUT, as_json)
    slurm = {"partition": partition, "account": account, "time_limit": time_limit,
             "mem_per_job": mem, "gpus_per_job": gpus, "gpu_type": gpu_type,
             "extra_directives": directive or [],
             "delayed_handover": delayed_handover.replace("-", "_"),
             "mail": {"user": mail, "types": mail_type or ["END", "FAIL"]} if mail else None}
    body = {"name": name, "kind": "slurm", "engine": "stub" if stub else "real",
            "cpus_per_job": cpus_per_job, "max_concurrent": max_concurrent,
            "remote": _remote(host, port, user, root, key, no_agent, no_ssh_config, module,
                              image, auto_reconnect, poll_seconds, slurm=slurm)}
    _created(as_json, body)


@targets_app.command("add-ssh", help="Add a Linux workstation reached over SSH. Example: qcw "
                     "targets add-ssh ws --host ws.example.org --user alex --root /home/alex/qcw "
                     "--runtime docker --image qcw-engine:0.1.0")
def add_ssh(
    name: Annotated[str, typer.Argument(help="Target name")],
    host: HostOption, user: UserOption, root: RootOption,
    runtime: Annotated[str, typer.Option(help="docker or apptainer")] = "docker",
    image: Annotated[str | None, typer.Option(help="The image on the workstation")] = None,
    port: Annotated[int, typer.Option(help="SSH port")] = 22,
    key: Annotated[str | None, typer.Option("--key", help="Private key file")] = None,
    no_agent: Annotated[bool, typer.Option("--no-agent", help="Do not use the SSH agent")] = False,
    no_ssh_config: Annotated[bool, typer.Option("--no-ssh-config",
                                                help="Do not read ~/.ssh/config")] = False,
    module: Annotated[list[str] | None, typer.Option("--module", help="A module to load")] = None,
    max_concurrent: Annotated[int, typer.Option(help="Jobs at once")] = 1,
    stub: Annotated[bool, typer.Option("--stub", help="Run the stand-in engine")] = False,
    auto_reconnect: Annotated[bool, typer.Option("--auto-reconnect", help="Reconnect by itself "
                              "after a drop when the host allows a login with the key alone")
                              ] = False,
    as_json: JsonOption = False, actor: ActorOption = None,
) -> None:
    body = {"name": name, "kind": "ssh", "engine": "stub" if stub else "real",
            "max_concurrent": max_concurrent,
            "remote": _remote(host, port, user, root, key, no_agent, no_ssh_config, module,
                              image, auto_reconnect, None, runtime=runtime)}
    _created(as_json, body)


@targets_app.command("remove", help="Remove a remote target that has no queued or running jobs. "
                     "Example: qcw targets remove hpc")
def remove_target(name: Annotated[str, typer.Argument(help="Target name")],
                  as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    api(as_json, lambda: client.delete(f"/targets/{name}"))
    emit(document("qcw.target-removed.v1", name=name), as_json,
         lambda: typer.echo(f"Removed target {name}."))


def _find(client, name, as_json):
    targets = api(as_json, lambda: client.get("/targets"))
    target = next((t for t in targets if t["name"] == name), None)
    if target is None:
        fail(f"there is no compute target named {name!r}", EXIT_INPUT, as_json)
    return target


@targets_app.command("connect", help="Log in to a remote target. Any password or Duo prompt "
                     "appears in the workbench window and as a desktop notification, never "
                     "here. Example: qcw targets connect hpc --wait 300")
def connect_target(name: Annotated[str, typer.Argument(help="Target name")],
                   wait: Annotated[float, typer.Option(help="Seconds to wait for the login; 0 "
                                                            "returns at once")] = 0,
                   as_json: JsonOption = False, actor: ActorOption = None) -> None:
    import time

    if actor is not None:
        # An agent must never put a login prompt in front of the researcher (controller
        # decision, 2026-11-25); the service refuses such a request too.
        fail("qcw targets connect does not run with an actor label: a login may put a password "
             "or Duo prompt in front of the researcher. Run it without QCW_ACTOR or --actor.",
             EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{name}/connect"))
    deadline = time.monotonic() + wait
    announced = False
    while wait and target["connection"]["summary"] not in ("connected", "disconnected"):
        if target["connection"]["waiting_prompts"] and not announced and not as_json:
            typer.echo(f"waiting for your answer to a login prompt for {name} in the workbench "
                       "window", err=True)
            announced = True
        if time.monotonic() >= deadline:
            fail(f"waiting for your answer to a login prompt for {name} in the workbench window "
                 f"timed out after {wait:g} s", EXIT_TIMEOUT, as_json)
        time.sleep(1.0)
        target = _find(client, name, as_json)
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_remote(target))


@targets_app.command("disconnect", help="Close the login to a remote target. Jobs keep running "
                     "there. Example: qcw targets disconnect hpc")
def disconnect_target(name: Annotated[str, typer.Argument(help="Target name")],
                      as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{name}/disconnect"))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_remote(target))


def _print_automation(a: dict) -> None:
    typer.echo(f"Key: {a['key_path']} ({a['fingerprint']})")
    typer.echo("Add this line to ~/.ssh/authorized_keys on the cluster as your site's automation "
               "page describes:")
    typer.echo(a["authorized_keys_line"])


@automation_app.command("key", help="Create the automation key and print its restricted "
                        "authorized_keys line. Example: qcw targets automation key hpc "
                        "--host robot.hpc.example.org --source 203.0.113.*")
def automation_key(
    name: Annotated[str, typer.Argument(help="Target name")],
    host: Annotated[str, typer.Option("--host", help="The automation host")],
    source: Annotated[list[str], typer.Option("--source", help="Your fixed public address or "
                                              "range for from=; repeat for several")],
    port: Annotated[int, typer.Option(help="SSH port")] = 22,
    user: Annotated[str | None, typer.Option("--user", help="User name, if it differs")] = None,
    ipv4: Annotated[bool, typer.Option("--ipv4", help="Connect over IPv4 only")] = False,
    ipv6: Annotated[bool, typer.Option("--ipv6", help="Connect over IPv6 only")] = False,
    regenerate: Annotated[bool, typer.Option("--regenerate", help="Replace the key")] = False,
    as_json: JsonOption = False, actor: ActorOption = None,
) -> None:
    if ipv4 and ipv6:
        fail("choose --ipv4 or --ipv6, not both", EXIT_INPUT, as_json)
    client = common.service(actor, as_json)
    body = {"host": host, "port": port, "username": user, "source_addresses": source,
            "address_family": "ipv4" if ipv4 else "ipv6" if ipv6 else "any",
            "regenerate": regenerate}
    out = api(as_json, lambda: client.post(f"/targets/{name}/automation/key", body))
    emit(document("qcw.automation.v1", automation=out), as_json, lambda: _print_automation(out))


@automation_app.command("guard", help="Install qcw-remote-guard on the cluster over your login. "
                        "Example: qcw targets automation guard hpc")
def automation_guard(name: Annotated[str, typer.Argument(help="Target name")],
                     as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    out = api(as_json, lambda: client.post(f"/targets/{name}/automation/guard"))
    emit(document("qcw.automation.v1", automation=out), as_json, lambda: _print_automation(out))


@automation_app.command("check", help="Check the automation host: trust its key in the "
                        "workbench window, then log in with the restricted key. Example: qcw "
                        "targets automation check hpc")
def automation_check(name: Annotated[str, typer.Argument(help="Target name")],
                     as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{name}/automation/check"))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_remote(target))


@image_app.command("build", help="Put the engine image on a remote target over your login. "
                   "Example: qcw targets image build hpc")
def image_build(name: Annotated[str, typer.Argument(help="Target name")],
                image: Annotated[str | None, typer.Option(help="Local engine image; default: "
                                                               "the engine_image setting")] = None,
                as_json: JsonOption = False, actor: ActorOption = None) -> None:
    client = common.service(actor, as_json)
    target = api(as_json, lambda: client.post(f"/targets/{name}/image", {"image": image}))
    emit(document("qcw.target.v1", target=target), as_json,
         lambda: typer.echo(target["image"]["message"]))


targets_app.add_typer(automation_app, name="automation")
targets_app.add_typer(image_app, name="image")
```

In `src/qchem_workbench/cli/common.py`, and in every other `--actor` option that Plan 2b defines (for example in `cli/job_cmds.py`), change the help to: `"Label for who made this request, for example an agent's name (also QCW_ACTOR). A job with an actor label never uses a cluster's automation host; it starts and is checked only while the researcher's own login is open."`

Add to Plan 2b's `set_target` command the options `engine: Annotated[str | None, typer.Option(help="real or stub")] = None` and `remote_file: Annotated[Path | None, typer.Option("--remote-file", help="A JSON file with the target's remote settings")] = None`, and put `engine` and `json.loads(remote_file.read_text(encoding="utf-8"))` into the PATCH body when they are given.

- [ ] **Step 6: Add the operations to** `src/qchem_workbench/cli/coverage.py`

Add to `CLI_FOR`:

```python
    "POST /api/v1/targets": "qcw targets add-slurm",
    "DELETE /api/v1/targets/{name}": "qcw targets remove",
    "POST /api/v1/targets/{name}/connect": "qcw targets connect",
    "POST /api/v1/targets/{name}/disconnect": "qcw targets disconnect",
    "POST /api/v1/targets/{name}/automation/key": "qcw targets automation key",
    "POST /api/v1/targets/{name}/automation/guard": "qcw targets automation guard",
    "POST /api/v1/targets/{name}/automation/check": "qcw targets automation check",
    "POST /api/v1/targets/{name}/image": "qcw targets image build",
    "POST /api/v1/targets/{name}/image/cancel": "qcw targets image cancel",
```

and to `BROWSER_ONLY`, with this comment above the new entries: `# Spec section 4: login prompts appear only in the workbench window, and trusting or removing a host key is the researcher's decision.`

```python
    "GET /api/v1/auth/prompts",
    "POST /api/v1/auth/prompts/{prompt_id}/answer",
    "POST /api/v1/auth/prompts/{prompt_id}/cancel",
    "DELETE /api/v1/targets/{name}/host-key",
```

- [ ] **Step 7: Regenerate the schemas and run the tests**

Run: `python -m uv run --extra app qcw schemas --write docs/schemas` (Plan 2b's regeneration command; use the exact one its Task 12 documents), then `python -m uv run --extra app pytest tests/unit tests/invariants -q`
Expected: all pass, including `test_cli_remote.py` (10 tests) and the coverage invariant.

- [ ] **Step 8: Commit**

```bash
git add src/qchem_workbench/cli docs/schemas tests/unit/test_cli_remote.py tests/unit/test_cli_admin.py
git commit -m "Add the remote-target commands: add-slurm, add-ssh, remove, connect with a browser login and a wait, disconnect, automation key, guard and check, and image build"
```

---

### Task 15: The targets page in the browser

Moved into Task 16 (controller decision, 2026-11-25): the interface is served from `/` (Plan 4b), so the React targets screen replaces the non-React page in `api/pages.py`.

---

### Task 16: Remote targets in the React interface

**Status (2026-11-26): done.** The screen is built in the Instrument style after Plan 4b merged. It also handles the university cluster's CILogon device-code sign-in and its login pod wait, which the recorded login of 2026-11-26 showed (`docs/evidence/cluster-login-no-capacity-2026-11-26.txt`, and "Device-code sign-ins and login pods on remote targets" in `docs/decisions.md`).

The interface work goes in `web/app`, which exists on branch `plan-4a` (to be merged to main). This task owns the remote-target parts that Plan 4b had drafted (remote-target settings, the login-prompt dialog and the remote connection view): the controller decided on 2026-11-25 that they move to Plan 3, so Plan 4b drops them and keeps its start-mode control. The code below is written against `web/app/src/api/port.ts`, `http.ts` and `mock/mockApi.ts` as they stand on `plan-4a` as of 2026-11-25.

**Files:**
- Modify: `web/app/src/api/schema.d.ts` (regenerated), `web/app/src/api/types.ts`, `web/app/src/api/port.ts`, `web/app/src/api/http.ts`, `web/app/src/api/mock/mockApi.ts`, `web/app/src/api/contract.test.ts`, `web/app/src/live/connection.ts`, `web/app/src/live/connection.test.ts`, `web/app/src/live/LiveProvider.tsx`, `web/app/src/app/Layout.tsx`, `web/app/src/screens/TargetsScreen.tsx`
- Create: `web/app/src/ui/LoginPrompt.tsx`, `web/app/src/ui/LoginPrompt.test.tsx`, `web/app/src/live/LoginPrompts.tsx`, `web/app/src/screens/RemoteTargets.tsx`, `web/app/src/screens/RemoteTargets.test.tsx`, `web/app/src/api/mock/remote.test.ts`

**Interfaces:**
- Consumes: the contract additions of Task 13 (regenerated into `schema.d.ts`).
- Produces:
  - `WorkbenchApi` methods `createTarget`, `deleteTarget`, `connectTarget`, `disconnectTarget`, `authPrompts`, `answerPrompt`, `cancelPrompt`, `forgetHostKey`, `automationKey`, `installGuard`, `checkAutomation`, `buildImage`, `cancelImageBuild`, with their `OPERATIONS` entries; `Method` gains `"delete"`.
  - `LiveEvent` gains `{ kind: "target"; id: string; target: TargetOut }`.
  - `MockWorkbench`: a stub-engine Slurm target `hpc` that starts disconnected and logs in through a host-key prompt, a password prompt and a Duo prompt.
  - `targetView` covers remote targets; `LoginPrompt` and `LoginPrompts`; `RemoteTargets` (the form to add a target, with `emptyRemote()` and `remoteProblems()`), `RemotePanel` (connect, disconnect, automation host, engine image, remove).

**Requirements from Task 13 and from the dropped Task 15** (controller decision, 2026-11-25). The code below predates them; add each with a test where looking cannot check it:
- `cancelImageBuild(name)`: `POST /api/v1/targets/{name}/image/cancel`, status 202, returning `TargetOut`, in `port.ts`, `http.ts`, the mock and the contract test. `ImageStateOut` gained the state `cancelled` and `build_job` (the Slurm job ID of a cluster build). `RemotePanel` shows "Cancel the image build" while `image.state` is `uploading` or `building`, and "Build the image again" after `failed` or `cancelled`; it shows `image.message` and, when there is one, the build job's ID. The service answers 409 to a build while one runs, and the panel shows that message.
- A connect or automation-check request with an actor label is refused with 403 (Task 13). The browser sends no actor label, so the panel needs no change, but the mock refuses such a request the same way.
- For each remote target the screen shows the connection state with a colour, an icon and a text label, the message that says what happens next, when its jobs were last checked and when the next check is due (`next_check_at`), the last error, the trusted host-key fingerprints, and for a Slurm target its delayed-handover choice with the caveat from `DELAYED_HANDOVER_CAVEATS`.
- Each tone's text colour has a contrast of at least 4.5:1 on its background.
- A prompt that still waits keeps what the researcher has typed across live updates and refreshes: prompts are keyed by `prompt_id`, and a test shows that a typed value survives a refresh that returns the same prompt. Secret fields are password inputs with `autocomplete="off"`, the first field takes the focus, and the answers are cleared from the inputs as soon as they are sent. A host-key prompt shows the host, port, algorithm and fingerprint with Trust and Refuse buttons. Each prompt has a Cancel login button.
- Check by eye against the service as well as the mock: start the service with a stub-engine Slurm target on the fake cluster (or on a real host once Task 17's access is arranged), open the interface with `qcw open`, connect, answer the prompts, build and cancel an image on a real-engine target, and record what was seen in `docs/evidence/plan-3-manual-checks.md` (Task 17).

- [ ] **Step 1: Regenerate the API types and name the new schemas**

Run: `cd web && npm run gen:api`

In `web/app/src/api/types.ts`, add after `export type RebuildOut = ...`:

```ts
export type ConnectionOut = Schemas["ConnectionOut"];
export type AuthPromptOut = Schemas["AuthPromptOut"];
export type AuthAnswerIn = Schemas["AuthAnswerIn"];
export type AutomationKeyIn = Schemas["AutomationKeyIn"];
export type AutomationSetupOut = Schemas["AutomationSetupOut"];
export type ImageBuildIn = Schemas["ImageBuildIn"];
export type ImageStateOut = Schemas["ImageStateOut"];
export type RemoteConfig = Schemas["RemoteConfig"];
export type SlurmConfig = Schemas["SlurmConfig"];
```

and add `"ConnectionOut", "AuthPromptOut", "AuthAnswerIn", "AutomationKeyIn", "AutomationSetupOut", "ImageBuildIn", "ImageStateOut", "RemoteConfig", "SlurmConfig", "TargetMessage"` to `REQUIRED_SCHEMAS`.

Run: `npm run typecheck -w app`
Expected: errors in `mock/mockApi.ts`, because `TargetConfig` now has `engine` and `remote`, `TargetOut` has `connection` and `image`, and `JobOut` has `unconfirmed_reason` and `begin_at`. Steps 4 and 5 fix them.

- [ ] **Step 2: Write the failing tests**

Create `web/app/src/api/mock/remote.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import type { LiveEvent } from "../port";
import { MockWorkbench } from "./mockApi";

function setup() {
  const clock = { t: Date.parse("2026-11-25T10:00:00Z"), now() { return this.t; } };
  const api = new MockWorkbench({ clock });
  const events: LiveEvent[] = [];
  api.subscribe((e) => events.push(e));
  return { api, events };
}

describe("the mock's remote target", () => {
  it("starts disconnected and says what happens next", async () => {
    const { api } = setup();
    const hpc = (await api.targets()).find((t) => t.name === "hpc")!;
    expect(hpc.connection?.summary).toBe("disconnected");
    expect(hpc.connection?.message).toBe("Not connected to hpc.example.org. Jobs keep " +
      "running there and show their last known state; connect to update them.");
  });

  it("logs in through a host-key prompt, a password prompt and a Duo prompt", async () => {
    const { api, events } = setup();
    await api.connectTarget("hpc");
    const kinds: string[] = [];
    for (let i = 0; i < 3; i++) {
      const [prompt] = await api.authPrompts();
      kinds.push(prompt!.kind + ":" + (prompt!.fields[0]?.text ?? ""));
      await api.answerPrompt(prompt!.prompt_id, prompt!.kind === "host_key"
        ? { accept_host_key: true } : { responses: ["demo"] });
    }
    expect(kinds).toEqual(["host_key:", "keyboard_interactive:Password: ",
      "keyboard_interactive:Passcode or option (1-1): "]);
    expect((await api.targets()).find((t) => t.name === "hpc")!.connection?.summary).toBe("connected");
    expect(events.filter((e) => e.kind === "target").length).toBeGreaterThanOrEqual(4);
  });

  it("refuses an answer with the wrong number of fields", async () => {
    const { api } = setup();
    await api.connectTarget("hpc");
    const [hostKey] = await api.authPrompts();
    await api.answerPrompt(hostKey!.prompt_id, { accept_host_key: true });
    const [password] = await api.authPrompts();
    await expect(api.answerPrompt(password!.prompt_id, { responses: ["a", "b"] }))
      .rejects.toMatchObject({ status: 422 });
  });

  it("refusing the host key leaves the target disconnected with the reason", async () => {
    const { api } = setup();
    await api.connectTarget("hpc");
    const [hostKey] = await api.authPrompts();
    await api.answerPrompt(hostKey!.prompt_id, { accept_host_key: false });
    const c = (await api.targets()).find((t) => t.name === "hpc")!.connection!;
    expect([c.summary, c.last_error]).toEqual(["disconnected", "You did not trust the host " +
      "key of hpc.example.org, so the workbench did not connect."]);
  });
});
```

Append to `web/app/src/live/connection.test.ts`:

```ts
import type { TargetOut } from "../api/types";

function remote(summary: NonNullable<TargetOut["connection"]>["summary"]): TargetOut {
  return {
    name: "hpc", available: true, unavailable_reason: null, running: 1, queued: 0,
    config: { name: "hpc", kind: "slurm", engine: "stub", max_concurrent: 4, cpus_per_job: 8,
      gpu_devices: null, run_windows: [], min_free_disk_mb: 1024, remote: null },
    image: null,
    connection: { interactive: "closed", automation: "not_configured", summary, message: "M.",
      connected_since: null, last_error: null, automation_error: null,
      last_checked_at: "2026-11-25T10:00:00Z", next_check_at: null, waiting_prompts: 0,
      facts: null, host_key_fingerprints: [] },
  };
}

describe("remote targets in the connection-state display", () => {
  it.each([
    ["connected", "ok", "check", "Connected"],
    ["automation_only", "warning", "sync", "Automation host only"],
    ["connecting", "busy", "sync", "Connecting"],
    ["waiting_for_you", "warning", "key", "Login needed"],
    ["disconnected", "error", "cross", "Disconnected"],
  ] as const)("a %s target shows the %s tone, the %s icon and the label %s", (summary, tone, icon, label) => {
    const view = targetView(remote(summary), "open", null);
    expect([view.tone, view.icon, view.label]).toEqual([tone, icon, label]);
  });

  it("puts the service's message and the last check time in the tooltip", () => {
    const view = targetView(remote("disconnected"), "open", null);
    expect(view.tooltip.startsWith("M. Jobs were last checked at ")).toBe(true);
    expect(view.tooltip.endsWith("No job is marked failed because a connection dropped.")).toBe(true);
  });
});
```

Create `web/app/src/ui/LoginPrompt.test.tsx`:

```tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AuthPromptOut } from "../api/types";
import { LoginPrompt } from "./LoginPrompt";

const PASSWORD: AuthPromptOut = {
  prompt_id: "p1", target: "hpc", kind: "keyboard_interactive", name: "",
  instructions: "", fields: [{ text: "Password: ", echo: false }],
  host_key: null, requested_by: "cli", created_at: "2026-11-25T10:00:00Z",
  expires_at: "2026-11-25T10:05:00Z",
};

describe("LoginPrompt", () => {
  it("masks a secret field, sends the answer, then clears the field", () => {
    const answer = vi.fn().mockResolvedValue(undefined);
    render(<LoginPrompt prompt={PASSWORD} onAnswer={answer} onCancel={vi.fn()} />);
    const input = screen.getByLabelText("Password:") as HTMLInputElement;
    expect([input.type, input.autocomplete]).toEqual(["password", "off"]);
    fireEvent.change(input, { target: { value: "s3cret" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(answer).toHaveBeenCalledWith("p1", { responses: ["s3cret"] });
    expect(input.value).toBe("");
  });

  it("shows a host key's fingerprint and sends the researcher's decision", () => {
    const answer = vi.fn().mockResolvedValue(undefined);
    const prompt: AuthPromptOut = { ...PASSWORD, kind: "host_key", fields: [],
      host_key: { host: "hpc.example.org", port: 22, algorithm: "ssh-ed25519",
                  fingerprint: "SHA256:abc" } };
    render(<LoginPrompt prompt={prompt} onAnswer={answer} onCancel={vi.fn()} />);
    expect(screen.getByText(/SHA256:abc/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Trust this key" }));
    expect(answer).toHaveBeenCalledWith("p1", { accept_host_key: true });
  });
});
```

Create `web/app/src/screens/RemoteTargets.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import { DELAYED_HANDOVER_CAVEATS, emptyRemote, remoteProblems } from "./RemoteTargets";

describe("the remote-target form", () => {
  it("accepts a complete Slurm target", () => {
    expect(remoteProblems({ ...emptyRemote("slurm"), name: "hpc", host: "hpc.example.org",
      username: "clg_x", remote_root: "/home/clg_x/scratch/qcw", time_limit: "24:00:00" })).toEqual([]);
  });

  it("names each problem the service would refuse", () => {
    expect(remoteProblems({ ...emptyRemote("slurm"), name: "HPC", host: "user@hpc",
      username: "", remote_root: "~/qcw", time_limit: "12h", poll_seconds: 30, cpus_per_job: 0 })).toEqual([
      "The name uses lower-case letters, digits, - and _, and starts with a letter or digit.",
      "The host is a name or an address, without spaces or a user part.",
      "Give your user name on the remote machine.",
      "Give the workbench's folder on the remote machine as an absolute path of plain names, for example /home/you/scratch/qcw.",
      "Write the time limit as sbatch does, for example 24:00:00 or 2-00:00:00.",
      "The workbench checks a remote target at most every 120 seconds.",
      "Give the CPUs each job asks Slurm for, at least 1."]);
  });

  it("states the caveat of each handover choice in the same words as the service", () => {
    expect(DELAYED_HANDOVER_CAVEATS.early).toContain("starts even if this computer is off or asleep");
    expect(DELAYED_HANDOVER_CAVEATS.at_start).toContain("must be on, awake and running the workbench");
  });
});
```

Run: `cd web && npx vitest run -w app src/api/mock/remote.test.ts src/live/connection.test.ts src/ui/LoginPrompt.test.tsx src/screens/RemoteTargets.test.tsx`
Expected: FAIL, first with `api.connectTarget is not a function` and `Failed to resolve import "./LoginPrompt"`.

- [ ] **Step 3: Extend** `web/app/src/api/port.ts`

Add to the type import: `AuthAnswerIn, AuthPromptOut, AutomationKeyIn, AutomationSetupOut, ImageBuildIn, TargetConfig`. Add the event to `LiveEvent`:

```ts
export type LiveEvent =
  | { kind: "job"; id: string; job: JobOut }
  | { kind: "target"; id: string; target: TargetOut }
  | { kind: "resync" }
  | { kind: "link"; state: LinkState };
```

Add to `WorkbenchApi`, after `patchTarget`:

```ts
  createTarget(body: TargetConfig): Promise<TargetOut>;
  deleteTarget(name: string): Promise<void>;
  connectTarget(name: string): Promise<TargetOut>;
  disconnectTarget(name: string): Promise<TargetOut>;
  /** Login prompts waiting for this browser; only a browser session can read them. */
  authPrompts(): Promise<AuthPromptOut[]>;
  /** The answer goes straight to the waiting login; nothing here keeps it. */
  answerPrompt(promptId: string, body: AuthAnswerIn): Promise<void>;
  cancelPrompt(promptId: string): Promise<void>;
  forgetHostKey(name: string): Promise<TargetOut>;
  automationKey(name: string, body: AutomationKeyIn): Promise<AutomationSetupOut>;
  installGuard(name: string): Promise<AutomationSetupOut>;
  checkAutomation(name: string): Promise<TargetOut>;
  buildImage(name: string, body: ImageBuildIn): Promise<TargetOut>;
```

Change `type Method = "get" | "post" | "patch" | "put";` to `type Method = "get" | "post" | "patch" | "put" | "delete";` and add to `OPERATIONS`, after `patchTarget`:

```ts
  createTarget: { method: "post", path: "/api/v1/targets", status: 201 },
  deleteTarget: { method: "delete", path: "/api/v1/targets/{name}", status: 204 },
  connectTarget: { method: "post", path: "/api/v1/targets/{name}/connect", status: 202 },
  disconnectTarget: { method: "post", path: "/api/v1/targets/{name}/disconnect", status: 200 },
  authPrompts: { method: "get", path: "/api/v1/auth/prompts", status: 200 },
  answerPrompt: { method: "post", path: "/api/v1/auth/prompts/{prompt_id}/answer", status: 204 },
  cancelPrompt: { method: "post", path: "/api/v1/auth/prompts/{prompt_id}/cancel", status: 204 },
  forgetHostKey: { method: "delete", path: "/api/v1/targets/{name}/host-key", status: 200 },
  automationKey: { method: "post", path: "/api/v1/targets/{name}/automation/key", status: 200 },
  installGuard: { method: "post", path: "/api/v1/targets/{name}/automation/guard", status: 200 },
  checkAutomation: { method: "post", path: "/api/v1/targets/{name}/automation/check", status: 202 },
  buildImage: { method: "post", path: "/api/v1/targets/{name}/image", status: 202 },
```

Change the `NOT_USED` entry for the event stream to `"subscribe() reads it as Server-Sent Events; its data is a JobOut or a TargetOut"`.

- [ ] **Step 4: Extend** `web/app/src/api/http.ts`

Add the same names to the type import, and these methods after `patchTarget`:

```ts
  createTarget(body: TargetConfig): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets", { body }));
  }
  async deleteTarget(name: string): Promise<void> {
    await this.call(() => this.client.DELETE("/api/v1/targets/{name}", { params: { path: { name } } }));
  }
  connectTarget(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/connect", { params: { path: { name } } }));
  }
  disconnectTarget(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/disconnect", { params: { path: { name } } }));
  }
  authPrompts(): Promise<AuthPromptOut[]> { return this.call(() => this.client.GET("/api/v1/auth/prompts")); }
  async answerPrompt(prompt_id: string, body: AuthAnswerIn): Promise<void> {
    await this.call(() => this.client.POST("/api/v1/auth/prompts/{prompt_id}/answer",
      { params: { path: { prompt_id } }, body }));
  }
  async cancelPrompt(prompt_id: string): Promise<void> {
    await this.call(() => this.client.POST("/api/v1/auth/prompts/{prompt_id}/cancel",
      { params: { path: { prompt_id } } }));
  }
  forgetHostKey(name: string): Promise<TargetOut> {
    return this.call(() => this.client.DELETE("/api/v1/targets/{name}/host-key", { params: { path: { name } } }));
  }
  automationKey(name: string, body: AutomationKeyIn): Promise<AutomationSetupOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/automation/key",
      { params: { path: { name } }, body }));
  }
  installGuard(name: string): Promise<AutomationSetupOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/automation/guard", { params: { path: { name } } }));
  }
  checkAutomation(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/automation/check", { params: { path: { name } } }));
  }
  buildImage(name: string, body: ImageBuildIn): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/image", { params: { path: { name } }, body }));
  }
```

In `subscribe`, add a branch to the `readSse` callback after the `job` branch:

```ts
              } else if (m.event === "target") {
                if (m.id !== null) lastId = m.id;
                listener({ kind: "target", id: m.id ?? "", target: JSON.parse(m.data) as TargetOut });
```

- [ ] **Step 5: Extend** `web/app/src/api/mock/mockApi.ts`

Add `AuthAnswerIn, AuthPromptOut, AutomationKeyIn, AutomationSetupOut, ConnectionOut, ImageBuildIn, ImageStateOut, RemoteConfig, SlurmConfig` to the type import.

Every `TargetConfig` the mock builds gains `engine: "real", remote: null`: change the two `this.targetConfigs.set(...)` calls in the constructor accordingly. Every `JobOut` gains the two fields of Task 2: in `create()`, change `last_confirmed_at: iso(now),` to `last_confirmed_at: iso(now), unconfirmed_reason: null, begin_at: null,`, and in `seedDemo()`, change `confirmed_current: true, last_confirmed_at: history[history.length - 1]!.at,` to `confirmed_current: true, last_confirmed_at: history[history.length - 1]!.at, unconfirmed_reason: null, begin_at: null,`.

Add these declarations above `export class MockWorkbench`:

```ts
const DEMO_FINGERPRINT = "SHA256:demonstration-host-key-not-a-real-fingerprint";
const DEMO_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDemonstrationKeyNotARealKey00000000 " +
  "qchem-workbench automation";

interface MockRemote {
  interactive: ConnectionOut["interactive"];
  automation: ConnectionOut["automation"];
  steps: ("host_key" | "password" | "duo")[];
  prompt: AuthPromptOut | null;
  trusted: boolean;
  connectedSince: string | null;
  lastChecked: string | null;
  lastError: string | null;
  image: ImageStateOut;
}

export function slurmSettings(): SlurmConfig {
  return { partition: "compute", account: null, time_limit: "24:00:00", mem_per_job: null,
    gpus_per_job: 0, gpu_type: null, mail: null, extra_directives: [], delayed_handover: "early" };
}

export function remoteSettings(host: string, username: string, slurm: SlurmConfig | null): RemoteConfig {
  return { host, port: 22, username, identity_file: null, use_agent: true, use_ssh_config: true,
    remote_root: `/home/${username}/scratch/qcw`, runtime: slurm ? "apptainer" : "docker",
    image: null, modules: [], isolate_network: true, auto_reconnect: false, poll_seconds: 120,
    max_poll_seconds: 600, command_timeout_seconds: 60, slurm, automation: null };
}
```

Add to the class fields: `private remotes = new Map<string, MockRemote>();`. At the end of the constructor, before the seed, add the demonstration cluster:

```ts
    // A demonstration Slurm target on the stub engine: it logs in through a host-key prompt, a
    // password prompt and a Duo prompt, as a cluster with MFA does (spec section 3).
    this.targetConfigs.set("hpc", { name: "hpc", kind: "slurm", engine: "stub",
      max_concurrent: 4, cpus_per_job: 8, gpu_devices: null, run_windows: [],
      min_free_disk_mb: 1024, remote: remoteSettings("hpc.example.org", "clg_demo", slurmSettings()) });
    this.remotes.set("hpc", this.newRemote());
```

Add the methods, after `patchTarget`:

```ts
  async createTarget(body: TargetConfig): Promise<TargetOut> {
    this.ready();
    if (this.targetConfigs.has(body.name)) throw new ApiError(409, `a target named '${body.name}' already exists`);
    this.targetConfigs.set(body.name, structuredClone(body));
    if (body.remote) this.remotes.set(body.name, this.newRemote());
    if (body.kind === "slurm") {
      const limits = this.currentSettings.approval;
      if (!limits.targets_requiring_approval.includes(body.name)) limits.targets_requiring_approval.push(body.name);
    }
    this.emitTarget(body.name);
    return this.targetOut(body.name);
  }

  async deleteTarget(name: string): Promise<void> {
    this.ready();
    this.config(name);
    if (name === "local") throw new ApiError(409, "the local target cannot be removed");
    const open = [...this.jobsById.values()].filter((j) => j.out.target === name && !TERMINAL.includes(j.out.state));
    if (open.length) {
      throw new ApiError(409, `target ${name} has ${open.length} queued or running job(s); cancel them or let them finish first`);
    }
    this.targetConfigs.delete(name);
    this.remotes.delete(name);
  }

  async connectTarget(name: string): Promise<TargetOut> {
    const r = this.remote(name);
    if (r.interactive === "closed") {
      r.interactive = "connecting";
      r.lastError = null;
      r.steps = r.trusted ? ["password", "duo"] : ["host_key", "password", "duo"];
      this.nextPrompt(name, r);
    }
    return this.targetOut(name);
  }

  async disconnectTarget(name: string): Promise<TargetOut> {
    const r = this.remote(name);
    Object.assign(r, { interactive: "closed", prompt: null, steps: [], connectedSince: null });
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async authPrompts(): Promise<AuthPromptOut[]> {
    this.ready();
    return [...this.remotes.values()].flatMap((r) => (r.prompt ? [structuredClone(r.prompt)] : []));
  }

  async answerPrompt(promptId: string, body: AuthAnswerIn): Promise<void> {
    this.ready();
    const [name, r] = this.promptOwner(promptId);
    const prompt = r.prompt!;
    if (prompt.kind === "host_key") {
      if (body.accept_host_key == null) throw new ApiError(422, "a host-key prompt needs accept_host_key");
      if (!body.accept_host_key) {
        const host = this.config(name).remote!.host;
        Object.assign(r, { interactive: "closed", prompt: null, steps: [],
          lastError: `You did not trust the host key of ${host}, so the workbench did not connect.` });
        this.emitTarget(name);
        return;
      }
      r.trusted = true;
    } else if ((body.responses ?? []).length !== prompt.fields.length) {
      throw new ApiError(422, `this prompt needs ${prompt.fields.length} answer(s), not ${(body.responses ?? []).length}`);
    }
    r.steps.shift();
    if (r.steps.length) {
      this.nextPrompt(name, r);
      return;
    }
    const now = iso(this.clock.now());
    Object.assign(r, { interactive: "open", prompt: null, connectedSince: now, lastChecked: now });
    this.emitTarget(name);
  }

  async cancelPrompt(promptId: string): Promise<void> {
    this.ready();
    const [name, r] = this.promptOwner(promptId);
    Object.assign(r, { interactive: "closed", prompt: null, steps: [],
      lastError: "You cancelled the login in the workbench window." });
    this.emitTarget(name);
  }

  async forgetHostKey(name: string): Promise<TargetOut> {
    this.remote(name).trusted = false;
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async automationKey(name: string, body: AutomationKeyIn): Promise<AutomationSetupOut> {
    const config = this.config(name);
    this.remote(name);
    if (config.kind !== "slurm") throw new ApiError(409, "only a Slurm target can have an automation host");
    config.remote!.automation = { host: body.host, port: body.port ?? 22, username: body.username ?? null,
      identity_file: `~/.local/share/qchem-workbench/remote/${name}/automation_ed25519`,
      source_addresses: body.source_addresses, address_family: body.address_family ?? "any" };
    this.emitTarget(name);
    return this.automationOut(name, false);
  }

  async installGuard(name: string): Promise<AutomationSetupOut> {
    const r = this.remote(name);
    if (!this.config(name).remote!.automation) throw new ApiError(409, `target ${name} has no automation host; create its key first`);
    if (r.interactive !== "open") {
      throw new ApiError(503, `This operation needs your interactive login to ${this.config(name).remote!.host}. Connect from the workbench window.`);
    }
    return this.automationOut(name, true);
  }

  async checkAutomation(name: string): Promise<TargetOut> {
    const r = this.remote(name);
    if (!this.config(name).remote!.automation) throw new ApiError(409, `target ${name} has no automation host; create its key first`);
    r.automation = "open";
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async buildImage(name: string, body: ImageBuildIn): Promise<TargetOut> {
    const r = this.remote(name);
    if (this.config(name).engine === "stub") throw new ApiError(409, `target ${name} runs the stub engine, which needs no image`);
    r.image = { state: "ready", reference: `/home/clg_demo/scratch/qcw/images/qcw-engine-demo.sif`,
      digest: "sha256:" + "0".repeat(64), message: `Demonstration: ${body.image ?? "the engine image"} is shown as built; nothing was uploaded.`,
      updated_at: iso(this.clock.now()) };
    this.emitTarget(name);
    return this.targetOut(name);
  }
```

Add these private helpers to the "Internals" section:

```ts
  private newRemote(): MockRemote {
    return { interactive: "closed", automation: "not_configured", steps: [], prompt: null,
      trusted: false, connectedSince: null, lastChecked: null, lastError: null,
      image: { state: "missing", reference: null, digest: null,
        message: "Demonstration target: it runs the stub engine and needs no image.", updated_at: null } };
  }

  private config(name: string): TargetConfig {
    const config = this.targetConfigs.get(name);
    if (!config) throw new ApiError(404, `there is no compute target named '${name}'`);
    return config;
  }

  private remote(name: string): MockRemote {
    this.ready();
    const config = this.config(name);
    const r = this.remotes.get(name);
    if (!config.remote || !r) throw new ApiError(409, `target ${name} is the local engine; it has no connection`);
    return r;
  }

  private promptOwner(promptId: string): [string, MockRemote] {
    for (const [name, r] of this.remotes) if (r.prompt?.prompt_id === promptId) return [name, r];
    throw new ApiError(404, "this login prompt was answered or has expired");
  }

  private nextPrompt(name: string, r: MockRemote): void {
    const now = this.clock.now();
    const remote = this.config(name).remote!;
    const step = r.steps[0]!;
    const base = { prompt_id: this.id("prompt"), target: name, requested_by: "interface" as const,
      created_at: iso(now), expires_at: iso(now + 300_000), host_key: null, name: "", instructions: "" };
    r.prompt = step === "host_key"
      ? { ...base, kind: "host_key", fields: [],
          host_key: { host: remote.host, port: remote.port, algorithm: "ssh-ed25519", fingerprint: DEMO_FINGERPRINT } }
      : step === "password"
        ? { ...base, kind: "keyboard_interactive", fields: [{ text: "Password: ", echo: false }] }
        : { ...base, kind: "keyboard_interactive", name: "Duo two-factor login (demonstration)",
            instructions: "1. Duo Push to XXX-XXX-1234", fields: [{ text: "Passcode or option (1-1): ", echo: true }] };
    this.emitTarget(name);
  }

  private connectionOut(name: string): ConnectionOut | null {
    const config = this.targetConfigs.get(name)!;
    const r = this.remotes.get(name);
    if (!config.remote || !r) return null;
    const host = config.remote.host;
    const waiting = r.prompt ? 1 : 0;
    const interactive = r.interactive === "connecting" && waiting ? "waiting_for_answer" : r.interactive;
    const summary = interactive === "open" ? "connected" : interactive === "waiting_for_answer" ? "waiting_for_you"
      : interactive === "connecting" ? "connecting" : r.automation === "open" ? "automation_only" : "disconnected";
    const message = {
      connected: `Connected to ${host} as ${config.remote.username} since ${r.connectedSince ? formatLocal(Date.parse(r.connectedSince)) : "now"}. The workbench checks this target's jobs at most every 2 minutes.`,
      waiting_for_you: `The login to ${host} waits for your answer in the workbench window. Jobs keep running on the host meanwhile.`,
      connecting: `Connecting to ${host}.`,
      automation_only: `Your login to ${host} is closed. The workbench submits and checks jobs without an actor label through the automation host ${config.remote.automation?.host ?? ""}. Jobs with an actor label, such as jobs from an agent, wait until you connect.`,
      disconnected: `Not connected to ${host}. Jobs keep running there and show their last known state; connect to update them.`,
    }[summary];
    return { interactive, automation: config.remote.automation ? r.automation === "not_configured" ? "idle" : r.automation : "not_configured",
      summary, message, connected_since: r.connectedSince, last_error: r.lastError, automation_error: null,
      last_checked_at: r.lastChecked, next_check_at: null, waiting_prompts: waiting,
      facts: r.interactive === "open" ? { user: config.remote.username, cpus: 32,
        tools: ["apptainer", "sacct", "sbatch", "scancel", "scontrol", "squeue", "tar"], gpus: [] } : null,
      host_key_fingerprints: r.trusted ? [DEMO_FINGERPRINT] : [] };
  }

  private automationOut(name: string, installed: boolean): AutomationSetupOut {
    const remote = this.config(name).remote!;
    const auto = remote.automation!;
    return { key_path: auto.identity_file, public_key: DEMO_KEY, fingerprint: "SHA256:demonstration-key",
      authorized_keys_line: `restrict,from="${auto.source_addresses.join(",")}",command="${remote.remote_root}/bin/qcw-remote-guard ${remote.remote_root} ${auto.username ?? remote.username}" ${DEMO_KEY}`,
      guard_path: `${remote.remote_root}/bin/qcw-remote-guard`, guard_installed: installed };
  }

  private emitTarget(name: string): void {
    if (!this.targetConfigs.has(name)) return;
    this.seq += 1;
    this.emit({ kind: "target", id: `mock:${this.seq}`, target: this.targetOut(name) });
  }
```

Replace `targetOut` with:

```ts
  private targetOut(name: string): TargetOut {
    const jobs = [...this.jobsById.values()].filter((j) => j.out.target === name);
    const r = this.remotes.get(name);
    return { name, config: structuredClone(this.targetConfigs.get(name)!),
      available: !this.unavailable.has(name), unavailable_reason: this.unavailable.get(name) ?? null,
      running: jobs.filter((j) => ACTIVE.includes(j.out.state)).length,
      queued: jobs.filter((j) => j.out.state === "queued").length,
      connection: this.connectionOut(name), image: r ? structuredClone(r.image) : null };
  }
```

- [ ] **Step 6: Extend the contract test** `web/app/src/api/contract.test.ts`

Add to `calls`, after `patchTarget`:

```ts
    createTarget: () => api.createTarget({ name: "ws", kind: "ssh", engine: "stub", max_concurrent: 1,
      cpus_per_job: null, gpu_devices: null, run_windows: [], min_free_disk_mb: 1024,
      remote: remoteSettings("ws.example.org", "alex", null) }),
    deleteTarget: async () => {
      await api.createTarget({ name: "spare", kind: "ssh", engine: "stub", max_concurrent: 1,
        cpus_per_job: null, gpu_devices: null, run_windows: [], min_free_disk_mb: 1024,
        remote: remoteSettings("spare.example.org", "alex", null) });
      return api.deleteTarget("spare");
    },
    connectTarget: () => api.connectTarget("hpc"),
    authPrompts: () => api.authPrompts(),
    answerPrompt: async () => {
      await api.connectTarget("hpc");
      const [prompt] = await api.authPrompts();
      return api.answerPrompt(prompt!.prompt_id, { accept_host_key: true });
    },
    cancelPrompt: async () => {
      await api.connectTarget("hpc");
      const [prompt] = await api.authPrompts();
      return api.cancelPrompt(prompt!.prompt_id);
    },
    disconnectTarget: () => api.disconnectTarget("hpc"),
    forgetHostKey: () => api.forgetHostKey("hpc"),
    automationKey: () => api.automationKey("hpc", { host: "robot.example.org", port: 22,
      username: null, source_addresses: ["203.0.113.*"], address_family: "ipv4", regenerate: false }),
    installGuard: async () => {
      await api.connectTarget("hpc");
      for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
        const [prompt] = await api.authPrompts();
        if (prompt) await api.answerPrompt(prompt.prompt_id, answer);
      }
      return api.installGuard("hpc");
    },
    checkAutomation: () => api.checkAutomation("hpc"),
    buildImage: async () => {
      await api.createTarget({ name: "cluster-real", kind: "slurm", engine: "real", max_concurrent: 2,
        cpus_per_job: 8, gpu_devices: null, run_windows: [], min_free_disk_mb: 1024,
        remote: remoteSettings("cluster.example.org", "alex", slurmSettings()) });
      return api.buildImage("cluster-real", { image: null });
    },
```

with `import { MockWorkbench, remoteSettings, slurmSettings } from "./mock/mockApi";`. The `answerPrompt` and `cancelPrompt` calls run in the order of `OPERATIONS`; `connectTarget` returns at once when a login is already under way, so each starts from a pending prompt. Add after the job-events test:

```ts
  it("sends live target events whose data is a TargetOut", async () => {
    await api.connectTarget("hpc");
    const targets = events.filter((e) => e.kind === "target");
    expect(targets.length).toBeGreaterThan(0);
    for (const e of targets) {
      expectValid({ $ref: "#/components/schemas/TargetMessage" }, { event: "target", id: e.id, data: e.target }, e.id);
    }
  });
```

- [ ] **Step 7: Show remote targets in the connection display, and keep them live**

In `web/app/src/live/connection.ts`, insert before `if (!target.available)` in `targetView`:

```ts
  if (target.connection) {
    const c = target.connection;
    const checked = c.last_checked_at
      ? ` Jobs were last checked at ${formatClock(Date.parse(c.last_checked_at))}.` : "";
    const looks: Record<typeof c.summary, [Tone, IconName, string]> = {
      connected: ["ok", "check", "Connected"],
      automation_only: ["warning", "sync", "Automation host only"],
      connecting: ["busy", "sync", "Connecting"],
      waiting_for_you: ["warning", "key", "Login needed"],
      disconnected: ["error", "cross", "Disconnected"],
    };
    const [tone, icon, label] = looks[c.summary];
    return { key: target.name, name, tone, icon, label,
      tooltip: c.message + checked + " No job is marked failed because a connection dropped." };
  }
```

and change the comment line "Plan 3 adds SSH and Slurm targets with ..." to "SSH and Slurm targets (Plan 3) carry their connection state, which the service describes in plain words."

In `web/app/src/live/LiveProvider.tsx`, in `applyEvent`, insert after `store.heard();`:

```ts
  if (event.kind === "target") {
    void client.invalidateQueries({ queryKey: ["targets"] });
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    return;
  }
```

- [ ] **Step 8: Write the login prompt and its dialog**

Create `web/app/src/ui/LoginPrompt.tsx`:

```tsx
// One login prompt, answered in the browser (spec section 4: password and Duo prompts appear
// in the workbench window). Secret fields are masked, and an answer leaves the form as soon as
// it is sent; nothing keeps it.
import { useRef, type FormEvent } from "react";
import type { AuthAnswerIn, AuthPromptOut } from "../api/types";

export interface LoginPromptProps {
  prompt: AuthPromptOut;
  onAnswer: (promptId: string, body: AuthAnswerIn) => Promise<void>;
  onCancel: (promptId: string) => Promise<void>;
}

export function LoginPrompt({ prompt, onAnswer, onCancel }: LoginPromptProps) {
  const inputs = useRef<HTMLInputElement[]>([]);
  if (prompt.kind === "host_key" && prompt.host_key) {
    const k = prompt.host_key;
    return (
      <section className="panel login-prompt" aria-label={`Host key of ${k.host}`}>
        <h2>Check the host key of {k.host}</h2>
        <p>The host presents a {k.algorithm} key with the fingerprint <code>{k.fingerprint}</code>.
          Trust it only if it matches the fingerprint your site publishes.</p>
        <button type="button" onClick={() => void onAnswer(prompt.prompt_id, { accept_host_key: true })}>Trust this key</button>{" "}
        <button type="button" onClick={() => void onAnswer(prompt.prompt_id, { accept_host_key: false })}>Refuse</button>
      </section>
    );
  }
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const responses = inputs.current.map((input) => input.value);
    for (const input of inputs.current) input.value = "";
    void onAnswer(prompt.prompt_id, { responses });
  };
  return (
    <form className="panel login-prompt" onSubmit={submit} aria-label={`Login for ${prompt.target}`}>
      <h2>Login for {prompt.target}</h2>
      {prompt.name && <p>{prompt.name}</p>}
      {prompt.instructions && <pre>{prompt.instructions}</pre>}
      {prompt.fields.map((field, i) => (
        <label key={i} className="field"><span>{field.text.trim()}</span>
          <input ref={(node) => { if (node) inputs.current[i] = node; }}
            type={field.echo ? "text" : "password"} autoComplete="off" autoFocus={i === 0} /></label>
      ))}
      <button type="submit">Send</button>{" "}
      <button type="button" onClick={() => void onCancel(prompt.prompt_id)}>Cancel login</button>
    </form>
  );
}
```

Create `web/app/src/live/LoginPrompts.tsx`:

```tsx
// Every waiting login prompt, shown over whichever screen is open, so the researcher answers a
// Duo prompt without first finding the targets page. The prompts are read only while a target
// says one waits.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AuthAnswerIn } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";
import { LoginPrompt } from "../ui/LoginPrompt";

export function LoginPrompts() {
  const api = useApi();
  const client = useQueryClient();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const waiting = (targets.data ?? []).some((t) => (t.connection?.waiting_prompts ?? 0) > 0);
  const prompts = useQuery({ queryKey: ["auth-prompts"], queryFn: () => api.authPrompts(),
    enabled: waiting, refetchInterval: waiting ? 2000 : false });
  const done = () => {
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    void client.invalidateQueries({ queryKey: ["targets"] });
  };
  const answer = useMutation({ mutationFn: (v: { id: string; body: AuthAnswerIn }) => api.answerPrompt(v.id, v.body), onSettled: done });
  const cancel = useMutation({ mutationFn: (id: string) => api.cancelPrompt(id), onSettled: done });
  if (!waiting || !prompts.data?.length) return null;
  return (
    <div role="dialog" aria-modal="false" aria-label="Login prompts" className="login-prompts">
      {prompts.data.map((p) => (
        <LoginPrompt key={p.prompt_id} prompt={p}
          onAnswer={(id, body) => answer.mutateAsync({ id, body })}
          onCancel={(id) => cancel.mutateAsync(id)} />
      ))}
      <ErrorNote error={answer.error ?? cancel.error} />
    </div>
  );
}
```

In `web/app/src/app/Layout.tsx`, import `LoginPrompts` and render `<LoginPrompts />` as the first child of `<main id="main">`, before the `link === "signed-out"` expression.

- [ ] **Step 9: Write the remote-target settings and panel** `web/app/src/screens/RemoteTargets.tsx`

```tsx
// Adding and managing SSH and Slurm targets (spec section 3). The form names every problem
// the service would refuse before anything is sent; the panel connects, disconnects, sets up
// the automation host, builds the engine image and removes the target. Login prompts are
// answered in the dialog (live/LoginPrompts.tsx); nothing here holds a password.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import type { AutomationSetupOut, TargetConfig, TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "../ui/Badges";

/** The words of DELAYED_HANDOVER_CAVEATS in jobs/targets.py (RemoteTargets.test.tsx). */
export const DELAYED_HANDOVER_CAVEATS = {
  early: "Slurm gets the job at once with its start time, so the job starts even if this computer is off or asleep then. It counts against this target's limit of jobs at once from now until it ends, so jobs submitted later may wait behind it.",
  at_start: "The workbench keeps the job and hands it to Slurm at its start time, so it takes no place in the limit of jobs at once before then. This computer must be on, awake and running the workbench at that time, or the job starts late.",
} as const;

export interface RemoteForm {
  kind: "slurm" | "ssh";
  name: string;
  host: string;
  port: number;
  username: string;
  identity_file: string;
  remote_root: string;
  runtime: "apptainer" | "docker";
  image: string;
  modules: string;
  partition: string;
  account: string;
  time_limit: string;
  mem_per_job: string;
  cpus_per_job: number;
  gpus_per_job: number;
  max_concurrent: number;
  mail_user: string;
  delayed_handover: "early" | "at_start";
  stub: boolean;
  auto_reconnect: boolean;
  poll_seconds: number;
}

export function emptyRemote(kind: "slurm" | "ssh"): RemoteForm {
  return { kind, name: "", host: "", port: 22, username: "", identity_file: "", remote_root: "",
    runtime: kind === "slurm" ? "apptainer" : "docker", image: "", modules: "", partition: "",
    account: "", time_limit: "24:00:00", mem_per_job: "", cpus_per_job: 8, gpus_per_job: 0,
    max_concurrent: kind === "slurm" ? 4 : 1, mail_user: "", delayed_handover: "early",
    stub: false, auto_reconnect: false, poll_seconds: 120 };
}

/** Problems the service would refuse (jobs/targets.py), named before anything is sent. */
export function remoteProblems(f: RemoteForm): string[] {
  const p: string[] = [];
  if (!/^[a-z0-9][a-z0-9_-]*$/.test(f.name)) p.push("The name uses lower-case letters, digits, - and _, and starts with a letter or digit.");
  if (!/^[A-Za-z0-9.:-]+$/.test(f.host)) p.push("The host is a name or an address, without spaces or a user part.");
  if (!/^[A-Za-z_][A-Za-z0-9_.-]{0,63}$/.test(f.username)) p.push("Give your user name on the remote machine.");
  if (!/^\/(?:[A-Za-z0-9_.+-]+\/)*[A-Za-z0-9_.+-]+$/.test(f.remote_root) || f.remote_root.split("/").some((x) => x === "." || x === "..")) {
    p.push("Give the workbench's folder on the remote machine as an absolute path of plain names, for example /home/you/scratch/qcw.");
  }
  if (f.kind === "slurm" && !/^(?:\d{1,3}-\d{1,2}(?::\d{2}){0,2}|\d{1,5}(?::\d{2}){0,2})$/.test(f.time_limit)) {
    p.push("Write the time limit as sbatch does, for example 24:00:00 or 2-00:00:00.");
  }
  if (f.poll_seconds < 120) p.push("The workbench checks a remote target at most every 120 seconds.");
  if (f.kind === "slurm" && !(f.cpus_per_job >= 1)) p.push("Give the CPUs each job asks Slurm for, at least 1.");
  if (f.mail_user && !/^[A-Za-z0-9_.+-]{1,64}(?:@[A-Za-z0-9.-]{1,253})?$/.test(f.mail_user)) p.push("Give one email address or user name for Slurm's emails.");
  return p;
}

export function toConfig(f: RemoteForm): TargetConfig {
  const blank = (s: string) => (s.trim() === "" ? null : s.trim());
  const slurm = f.kind === "slurm" ? { partition: blank(f.partition), account: blank(f.account),
    time_limit: f.time_limit, mem_per_job: blank(f.mem_per_job), gpus_per_job: f.gpus_per_job,
    gpu_type: null, mail: f.mail_user ? { user: f.mail_user, types: ["END", "FAIL"] as ("END" | "FAIL")[] } : null,
    extra_directives: [], delayed_handover: f.delayed_handover } : null;
  return { name: f.name, kind: f.kind, engine: f.stub ? "stub" : "real", max_concurrent: f.max_concurrent,
    cpus_per_job: f.kind === "slurm" ? f.cpus_per_job : null, gpu_devices: null, run_windows: [],
    min_free_disk_mb: 1024,
    remote: { host: f.host, port: f.port, username: f.username, identity_file: blank(f.identity_file),
      use_agent: true, use_ssh_config: true, remote_root: f.remote_root,
      runtime: f.kind === "slurm" ? "apptainer" : f.runtime, image: blank(f.image),
      modules: f.modules.split(/\s+/).filter(Boolean), isolate_network: true,
      auto_reconnect: f.auto_reconnect, poll_seconds: f.poll_seconds, max_poll_seconds: 600,
      command_timeout_seconds: 60, slurm, automation: null } };
}

export function AddRemoteTarget() {
  const api = useApi();
  const client = useQueryClient();
  const [f, setF] = useState<RemoteForm>(emptyRemote("slurm"));
  const [tried, setTried] = useState(false);
  const save = useMutation({ mutationFn: () => api.createTarget(toConfig(f)),
    onSuccess: () => { void client.invalidateQueries({ queryKey: ["targets"] }); setF(emptyRemote(f.kind)); setTried(false); } });
  const problems = remoteProblems(f);
  const set = <K extends keyof RemoteForm>(k: K, v: RemoteForm[K]) => setF({ ...f, [k]: v });
  const text = (k: keyof RemoteForm, label: string, hint?: string) => (
    <label className="field"><span>{label}</span>
      <input value={String(f[k])} onChange={(e) => set(k, (typeof f[k] === "number" ? Number(e.target.value) : e.target.value) as never)} />
      {hint && <span className="hint">{hint}</span>}</label>
  );
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (problems.length === 0) save.mutate(); };
  return (
    <form onSubmit={submit} className="panel" aria-label="Add a remote target">
      <h2>Add a remote target</h2>
      <fieldset className="filters"><legend>Kind</legend>
        <label><input type="radio" name="kind" checked={f.kind === "slurm"} onChange={() => setF({ ...emptyRemote("slurm"), name: f.name, host: f.host, username: f.username, remote_root: f.remote_root })} /> Slurm cluster over SSH</label>{" "}
        <label><input type="radio" name="kind" checked={f.kind === "ssh"} onChange={() => setF({ ...emptyRemote("ssh"), name: f.name, host: f.host, username: f.username, remote_root: f.remote_root })} /> Linux workstation over SSH</label>
      </fieldset>
      {text("name", "Name")}
      {text("host", "Host", "The machine's name or address, for example hpc.example.org.")}
      {text("username", "Your user name there")}
      {text("remote_root", "The workbench's folder there", "An absolute path, for example /home/you/scratch/qcw. Job folders go in its jobs folder, and the workbench does not delete them.")}
      {text("identity_file", "Key file (optional)", "A private key on this computer. Without one, the workbench uses your SSH agent and your usual keys. Passwords and Duo codes are asked in this window at each login and never stored.")}
      {f.kind === "ssh" && (
        <fieldset className="filters"><legend>Container runtime</legend>
          <label><input type="radio" name="runtime" checked={f.runtime === "docker"} onChange={() => set("runtime", "docker")} /> Docker</label>{" "}
          <label><input type="radio" name="runtime" checked={f.runtime === "apptainer"} onChange={() => set("runtime", "apptainer")} /> Apptainer</label>
        </fieldset>
      )}
      {text("modules", "Modules to load (optional)", "For example apptainer/1.4.5; separate several with spaces.")}
      {f.kind === "slurm" && (
        <>
          {text("partition", "Partition (optional)")}
          {text("account", "Account (optional)")}
          {text("time_limit", "Time limit per job", "As sbatch writes it. 24:00:00 is the workbench's provisional default.")}
          {text("mem_per_job", "Memory per job (optional)", "For example 16G.")}
          {text("cpus_per_job", "CPUs per job")}
          {text("gpus_per_job", "GPUs per GPU job")}
          {text("mail_user", "Slurm's own emails to (optional)", "Slurm, not the workbench, sends these when a job ends or fails.")}
          <fieldset><legend>Jobs with a later start time</legend>
            <label><input type="radio" name="handover" checked={f.delayed_handover === "early"} onChange={() => set("delayed_handover", "early")} /> Hand them to Slurm at once (default)</label>
            <p className="hint">{DELAYED_HANDOVER_CAVEATS.early}</p>
            <label><input type="radio" name="handover" checked={f.delayed_handover === "at_start"} onChange={() => set("delayed_handover", "at_start")} /> Keep them here until their start time</label>
            <p className="hint">{DELAYED_HANDOVER_CAVEATS.at_start}</p>
          </fieldset>
        </>
      )}
      {text("max_concurrent", "Jobs at once")}
      <label><input type="checkbox" checked={f.auto_reconnect} onChange={(e) => set("auto_reconnect", e.target.checked)} /> Reconnect by itself after a drop</label>
      <p className="hint">Only for a host that accepts your key without a password or code; the workbench never answers a prompt by itself, and many clusters with MFA ask you to approve each new login.</p>
      <label><input type="checkbox" checked={f.stub} onChange={(e) => set("stub", e.target.checked)} /> Stub engine (demonstration: jobs only sleep, and the results are stand-in values)</label>
      {tried && problems.map((p) => <p key={p} className="hint tone-error" role="alert">{p}</p>)}
      <button disabled={save.isPending}>Add target</button>
      <ErrorNote error={save.error} />
    </form>
  );
}

export function RemotePanel({ t }: { t: TargetOut }) {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => void client.invalidateQueries({ queryKey: ["targets"] });
  const c = t.connection!;
  const remote = t.config.remote!;
  const [autoHost, setAutoHost] = useState(remote.automation?.host ?? "");
  const [sources, setSources] = useState((remote.automation?.source_addresses ?? []).join(" "));
  const [setup, setSetup] = useState<AutomationSetupOut | null>(null);
  const act = useMutation({ mutationFn: (f: () => Promise<unknown>) => f(), onSettled: refresh });
  const key = useMutation({ mutationFn: () => api.automationKey(t.name, { host: autoHost, port: 22, username: null,
    source_addresses: sources.split(/\s+/).filter(Boolean), address_family: "any", regenerate: false }),
    onSuccess: setSetup, onSettled: refresh });
  const open = c.interactive === "open";
  return (
    <div aria-label={`Connection of target ${t.name}`}>
      <p>{c.message}</p>
      {c.last_error && <p className="tone-error">Last error: {c.last_error}</p>}
      <button type="button" onClick={() => act.mutate(() => open ? api.disconnectTarget(t.name) : api.connectTarget(t.name))}>
        {open ? "Disconnect" : "Connect"}</button>{" "}
      {c.host_key_fingerprints.length > 0 && (
        <button type="button" onClick={() => act.mutate(() => api.forgetHostKey(t.name))}>Remove the trusted host key</button>)}{" "}
      {t.config.engine === "real" && (
        <button type="button" onClick={() => act.mutate(() => api.buildImage(t.name, { image: null }))}>Put the engine image on this target</button>)}{" "}
      <button type="button" onClick={() => act.mutate(() => api.deleteTarget(t.name))}>Remove target</button>
      {t.image && <p className="hint">Engine image: {t.image.message}</p>}
      {t.config.kind === "slurm" && (
        <details>
          <summary>Automation host (unattended checks for jobs without an actor label)</summary>
          <p className="hint">Jobs with an actor label, such as jobs from an agent, never use the automation host. See docs/guides/alliance-automation-node.md.</p>
          <label className="field"><span>Automation host</span><input value={autoHost} onChange={(e) => setAutoHost(e.target.value)} /></label>
          <label className="field"><span>Your fixed public addresses for from=</span><input value={sources} onChange={(e) => setSources(e.target.value)} /></label>
          <button type="button" onClick={() => key.mutate()}>Create the key</button>{" "}
          <button type="button" disabled={!open} onClick={() => act.mutate(async () => setSetup(await api.installGuard(t.name)))}>Install the guard script</button>{" "}
          <button type="button" onClick={() => act.mutate(() => api.checkAutomation(t.name))}>Check the automation host</button>
          {setup && <><p>Add this line to ~/.ssh/authorized_keys on the cluster as your site's automation page describes:</p>
            <pre className="mono">{setup.authorized_keys_line}</pre></>}
        </details>
      )}
      <ErrorNote error={act.error ?? key.error} />
    </div>
  );
}
```

In `web/app/src/screens/TargetsScreen.tsx`, import `{ AddRemoteTarget, RemotePanel }` from `./RemoteTargets`; in each target's section, render `{t.connection && <RemotePanel t={t} />}` after `<p>{view.tooltip}</p>`; and render `<AddRemoteTarget />` after the list of targets.

- [ ] **Step 10: Run the interface checks**

Run: `cd web && npm run typecheck && npm test -w app && npm run e2e -w app && npm run build`
Expected: all pass, including the contract test against the regenerated `openapi.json`, `remote.test.ts` (4 tests), the remote cases in `connection.test.ts`, `LoginPrompt.test.tsx` and `RemoteTargets.test.tsx`.

Check by eye in the mock (`npm run dev -w app`): the hpc chip shows "Disconnected"; Connect raises the host-key prompt over the page, then the password and Duo prompts; the chip turns to "Connected"; the add form shows both handover choices with their caveats.

- [ ] **Step 11: Commit**

```bash
git add web/app
git commit -m "Show remote targets in the interface: connection state, login prompts answered in a dialog, the remote-target form with both handover choices and their caveats, and the automation host and engine image controls"
```

---

### Task 17: Guides, the remaining invariants, the manual check and close-out

**Status (2026-11-25):** done, except what needs Task 16 or outside access. Open: the checks by hand on a university Slurm cluster (they wait for access; Task 16's targets screen, which check 1 needs, is done); and the GitHub Actions run on three systems (Step 8, when the branch is pushed). The agent guide's remote section departs from Step 4: an agent cannot run `qcw targets connect`, because it refuses an actor label (Task 14), so the guide tells the agent to ask the researcher to connect. The automation request text in Step 2 lists every command form the guard allows, including the `sbatch --begin` and `scontrol update` forms added in Task 9 and the review fixes. The GNU tar check is done (`docs/decisions.md`).

**Files:**
- Create: `docs/guides/alliance-automation-node.md`, `docs/guides/remote-targets.md`, `docs/evidence/plan-3-manual-checks.md`
- Modify: `src/qchem_workbench/cli/guide.md`, `README.md`, `tests/invariants/test_invariants.py`, `docs/decisions.md`, `docs/superpowers/plans/2026-11-23-roadmap.md`, `.github/workflows/host-tests.yml`

**Interfaces:**
- Consumes: everything above.
- Produces: the setup guides, the agent guide's remote section, the credential invariant for remote logins, and the record of what was checked by hand.

- [ ] **Step 1: Write the credential invariant**

Append to `tests/invariants/test_invariants.py`:

```python
def test_credentials_and_authentication_prompts_are_never_written_to_disk_logs_or_results(
        api_remote, tmp_path, caplog):
    import logging

    from conftest import browser_login, hpc_body
    from remote_fakes import DUO_INSTRUCTIONS, PASSWORD

    caplog.set_level(logging.DEBUG)
    env, cluster = api_remote
    browser = env.browser()
    browser.post("/api/v1/targets", json=hpc_body(cluster))
    browser.post("/api/v1/targets/hpc/connect")
    browser_login(browser, "hpc")
    job_id = env.submit(target="hpc")["jobs"][0]["job_id"]
    browser.post(f"/api/v1/approvals/{job_id}/approve")
    env.tick()
    cluster.finish(cluster.slurm_id_of(job_id), write_result=False)
    for _ in range(8):
        env.tick(seconds=120)
    secrets = [PASSWORD, DUO_INSTRUCTIONS]
    for folder in (env.ctx.home.root, tmp_path / "project"):
        for path in folder.rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                assert not any(s.encode() in data for s in secrets), path
    assert not any(s in caplog.text for s in secrets)
    assert not any(s in str(env.published) for s in secrets)
```

Run: `python -m uv run --extra app pytest tests/invariants -q`
Expected: all pass.

- [ ] **Step 2: Write** `docs/guides/alliance-automation-node.md`

The guide follows the [Automation page](https://docs.alliancecan.ca/wiki/Automation_in_the_context_of_multifactor_authentication) as the controller read it in a real browser on 2026-11-25 (see "Sources read for this plan"); that check is done. Write the guide with these sections, each paragraph on one line:

1. **What an automation node is for.** The Automation page says that "an automated workflow which involves some outside machine connecting to a cluster without human intervention" must use an automation node, that access is by request to support, and: "The automation nodes are designed for predictable workloads. They are not suitable for usage of AI agents." The nodes are `robot.fir.alliancecan.ca`, `robot.narval.alliancecan.ca`, `robot.nibi.alliancecan.ca`, `robot.rorqual.alliancecan.ca` and `robot.tamia.ecpia.ca`. The workbench uses the automation node only while your own login is closed and only for jobs that carry no actor label; jobs with an actor label, such as jobs from an agent, wait for your login.
2. **Before you start.** You need a machine with a fixed public IP address (for example a lab workstation), the cluster target already added with `qcw targets add-slurm`, and one interactive login (`qcw targets connect <target>`).
3. **Create the key.** `qcw targets automation key <target> --host robot.<cluster>.alliancecan.ca --source <your address or range> --ipv4`. The workbench creates an Ed25519 key in its data folder, readable only by you, and prints the `authorized_keys` line with the three restrictions an accepted key must carry: `restrict`, `from="..."` (at least as narrow as x.y.z.*, as the Automation page requires) and `command="<root>/bin/qcw-remote-guard <root> <user>"`. `restrict` turns off port, agent and X11 forwarding and the terminal, because, in the page's words, "these automation nodes are not intended to be used to start long-running or interactive processes"; the workbench needs none of them.
4. **IPv4 and IPv6.** The Automation page describes connections that arrive over IPv6 when the key's `from=` lists only an IPv4 range. Pass `--ipv4` (or `--ipv6`) so the workbench connects over one address family, and list the matching range; or list both ranges.
5. **Install the whitelist.** `qcw targets automation guard <target>` copies `qcw-remote-guard` to `<root>/bin` over your login. The script allows exactly the commands the workbench sends to an automation host and refuses everything else; read it before you send your request.
6. **Why the workbench needs its own `command=` script.** Alliance provides two wrappers for `command=`: `/cvmfs/soft.computecanada.ca/custom/bin/computecanada/allowed_commands/transfer_commands.sh`, which allows only file transfers such as scp and rsync, and a Slurm wrapper, which allows squeue, scancel, sbatch, scontrol and sq. Neither allows tar over exec or `sacct`, which the workbench uses to move job folders and to read how a job ended. The workbench's guard script, named in `command=`, allows exactly those commands, so the request asks Alliance to accept it.
7. **Ask support.** The Automation page asks you to "explain in detail the type of automation you intend to use. Tell us what commands will be executed and what tools or libraries you will be using to manage the automation." The guide gives this request text to copy, with the blanks filled: "I would like access to `robot.<cluster>` for unattended job management by qchem-workbench, an open-source quantum-chemistry workbench (link to the repository). It runs on my workstation at `<address or range>`, which has a fixed public address, and uses the Python SSH library asyncssh. The key below carries `restrict`, `from="<range>"` and `command="<root>/bin/qcw-remote-guard <root> <user>"`. I attach `qcw-remote-guard`, a POSIX sh script that runs only these commands and refuses every other one: `mkdir -p` and `tar -xf - -C` on a job folder `<root>/jobs/<job id>` (to copy a job's input in), `tar -cf - -C <root>/jobs/<job id> output qcw-state` (to copy its results out), `sbatch --parsable <root>/jobs/<job id>/job.sh`, `squeue -u <user> -h -o %i:%j:%T:%r`, `sacct -j <ids> -X -n -P -o JobID,JobName,State,ExitCode,Reason`, `scontrol -o show job <id>` and `scancel <id>`. Alliance's Slurm wrapper does not allow tar or sacct, which is why I ask you to accept this script. The workbench checks my jobs no more often than every two minutes. No AI agent uses this access: jobs that an agent submits never use the automation node. Public key: `<the key line>`." The request attaches the script that `qcw targets automation guard` installed (`<root>/bin/qcw-remote-guard`).
8. **If Alliance declines the script.** Without an automation node for that cluster, you lose unattended polling and file transfer there: while your login is closed, jobs on that cluster keep running but their states are not updated, finished jobs are not collected, and new jobs wait until you connect. Interactive connections work as before, and jobs submitted with an early handover still start at their begin time. Remove the automation host from the target with `qcw targets set <target> --remote-file <settings without automation>`.
9. **Check it.** `qcw targets automation check <target>` asks you to trust the automation node's host key in the workbench window, then logs in with the key and runs one `squeue`. The targets page then shows "Automation host only" whenever your login is closed.
10. **What it does not do.** It never answers a login prompt, never runs a job with an actor label, never opens a terminal or forwards anything, and polls no more often than every two minutes, as the Running jobs page asks.

- [ ] **Step 3: Write** `docs/guides/remote-targets.md`

Cover, one paragraph or list item per line: adding a workstation (`qcw targets add-ssh`, Docker or Apptainer, Linux only) and a cluster (`qcw targets add-slurm`, Apptainer, modules, partition, account, time limit, memory, GPUs, Slurm email with `--mail`); trusting the host key and logging in from the targets page or `qcw targets connect` (prompts appear in the browser and as a desktop notification); what the connection states mean and what happens next in each; what happens when the connection drops (jobs keep running, states show when they were last checked, nothing is marked failed, reconnect with one approval); `auto_reconnect` and its caveat (only for hosts that allow a key login without a prompt); putting the engine image on the target (`qcw targets image build`, which runs the Apptainer build in a Slurm job on a cluster); the stub engine for demonstrations (`--stub`); delayed starts and run windows on Slurm (passed as `--begin`, and Slurm may still start a job after its window closes when the cluster is busy); where the job folders are (`<root>/jobs/<job id>`) and that the workbench does not delete them; and the documented limits listed in Step 6.

- [ ] **Step 4: Add the remote section to the agent guide** `src/qchem_workbench/cli/guide.md`

```markdown
## Remote targets

Jobs can run on a remote workstation or a Slurm cluster (`qcw targets list` shows them). A remote target needs the researcher's login. `qcw targets connect <target> --wait 300` asks for it: the password and Duo prompts appear in the researcher's workbench window and as a desktop notification, never in your terminal, and you cannot answer them. The command reports that it is waiting, and it exits with code 6 if the login is not answered in time.

Setting an actor label (`QCW_ACTOR` or `--actor`) keeps a job off automation hosts: because you set it, your jobs never use a cluster's automation host, which the Alliance does not allow for AI agents ("They are not suitable for usage of AI agents"). They start and are checked only while the researcher's login is open; until then they wait with the hold `interactive_login`, and a running job shows its last known state with `unconfirmed_reason`. Jobs on cluster targets also wait for the researcher's approval in the workbench window.

The workbench checks a remote target's jobs no more often than every two minutes, so a finished job can take a few minutes to show as finished. `last_confirmed_at` says when each state was last confirmed.
```

Regenerate the `qcw.guide.v1` document if Plan 2b's schema test snapshots the guide's text.

- [ ] **Step 5: Add remote targets to the README**

Add a section "Remote targets" with one line each: what the two remote kinds are, the commands to add and connect them, the link to `docs/guides/remote-targets.md`, and the link to `docs/guides/alliance-automation-node.md`.

- [ ] **Step 6: Record the limits and the deferred items in `docs/decisions.md`**

Append:

```markdown
## Remote executors: documented limits and deferred checks

Recorded 2026-11-25 by Claude for the project lead.

Documented limits:

- An agent that does not set an actor label cannot be detected, so its jobs can use the automation host (spec section 3).
- On Slurm, run windows gate the earliest start: Slurm may start a job after its window closes when the cluster is busy.
- With `delayed_handover = "early"`, a job handed to Slurm with a future begin time holds a concurrency slot from handover until it ends; with `"at_start"`, the workbench must be running at the start time. The researcher chooses per target.
- The workbench does not delete remote job folders; clusters' own scratch purge policies apply.
- Workstation targets are Linux machines with Docker or Apptainer; Podman is not supported in version 1.
- A login whose server closes long-held connections needs the researcher's approval again after each drop, unless `auto_reconnect` is on and the host accepts the key alone (spec section 3, assumption of 2026-11-23).

Deferred checks (heavy testing waits, by the project lead's instruction of 2026-11-25):

- Spec section 7 lists integration tests against a containerised SSH server and Slurm cluster in continuous integration. This plan tests every flow against the in-process fake cluster (`tests/remote_fakes.py`) instead; the containerised cluster remains to be added.
- The Slurm output in `tests/unit/test_slurm_parsing.py` follows the Slurm 26.11 man pages. Spec section 7 asks for recorded real outputs; they are added from the first manual check on a university Slurm cluster (`docs/evidence/plan-3-manual-checks.md`), which runs after the project lead arranges access.
- GNU tar's handling of absolute and `..` member names on extraction is to be confirmed from its manual (`https://www.gnu.org/software/tar/manual/html_node/absolute.html`), which returned HTTP 429 when this plan was written.

Done on 2026-11-25: the controller read the Alliance Automation page in a real browser (Playwright), and the guide and its request text follow it ("Sources read for this plan" in the Plan 3 plan).
```

- [ ] **Step 7: Write the manual check record** `docs/evidence/plan-3-manual-checks.md`

Create the file with a table of the checks the project lead runs by hand, each with the date, the host and the outcome to be filled in: connecting to the cluster (keyboard-interactive login with its generated user name) from the targets page; the probe's findings (`sbatch`, `squeue`, `sacct`, `apptainer` after `module load <apptainer module>`); a stub-engine job submitted, polled, finished and collected; the same job after pulling the network cable for five minutes (it stays running, then finishes after reconnecting); `qcw targets image build hpc` and one real CPU job (on the CPU when the cluster's GPUs are below GPU4PySCF's compute capability 7.0); and the real `squeue`, `sacct` and `scontrol -o` lines, copied into `tests/unit/test_slurm_parsing.py` as recorded fixtures with the date and Slurm version. Spec section 3's open question about a real-cluster test target still applies: the project lead arranges access, including permission for automated test jobs, before any of these checks runs, so the file's first line records that arrangement and its date, and the checks stay listed until then.

- [ ] **Step 8: Run every host test on all three systems**

Run locally: `python -m uv run --extra app pytest tests/unit tests/invariants -q` and `python -m uv run ruff check .`
Expected: all pass; ruff reports no problems.

Push the branch (after the project lead's go-ahead) and confirm that the GitHub Actions host-test job passes on Ubuntu 24.04, Windows Server 2025 and macOS 15, which exercises asyncssh, the fake cluster, the job scripts under each system's `sh` and the guard script. If the Windows runner's `sh` is not on `PATH`, add `C:\Program Files\Git\usr\bin` to `PATH` in the workflow's Windows step so the guard and job-script tests run there instead of being skipped.

- [ ] **Step 9: Update the roadmap**

In `docs/superpowers/plans/2026-11-23-roadmap.md`, mark plan 3 as planned with a link to this file, and add the deferred containerised Slurm cluster to the carried items.

- [ ] **Step 10: Commit**

```bash
git add docs/guides docs/evidence/plan-3-manual-checks.md src/qchem_workbench/cli/guide.md README.md tests/invariants/test_invariants.py docs/decisions.md docs/superpowers/plans/2026-11-23-roadmap.md .github/workflows/host-tests.yml
git commit -m "Add the remote-target and Alliance automation-node guides, the agent guide's remote section, the credential invariant for remote logins, and the record of limits and checks still to run by hand"
```

---

## Self-review notes

- **Spec coverage (section 3).** One authenticated asyncssh connection per target: Tasks 7 and 8. MFA prompts in the browser: Tasks 7, 13, 15 and 16, with desktop notifications in Task 13. Reconnect and reconcile from sacct: Tasks 8 and 9. Polling every two minutes at most, with backoff, `squeue -u` and `sacct -j` only: Task 9, invariant in Task 9. Slurm email: Tasks 3 and 5. Automation host with restricted key and whitelist: Task 11. Alliance setup guide: Task 17. Agent-labelled jobs never use automation hosts, and such a job waits with a stated reason: Tasks 2, 9 and 11, invariant in Task 11. Connection-state interface: Tasks 13, 15 and 16. Jobs show their last known state with the time it was checked: Tasks 2 and 9. Delayed starts through `--begin`: Tasks 2, 5 and 9. A scheduler kill fails with the reason from sacct: Tasks 4 and 9. Apptainer on clusters and the image on remote targets: Tasks 5 and 12. The stub engine remotely: Tasks 5, 9 and 10.
- **Invariants (section 7).** "A dropped connection never marks a job as failed" (Task 9), "A job with an agent actor label never runs through an automation host" (Task 11), "The app runs only whitelisted commands on an automation host" (Task 11), "Polling never runs more often than every two minutes" (Task 9), "Credentials and authentication prompts are never written to disk, logs or results" (Task 17), and the existing "Every operation in the interface has a command-line equivalent" (Task 14).
- **Plan 2a scheduler review notes.** The begin time inside run windows (Task 2, `delayed_begin`, with the 20:00-07:00 and 10:00 example as a literal test), the researcher's choice of `delayed_handover` (`early` holds a slot from handover, `at_start` needs the workbench running at the start time; Tasks 3, 9, 14, 15 and 16, with the concurrency invariant tested under both in Task 9), and Slurm capacity without GPU slots (Tasks 2, 3 and 9).
- **Type consistency.** `TargetFailure`, `NeedsInteractiveLogin`, `agent_labelled` and `ExecutorDefaults` (Task 2) are used unchanged in Tasks 8 to 11. `NotConnected` is an `EngineUnavailable`, so the manager's existing handling covers it. `LinkSnapshot` fields (Task 8) map one to one onto `ConnectionOut` (Task 13). `ImageState` (Task 12) maps onto `ImageStateOut`. The command words of Task 4 are the ones the guard script of Task 11 checks, and a test holds them together.
