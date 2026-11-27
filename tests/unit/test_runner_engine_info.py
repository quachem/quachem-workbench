import json
import runpy

from qchem_workbench.core.gpu import GpuProbe
from qchem_workbench.core.result import EnginePatch, GpuInfo
from qchem_workbench.runner import engine_info

A100 = GpuInfo(name="NVIDIA A100-SXM4-40GB", compute_capability="8.0",
               total_memory_bytes=42505273344, concurrent_managed_access=True,
               driver_version=12080, runtime_version=12060)
PATCH = EnginePatch(name="libxc-host-memory", sha256="a" * 64, source_commit="b" * 40,
                    libxc_commit="c" * 40)


def test_engine_info_reports_a_usable_gpu_with_its_launch_mode(monkeypatch):
    monkeypatch.setattr(engine_info, "probe_gpu_detailed", lambda: GpuProbe(A100, ""))
    assert engine_info.engine_info() == {
        "schema": "qcw.engine-runner-info.v1",
        "gpu": {
            "found": True, "name": "NVIDIA A100-SXM4-40GB", "compute_capability": "8.0",
            "total_memory_bytes": 42505273344, "driver_version": 12080,
            "runtime_version": 12060, "concurrent_managed_access": True, "usable": True,
            "reason": None, "launch_mode": "normal", "engine_patches": [],
            "engine_patch_error": None}}


def test_engine_info_without_a_gpu_says_why_and_names_no_launch_mode():
    assert engine_info.engine_info(GpuProbe(None, "ModuleNotFoundError: no cupy"))["gpu"] == {
        "found": False, "name": None, "compute_capability": None, "total_memory_bytes": None,
        "driver_version": None, "runtime_version": None, "concurrent_managed_access": None,
        "usable": False,
        "reason": "no NVIDIA GPU was found (probe: ModuleNotFoundError: no cupy)",
        "launch_mode": None, "engine_patches": [], "engine_patch_error": None}


def test_engine_info_gives_the_libxc_patch_record_and_normal_launches_without_managed_access():
    gpu = A100.model_copy(update={"concurrent_managed_access": False})
    info = engine_info.engine_info(GpuProbe(gpu, "", (PATCH,)))["gpu"]
    assert info["launch_mode"] == "normal"
    assert info["engine_patches"] == [{
        "name": "libxc-host-memory", "sha256": "a" * 64, "source_commit": "b" * 40,
        "libxc_commit": "c" * 40}]


def test_the_runner_engine_info_argument_prints_one_json_document(monkeypatch, capsys):
    monkeypatch.setattr(engine_info, "probe_gpu_detailed",
                        lambda: GpuProbe(None, "no CUDA devices"))
    monkeypatch.setattr("sys.argv", ["runner", "engine-info"])
    try:
        runpy.run_module("qchem_workbench.runner", run_name="__main__")
    except SystemExit as exit_:
        assert exit_.code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["gpu"]["reason"] == "no NVIDIA GPU was found (probe: no CUDA devices)"
