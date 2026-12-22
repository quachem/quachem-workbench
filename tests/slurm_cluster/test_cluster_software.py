"""A Slurm target that runs the cluster's own Python and PySCF (runtime "cluster") against the
containerised Slurm test cluster: the environment check, the setup of ~/quachem/env from PyPI
with the system's Python 3.12 (the test cluster has no module system and no wheel collection),
the runner's copy, and a water single point that runs end to end as an ordinary sbatch job with
no image (docs/decisions.md, "Cluster software on Slurm"); then the same with ~/quachem/env made
by the uv setup, which downloads uv and its Python from github.com and the engine image's locked
packages from PyPI. Skipped unless the cluster is up."""

import time
import uuid
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.core.validation_status import environment_note
from qchem_workbench.executors.base import ExecutionState
from qchem_workbench.remote.environment import EnvironmentService

from .conftest import TARGET, cluster_available, make_world

pytestmark = [
    pytest.mark.slurm_cluster,
    pytest.mark.skipif(not cluster_available(),
                       reason="no Slurm test cluster (scripts/slurm-test-cluster.sh up)"),
]

FINAL = {ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.CANCELLED,
         ExecutionState.GONE}
WATER = Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692",
                          name="water")
# RHF/STO-3G of this water from PySCF 2.14.0 at conv_tol 1e-10 (computed on 2026-12-12 in a
# plain python:3.12 container); the test cluster installs PyPI's current PySCF.
WATER_RHF_STO3G = -74.963023138
SETUP_SECONDS = 900  # pip downloads PySCF and its dependencies from PyPI


@pytest.fixture
def software_world(cluster_info, hub, relay, clock, remote_root, tmp_path):
    """A connected Slurm target with runtime cluster on the test cluster."""
    return make_world(cluster_info, hub, relay, clock, remote_root, tmp_path, engine="real",
                      runtime="cluster", time_limit="00:10:00")


def _ready(service: EnvironmentService) -> None:
    """Set up ~/quachem/env when the check finds it missing; the cluster's home folder keeps
    it for the other tests of the run."""
    service.check(TARGET)
    if service.status(TARGET).state == "ready":
        return
    service.start_setup(TARGET)
    deadline = time.monotonic() + SETUP_SECONDS
    while service.run_state(TARGET).state == "running":
        assert time.monotonic() < deadline, "the setup of ~/quachem/env did not finish"
        time.sleep(2)
    run = service.run_state(TARGET)
    assert run.state == "succeeded", "\n".join([run.message, *run.output[-40:]])


def test_the_test_clusters_setup_uses_its_python3_and_pypi(software_world):
    service = EnvironmentService(software_world.hub, clock=software_world.clock)
    facts = service.check(TARGET)
    assert facts.module_system is None and facts.system_python.startswith("3.12.")
    plan = service.plan(TARGET)
    assert plan.modules == () and plan.wheelhouse is False
    assert plan.commands[0] == f"python3 -m venv --clear {facts.home}/quachem/env"


def test_copying_the_runner_again_to_a_home_that_has_it_succeeds(software_world):
    # The test cluster's home has Ubuntu's default ~/.bash_logout, whose clear_console fails
    # without a terminal; a login shell that called exit returned 1 there.
    from qchem_workbench.remote.runner_files import RECORD_FILE, ensure_runner

    world = software_world
    home = EnvironmentService(world.hub, clock=world.clock).check(TARGET).home
    folder = ensure_runner(world.hub, TARGET, home)
    (world.hub.target_dir(TARGET) / RECORD_FILE).unlink()
    assert ensure_runner(world.hub, TARGET, home) == folder


