from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import (
    ExcitedStates,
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
    ExecutorDefaults,
    Submission,
    SubmissionFailed,
    read_bundle_progress,
)
from qchem_workbench.jobs.model import JobSpec
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig

# Geometry used by the 2026-11-23 engine probe (docs/evidence/2026-11-23-engine-probe).
WATER_XYZ = """3
water
O 0.0000 0.0000 0.1173
H 0.0000 0.7572 -0.4692
H 0.0000 -0.7572 -0.4692
"""


# Session-scoped so module-scoped engine fixtures share this one geometry; Molecule is frozen.
@pytest.fixture(scope="session")
def water() -> Molecule:
    return Molecule.from_xyz(WATER_XYZ, name="water")


@pytest.fixture(scope="session")
def water_xyz() -> str:
    return WATER_XYZ


# Per-atom norms 2e-5, 1e-5 and 1e-5 hartree/bohr: well inside the thresholds.
STATIONARY_ROWS = ((0.0, 0.0, -2e-5), (0.0, 0.0, 1e-5), (0.0, 0.0, 1e-5))
# The r2SCAN-3c gradient of the unoptimised water fixture at grid level 5, rounded. Per-atom
# norms 5.354e-3, 3.8648e-3 and 3.8648e-3 hartree/bohr; RMS 4.41732e-3.
NON_STATIONARY_ROWS = ((0.0, 0.0, -5.354e-3), (0.0, -2.773e-3, 2.692e-3),
                       (0.0, 2.773e-3, 2.692e-3))


def _residual_gradient(rows, grid_level=5) -> ResidualGradient:
    return ResidualGradient(gradient_hartree_per_bohr=rows, rms_threshold_hartree_per_bohr=3e-4,
                            max_threshold_hartree_per_bohr=4.5e-4, grid_level=grid_level)


@pytest.fixture
def make_gradient():
    """Build a residual gradient with the default optimiser thresholds (3e-4 and 4.5e-4)."""
    return _residual_gradient


@pytest.fixture
def stationary_rows():
    return STATIONARY_ROWS


@pytest.fixture
def non_stationary_rows():
    return NON_STATIONARY_ROWS


FIXED_TIME = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)
ENGINE_VERSIONS = {"pyscf": "2.15.1", "geometric": "1.1.1", "gpu4pyscf-cuda12x": "1.9.2"}
# The pyscf-properties commit of container/engine/requirements.lock.
ENGINE_COMMITS = {"pyscf-properties": "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"}


def make_provenance(molecule, task=Task.OPT_FREQ, device="cpu", gpu=None, gpu_mode=None,
                    **request):
    calc = resolve(CalculationRequest(task=task, **request))
    return Provenance(
        workbench_version="0.1.0", engine_versions=ENGINE_VERSIONS, engine_commits=ENGINE_COMMITS,
        image=EngineImage(reference="qcw-engine:0.1.0", digest="sha256:" + "a" * 64),
        task=task, settings=calc.settings, settings_uv_vis=calc.uv_vis, settings_nmr=calc.nmr,
        settings_ts=calc.ts, settings_scan=calc.scan, device=device,
        gpu=gpu, gpu_mode=gpu_mode,
        molecule_hash=molecule.content_hash, target="local", route="cli", actor=None,
        started_at=FIXED_TIME, finished_at=FIXED_TIME,
    )


@pytest.fixture
def make_prov():
    return make_provenance


@pytest.fixture
def completed_result(water) -> Result:
    return Result(
        result_id="11111111-1111-4111-8111-111111111111",
        job_id="22222222-2222-4222-8222-222222222222",
        status="completed",
        energy_hartree=-76.41888582246563,
        final_molecule=water,
        dipole_debye=(0.0, 0.0, -1.8533805707326236),
        dipole_origin="centre_of_mass",
        orbitals=Orbitals(homo_hartree=-0.29, lumo_hartree=0.05),
        vibrations=Vibrations(frequencies_cm1=[1636.55, 3869.16, 3990.46],
                              ir_intensities_km_mol=[79.2, 4.8, 42.5],
                              residual_gradient=_residual_gradient(STATIONARY_ROWS)),
        thermochemistry=Thermochemistry(temperature_k=298.15, pressure_pa=101325.0,
                                        zpe_hartree=0.0216, enthalpy_hartree=-76.3934,
                                        gibbs_hartree=-76.4148,
                                        entropy_hartree_per_k=7.19e-5, point_group="C2v",
                                        symmetry_number=2),
        scf_converged=True,
        optimisation_converged=True,
        failure=None,
        provenance=make_provenance(water),
    )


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


