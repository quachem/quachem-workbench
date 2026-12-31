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
from dataclasses import dataclass, field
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
FAKE_WINDOW_BYTES = 256 << 10
# A cluster's sign-in and no-capacity output, recorded on 2026-11-26 with its identifiers replaced
# (docs/evidence). The fake's CILogon login sends these lines as that cluster does.
HPC_LOGIN = (Path(__file__).parents[1] / "docs" / "evidence" /
                "cluster-login-no-capacity-2026-11-26.txt").read_text(encoding="utf-8")
_HPC_LINES = HPC_LOGIN.splitlines()[1:]  # without the recording's comment line
DEVICE_INSTRUCTIONS = "\n".join(_HPC_LINES[0:5])  # "Authenticate at" ... "Waiting for ..."
POD_WAITING = "\n".join(_HPC_LINES[6:9])  # "Authentication successful." ... "Waiting ..."
NO_CAPACITY = "\n".join(_HPC_LINES[9:])  # "ERROR: No capacity ..." ... "Unable to start ..."
DEVICE_URL = "https://cilogon.org/device/?user_code=AAA-BBB-CCC"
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
    updates: list[str] = field(default_factory=list)  # scontrol update changes, in order
    script: str = ""  # the remote path of the batch script
    # (step, state, exit code) of each step that sacct lists without -X, such as ("0",
    # "OUT_OF_MEMORY", "0:125").
    steps: tuple[tuple[str, str, str], ...] = ()


class _Server(asyncssh.SSHServer):
    def __init__(self, cluster: "FakeCluster"):
        self.cluster = cluster
        self.conn = None
        self.via = "interactive"
        self.step = 0  # the CILogon login's step

    def connection_made(self, conn):
        self.conn = conn
        if self.cluster.refuse_connections:
            # As when the host is down: the connection breaks before the SSH handshake ends.
            self.cluster.refused_connections += 1
            conn.abort()
            return
        self.cluster._conns.add(conn)

    def connection_lost(self, exc):
        self.cluster._conns.discard(self.conn)
        self.cluster._via.pop(self.conn, None)

    def begin_auth(self, username):
        return True

    def public_key_auth_supported(self):
        return not self.cluster.refuse_logins

    async def validate_public_key(self, username, key):
        c = self.cluster
        if c.hang_logins:  # the login never completes, as on an unresponsive host
            await asyncio.sleep(3600)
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
        if self.cluster.login_flow == "cilogon":
            # A device-code sign-in: the URL to open, and no question to answer.
            return ("", DEVICE_INSTRUCTIONS, "", [])
        return ("", "", "", [("Password: ", False)])

    async def validate_kbdint_response(self, username, responses):
        c = self.cluster
        if c.login_flow == "cilogon":
            self.step += 1
            if self.step == 1:  # signed in at CILogon; a login pod now waits for room
                return ("", POD_WAITING, "", [])
            if self.step == 2:
                while c.pod_capacity is None:
                    await asyncio.sleep(0.02)
                if c.pod_capacity:
                    return True
                return ("", NO_CAPACITY, "", [])
            return False
        if responses == [PASSWORD]:
            if self.cluster.duo:
                return (DUO_NAME, DUO_INSTRUCTIONS, "", [(DUO_PROMPT, True)])
            return True
        return self.cluster.duo and responses == [PASSCODE]

    def auth_completed(self):
        self.cluster._via[self.conn] = self.via
        self.cluster.logins.append(self.via)


READY_ENVIRONMENT = (
    "module_system=lmod", "python_module=python/3.10.13", "python_module=python/3.12.4",
    "stack_module=scipy-stack/2026a", "system_python=3.9.18", "wheelhouse=avail_wheels",
    "environment=/home/clg_test/quachem/env", "environment_exists=1", "env_python=3.12.4",
    "package=pyscf=2.14.0", "package=geometric=1.1", "package=pyscf-dispersion=1.3.0",
    "package=pydantic=2.14.4", "package=basis-set-exchange=0.8.13", "package=numpy=2.2.6",
    "package=scipy=1.15.3")


