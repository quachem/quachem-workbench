"""Each job runs on an engine image that has the add-on layers (QM/MM, Materials) it needs."""

import re
import subprocess

import pytest
from conftest import (
    IMAGE_ID,
    JOB_A,
    login,
    make_bundle,
    make_script_bundle,
    slurm_target,
    ssh_target,
)
from conftest import local_docker as _local_docker
from remote_fakes import PASSWORD

from qchem_workbench import DEFAULT_IMAGE, ENGINE_VERSION
from qchem_workbench.core.bundle import JobBundle
from qchem_workbench.core.calculation import Task
from qchem_workbench.executors import arch
from qchem_workbench.executors.arch import VARIANT_FORMAT, required_layers
from qchem_workbench.executors.base import Allocation, SubmissionFailed
from qchem_workbench.executors.local import LocalDockerExecutor
from qchem_workbench.executors.release_images import ReleaseRecordError
from qchem_workbench.executors.slurm import SlurmExecutor
from qchem_workbench.jobs.targets import SlurmConfig
from qchem_workbench.remote.images import ImageProvisioner, image_variant

DEFAULT_ID = "sha256:" + "a" * 64
FULL_ID = "sha256:" + "f" * 64
MANIFEST = "sha256:" + "1" * 64
REPOSITORY = "ghcr.io/quachem/engine"
FULL_TAG = f"qcw-engine:{ENGINE_VERSION}-cpu-full-amd64"
RECORD = {
    "schema": "qcw.engine-images.v1", "engine_version": ENGINE_VERSION,
    "repository": REPOSITORY,
    "images": [{"variant": "cpu-full", "arch": "amd64", "tag": f"{ENGINE_VERSION}-cpu-full",
                "gpu": False, "manifest_digest": MANIFEST, "image_id": FULL_ID,
                "index_digest": None}],
}


@pytest.fixture
def qmmm_job(monkeypatch):
    """Single-point jobs stand in for a job kind that needs the QM/MM layer."""
    monkeypatch.setitem(arch.JOB_LAYERS, Task.SINGLE_POINT.value, frozenset({"qmmm"}))


class Docker:
    """The local docker CLI: images maps a tag to (image ID, variant label, architecture), and
    a pull of a reference in `published` adds that image."""

    def __init__(self, images, published=None):
        self.images, self.published, self.calls = dict(images), published or {}, []

    def __call__(self, args):
        self.calls.append(args)
        out, code = "", 0
        if args[1:3] == ["image", "inspect"]:
            if args[-1] not in self.images:
                return subprocess.CompletedProcess(args, 1, "", "No such image")
            image_id, variant, platform = self.images[args[-1]]
            out = {"{{.Id}}": image_id, VARIANT_FORMAT: variant or "<no value>",
                   "{{.Id}} {{.Architecture}}": f"{image_id} {platform}"}[args[4]]
        elif args[1] == "version":
            out = "amd64"
        elif args[1] == "info":
            out = "8"
        elif args[1] == "pull":
            if args[-1] not in self.published:
                return subprocess.CompletedProcess(args, 1, "", "denied")
            self.images[args[-1]] = self.published[args[-1]]
        elif args[1] == "tag":
            self.images[args[3]] = self.images[args[2]]
        return subprocess.CompletedProcess(args, code, out + "\n", "")

    def job_runs(self):
        return [c for c in self.calls if c[1] == "run" and "-d" in c]


def _local(docker, record=lambda: RECORD):
    return LocalDockerExecutor(DEFAULT_IMAGE, gpus=False, cpus=2, run_as=None,
                               command_runner=docker, release_record=record)


def test_no_current_job_kind_needs_an_add_on_layer():
    assert {kind.value: required_layers(kind.value) for kind in Task} == {
        "single-point": frozenset(), "opt": frozenset(), "freq": frozenset(),
        "opt-freq": frozenset(), "ts": frozenset(), "scan": frozenset()}


def test_a_script_job_needs_no_add_on_layer_and_runs_on_the_plain_image(tmp_path):
    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu", "amd64")})
    bundle = make_script_bundle(tmp_path / JOB_A, target="local")
    _local(docker).submit(bundle)
    assert (arch.job_kind(JobBundle.read(bundle)), docker.job_runs()[0][-2:],
            any(VARIANT_FORMAT in c for c in docker.calls)) == ("script", [DEFAULT_ID, "/bundle"],
                                                                False)


def test_a_job_without_add_on_needs_runs_on_the_plain_image_without_a_variant_check(tmp_path):
    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu", "amd64")})
    _local(docker).submit(make_bundle(tmp_path / JOB_A, target="local"))
    assert docker.job_runs()[0][-2:] == [DEFAULT_ID, "/bundle"]
    assert not any(VARIANT_FORMAT in c for c in docker.calls)


def test_a_qmmm_job_on_a_cpu_image_downloads_the_cpu_full_image_and_runs_on_it(
        tmp_path, qmmm_job):
    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu", "amd64")},
                    {f"{REPOSITORY}@{MANIFEST}": (FULL_ID, "cpu-full", "amd64")})
    _local(docker).submit(make_bundle(tmp_path / JOB_A, target="local"))
    assert ["docker", "pull", "--platform", "linux/amd64", f"{REPOSITORY}@{MANIFEST}"] \
        in docker.calls
    assert ["docker", "tag", f"{REPOSITORY}@{MANIFEST}", FULL_TAG] in docker.calls
    run = docker.job_runs()[0]
    assert run[-2:] == [FULL_ID, "/bundle"] and f"QCW_IMAGE_REFERENCE={FULL_TAG}" in run