# Job-manager test doubles -------------------------------------------------------------------

MST = timezone(timedelta(hours=-7))  # the computer's local time in manager tests


class FakeClock:
    def __init__(self, start: datetime = FIXED_TIME):
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta) -> None:
        self.now = self.now + timedelta(**delta)


class FakeExecutor(ExecutorDefaults):
    """An executor that keeps its containers in a dictionary."""

    name = "local"
    owns_delayed_start = False
    min_poll_seconds = 0.0

    def __init__(self, cpus: int = 8, gpu_devices: tuple[str, ...] = ()):
        self.cpus, self.gpu_devices = cpus, tuple(gpu_devices)
        self.containers: dict[str, ExecutionState] = {}
        self.bundles: dict[str, Path] = {}
        self.allocations: dict[str, Any] = {}
        self.submitted: list[tuple[str, Any]] = []
        self.cancelled: list[str] = []
        self.cancel_actors: list[str | None] = []
        self.refuse: set[str] = set()
        self.reachable = True
        self.last_error: str | None = None
        self.digest = "sha256:" + "f" * 64
        self.confirmed: dict[str, Any] = {}  # job_id -> datetime the target last confirmed
        self.failures: dict[str, Any] = {}  # job_id -> TargetFailure
        self.holds: dict[str | None, str] = {}  # actor -> start hold message
        self.job_unknown: set[str] = set()  # job IDs whose status is UNKNOWN for the job only
        self.stage_out_unavailable = False
        self.begin_times: dict[str, Any] = {}  # handle -> begin time held, as Slurm's StartTime
        self.edits_supported = False  # whether reschedule() and set_priority() work
        self.edits: list[tuple] = []  # (operation, job_id, value) for each edit the target took
        self.on_submit = None  # called with the job ID as each job starts
        self.progress_error: Exception | None = None  # raised by read_progress when set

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
        self.allocations[handle] = allocation
        self.begin_times[handle] = begin_at
        if self.on_submit is not None:
            self.on_submit(bundle.job_id)
        return Submission(job_id=bundle.job_id, handle=handle, allocation=allocation,
                          begin_at=begin_at)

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

    def find_submission(self, job_id):
        self._check()
        handle = f"qcw-{job_id}"
        if handle not in self.containers:
            return None
        # Like the container labels: known for a container this executor started.
        return Submission(job_id=job_id, handle=handle, allocation=self.allocations.get(handle),
                          begin_at=self.begin_times.get(handle))

    def cancel(self, submission, actor=None) -> None:
        self._check()
        self.cancel_actors.append(actor)
        self.containers.pop(submission.handle, None)
        self.cancelled.append(submission.job_id)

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

    def reschedule(self, submission, begin_at, actor=None):
        if not self.edits_supported:
            return super().reschedule(submission, begin_at)
        self._check()
        self.begin_times[submission.handle] = begin_at
        self.edits.append(("reschedule", submission.job_id, begin_at))

    def set_priority(self, submission, priority, actor=None):
        if not self.edits_supported:
            return super().set_priority(submission, priority)
        self._check()
        self.edits.append(("priority", submission.job_id, priority))

    def run_to_completion(self, bundle_dir, poll_seconds=2.0):
        raise NotImplementedError("the job manager never calls run_to_completion")

    def read_progress(self, submission, bundle_dir, offset):
        if self.progress_error is not None:
            raise self.progress_error
        return read_bundle_progress(bundle_dir, offset)

    def finish(self, job_id, result=None, state=ExecutionState.COMPLETED) -> None:
        """Stop the job's container in `state`, first writing `result` with this job's ID."""
        if result is not None:
            out = self.bundles[job_id] / OUTPUT_DIR
            out.mkdir(exist_ok=True)
            write_result(out / RESULT_FILE, result.model_copy(update={"job_id": job_id}))
        self.containers[f"qcw-{job_id}"] = state

    def vanish(self, job_id) -> None:
        self.containers.pop(f"qcw-{job_id}", None)