def discovery_answers(name: str) -> dict[str, tuple[str, int]]:
    """A file of tests/fixtures/cluster-discovery as "<check>/<attempt>" -> (output, status)."""
    path = Path(__file__).parent / "fixtures" / "cluster-discovery" / f"{name}.txt"
    parts = re.split(r"^@@ (\S+) exit (\d+)\n", path.read_text(encoding="utf-8"), flags=re.M)
    return {parts[i]: (parts[i + 2], int(parts[i + 1])) for i in range(1, len(parts), 3)}


def discovery_reply(answers: dict[str, tuple[str, int]], script: str) -> str:
    """What the login node prints for one command of remote/discovery.py, after a line of the
    site's own login script."""
    attempt = script.split("\n", 1)[0].removeprefix("# qcw-discover ")
    text, status = answers.get(attempt, ("bash: command not found\n", 127))
    return f"Welcome to the cluster\nQCW-BEGIN\n{text}QCW-EXIT {status}\n"


class FakeCluster:
    def __init__(self, base: Path, clock, *, user: str = "clg_test", kind: str = "slurm",
                 duo: bool = True, accounting: bool = True):
        self.base = Path(base)
        self.base.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.user, self.kind, self.duo, self.accounting = user, kind, duo, accounting
        self.host_key = asyncssh.generate_private_key("ssh-ed25519")
        self.extra_host_keys: list = []  # more host keys the server holds; set before start()
        self.interactive_keys: list = []
        self.automation_keys: list = []
        self.allow_interactive_key_login = False
        self.refuse_logins = False
        self.refuse_connections = False  # break every new connection at once
        self.refused_connections = 0
        self.calls: list[Call] = []
        self.logins: list[str] = []
        self.jobs: dict[str, FakeJob] = {}
        self.ws_jobs: dict[str, str] = {}  # remote job folder -> "running" or "cancelled"
        self.docker_images: dict[str, str] = {}  # reference -> image ID
        self.docker_archs: dict[str, str] = {}  # reference -> architecture, for pulled images
        # What `docker pull --platform P REF` gets: REF -> (image ID, architecture); a pull of
        # any other reference fails, and every pull fails with pull_error when it is set.
        self.registry: dict[str, tuple[str, str]] = {}
        self.pull_error: str | None = None
        self.image_builds: list[str] = []  # the nohup commands of workstation image builds
        self.ws_slow_start = False  # the helper's start gives up (exit 70); the job starts late
        self.probe_extra: list[str] = []
        # What the environment check of a cluster-software target reports after home=
        # (remote/environment.py): by default an Lmod cluster with a wheel collection and a
        # ready ~/quachem/env holding PySCF 2.14.0.
        self.environment_lines: list[str] = list(READY_ENVIRONMENT)
        self.setups: list[str] = []  # the setup scripts run
        self.discovery = discovery_answers("slurm-26.05")  # what the setup checks print
        self.submitted: list[str] = []  # the scripts sbatch read from its standard input
        self.test_only_error: str | None = None  # set to make sbatch --test-only refuse
        self.shipped: list[str] = []  # the runner folders copied
        self.sbatch_error: str | None = None  # set to make sbatch refuse every job
        self.squeue_error: str | None = None  # set to make squeue fail with this message
        # A command prefix: the next command that starts with it sends half its output, then
        # every connection breaks, as when the network drops during a copy.
        self.drop_during: str | None = None
        # (chunks, simulated seconds per chunk, stall after this many chunks or None): send the
        # output of tar -cf slowly, advancing the test clock, as over a slow link.
        self.slow_output: tuple[int, float, int | None] | None = None
        # (simulated seconds per 256 KiB piece read, stall after this many pieces or None): read
        # the upload of tar -xf slowly, advancing the test clock, as over a slow link.
        self.slow_upload: tuple[float, int | None] | None = None
        self.hang_logins = False  # a key login never completes
        # Command prefix -> real seconds the fake waits before it answers that command, as a
        # busy cluster does; other commands on the same connection answer meanwhile.
        self.command_delays: dict[str, float] = {}
        self.df_free_kb = 100 * 2**20  # what df -Pk reports as available: 100 GB
        # "password" (password then Duo) or "cilogon" (a cluster's device-code sign-in, then a
        # login pod); for cilogon, pod_capacity is None while the pod waits for room, then True
        # (the login opens) or False (no capacity: the login ends).
        self.login_flow = "password"
        self.pod_capacity: bool | None = True
        self.guard_root = REMOTE_ROOT
        self._next_id = 4242
        self._via: dict = {}
        self._conns: set = set()
        self._stopped = False
        self._loop = LoopThread("fake-cluster")
        self._server = None
        self.port: int | None = None

    # Life cycle ---------------------------------------------------------------------------

    def start(self) -> int:
        async def start():
            self._server = await asyncssh.create_server(
                lambda: _Server(self), "127.0.0.1", 0,
                server_host_keys=[self.host_key, *self.extra_host_keys],
                process_factory=self._process, encoding=None,
                # A small channel window, as over a slow link: asyncssh grants window as data
                # reaches its own buffer, so with its default 2 MiB the client's last write would
                # return while several MiB still wait here, which no slow link holds.
                window=FAKE_WINDOW_BYTES)
            return self._server.sockets[0].getsockname()[1]
        self.port = self._loop.run(start(), 10)
        return self.port

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True

        async def stop():
            await self._abort_all()
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()
        try:
            self._loop.run(stop(), 10)
        finally:
            self._loop.stop()

    async def _abort_all(self) -> None:
        # No wall-clock wait: abort() closes each connection, and wait_closed() returns when
        # the loop has finished closing it.
        conns = list(self._conns)
        for conn in conns:
            conn.abort()
        await asyncio.gather(*(c.wait_closed() for c in conns), return_exceptions=True)

    def drop_connections(self) -> None:
        """Every open connection breaks, as when a laptop loses its network."""
        self._loop.run(self._abort_all(), 5)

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
               write_result: bool = True, exit_code: str | None = None,
               steps: tuple[tuple[str, str, str], ...] = ()) -> None:
        """End a job in `state`. runner_rc is what the job script recorded (None when Slurm
        killed the script before the runner returned); steps are the job's step lines."""
        job = self.jobs[slurm_id]
        if job.state == "PENDING":
            self.start_job(slurm_id)
        folder = self.path(job.folder)
        if runner_rc is not None:
            (self._state_dir(job) / "exit_code").write_text(f"{runner_rc}\n", encoding="utf-8")
            if write_result and runner_rc in (0, 2):
                self._write_result(folder)
        job.state, job.steps = state, steps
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

    # Image builds -------------------------------------------------------------------------

    def complete_image_build(self, sif: str, image_id: str, rc: int = 0) -> None:
        """Finish the latest image build the way its build script does: on success the image
        file (a SIF or a .sqsh file) and its digest file appear under their final names, and
        the exit code goes to the exit file the script names. A failed build leaves no image
        file."""
        stem = (sif.rsplit("/", 1)[1].removesuffix(".sif").removesuffix(".sqsh")
                .removeprefix("qcw-engine-"))
        scripts = [j.script for j in self.jobs.values() if j.name == f"qcw-image-{stem}"]
        scripts += [b.split()[2] for b in self.image_builds if f"build-{stem}" in b]
        text = self.path(scripts[-1]).read_text(encoding="utf-8")
        exit_file = re.search(r'echo "\$rc" > (\S+)', text).group(1)
        if rc == 0:
            self.path(sif).write_bytes(b"SIF image built from " + image_id.encode())
            self.path(sif + ".digest").write_text(image_id + "\n", encoding="utf-8")
        self.path(exit_file).write_text(f"{rc}\n", encoding="utf-8")
        # The build job ends as the script exits, as Slurm reports it.
        for job in self.jobs.values():
            if job.name == f"qcw-image-{stem}" and job.state in _LISTED:
                job.state = "COMPLETED" if rc == 0 else "FAILED"
                job.exit_code = f"{rc}:0"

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
            for name in ("mkdir", "tar", "sbatch", "squeue", "sacct", "scancel", "scontrol",
                         "tail"):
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

    async def _process(self, process) -> None:
        conn = process.get_extra_info("connection")
        via = self._via.get(conn, "interactive")
        command = process.command or ""
        try:
            argv = shlex.split(command)
        except ValueError:
            argv = [command]
        stdin = b""
        if self.slow_upload is not None and argv[:2] in (["tar", "-xf"], ["sh", "-c"]):
            read = await self._receive_slowly(process)
            if read is None:
                return
            stdin = read
        elif (argv[:2] in (["tar", "-xf"], ["sh", "-c"]) or argv[:2] == ["docker", "load"]
              or argv in (["sbatch", "--test-only"], ["sbatch", "--parsable"])
              or (argv[:2] == ["bash", "-lc"] and "tar -xzf - -C" in argv[2])):
            stdin = await process.stdin.read()
        if via == "automation" and not self.guard_allows(command):
            self.calls.append(Call(self.clock(), via, "REFUSED " + command))
            process.stderr.write(b"qcw-remote-guard: refused: not an allowed command\n")
            process.exit(126)
            return
        self.calls.append(Call(self.clock(), via, command))
        for prefix, seconds in self.command_delays.items():
            if command.startswith(prefix):
                await asyncio.sleep(seconds)
        if argv[:1] == ["sleep"] and len(argv) == 2:  # a command that hangs
            try:
                await asyncio.sleep(float(argv[1]))
                process.exit(0)
            except (OSError, asyncssh.Error, asyncio.CancelledError):
                pass
            return
        if self.slow_output is not None and command.startswith("tar -cf"):
            await self._send_slowly(process, *self._dispatch(argv, stdin))
            return
        try:
            out, err, rc = self._dispatch(argv, stdin)
            if self.drop_during is not None and command.startswith(self.drop_during):
                self.drop_during = None
                process.stdout.write(out[: len(out) // 2])
                await process.stdout.drain()
                await self._abort_all()
                return
        except Exception as exc:  # a bug in the fake shows up as a failed command
            out, err, rc = b"", f"fake cluster error: {type(exc).__name__}: {exc}\n", 70
        try:
            process.stdout.write(out)
            process.stderr.write(err.encode())
            process.exit(rc)
        except (OSError, asyncssh.Error):
            # The client closed this channel first (a cancelled upload): as with sshd, only
            # the channel ends, and the connection stays open.
            pass

    async def _stall(self) -> None:
        """Move nothing while the test clock runs on: 30 simulated seconds every 50 ms, for
        up to 10 minutes of simulated time, as a real clock would while a link is stuck."""
        for _ in range(20):
            self.clock.advance(seconds=30)
            await asyncio.sleep(0.05)

    async def _receive_slowly(self, process) -> bytes | None:
        """Read an upload in 256 KiB pieces, advancing the test clock between them as
        slow_upload says; with a stall, stop reading after that many pieces and let the clock
        run on. None when the reading stopped."""
        seconds_per_chunk, stall_after = self.slow_upload
        pieces = []
        try:
            while True:
                if stall_after is not None and len(pieces) == stall_after:
                    await self._stall()
                    return None
                piece = await process.stdin.read(256 << 10)
                if not piece:
                    return b"".join(pieces)
                pieces.append(piece)
                self.clock.advance(seconds=seconds_per_chunk)
                await asyncio.sleep(0.01)
        except (OSError, asyncssh.Error, asyncio.CancelledError):
            return None

    async def _send_slowly(self, process, out: bytes, err: str, rc: int) -> None:
        """Send a copy's output in slow_output's chunks, advancing the test clock between them;
        with a stall, stop sending after that many chunks and let the clock run on."""
        chunks, seconds_per_chunk, stall_after = self.slow_output
        size = max(1, -(-len(out) // chunks))
        try:
            for index, start in enumerate(range(0, len(out), size)):
                if stall_after is not None and index == stall_after:
                    await self._stall()
                    return
                process.stdout.write(out[start:start + size])
                await process.stdout.drain()
                self.clock.advance(seconds=seconds_per_chunk)
                await asyncio.sleep(0.02)
            process.stderr.write(err.encode())
            process.exit(rc)
        except (OSError, asyncssh.Error, asyncio.CancelledError):
            pass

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
            case ["sbatch", "--test-only"]:
                if self.test_only_error is not None:
                    return b"", self.test_only_error, 1
                return b"", "sbatch: Job 4000 to start at 2026-12-24T16:29:30\n", 0
            case ["sbatch", "--parsable"]:  # the script comes on standard input
                if self.sbatch_error is not None:
                    return b"", self.sbatch_error, 1
                return self._sbatch_stdin(stdin.decode())
            case ["sbatch", "--parsable", script]:
                return self._sbatch(script)
            case ["sbatch", "--parsable", option, script] if option.startswith("--begin="):
                return self._sbatch(script, {"--begin": option.removeprefix("--begin=")})
            case ["squeue", "-u", user, "-h", "-o", fmt] if fmt == SQUEUE_FORMAT:
                if self.squeue_error is not None:
                    return b"", self.squeue_error, 1
                lines = [f"{j.slurm_id}:{j.name}:{j.state}:{j.reason}\n"
                         for j in self.jobs.values()
                         if j.in_controller and j.state in _LISTED and user == self.user]
                return "".join(lines).encode(), "", 0
            case ["sacct", "-j", ids, *flags, "-n", "-P", "-o", fields] if (
                    fields == SACCT_FIELDS and flags in ([], ["-X"])):
                if not self.accounting:
                    return b"", "sacct: error: Slurm accounting storage is disabled\n", 1
                lines = []
                for i in ids.split(","):
                    if (j := self.jobs.get(i)) and j.in_accounting:
                        lines.append(f"{j.slurm_id}|{j.name}|{j.state}|{j.exit_code}|{j.reason}\n")
                        if not flags:
                            lines.extend(f"{j.slurm_id}.{step}|{step}|{state}|{code}|\n"
                                         for step, state, code in j.steps)
                return "".join(lines).encode(), "", 0
            case ["scontrol", "-o", "show", "job", slurm_id]:
                job = self.jobs.get(slurm_id)
                if job is None or not job.in_controller:
                    return b"", "slurm_load_jobs error: Invalid job id specified\n", 1
                return (f"JobId={job.slurm_id} JobName={job.name} UserId={self.user}(3001) "
                        f"JobState={job.state} Reason={job.reason} ExitCode={job.exit_code}\n"
                        ).encode(), "", 0
            case ["scontrol", "update", job, change] if job.startswith("JobId="):
                return self._update(job.removeprefix("JobId="), change)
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
            case ["bash", "-lc", script] if script.startswith("# qcw-discover"):
                return discovery_reply(self.discovery, script).encode(), "", 0
            case ["bash", "-lc", script] if script.startswith("# qcw-environment"):
                return (f"home=/home/{self.user}\n"
                        + "".join(f"{line}\n" for line in self.environment_lines)).encode(), "", 0
            case ["bash", "-lc", script] if "tar -xzf - -C" in script:
                return self._ship(script, stdin)
            case ["bash", "-lc", script] if script.startswith("exec 2>&1"):
                self.setups.append(script)
                return (b"$ module load python/3.12.4 scipy-stack\n"
                        b"Successfully installed pyscf\n"), "", 0
            case ["sha256sum", path]:
                if not self.path(path).is_file():
                    return b"", f"sha256sum: {path}: No such file or directory\n", 1
                digest = hashlib.sha256(self.path(path).read_bytes()).hexdigest()
                return f"{digest}  {path}\n".encode(), "", 0
            case ["sh", "-c", script] if script.startswith("cat > "):
                target = shlex.split(script[len("cat > "):])[0]
                self.path(target).write_bytes(stdin)
                return b"", "", 0
            case ["sh", "-c", script] if script.startswith("nohup sh "):
                self.image_builds.append(script)
                return b"", "", 0
            case ["df", "-Pk", path]:
                return (f"Filesystem 1024-blocks Used Available Capacity Mounted on\n"
                        f"/dev/sda1 {self.df_free_kb * 2} {self.df_free_kb} {self.df_free_kb} "
                        f"50% {path}\n").encode(), "", 0
            case ["rm", "-f", path]:
                self.path(path).unlink(missing_ok=True)
                return b"", "", 0
            case ["mv", "-f", source, target]:
                if not self.path(source).is_file():
                    return b"", f"mv: cannot stat '{source}': No such file or directory\n", 1
                self.path(source).replace(self.path(target))
                return b"", "", 0
            case ["tail", "-c", start, path] if start.startswith("+"):
                local = self.path(path)
                if not local.is_file():
                    return b"", f"tail: cannot open '{path}' for reading: No such file\n", 1
                return local.read_bytes()[int(start[1:]) - 1:], "", 0
            case ["tail", "-c", count, path]:  # the last count bytes
                local = self.path(path)
                if not local.is_file():
                    return b"", f"tail: cannot open '{path}' for reading: No such file\n", 1
                return local.read_bytes()[-int(count):], "", 0
            case ["cat", path]:
                local = self.path(path)
                if not local.is_file():
                    return b"", f"cat: {path}: No such file or directory\n", 1
                return local.read_bytes(), "", 0
            case ["docker", "load"]:
                # The stand-in archive is "<reference>|<image ID>|...": a real archive records
                # the tag that docker save was given and the image's configuration digest.
                reference, image_id = stdin.decode("utf-8", errors="replace").split("|")[:2]
                self.docker_images[reference] = image_id
                return f"Loaded image: {reference}\n".encode(), "", 0
            case ["docker", "image", "inspect", "--format", "{{.Id}}", reference]:
                if reference not in self.docker_images:
                    return b"", f"Error: No such image: {reference}\n", 1
                return f"{self.docker_images[reference]}\n".encode(), "", 0
            case ["docker", "image", "inspect", "--format", "{{.Id}} {{.Architecture}}",
                  reference]:
                if reference not in self.docker_images:
                    return b"", f"Error: No such image: {reference}\n", 1
                return (f"{self.docker_images[reference]} "
                        f"{self.docker_archs.get(reference, 'amd64')}\n").encode(), "", 0
            case ["docker", "pull", "--platform", _platform, reference]:
                if self.pull_error is not None:
                    return b"", self.pull_error, 1
                if reference not in self.registry:
                    return b"", "Error response from daemon: manifest unknown\n", 1
                self.docker_images[reference], self.docker_archs[reference] = (
                    self.registry[reference])
                return f"Status: Downloaded newer image for {reference}\n".encode(), "", 0
            case ["docker", "tag", source, target]:
                if source not in self.docker_images:
                    return b"", f"Error response from daemon: No such image: {source}\n", 1
                self.docker_images[target] = self.docker_images[source]
                if source in self.docker_archs:
                    self.docker_archs[target] = self.docker_archs[source]
                return b"", "", 0
        return b"", f"bash: {argv[0] if argv else ''}: command not found\n", 127

    def _update(self, slurm_id: str, change: str) -> tuple[bytes, str, int]:
        job = self.jobs.get(slurm_id)
        if job is None or not job.in_controller:
            return b"", "slurm_update error: Invalid job id specified\n", 1
        if job.state != "PENDING":
            return b"", "slurm_update error: Job is no longer pending execution\n", 1
        job.updates.append(change)
        if change.startswith("StartTime="):
            job.reason = "Priority" if change == "StartTime=now" else "BeginTime"
        return b"", "", 0

    def _tar_out(self, path: str, members: list[str]) -> tuple[bytes, str, int]:
        folder = self.path(path)
        if not folder.is_dir():  # GNU tar stops at once when -C fails, and writes nothing
            return b"", (f"tar: {path}: Cannot open: No such file or directory\n"
                         "tar: Error is not recoverable: exiting now\n"), 2
        buf, errors = io.BytesIO(), ""
        with tarfile.open(fileobj=buf, mode="w") as archive:
            for member in members:
                if (folder / member).exists():
                    archive.add(folder / member, arcname=member)
                else:
                    errors += f"tar: {member}: Cannot stat: No such file or directory\n"
        return buf.getvalue(), errors, 2 if errors else 0

    def _sbatch(self, script: str, options: dict[str, str] | None = None
                ) -> tuple[bytes, str, int]:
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
        directives.update(options or {})
        slurm_id = str(self._next_id)
        self._next_id += 1
        self.jobs[slurm_id] = FakeJob(
            slurm_id=slurm_id, name=directives.get("--job-name", "job"),
            folder=script.rsplit("/", 1)[0], directives=directives, script=script,
            reason="BeginTime" if "--begin" in directives else "Priority")
        return f"{slurm_id}\n".encode(), "", 0

    def _sbatch_stdin(self, text: str) -> tuple[bytes, str, int]:
        self.submitted.append(text)
        directives = dict(re.findall(r"^#SBATCH (--[a-z-]+)=(\S+)$", text, flags=re.M))
        slurm_id = str(self._next_id)
        self._next_id += 1
        self.jobs[slurm_id] = FakeJob(
            slurm_id=slurm_id, name=directives.get("--job-name", "job"),
            folder=directives["--output"].rsplit("/", 1)[0], directives=directives)
        return f"{slurm_id}\n".encode(), "", 0

    def end_setup_job(self, slurm_id: str, output: str | None) -> None:
        """The setup's test job leaves the queue; output is what it printed, or None for none."""
        job = self.jobs[slurm_id]
        job.state, job.reason = "COMPLETED", "None"
        if output is not None:
            path = self.path(job.directives["--output"].replace("%j", slurm_id))
            path.write_text(output, encoding="utf-8")

    def _ws(self, folder: str, verb: str) -> tuple[bytes, str, int]:
        local = self.path(folder)
        if not local.is_dir():
            return b"", f"sh: 0: cannot open {folder}/{WS_HELPER}: No such file\n", 2
        state = local / STATE_DIR
        state.mkdir(exist_ok=True)
        # As remote/scripts/qcw-ws.sh: a job starts once, and a cancel leaves a finished job
        # finished. The fake's "running" stands for the helper's identity check.
        if verb == "start":
            if (state / "pid").is_file():
                return b"", "this job was started before\n", 65
            self.ws_jobs[folder] = "running"
            (state / "pid").write_text("777\n", encoding="utf-8")
            if self.ws_slow_start:  # the job recorded itself only after the helper gave up
                return b"", "the job did not start within 10 s\n", 70
            return b"started 777\n", "", 0
        if verb == "cancel":
            if (state / "exit_code").is_file():
                code = (state / "exit_code").read_text(encoding="utf-8").strip()
                return f"exited {code}\n".encode(), "", 0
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

    def _ship(self, script: str, stdin: bytes) -> tuple[bytes, str, int]:
        target = re.search(r"\n *mv (\S+) (\S+)\n", script).group(2)
        folder = self.path(target)
        folder.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(stdin), mode="r:gz") as archive:
            archive.extractall(folder, filter="data")
        self.shipped.append(target)
        return b"copied\n", "", 0

    def _probe(self, script: str) -> tuple[bytes, str, int]:
        lines = [f"user={self.user}", "cpus=32"]
        tools = (["sbatch", "squeue", "sacct", "scancel", "scontrol", "srun", "tar",
                  "apptainer", "setsid"] if self.kind == "slurm"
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
