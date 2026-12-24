"""A Slurm target with runtime "cluster" on the fake cluster: the environment check, the setup,
the runner's copy and the job script that the executor sends (docs/decisions.md, "Cluster
software on Slurm")."""

import time

import pytest
from conftest import FIXED_TIME, JOB_A, JOB_B, login, slurm_target

from qchem_workbench import __version__
from qchem_workbench.core.bundle import EngineEnvironment, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.executors.base import Allocation, EngineUnavailable, TargetFailure
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.remote.environment import EnvironmentService

ENV = "/home/clg_test/quachem/env"
RUNNER = f"/home/clg_test/quachem/runner/{__version__}"


@pytest.fixture
def cluster_software(hub, cluster, tmp_path, remote_clock):
    """A connected Slurm target that runs the cluster's own software, with its environment
    checked; the executor's bundles live in tmp/bundles."""
    hub.set_config(slurm_target(cluster, remote_fields={"runtime": "cluster"}))
    login(hub, "hpc")
    service = EnvironmentService(hub, clock=remote_clock)
    bundles = tmp_path / "bundles"
    executor = SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id, clock=remote_clock)
    return executor, service, bundles


def _bundle(directory, job_id, environment):
    JobBundle(job_id=job_id, created_at=FIXED_TIME,
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf",
                                                     basis="def2-svp", device="cpu")),
              environment=environment, target="hpc").write(directory)
    return directory


def test_the_checked_environment_with_its_setup_is_the_reference_a_new_job_names(cluster_software):
    executor, service, _ = cluster_software
    service.check("hpc")
    assert executor.image_reference() == EngineEnvironment(modules=(), path=ENV, setup="cluster")


def test_an_environment_not_set_up_holds_new_jobs_with_the_setup_command(cluster_software,
                                                                       cluster):
    executor, service, _ = cluster_software
    cluster.environment_lines = ["module_system=lmod", "python_module=python/3.12.4",
                                 f"environment={ENV}"]
    service.check("hpc")
    with pytest.raises(EngineUnavailable, match="qcw targets setup-env hpc"):
        executor.image_reference()


def test_a_submitted_job_copies_the_runner_once_and_sends_a_script_without_a_container(
        cluster_software, cluster):
    executor, service, bundles = cluster_software
    service.check("hpc")
    where = executor.image_reference()
    for job_id in (JOB_A, JOB_B):
        executor.submit(_bundle(bundles / job_id, job_id, where), allocation=Allocation(cpus=8))
    assert cluster.shipped == [RUNNER]
    assert (cluster.path(RUNNER) / "qchem_workbench" / "runner" / "run.py").is_file()
    script = (cluster.job_folder(JOB_A) / "job.sh").read_text(encoding="utf-8")
    assert "apptainer" not in script and f"export PYTHONPATH={RUNNER}" in script
    assert (bundles / JOB_A / "job.sh").read_text(encoding="utf-8") == script


def test_a_job_whose_module_did_not_load_fails_with_the_sentence_the_script_wrote(
        cluster_software, cluster, remote_clock):
    executor, service, bundles = cluster_software
    service.check("hpc")
    submission = executor.submit(_bundle(bundles / JOB_A, JOB_A, executor.image_reference()),
                                 allocation=Allocation(cpus=8))
    state = cluster.job_folder(JOB_A) / "qcw-state"
    (state / "env_error").write_text("The cluster's PySCF could not be loaded: module "
                                     "python/3.12.4 could not be loaded.\n", encoding="utf-8")
    cluster.finish("4242", "FAILED", runner_rc=91, exit_code="91:0")
    remote_clock.advance(seconds=120)
    executor.status(submission)
    executor.stage_out(submission, bundles / JOB_A)
    assert executor.failure(submission) == TargetFailure(
        "environment_module_missing",
        "The cluster's PySCF could not be loaded: module python/3.12.4 could not be loaded.")


def test_the_setup_runs_the_proposed_commands_and_records_the_modules_it_chose(
        cluster_software, cluster):
    _, _, _ = cluster_software
    chosen = []
    service = EnvironmentService(cluster_software[0].hub,
                                 on_setup=lambda name, plan: chosen.append(plan.modules))
    cluster.environment_lines = ["module_system=lmod", "python_module=python/3.12.4",
                                 "stack_module=scipy-stack/2026a", "wheelhouse=avail_wheels",
                                 f"environment={ENV}"]
    service.check("hpc")
    service.start_setup("hpc")
    deadline = time.monotonic() + 20
    while service.run_state("hpc").state == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
    run = service.run_state("hpc")
    assert run.state == "succeeded", run.message
    assert chosen == [("python/3.12.4", "scipy-stack")]
    assert run.output[0] == "$ module load python/3.12.4 scipy-stack"
    assert len(cluster.setups) == 1