def script_request(project_id: str, name: str, text: str, *, inputs=None, molecules=None,
                   device: str = "cpu", **fields):
    """A submission of the script `name` with `inputs` (name -> bytes): one job for each of
    `molecules`, or one job without a molecule when none is given."""
    from qchem_workbench.core.script import ScriptRequest, resolve_script
    from qchem_workbench.jobs.manager import NewJob, SubmissionRequest

    inputs = dict(inputs or {})
    script = resolve_script(ScriptRequest(file=name, inputs=list(inputs), device=device), text,
                            inputs)
    fields.setdefault("route", "cli")
    jobs = (tuple(NewJob(name=m.name or f"molecule-{i + 1}", molecule=m)
                  for i, m in enumerate(molecules)) if molecules
            else (NewJob(name=name.removesuffix(".py"), molecule=None),))
    return SubmissionRequest(project_id=project_id, calculation=None, script=script,
                             script_inputs=inputs, molecules=jobs, **fields)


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

    def script_request(self, name: str, text: str, **options):
        """A submission of the script `name` (script_request below)."""
        return script_request(self.project_id, name, text, **options)

    def submit_script(self, name: str, text: str, *, manager=None, **options):
        """Submit a script job (script_request) and return the first job's view."""
        return (manager or self.manager()).submit(self.script_request(name, text, **options))[0]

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
    from qchem_workbench.storage.base import ProjectExists

    try:
        project = storage.create_project("Test", tmp_path / "project", route="cli")
    except ProjectExists:  # a second environment on the same folder, as after a restart
        project = storage.find_project("Test")
    yield ManagerEnv(storage=storage, executor=FakeExecutor(), clock=clock,
                     project_id=project.record.project_id, water=water)
    storage.close()


# HTTP API test doubles ----------------------------------------------------------------------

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
    raise_server_exceptions: bool = True
    close: Any = None  # set by api_env_factory
    folder: Any = None  # set by api_env_factory

    def auth(self, actor: str | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.ctx.credentials.token}"}
        if actor is not None:
            headers["X-QCW-Actor"] = actor
        return headers

    def browser(self, issued_by_actor: str | None = None):
        """A browser session; issued_by_actor names the actor label of the request whose
        sign-in code made it."""
        from fastapi.testclient import TestClient

        creds = self.ctx.credentials
        session = creds.redeem_code(creds.issue_code(issued_by_actor=issued_by_actor))
        # The same server-error setting as the command-line client, so a test that expects the
        # service's catch-all 500 sees it from either credential.
        browser = TestClient(self.client.app, base_url="http://127.0.0.1:8765",
                             headers={"Origin": "http://127.0.0.1:8765",
                                      "X-QCW-Session-Key": session.key},
                             raise_server_exceptions=self.raise_server_exceptions)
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


