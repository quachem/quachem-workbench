"""Each GPU job's share of its GPU's memory: the default, the target's setting, the variable
that carries it to the runner, and the free memory the runner reports to GPU4PySCF
(core/gpu_memory.py, runner/gpu_memory.py; docs/decisions.md, "GPU memory per job")."""

import subprocess

import pytest

from qchem_workbench.core.bundle import EngineImage
from qchem_workbench.core.gpu_memory import GpuMemoryRequest, job_share
from qchem_workbench.executors.base import Allocation
from qchem_workbench.executors.local import LocalDockerExecutor
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.remote.jobscript import RunSpec, slurm_script, workstation_script
from qchem_workbench.runner.gpu_memory import capped_mem_get_info

GIB = 2**30
MIB = 2**20
JOB = "0f8fad5b-d9cb-469f-a165-70867728950e"
ROOT = "/home/clg_test/qcw"
DIGEST = "sha256:" + "a" * 64
SIF = EngineImage(reference=f"{ROOT}/images/qcw-engine-aaaaaaaaaaaa.sif", digest=DIGEST)
SQSH = EngineImage(reference=f"{ROOT}/images/qcw-engine-aaaaaaaaaaaa.sqsh", digest=DIGEST)


def _spec(**fields) -> RunSpec:
    base = dict(job_id=JOB, root=ROOT, cpus=8, image=SIF, engine="real", runtime="apptainer",
                modules=(), gpu="all")
    return RunSpec(**{**base, **fields})


def _inspect_ok():
    """A docker command that reports DIGEST as the image's ID."""
    return lambda args: subprocess.CompletedProcess(args, 0, stdout=DIGEST + "\n", stderr="")

# The RTX 3070 8 GB card, in bytes as CUDA reports it.
RTX3070 = 8589410304


# The default share ------------------------------------------------------------------------

def test_a_local_8_gb_card_gives_one_job_6_gb_and_leaves_2_gb_for_the_desktop():
    share = job_share(8 * GIB, GpuMemoryRequest(desktop=True))
    assert share.budget_bytes == 6 * GIB
    assert share.pool_limit_bytes == 6 * GIB - 1024 * MIB
    assert share.source == "automatic"


def test_a_local_24_gb_card_leaves_a_quarter_for_the_desktop():
    assert job_share(24 * GIB, GpuMemoryRequest(desktop=True)).budget_bytes == 18 * GIB


def test_a_card_without_a_desktop_gives_one_job_90_percent_as_gpu4pyscf_does():
    assert job_share(80 * GIB, GpuMemoryRequest()).budget_bytes == 72 * GIB


def test_jobs_that_share_a_gpu_divide_the_default_among_them():
    share = job_share(80 * GIB, GpuMemoryRequest(jobs_per_gpu=4))
    assert share.budget_bytes == 18 * GIB
    assert share.pool_limit_bytes == 18 * GIB - 1024 * MIB


def test_two_jobs_on_a_local_8_gb_card_get_3_gb_each():
    assert job_share(8 * GIB, GpuMemoryRequest(jobs_per_gpu=2, desktop=True)).budget_bytes == (
        3 * GIB)


# The target's setting ---------------------------------------------------------------------

def test_a_target_setting_of_3_gb_gives_the_job_3_gb_whatever_the_card():
    share = job_share(80 * GIB, GpuMemoryRequest(limit_gb=3, desktop=True))
    assert (share.budget_bytes, share.source) == (3 * GIB, "target")


def test_a_target_setting_larger_than_the_card_gives_the_job_the_whole_card():
    assert job_share(RTX3070, GpuMemoryRequest(limit_gb=24)).budget_bytes == RTX3070


def test_a_share_smaller_than_the_memory_outside_the_pool_still_leaves_a_256_mb_pool():
    assert job_share(8 * GIB, GpuMemoryRequest(limit_gb=0.5)).pool_limit_bytes == 256 * MIB


def test_a_local_target_asks_for_room_for_the_desktop_and_a_remote_one_does_not():
    assert TargetConfig(name="local").gpu_memory_request() == GpuMemoryRequest(desktop=True)
    ssh = TargetConfig.model_validate({
        "name": "ws", "kind": "ssh",
        "remote": {"host": "ws.example.org", "username": "me", "remote_root": "/home/me/qcw",
                   "runtime": "docker"}})
    assert ssh.gpu_memory_request() == GpuMemoryRequest()


def test_a_target_with_a_gpu_memory_setting_asks_for_that_share():
    assert TargetConfig(name="local", gpu_memory_gb=3).gpu_memory_request() == (
        GpuMemoryRequest(limit_gb=3, desktop=True))


def test_two_jobs_that_share_the_local_gpu_each_get_half_of_what_one_would():
    alone = TargetConfig(name="local").gpu_memory_request()
    sharing = TargetConfig(name="local", jobs_per_gpu=2).gpu_memory_request()
    assert job_share(8 * GIB, alone).budget_bytes == 6 * GIB
    assert job_share(8 * GIB, sharing).budget_bytes == 3 * GIB


@pytest.mark.parametrize("gb", [0, 0.1, 2000])
def test_a_gpu_memory_setting_out_of_range_is_refused(gb):
    with pytest.raises(ValueError):
        TargetConfig(name="local", gpu_memory_gb=gb)


# The variable that carries the share ------------------------------------------------------

