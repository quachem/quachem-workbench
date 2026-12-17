"""Fixtures for the tests against the containerised Slurm test cluster (container/slurm-test).

`bash scripts/slurm-test-cluster.sh up` starts the cluster and writes its details to
container/slurm-test/.state/cluster.json; QCW_SLURM_CLUSTER may name another cluster.json (for
example one copied from another machine, whose "host" is that machine's address). Without the
file, or when its sshd does not answer, every test here is skipped; with
QCW_SLURM_CLUSTER_REQUIRED=1 (continuous integration sets it) each test fails instead, so a run
that reached no cluster cannot pass.

The tests drive the workbench's own ConnectionHub and SlurmExecutor. Their shared clock runs in
real time plus an offset that a test moves forward, so the two-minute poll gate holds without a
test waiting two minutes. The hub reaches the login node through a TCP relay in this process,
and cutting the relay drops the connection as a network failure would.
"""

import asyncio
import json
import os
import socket
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig

REPO = Path(__file__).parents[2]
CLUSTER_FILE = Path(os.environ.get("QCW_SLURM_CLUSTER")
                    or REPO / "container" / "slurm-test" / ".state" / "cluster.json")
TARGET = "testcluster"
# One poll interval and a little more: the gate allows the next poll once the clock passes it.
POLL_STEP = timedelta(seconds=125)


@dataclass(frozen=True)
class ClusterInfo:
    host: str
    port: int
    username: str
    key_file: Path
    host_key: str
    remote_root: str
    partition: str
    slurm_version: str

    @property
    def fingerprint(self) -> str:
        import asyncssh

        return asyncssh.import_public_key(self.host_key).get_fingerprint("sha256")


def cluster_required() -> bool:
    return os.environ.get("QCW_SLURM_CLUSTER_REQUIRED") == "1"


def _unavailable() -> str | None:
    """Why the cluster cannot be used, or None: its cluster.json is missing, or its sshd does
    not accept a TCP connection (a cluster that was stopped without `down` leaves the file)."""
    if not CLUSTER_FILE.is_file():
        return f"{CLUSTER_FILE} is missing"
    try:
        data = json.loads(CLUSTER_FILE.read_text(encoding="utf-8"))
        with socket.create_connection((data["host"], int(data["port"])), timeout=3):
            pass
    except (OSError, ValueError, KeyError) as exc:
        return f"the cluster in {CLUSTER_FILE} does not answer ({exc})"
    return None


UNAVAILABLE = _unavailable()


def cluster_available() -> bool:
    """True when the tests can run. With QCW_SLURM_CLUSTER_REQUIRED=1 it is True even when the
    cluster is missing, so the tests run and cluster_info fails them."""
    return UNAVAILABLE is None or cluster_required()


@pytest.fixture(scope="session")
def cluster_info() -> ClusterInfo:
    if UNAVAILABLE is not None:
        message = (f"no Slurm test cluster: {UNAVAILABLE}; start one with "
                   "scripts/slurm-test-cluster.sh up")
        if cluster_required():
            pytest.fail(f"{message} (QCW_SLURM_CLUSTER_REQUIRED=1)", pytrace=False)
        pytest.skip(message)
    data = json.loads(CLUSTER_FILE.read_text(encoding="utf-8"))
    return ClusterInfo(host=data["host"], port=int(data["port"]), username=data["username"],
                       key_file=CLUSTER_FILE.parent / data["identity_file"],
                       host_key=data["host_key"], remote_root=data["remote_root"],
                       partition=data["partition"], slurm_version=data["slurm_version"])


class ShiftClock:
    """Real UTC time plus an offset that advance() moves forward.

    The hub and the executor share it, so their PollGate allows a poll as soon as a test moves
    the offset past the two-minute minimum interval. The offset never reaches Slurm: every time
    the workbench sends there is relative to the same clock (sbatch --begin=now+<seconds>,
    scontrol StartTime=now+<seconds>), so a shifted clock gives the same seconds as a real one.
    It also moves the times the workbench records (confirmed_at, the folder's begin_at), which
    the tests compare only with each other or with the same clock."""

    def __init__(self):
        self.offset = timedelta()

    def __call__(self) -> datetime:
        return datetime.now(UTC) + self.offset

    @property
    def now(self) -> datetime:
        return self()

    def advance(self, delta: timedelta = POLL_STEP) -> None:
        self.offset += delta