def _make_api_env(tmp_path, targets=None, executors=None, raise_server_exceptions=True):
    """The API over a JobManager with a FakeClock and one project "Test". By default the only
    target is "local", run by a FakeExecutor; `targets` and `executors` add or replace targets.
    Returns the ApiEnv and a function that closes the storage."""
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
    from qchem_workbench.storage.base import ProjectExists

    try:
        project = storage.create_project("Test", tmp_path / "project", route="cli")
    except ProjectExists:  # a second environment on the same folder, as after a restart
        project = storage.find_project("Test")
    executor = FakeExecutor()
    manager = JobManager(storage, {"local": executor, **(executors or {})},
                         {"local": TargetConfig(name="local"), **(targets or {})},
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
    manager.script_rules = ctx.script_rules
    publish_jobs(ctx)
    client = TestClient(create_app(ctx), base_url="http://127.0.0.1:8765",
                        raise_server_exceptions=raise_server_exceptions)
    env = ApiEnv(ctx=ctx, client=client, executor=executor, clock=clock,
                 project_id=project.record.project_id,
                 raise_server_exceptions=raise_server_exceptions)
    return env, storage.close


@pytest.fixture
def api_env(tmp_path, water):
    """The API over a JobManager with a FakeExecutor, a FakeClock, one project "Test", and a
    TestClient that sends Host 127.0.0.1:8765."""
    env, close = _make_api_env(tmp_path)
    yield env
    close()


@pytest.fixture
def api_env_factory(tmp_path, water):
    """Build an ApiEnv with other targets or executors: api_env_factory(targets={...},
    executors={...}, raise_server_exceptions=True). Each one has its own folder unless
    folder= names the folder of an earlier one (its env.folder), which then opens again as after
    a restart once the earlier one is closed with env.close(). Every one is closed at the end of
    the test. A test that expects the service's catch-all 500 passes
    raise_server_exceptions=False; every other test keeps the default, so an unexpected server
    error fails it with the traceback."""
    closers = []

    def build(folder: Path | None = None, **options) -> ApiEnv:
        folder = folder or tmp_path / f"env-{len(closers)}"
        env, close = _make_api_env(folder, **options)
        closers.append(close)
        env.close, env.folder = close, folder
        return env

    yield build
    for close in closers:
        close()


@pytest.fixture
def water_input() -> str:
    """A job input for a Hartree-Fock/def2-SVP single point of water.xyz on the CPU."""
    return WATER_INPUT


def point_cli_at(env, monkeypatch) -> None:
    """Point the command line at an ApiEnv's application through a TestClient."""
    from fastapi.testclient import TestClient

    from qchem_workbench.cli import common
    from qchem_workbench.cli.client import ServiceClient

    def factory(actor, autostart=True, demo=False):
        http = TestClient(env.client.app, base_url="http://127.0.0.1:8765", headers=env.auth())
        return ServiceClient(http, actor)

    monkeypatch.setattr(common, "CLIENT_FACTORY", factory)


@pytest.fixture
def cli_client(api_env, monkeypatch):
    """Point the command line at the api_env application through a TestClient."""
    point_cli_at(api_env, monkeypatch)
    return api_env


# Test isolation: no test touches the researcher's real folders ----------------------------------

@pytest.fixture(autouse=True)
def _no_real_home(request, tmp_path_factory, monkeypatch):
    """Point HOME, USERPROFILE and QCW_HOME at a temporary folder, so that nothing a test
    writes can land in the researcher's real home folder, projects folder or data folder
    (a developer's own projects may be in ~/qchem-workbench). Code that names the default
    projects folder through default_projects_root() raises, because a test that creates a
    project without a folder of its own would otherwise write to ~/qchem-workbench. A test that
    reads the default on purpose is marked default_projects_folder and sees the temporary HOME.
    Every module that imports the name is patched: find them with
    `grep -rn default_projects_root src`."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("QCW_HOME", str(home / "qcw-data"))
    if request.node.get_closest_marker("default_projects_folder"):
        return

    def refuse():
        raise AssertionError("a test used the real projects folder")

    try:
        import qchem_workbench.api.app as api_app
        import qchem_workbench.service.home as service_home
    except ImportError:  # the engine-test container has no service dependencies
        return
    monkeypatch.setattr(service_home, "default_projects_root", refuse)
    monkeypatch.setattr(api_app, "default_projects_root", refuse)


# Remote-target fixtures (Plan 3) -------------------------------------------------------------

LOOP_THREAD_NAMES = ("qcw-ssh", "fake-cluster")


@pytest.fixture(autouse=True)
def no_leaked_loop_threads():
    """Fail a test that leaves an SSH loop thread or a fake cluster running. Autouse fixtures
    are set up first and torn down last, so every other fixture has stopped its fake by now."""
    import threading

    yield
    for thread in threading.enumerate():
        if thread.name in LOOP_THREAD_NAMES and thread.is_alive():
            thread.join(2)  # returns at once when the thread has already ended
            if thread.is_alive():
                pytest.fail(f"the test left the thread {thread.name!r} running; stop the "
                            "cluster, the hub or the LoopThread it started", pytrace=False)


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


def slurm_target(cluster, name="hpc", **fields):
    """A Slurm target on the fake cluster. remote_fields may replace the Slurm settings
    (partition "compute" by default) and any other remote setting; max_concurrent defaults to
    4."""
    remote_fields = {"slurm": SlurmConfig(partition="compute"),
                     **fields.pop("remote_fields", {})}
    remote = RemoteConfig(host="127.0.0.1", port=cluster.port, username=cluster.user,
                          remote_root="/home/clg_test/qcw", use_agent=False,
                          use_ssh_config=False, **remote_fields)
    fields.setdefault("max_concurrent", 4)
    return TargetConfig(name=name, kind="slurm", cpus_per_job=8, remote=remote, **fields)


def ssh_target(workstation, name="ws", **fields):
    """A workstation target on the fake. remote_fields may replace the runtime (Docker by
    default) and the image (qcw-engine:0.1.0) and set any other remote setting."""
    remote_fields = {"runtime": "docker", "image": "qcw-engine:0.1.0",
                     **fields.pop("remote_fields", {})}
    remote = RemoteConfig(host="127.0.0.1", port=workstation.port, username=workstation.user,
                          remote_root="/home/clg_test/qcw", use_agent=False,
                          use_ssh_config=False, **remote_fields)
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
def stepped_wait():
    """An image-build watcher's pause that the test drives (helpers.SteppedWait); the watcher's
    thread ends with the test."""
    from helpers import SteppedWait

    wait = SteppedWait()
    yield wait
    wait.close()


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


# Slurm executor fixtures (Plan 3, Task 9) --------------------------------------------------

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


def make_script_bundle(directory, job_id=JOB_A, target="hpc", inputs=None):
    """A script job's bundle as the job manager writes it: bundle.json, the script, its inputs
    and the molecule's structure files."""
    from qchem_workbench.core.bundle import write_bundle_files
    from qchem_workbench.core.script import ScriptRequest, resolve_script

    inputs = {"a.csv": b"x,y\n1,2\n"} if inputs is None else inputs
    script = resolve_script(ScriptRequest(file="run.py", inputs=sorted(inputs), device="cpu"),
                            "print(1)\n", inputs)
    bundle = JobBundle(
        job_id=job_id, created_at=FIXED_TIME, molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
        calculation=None, script=script,
        image=EngineImage(reference="qcw-stub-engine", digest="sha256:" + "0" * 64),
        target=target, route="cli", actor=None)
    bundle.write(directory)
    write_bundle_files(directory, bundle.files(inputs))
    return directory


@pytest.fixture
def remote_world(manager_env, tmp_path):
    """A fake cluster and a hub that share manager_env's clock, for manager-level tests."""
    from remote_fakes import FakeCluster

    from qchem_workbench.remote.hub import ConnectionHub

    fake = FakeCluster(tmp_path / "remote", manager_env.clock)
    fake.start()
    h = ConnectionHub(tmp_path / "home" / "remote", clock=manager_env.clock,
                      user_known_hosts=None, load_default_keys=False, tz=MST)
    yield fake, h
    h.close()
    fake.stop()


def ticking(env):
    """A context manager that runs env's scheduler passes on a thread, as the service does."""
    import contextlib
    import threading
    import time

    @contextlib.contextmanager
    def run():
        stop = threading.Event()

        def loop():
            while not stop.is_set():
                env.tick()
                time.sleep(0.005)

        thread = threading.Thread(target=loop, daemon=True)
        thread.start()
        try:
            yield env
        finally:
            stop.set()
            thread.join(timeout=5)
    return run()


@pytest.fixture(autouse=True)
def _no_real_service(monkeypatch):
    """No test reaches or starts a real workbench service: the command line's client factory
    refuses until a test points it elsewhere (cli_client), and QCW_ACTOR from the environment
    and QCW_NO_INPUT from the environment do not leak into a test."""
    monkeypatch.delenv("QCW_ACTOR", raising=False)
    monkeypatch.delenv("QCW_NO_INPUT", raising=False)
    try:
        from qchem_workbench.cli import common
        from qchem_workbench.cli.client import ServiceUnavailable
    except ImportError:  # the engine-test container has no command-line dependencies
        return

    def refuse(actor, autostart=True, demo=False):
        raise ServiceUnavailable("tests never reach a real workbench service")

    monkeypatch.setattr(common, "CLIENT_FACTORY", refuse)


@pytest.fixture
def cli_env(cli_client, completed_result, monkeypatch):
    """cli_client with a scheduler thread, and a FakeExecutor that finishes each job with the
    completed water result as soon as it starts."""
    from qchem_workbench.cli import job_cmds

    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    cli_client.executor.on_submit = lambda job_id: cli_client.executor.finish(job_id,
                                                                              completed_result)
    with ticking(cli_client):
        yield cli_client


# API fixtures for remote targets (Plan 3, Task 13) -------------------------------------------

IMAGE_ID = "sha256:" + "c" * 64


ENGINE_ENV = ["PATH=/opt/venv/bin:/usr/local/cuda/bin:/usr/bin:/bin",
              "NVIDIA_REQUIRE_CUDA=cuda>=12.6 brand=tesla,driver>=470,driver<471",
              "NVIDIA_VISIBLE_DEVICES=all", "NVIDIA_DRIVER_CAPABILITIES=compute,utility",
              "HOME=/home/qcw", "CUPY_CACHE_DIR=/cache/cupy"]
# ENGINE_ENV as the enroot image's /etc/environment (remote/images.py, image_environment).
ENROOT_ENVIRONMENT = ("PATH=/opt/venv/bin:/usr/local/cuda/bin:/usr/bin:/bin\n"
                      "CUPY_CACHE_DIR=/cache/cupy\nHOME=/tmp\n")


def local_docker(archive: bytes, saved: list | None = None, size: int | None = None,
                 save_waits=None, env: list | None = None, variant: str | None = None,
                 arch: str = "amd64", registry: dict | None = None):
    """A stand-in for the local docker CLI: `image inspect` gives IMAGE_ID for --format
    {{.Id}}, the image's size for --format {{.Size}} (len(archive) unless size is given),
    `env` (ENGINE_ENV by default) for --format {{json .Config.Env}} and `variant` (no value by
    default) for the variant label. `save -o FILE` and `export
    -o FILE CONTAINER` write `archive` to FILE, as docker save and docker export do; `create`
    prints a container ID and `rm` succeeds. `saved` collects the archive paths and `calls` on
    the returned function every command. `run.popen` stands in for subprocess.Popen, which runs
    docker save and docker export: with save_waits (a threading.Event) the command goes on
    until the event is set or the process is killed. The local image is for `arch`. `pull
    --platform P REF` (through popen) gets registry[REF], an (image ID, architecture, variant)
    triple, and fails for any other REF; `tag` gives an image a second name, and `image inspect`
    of a pulled or tagged name reports that image."""
    import json
    import subprocess

    from qchem_workbench.executors.arch import VARIANT_FORMAT

    class Popen:
        def __init__(self, args, **kwargs):
            run.calls.append(list(args))
            self.args = list(args)
            if args[1] == "pull":
                self.path, self.returncode, self.killed = None, None, False
                return
            assert args[1:3] in (["save", "-o"], ["export", "-o"])
            self.path, self.returncode, self.killed = Path(args[3]), None, False

        def communicate(self, timeout=None):
            if save_waits is not None and not save_waits.is_set() and not self.killed:
                if not save_waits.wait(timeout):
                    raise subprocess.TimeoutExpired("docker save", timeout)
            if self.killed:
                self.returncode = -9
                return "", "killed"
            if self.path is None:  # docker pull
                reference = self.args[-1]
                if reference not in (registry or {}):
                    self.returncode = 1
                    return "", "Error response from daemon: manifest unknown"
                images[reference] = registry[reference]
                self.returncode = 0
                return "", ""
            self.path.write_bytes(archive)
            if saved is not None:
                saved.append(self.path)
            self.returncode = 0
            return "", ""

        def kill(self):
            self.killed = True

    images: dict[str, tuple[str, str, str | None]] = {}

    def run(args, **kwargs):
        run.calls.append(list(args))
        if args[1:3] == ["image", "inspect"] and args[5] in images:
            image_id, image_arch, image_variant = images[args[5]]
            out = {"{{.Id}}": image_id, "{{.Architecture}}": image_arch,
                   "{{.Id}} {{.Architecture}}": f"{image_id} {image_arch}",
                   VARIANT_FORMAT: image_variant or "<no value>",
                   "{{json .Config.Env}}": json.dumps(ENGINE_ENV if env is None else env),
                   }.get(args[4], str(len(archive) if size is None else size))
            return subprocess.CompletedProcess(args, 0, stdout=out + "\n", stderr="")
        if args[1:3] == ["image", "inspect"]:
            out = {"{{.Id}}": IMAGE_ID, "{{.Architecture}}": arch,
                   "{{json .Config.Env}}": json.dumps(ENGINE_ENV if env is None else env),
                   VARIANT_FORMAT: variant or "<no value>",
                   }.get(args[4], str(len(archive) if size is None else size))
            return subprocess.CompletedProcess(args, 0, stdout=out + "\n", stderr="")
        if args[1] == "create":
            return subprocess.CompletedProcess(args, 0, stdout="f" * 64 + "\n", stderr="")
        if args[1] == "rm":
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        if args[1] == "tag":
            images[args[3]] = images.get(args[2], (IMAGE_ID, arch, variant))
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        assert args[1:3] == ["save", "-o"]
        Path(args[3]).write_bytes(archive)
        if saved is not None:
            saved.append(Path(args[3]))
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
    run.calls = []
    run.popen = Popen
    return run


@pytest.fixture
def api_remote(api_env, tmp_path):
    """api_env with remote services: a fake cluster, a hub on api_env's clock, an image
    provisioner with a stand-in local docker that checks a build every 10 ms, and the target
    events. env.published records every (kind, payload) the event bus publishes."""
    import time as _time

    from remote_fakes import FakeCluster

    from qchem_workbench.api.app import start_target_events
    from qchem_workbench.remote.hub import ConnectionHub
    from qchem_workbench.remote.images import ImageProvisioner
    from qchem_workbench.remote.services import RemoteServices

    fake = FakeCluster(tmp_path / "remote", api_env.clock)
    fake.start()
    h = ConnectionHub(api_env.ctx.home.root / "remote", clock=api_env.clock,
                      user_known_hosts=None, load_default_keys=False, tz=MST)
    docker = local_docker(b"docker archive")

    def wait(seconds):  # the next check of a build is due on the shared poll gate
        api_env.clock.advance(seconds=600)
        _time.sleep(0.01)
    images = ImageProvisioner(h, clock=api_env.clock, run=docker, popen=docker.popen,
                              check_seconds=0, wait=wait)
    api_env.ctx.remote = RemoteServices(hub=h, images=images)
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


@pytest.fixture
def api_setup(api_remote):
    """api_remote with cluster setups, whose test jobs a test checks itself."""
    from qchem_workbench.remote.cluster_setup import ClusterSetupService
    from qchem_workbench.remote.environment import EnvironmentService

    env, fake = api_remote
    remote = env.ctx.remote
    remote.environments = EnvironmentService(remote.hub, clock=env.clock)
    remote.setups = ClusterSetupService(remote.hub, remote.environments, clock=env.clock,
                                        watch=False)
    return env, fake


def setup_body(cluster, **fields):
    """The POST /api/v1/cluster-setups body for the fake cluster."""
    remote = slurm_target(cluster).remote
    return {"name": "hpc", "host": remote.host, "port": remote.port,
            "username": remote.username, "identity_file": remote.identity_file,
            "use_agent": remote.use_agent, "use_ssh_config": remote.use_ssh_config, **fields}


def open_setup(env, cluster):
    """Start a setup of the fake cluster in the window, sign in, and wait for its checks.
    Returns the browser client and the setup."""
    import time as _time

    from remote_fakes import DUO_PROMPT, PASSCODE, PASSWORD

    answers = {"Password: ": PASSWORD, DUO_PROMPT: PASSCODE}
    browser = env.browser()
    assert browser.post("/api/v1/cluster-setups", json=setup_body(cluster)).status_code == 201
    deadline = _time.monotonic() + 30
    while _time.monotonic() < deadline:
        for prompt in browser.get("/api/v1/auth/prompts").json():
            body = ({"accept_host_key": True} if prompt["kind"] == "host_key" else
                    {"responses": [answers[f["text"]] for f in prompt["fields"]]})
            browser.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/answer", json=body)
        setup = browser.get("/api/v1/cluster-setups/hpc").json()
        if setup["proposal"] is not None:
            return browser, setup
        _time.sleep(0.02)
    raise AssertionError("the checks did not end")


def hpc_body(cluster, **fields):
    """The POST /api/v1/targets body of a Slurm target on the fake cluster, with the stub
    engine unless fields say otherwise."""
    fields.setdefault("engine", "stub")
    return slurm_target(cluster, **fields).model_dump(mode="json")


def browser_login(browser, name, answers=None, timeout=20.0):
    """Answer every login prompt of target `name` through the browser-only routes, until the
    target is connected and probed, or the time runs out. Returns the kinds of prompt
    answered."""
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
        # The probe runs just after the login opens; wait for its findings too.
        if target["connection"]["summary"] == "connected" and target["connection"]["facts"]:
            return kinds
        _time.sleep(0.02)
    raise AssertionError(f"target {name} did not connect")


def build_uv_result(water, method="cam-b3lyp", solvent=None, lambdas=None, last_ev=11.2,
                    approximation="tddft", basis="def2-tzvp", spin="singlet", device="cpu"):
    """A completed water result with ten literal singlet states from 4.0 eV in steps of
    (last_ev - 4.0) / 9 eV, the given Λ values for the first states, and the UV-Vis step of
    `method` in `basis`, gas phase or in `solvent`."""
    from helpers import excited_state

    from qchem_workbench.core.result import Solvation

    step = (last_ev - 4.0) / 9
    states = [excited_state(i + 1, 4.0 + i * step, 0.1) for i in range(10)]
    for i, value in enumerate(lambdas or ()):
        states[i] = states[i].model_copy(update={"overlap_lambda": value})
    solvation = (Solvation(model="IEF-PCM", solvent=solvent, epsilon=24.852,
                           epsilon_optical=1.85259321, equilibrium="non-equilibrium")
                 if solvent else None)
    block = ExcitedStates(
        method=method, basis=basis, approximation=approximation, solvation=solvation,
        states=tuple(states), states_requested=10, states_computed=13,
        unconverged_extra_states=0, ground_state_energy_hartree=-76.4, device=device,
        molecule_hash=water.content_hash, device_reason="the CPU was requested", gpu=None,
        gpu_mode=None)
    uv = {"method": method, "basis": basis, "approximation": approximation, "spin": spin}
    if solvent:
        uv["solvent"] = solvent
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status="completed",
                  energy_hartree=-76.41888582246563, final_molecule=water, scf_converged=True,
                  optimisation_converged=True, excited_states=block,
                  provenance=make_provenance(water, task=Task.OPT, uv_vis=uv))


@pytest.fixture
def uv_result_cam(water):
    return build_uv_result(water)


@pytest.fixture
def uv_result_pcm(water):
    return build_uv_result(water, solvent="ethanol")


@pytest.fixture
def uv_result_b3lyp_low_lambda(water):
    return build_uv_result(water, method="b3lyp", lambdas=(0.8, 0.21))


@pytest.fixture
def uv_result_cam_low_lambda(water):
    return build_uv_result(water, lambdas=(0.8, 0.21))


@pytest.fixture
def api_env_with_uv_result(api_env, uv_result_cam):
    """api_env with one finished water job whose result holds ten UV-Vis singlet states from
    4.0 eV (uv_result_cam). Gives (env, job_id)."""
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, uv_result_cam)
    api_env.tick()
    return api_env, job_id