@pytest.mark.parametrize(("request_", "word"), [
    (GpuMemoryRequest(), "auto:1:none"),
    (GpuMemoryRequest(desktop=True), "auto:1:desktop"),
    (GpuMemoryRequest(limit_gb=3), "3:1:none"),
    (GpuMemoryRequest(limit_gb=2.5, jobs_per_gpu=2), "2.5:2:none"),
])
def test_a_share_is_written_as_one_plain_word_and_read_back_unchanged(request_, word):
    assert request_.encode() == word
    assert GpuMemoryRequest.decode(word) == request_


@pytest.mark.parametrize("word", ["", "3", "3:1", "3 GB:1:none", "auto:0:none", "-1:1:none",
                                  "auto:1:desktop;rm"])
def test_a_malformed_share_is_refused(word):
    with pytest.raises(ValueError):
        GpuMemoryRequest.decode(word)


def test_a_local_gpu_job_gets_its_share_in_qcw_gpu_memory():
    ex = LocalDockerExecutor("qcw-engine:0.1.0", gpus=True, cpus=8, run_as=None,
                             command_runner=_inspect_ok())
    cmd = ex.build_run_command(".", "qcw-job", gpus=True, job_id="job-1",
                               gpu_memory=GpuMemoryRequest(limit_gb=3, desktop=True))
    assert cmd[-8:] == ["-e", "QCW_GPU_ASSIGNED=1", "--gpus", "all",
                        "-e", "QCW_GPU_MEMORY=3:1:desktop", DIGEST, "/bundle"]


def test_a_local_cpu_job_gets_no_gpu_memory_share():
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as=None,
                             command_runner=_inspect_ok())
    cmd = ex.build_run_command(".", "n", gpus=False,
                               gpu_memory=GpuMemoryRequest(desktop=True))
    assert not any(part.startswith("QCW_GPU_MEMORY") for part in cmd)


def test_the_job_manager_gives_each_job_its_targets_gpu_memory_request(manager_env):
    manager = manager_env.manager(gpu_memory_gb=3)
    manager.submit(manager_env.request())
    manager_env.tick(manager)
    (_, allocation), = manager_env.executor.submitted
    assert isinstance(allocation, Allocation)
    assert allocation.gpu_memory == GpuMemoryRequest(limit_gb=3, desktop=True)


def test_an_apptainer_gpu_job_gets_its_share_in_qcw_gpu_memory():
    script = workstation_script(_spec(modules=(), gpu="all",
                                      gpu_memory=GpuMemoryRequest(limit_gb=3)), version="0.1.0")
    assert " --nv --env QCW_GPU_ASSIGNED=1 --env QCW_GPU_MEMORY=3:1:none " in script


def test_an_enroot_gpu_job_exports_its_share():
    from qchem_workbench.jobs.targets import SlurmConfig

    spec = _spec(runtime="enroot", image=SQSH, modules=(),
                 gpu_memory=GpuMemoryRequest(jobs_per_gpu=1))
    script = slurm_script(spec, SlurmConfig(gpus_per_job=1), begin_seconds=None, gpus=1,
                          version="0.1.0")
    assert "\nexport QCW_GPU_ASSIGNED=1\nexport QCW_GPU_MEMORY=auto:1:none\n" in script


def test_a_workstation_docker_gpu_job_gets_its_share_after_the_gpu_flag():
    image = EngineImage(reference="qcw-engine:0.1.0", digest=DIGEST)
    script = workstation_script(_spec(runtime="docker", image=image, modules=(), gpu="1",
                                      gpu_memory=GpuMemoryRequest(limit_gb=3)), version="0.1.0")
    assert (f"--gpus device=1 -e QCW_GPU_MEMORY=3:1:none {DIGEST} /bundle\n") in script


def test_a_remote_cpu_job_gets_no_gpu_memory_share():
    spec = RunSpec(job_id=JOB, root=ROOT, cpus=8, image=SQSH, engine="real",
                   runtime="apptainer", gpu=None, gpu_memory=GpuMemoryRequest())
    assert "QCW_GPU_MEMORY" not in workstation_script(spec, version="0.1.0")


# The free memory the runner reports ---------------------------------------------------------

class _Pool:
    def __init__(self, held: int):
        self.held = held

    def total_bytes(self) -> int:
        return self.held


def test_gpu4pyscf_sees_no_more_free_memory_than_the_pool_may_still_take():
    pool = _Pool(held=1 * GIB)
    info = capped_mem_get_info(lambda: (7 * GIB, 8 * GIB), pool, pool_limit=3 * GIB)
    assert info() == (2 * GIB, 3 * GIB)


def test_gpu4pyscf_sees_the_cards_free_memory_when_that_is_less_than_the_pools_room():
    pool = _Pool(held=0)
    info = capped_mem_get_info(lambda: (1 * GIB, 8 * GIB), pool, pool_limit=3 * GIB)
    assert info() == (1 * GIB, 3 * GIB)


def test_a_pool_at_its_limit_leaves_no_free_memory_and_each_call_reports_the_pools_size():
    pool, seen = _Pool(held=3 * GIB), []
    info = capped_mem_get_info(lambda: (5 * GIB, 8 * GIB), pool, pool_limit=3 * GIB,
                               seen=seen.append)
    assert info()[0] == 0
    assert seen == [3 * GIB]
