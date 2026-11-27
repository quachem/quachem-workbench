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