def test_a_water_single_point_runs_end_to_end_on_the_clusters_own_software(software_world):
    world = software_world
    service = EnvironmentService(world.hub, clock=world.clock)
    _ready(service)
    assert service.status(TARGET).message.startswith("Ready: cluster software, PySCF ")
    where = world.executor.image_reference()
    job_id = str(uuid.uuid4())
    JobBundle(job_id=job_id, created_at=datetime.now(UTC), molecule=WATER,
              calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf",
                                                     basis="sto-3g", device="cpu")),
              environment=where, target=TARGET).write(world.bundles / job_id)
    submission = world.executor.submit(world.bundles / job_id)
    script = (world.bundles / job_id / "job.sh").read_text(encoding="utf-8")
    assert "apptainer" not in script and "python -m qchem_workbench.runner" in script
    assert world.poll_until(submission, FINAL, timeout=600) == ExecutionState.COMPLETED
    world.executor.stage_out(submission, world.bundles / job_id)
    result = read_result(world.bundles / job_id / OUTPUT_DIR / RESULT_FILE)
    assert result.status == "completed"
    assert result.energy_hartree == pytest.approx(WATER_RHF_STO3G, abs=1e-6)
    environment = result.provenance.environment
    assert result.provenance.image is None and environment.path == where.path
    assert environment.python_version.startswith("3.12.")
    assert environment_note(result.provenance) == (
        f"Results from the cluster's PySCF {environment.packages['pyscf']} are unvalidated. "
        "Please check your work.")


# The uv setup (remote.setup "uv"). It runs after the test above, because it makes
# ~/quachem/env again with uv's own Python and the engine image's locks.

@pytest.fixture
def uv_world(cluster_info, hub, relay, clock, remote_root, tmp_path):
    """A connected Slurm target with runtime cluster whose ~/quachem/env is made with uv."""
    return make_world(cluster_info, hub, relay, clock, remote_root, tmp_path, engine="real",
                      runtime="cluster", time_limit="00:10:00", setup="uv")


def test_the_uv_setup_makes_the_environment_from_the_engine_images_locks(uv_world):
    world = uv_world
    service = EnvironmentService(world.hub, clock=world.clock)
    facts = service.check(TARGET)
    assert (facts.machine, facts.downloader) == ("x86_64", "curl")
    assert (facts.reaches_github, facts.reaches_pypi) == (True, True)
    plan = service.plan(TARGET)
    assert plan.setup == "uv" and plan.problem is None
    _ready(service)
    current = service.status(TARGET)
    assert current.message.startswith("Ready: uv environment, Python 3.12.")
    assert current.facts.packages["pyscf"] == "2.15.1"
    assert current.limits == ()  # r2SCAN-3c, wB97X-3c and UV-Vis are allowed


def test_a_water_single_point_runs_end_to_end_in_the_uv_environment(uv_world):
    world = uv_world
    service = EnvironmentService(world.hub, clock=world.clock)
    _ready(service)
    where = world.executor.image_reference()
    assert where.setup == "uv"
    job_id = str(uuid.uuid4())
    JobBundle(job_id=job_id, created_at=datetime.now(UTC), molecule=WATER,
              calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf",
                                                     basis="sto-3g", device="cpu")),
              environment=where, target=TARGET).write(world.bundles / job_id)
    submission = world.executor.submit(world.bundles / job_id)
    script = (world.bundles / job_id / "job.sh").read_text(encoding="utf-8")
    assert "module load" not in script and "QCW_ENVIRONMENT_SETUP=uv" in script
    assert world.poll_until(submission, FINAL, timeout=600) == ExecutionState.COMPLETED
    world.executor.stage_out(submission, world.bundles / job_id)
    result = read_result(world.bundles / job_id / OUTPUT_DIR / RESULT_FILE)
    assert result.status == "completed"
    assert result.energy_hartree == pytest.approx(WATER_RHF_STO3G, abs=1e-6)
    environment = result.provenance.environment
    assert (environment.setup, environment.packages["pyscf"]) == ("uv", "2.15.1")
    assert environment_note(result.provenance) == (
        "Results from PySCF 2.15.1 installed with uv on the cluster are unvalidated. "
        "Please check your work.")
