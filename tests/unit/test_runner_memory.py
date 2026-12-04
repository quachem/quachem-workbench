"""PySCF's max_memory from the memory a job can use (runner/memory.py)."""

from qchem_workbench.core.result import EngineMemory
from qchem_workbench.runner.memory import (
    available_bytes,
    cgroup_limit_bytes,
    engine_memory,
    job_memory_limit,
)

GIB = 1024**3


def test_a_cgroup_limit_is_used_before_slurm_and_system_memory():
    assert job_memory_limit(16 * GIB, 32000, None, None, 64 * GIB) == (16384, "cgroup")


def test_slurm_memory_per_node_is_used_when_there_is_no_cgroup_limit():
    assert job_memory_limit(None, 16384, None, 8, 64 * GIB) == (16384, "slurm")


def test_slurm_memory_per_cpu_is_multiplied_by_the_cpus_on_the_node():
    assert job_memory_limit(None, None, 2000, 8, 64 * GIB) == (16000, "slurm")


def test_available_system_memory_is_used_when_nothing_else_is_set():
    assert job_memory_limit(None, None, None, None, 12 * GIB) == (12288, "system")


def test_no_memory_figure_gives_none():
    assert job_memory_limit(None, None, 2000, None, None) is None
    assert engine_memory(None) is None


def test_pyscf_plans_for_three_quarters_of_the_jobs_memory():
    assert engine_memory((16384, "cgroup")) == EngineMemory(max_memory_mb=12288,
                                                             limit_mb=16384, source="cgroup")


def test_the_500_mb_site_default_gives_375_mb_not_pyscfs_4000():
    assert engine_memory((500, "slurm")).max_memory_mb == 375


def test_a_cgroup_v2_limit_is_the_smallest_on_the_path_to_the_root(tmp_path):
    proc = tmp_path / "cgroup"
    proc.write_text("0::/system.slice/slurmstepd.scope/job_3659/step_0/user/task_0\n")
    root = tmp_path / "sys"
    job = root / "system.slice" / "slurmstepd.scope" / "job_3659"
    task = job / "step_0" / "user" / "task_0"
    task.mkdir(parents=True)
    (root / "cgroup.controllers").write_text("cpu memory\n")
    (task / "memory.max").write_text("max\n")
    (job / "memory.max").write_text("524288000\n")
    (job.parent / "memory.max").write_text("max\n")
    assert cgroup_limit_bytes(proc, root) == 524288000


def test_a_namespaced_cgroup_v2_reads_the_roots_memory_max(tmp_path):
    proc = tmp_path / "cgroup"
    proc.write_text("0::/\n")
    root = tmp_path / "sys"
    root.mkdir()
    (root / "cgroup.controllers").write_text("memory\n")
    (root / "memory.max").write_text("8589934592\n")
    assert cgroup_limit_bytes(proc, root) == 8 * GIB


def test_cgroup_v2_without_a_limit_gives_none(tmp_path):
    proc = tmp_path / "cgroup"
    proc.write_text("0::/\n")
    root = tmp_path / "sys"
    root.mkdir()
    (root / "cgroup.controllers").write_text("memory\n")
    (root / "memory.max").write_text("max\n")
    assert cgroup_limit_bytes(proc, root) is None


def test_a_cgroup_v1_limit_is_read_and_the_unlimited_value_ignored(tmp_path):
    proc = tmp_path / "cgroup"
    proc.write_text("5:cpuset:/slurm/uid_1000/job_42/step_0\n"
                    "4:memory:/slurm/uid_1000/job_42/step_0\n")
    root = tmp_path / "sys"
    step = root / "memory" / "slurm" / "uid_1000" / "job_42" / "step_0"
    step.mkdir(parents=True)
    (step / "memory.limit_in_bytes").write_text("9223372036854771712\n")
    (step.parent / "memory.limit_in_bytes").write_text("17179869184\n")
    assert cgroup_limit_bytes(proc, root) == 16 * GIB


def test_mem_available_is_read_from_meminfo_in_bytes(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       65536000 kB\nMemFree:         1000000 kB\n"
                       "MemAvailable:   12582912 kB\n")
    assert available_bytes(meminfo) == 12 * GIB