def test_a_qmmm_job_uses_the_full_image_downloaded_earlier_without_downloading_again(
        tmp_path, qmmm_job):
    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu", "amd64"),
                     FULL_TAG: (FULL_ID, "cpu-full", "amd64")})
    _local(docker).submit(make_bundle(tmp_path / JOB_A, target="local"))
    assert not [c for c in docker.calls if c[1] == "pull"]
    assert docker.job_runs()[0][-2:] == [FULL_ID, "/bundle"]


def test_a_qmmm_job_runs_on_the_default_image_when_it_has_the_add_ons(tmp_path, qmmm_job):
    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu-full", "amd64")})
    _local(docker).submit(make_bundle(tmp_path / JOB_A, target="local"))
    assert docker.job_runs()[0][-2:] == [DEFAULT_ID, "/bundle"]


def test_a_qmmm_job_fails_before_it_starts_when_the_full_image_cannot_be_downloaded(
        tmp_path, qmmm_job):
    def offline():
        raise ReleaseRecordError("The release record could not be downloaded from GitHub")

    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu", "amd64")})
    with pytest.raises(SubmissionFailed, match=re.escape(
            "This job needs the QM/MM layer, which this computer's engine image (cpu) does not "
            "have, and the cpu-full image could not be downloaded: The release record could "
            "not be downloaded from GitHub. Get it with: qcw engine build --variant cpu-full "
            f"--tag {FULL_TAG}")):
        _local(docker, offline).submit(make_bundle(tmp_path / JOB_A, target="local"))
    assert docker.job_runs() == []


def test_a_downloaded_full_image_whose_id_differs_from_the_record_is_not_used(
        tmp_path, qmmm_job):
    docker = Docker({DEFAULT_IMAGE: (DEFAULT_ID, "cpu", "amd64")},
                    {f"{REPOSITORY}@{MANIFEST}": ("sha256:" + "d" * 64, "cpu-full", "amd64")})
    with pytest.raises(SubmissionFailed, match="differs from the image the release records"):
        _local(docker).submit(make_bundle(tmp_path / JOB_A, target="local"))
    assert docker.job_runs() == [] and ["docker", "tag", f"{REPOSITORY}@{MANIFEST}",
                                        FULL_TAG] not in docker.calls


def _real_slurm(hub, cluster, tmp_path, **slurm):
    image = "/home/clg_test/qcw/images/engine.sif"
    cluster.path(image).parent.mkdir(parents=True)
    cluster.path(image).write_bytes(b"not really an image")
    hub.set_config(slurm_target(cluster, remote_fields={
        "image": image, "slurm": SlurmConfig(partition="compute", **slurm)}))
    login(hub, "hpc")
    bundles = tmp_path / "bundles"
    return SlurmExecutor("hpc", hub, lambda job_id: bundles / job_id), bundles


def test_a_qmmm_job_on_a_cluster_with_an_unrecorded_image_fails_before_sbatch(
        hub, cluster, tmp_path, qmmm_job):
    executor, bundles = _real_slurm(hub, cluster, tmp_path)
    make_bundle(bundles / JOB_A)
    with pytest.raises(SubmissionFailed, match=re.escape(
            "This job needs the QM/MM layer, which the target's engine image (cpu) does not "
            "have. Get it with: qcw targets image build hpc --variant cpu-full")):
        executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    assert not any(c.startswith("sbatch") for c in cluster.commands())


def test_an_unrecorded_image_on_a_gpu_cluster_counts_as_the_plain_gpu_image(
        hub, cluster, tmp_path, qmmm_job):
    executor, bundles = _real_slurm(hub, cluster, tmp_path, gpus_per_job=1)
    make_bundle(bundles / JOB_A)
    with pytest.raises(SubmissionFailed, match=re.escape(
            "(gpu) does not have. Get it with: qcw targets image build hpc --variant gpu-full")):
        executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))


def test_a_job_without_add_on_needs_is_submitted_to_a_cluster_with_any_image(
        hub, cluster, tmp_path):
    executor, bundles = _real_slurm(hub, cluster, tmp_path)
    make_bundle(bundles / JOB_A)
    executor.submit(bundles / JOB_A, allocation=Allocation(cpus=8))
    assert any(c.startswith("sbatch") for c in cluster.commands())


def test_the_provisioner_records_the_variant_of_the_image_it_puts_on_a_target(hub, workstation):
    hub.set_config(ssh_target(workstation))
    login(hub, "ws", {"Password: ": PASSWORD})
    docker = _local_docker(f"qcw-engine:0.1.0|{IMAGE_ID}|layers".encode(), variant="cpu-full")
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0)
    assert provisioner.start("ws", "qcw-engine:0.1.0", background=False).state == "ready"
    assert image_variant(hub, "ws", IMAGE_ID) == "cpu-full"
    assert image_variant(hub, "ws", "sha256:" + "e" * 64) is None
