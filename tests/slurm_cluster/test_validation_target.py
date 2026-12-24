"""The validation suite with run --target: its jobs go through a workbench service of their own
to a Slurm target configured in the service's data folder, and their results are copied back
into the runs folder. The target runs the stand-in engine on the containerised test cluster.
Skipped unless the cluster is up (tests/slurm_cluster/conftest.py). Each test waits for at
least one two-minute poll of the cluster, as a real run does.
"""

import os
import subprocess
import sys
import uuid

import asyncssh
import pytest

from qchem_workbench.executors.stub import StubExecutor
from qchem_workbench.jobs.targets import (
    DEFAULT_TARGETS,
    RemoteConfig,
    SlurmConfig,
    TargetConfig,
    save_targets,
)
from qchem_workbench.remote.hostkeys import HostKeys
from qchem_workbench.validation.jobs import JobSpec, QcwRunner
from qchem_workbench.validation.parallel import run_in_waves
from qchem_workbench.validation.service import ServiceSession

from .conftest import cluster_available, remote_shell

pytestmark = [
    pytest.mark.slurm_cluster,
    pytest.mark.skipif(not cluster_available(),
                       reason="no Slurm test cluster (scripts/slurm-test-cluster.sh up)"),
]

TARGET = "validation-cluster"


def _qcw(home, *args):
    env = {**os.environ, "QCW_HOME": str(home), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-m", "qchem_workbench.cli.main", *args],
                          capture_output=True, text=True, encoding="utf-8", env=env,
                          timeout=180)


@pytest.fixture
def service_home(tmp_path, cluster_info):
    """A service data folder with the cluster as a target that needs no approval, its host key
    trusted, and the login opened; the service is stopped afterwards."""
    home = tmp_path / "home"
    home.mkdir()
    root = f"{cluster_info.remote_root}/validation-{uuid.uuid4().hex[:8]}"
    remote = RemoteConfig(
        host=cluster_info.host, port=cluster_info.port, username=cluster_info.username,
        identity_file=str(cluster_info.key_file), use_agent=False, use_ssh_config=False,
        remote_root=root,
        slurm=SlurmConfig(partition=cluster_info.partition, time_limit="00:05:00",
                          mem_per_job="500M"))
    save_targets(home / "targets.json", {
        **DEFAULT_TARGETS,
        TARGET: TargetConfig(name=TARGET, kind="slurm", engine="stub", cpus_per_job=1,
                             max_concurrent=2, remote=remote)})
    HostKeys(home / "remote" / "known_hosts").trust(
        cluster_info.host, cluster_info.port, asyncssh.import_public_key(cluster_info.host_key))
    started = _qcw(home, "service", "start", "--json")
    assert started.returncode == 0, started.stdout + started.stderr
    try:
        connected = _qcw(home, "targets", "connect", TARGET, "--wait", "60", "--json")
        assert connected.returncode == 0, connected.stdout + connected.stderr
        yield home
    finally:
        _qcw(home, "service", "stop")
        remote_shell(cluster_info, f"rm -rf {root}", check=False)


def _spec(label, device):
    return JobSpec.make("uv-vis-a0", label, "O", task="single-point", method="hf",
                        device=device)


def test_validation_jobs_sent_with_target_run_on_the_cluster_and_their_results_come_back(
        tmp_path, service_home):
    digest = StubExecutor().image_reference().digest
    specs = [_spec("water hf cpu 1", "cpu"), _spec("water hf cpu 2", "cpu"),
             _spec("water hf gpu", "gpu")]
    with ServiceSession(service_home, "qcw-engine:test", parallel=3, target=TARGET,
                        log=lambda m: None) as session:
        runner = QcwRunner(tmp_path / "runs", "qcw-engine:test", digest, env=session.env,
                           target=TARGET, devices=frozenset({"cpu"}), log=lambda m: None)
        outcomes = run_in_waves(lambda r: {s.label: r.run(s) for s in specs}, runner,
                                parallel=3, log=lambda m: None)
    cpu = [outcomes["water hf cpu 1"], outcomes["water hf cpu 2"]]
    assert [o.status for o in cpu] == ["completed", "completed"]
    assert all(o.result.provenance.target == TARGET for o in cpu)
    assert all(o.directory.is_relative_to((tmp_path / "runs").resolve()) for o in cpu)
    assert outcomes["water hf gpu"].failure["reason"] == "not-run"
    assert runner.jobs_run == 2 and runner.not_run == {"uv-vis-a0 water hf gpu"}