class Relay:
    """A TCP relay from 127.0.0.1:<port> to the cluster's sshd. cut() closes every relayed
    connection at once and leaves the relay listening, as a network drop followed by the
    network coming back would."""

    def __init__(self, host: str, port: int):
        self.upstream = (host, port)
        self._server = socket.create_server(("127.0.0.1", 0))
        self.port = self._server.getsockname()[1]
        self._lock = threading.Lock()
        self._sockets: list[socket.socket] = []
        self._closed = False
        self._thread = threading.Thread(target=self._accept, name="qcw-slurmtest-relay",
                                        daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self._server.accept()
            except OSError:
                return
            try:
                upstream = socket.create_connection(self.upstream, timeout=10)
                upstream.settimeout(None)
            except OSError:
                client.close()
                continue
            with self._lock:
                if self._closed:
                    client.close()
                    upstream.close()
                    return
                self._sockets += [client, upstream]
            for a, b in ((client, upstream), (upstream, client)):
                threading.Thread(target=self._pump, args=(a, b), daemon=True,
                                 name="qcw-slurmtest-pump").start()

    @staticmethod
    def _pump(source: socket.socket, sink: socket.socket) -> None:
        try:
            while data := source.recv(65536):
                sink.sendall(data)
        except OSError:
            pass
        for s in (source, sink):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def cut(self) -> None:
        with self._lock:
            sockets, self._sockets = self._sockets, []
        for s in sockets:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()

    def close(self) -> None:
        with self._lock:
            self._closed = True
        self._server.close()
        self.cut()


def remote_shell(info: ClusterInfo, command: str, check: bool = True) -> str:
    """Run a command on the login node as the test user over a connection of its own: the
    researcher typing in a terminal, outside the workbench."""
    import asyncssh

    async def run() -> object:
        async with asyncssh.connect(info.host, info.port, username=info.username,
                                    client_keys=[str(info.key_file)],
                                    known_hosts=([asyncssh.import_public_key(info.host_key)],
                                                 [], []),
                                    agent_path=None, config=[]) as conn:
            return await conn.run(command, check=check)

    return str(asyncio.run(run()).stdout)


@pytest.fixture
def clock() -> ShiftClock:
    return ShiftClock()


@pytest.fixture
def relay(cluster_info):
    r = Relay(cluster_info.host, cluster_info.port)
    yield r
    r.close()


@pytest.fixture
def remote_root(cluster_info):
    """A job root of this test's own, so tests never see each other's folders."""
    root = f"{cluster_info.remote_root}/t{uuid.uuid4().hex[:12]}"
    remote_shell(cluster_info, f"mkdir -p {root}")
    return root


@pytest.fixture
def hub(tmp_path, clock):
    from qchem_workbench.remote.hub import ConnectionHub

    h = ConnectionHub(tmp_path / "home" / "remote", clock=clock, user_known_hosts=None,
                      load_default_keys=False)
    yield h
    h.close()


def target(info: ClusterInfo, relay: Relay, remote_root: str, *, kind: str = "slurm",
           engine: str = "stub", image: str | None = None,
           time_limit: str = "00:05:00", runtime: str = "apptainer",
           setup: str = "cluster") -> TargetConfig:
    """A Slurm target on the cluster, or (kind "ssh") a workstation target whose host is the
    login node, which runs the job itself with the apptainer shim. With runtime "enroot" a
    Slurm job runs through the cluster's srun shim."""
    # The test cluster's node has RealMemory=2000 (container/slurm-test/slurm.conf), so sbatch
    # refuses the default --mem=16G; every job asks for 500M, which also sends --mem through a
    # real sbatch.
    slurm = (SlurmConfig(partition=info.partition, time_limit=time_limit, mem_per_job="500M")
             if kind == "slurm" else None)
    remote = RemoteConfig(host="127.0.0.1", port=relay.port, username=info.username,
                          identity_file=str(info.key_file), use_agent=False,
                          use_ssh_config=False, remote_root=remote_root, image=image,
                          runtime=runtime, slurm=slurm, setup=setup)
    if kind == "slurm":
        return TargetConfig(name=TARGET, kind="slurm", cpus_per_job=1, max_concurrent=4,
                            engine=engine, remote=remote)
    return TargetConfig(name=TARGET, kind="ssh", max_concurrent=2, engine=engine,
                        remote=remote)


def connect(hub, info: ClusterInfo, timeout: float = 30) -> str:
    """Open the target's interactive login and accept the host key only when its fingerprint
    is the cluster's. Returns the login's state."""
    stop = threading.Event()
    refused: list[str] = []

    def answer() -> None:
        while not stop.is_set():
            for prompt in hub.broker.pending():
                if prompt.kind == "host_key":
                    ok = prompt.host_key.fingerprint == info.fingerprint
                    if not ok:
                        refused.append(prompt.host_key.fingerprint)
                    hub.broker.answer_host_key(prompt.prompt_id, ok)
            time.sleep(0.02)

    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        hub.connect(TARGET, requested_by="interface")
        snap = hub.wait_until_settled(TARGET, timeout)
    finally:
        stop.set()
        thread.join()
    assert not refused, f"the login node offered an unexpected host key {refused}"
    return snap.interactive


@dataclass
class World:
    info: ClusterInfo
    hub: object
    relay: Relay
    clock: ShiftClock
    root: str
    bundles: Path
    executor: object  # SlurmExecutor or SshWorkstationExecutor

    def new_executor(self):
        return type(self.executor)(TARGET, self.hub, lambda job_id: self.bundles / job_id,
                                   clock=self.clock)

    def poll_until(self, submission, wanted, timeout: float = 120,
                   executor=None) -> ExecutionState:
        """Move the clock past the poll gate and ask for the job's state until it is one of
        `wanted` or `timeout` seconds of real time pass; returns the last state."""
        executor = executor or self.executor
        wanted = {wanted} if isinstance(wanted, ExecutionState) else set(wanted)
        deadline = time.monotonic() + timeout
        while True:
            self.clock.advance()
            state = executor.status(submission)
            if state in wanted or time.monotonic() > deadline:
                return state
            time.sleep(1.0)

    def shell(self, command: str, check: bool = True) -> str:
        return remote_shell(self.info, command, check)

    def slurm_id(self, submission) -> str:
        return submission.handle.removeprefix("slurm:")

    def source(self, submission, executor=None) -> str:
        """Where the executor's current record of the job came from: "sbatch", "squeue",
        "sacct", "scontrol" or "folder"."""
        executor = executor or self.executor
        return executor._records[submission.job_id].source

    def job_fields(self, submission) -> dict[str, str]:
        """scontrol's fields of the job, read outside the workbench."""
        text = self.shell(f"scontrol -o show job {self.slurm_id(submission)}")
        return dict(part.split("=", 1) for part in text.split() if "=" in part)


def make_world(cluster_info, hub, relay, clock, remote_root, tmp_path, **target_fields):
    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.executors.ssh import SshWorkstationExecutor

    config = target(cluster_info, relay, remote_root, **target_fields)
    hub.set_config(config)
    assert connect(hub, cluster_info) == "open"
    bundles = tmp_path / "bundles"
    kind = SlurmExecutor if config.kind == "slurm" else SshWorkstationExecutor
    executor = kind(TARGET, hub, lambda job_id: bundles / job_id, clock=clock)
    return World(cluster_info, hub, relay, clock, remote_root, bundles, executor)


@pytest.fixture
def world(cluster_info, hub, relay, clock, remote_root, tmp_path):
    """A connected stub-engine Slurm target on the test cluster."""
    return make_world(cluster_info, hub, relay, clock, remote_root, tmp_path)


SHIM_DIGEST = "sha256:" + "ab" * 32


def shim_image(info: ClusterInfo, remote_root: str, options: dict) -> str:
    """Write the stand-in image file that the apptainer and srun shims read ("sleep" and
    "exit", and for the srun shim the "qcw-image" marker, by default the digest), and its
    digest file. With "runtime" enroot the file is a .sqsh. Returns the image path."""
    lines = [f"{k}={options[k]}" for k in ("sleep", "exit") if k in options]
    if options.get("marker", SHIM_DIGEST) is not None:  # None: an image with no marker
        lines.append(f"qcw-image={options.get('marker', SHIM_DIGEST)}")
    suffix = "sqsh" if options.get("runtime") == "enroot" else "sif"
    image = f"{remote_root}/images/engine.{suffix}"
    digest = SHIM_DIGEST
    body = "\\n".join(["qcw-slurmtest stand-in image", *lines])
    remote_shell(info, f"mkdir -p {remote_root}/images && printf '{body}\\n' > {image} "
                       f"&& printf '{digest}' > {image}.digest")
    return image


@pytest.fixture
def engine_world(cluster_info, hub, relay, clock, remote_root, tmp_path, request):
    """A connected real-engine target whose image is a file for the cluster's apptainer shim,
    or with "runtime" enroot for its srun shim. Parametrise with indirect=True and a dict of
    "sleep", "exit", "time_limit", "runtime" and "marker"."""
    options = dict(getattr(request, "param", {}))
    image = shim_image(cluster_info, remote_root, options)
    return make_world(cluster_info, hub, relay, clock, remote_root, tmp_path, engine="real",
                      image=image, time_limit=options.get("time_limit", "00:05:00"),
                      runtime=options.get("runtime", "apptainer"))


@pytest.fixture
def ws_world(cluster_info, hub, relay, clock, remote_root, tmp_path, request):
    """A connected workstation target whose host is the login node. Without a param it runs
    the stub engine; with a param dict ("sleep", "exit") it runs the real engine through the
    apptainer shim."""
    options = getattr(request, "param", None)
    if options is None:
        return make_world(cluster_info, hub, relay, clock, remote_root, tmp_path, kind="ssh")
    image = shim_image(cluster_info, remote_root, dict(options))
    return make_world(cluster_info, hub, relay, clock, remote_root, tmp_path, kind="ssh",
                      engine="real", image=image)
