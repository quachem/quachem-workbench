import json
import sys

import pytest

from qchem_workbench.core.gpu import no_gpu_reason

NO_GPU4PYSCF = "this engine image has no GPU support; GPU jobs need the gpu image"


@pytest.mark.parametrize(("machine", "reason"), [
    ("x86_64", NO_GPU4PYSCF),
    ("aarch64", NO_GPU4PYSCF),
])
def test_the_probe_reports_no_gpu_and_names_the_gpu_image_when_gpu4pyscf_is_missing(
        monkeypatch, capsys, machine, reason):
    from qchem_workbench.runner import gpuprobe

    monkeypatch.setitem(sys.modules, "gpu4pyscf", None)
    monkeypatch.setattr(gpuprobe.platform, "machine", lambda: machine)
    gpuprobe.main()
    assert json.loads(capsys.readouterr().out) == {"available": False, "reason": reason}


def _fake_cupy(major: int, minor: int):
    """A CuPy module whose one device has this compute capability."""
    from types import SimpleNamespace

    runtime = SimpleNamespace(
        getDeviceCount=lambda: 1,
        getDeviceProperties=lambda index: {
            "name": b"NVIDIA GH200 480GB" if major == 9 else b"Orin", "major": major,
            "minor": minor, "totalGlobalMem": 96 * 2**30, "concurrentManagedAccess": 1},
        driverGetVersion=lambda: 12060, runtimeGetVersion=lambda: 12060)
    return SimpleNamespace(cuda=SimpleNamespace(runtime=runtime))


@pytest.mark.parametrize(("machine", "major", "minor", "available"), [
    ("aarch64", 9, 0, True),
    ("aarch64", 8, 7, False),
    ("x86_64", 8, 6, True),
])
def test_the_arm64_probe_reports_a_gpu_below_compute_capability_9_as_unsupported_by_the_image(
        monkeypatch, capsys, machine, major, minor, available):
    from qchem_workbench.runner import gpuprobe

    monkeypatch.setitem(sys.modules, "cupy", _fake_cupy(major, minor))
    monkeypatch.setattr(gpuprobe.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(gpuprobe.platform, "machine", lambda: machine)
    monkeypatch.setattr(gpuprobe, "_patches", lambda: {"engine_patches": []})
    gpuprobe.main()
    found = json.loads(capsys.readouterr().out)
    assert found["available"] is available
    if not available:
        assert found["reason"] == (
            "this engine image has no GPU support for Orin (compute capability 8.7): the arm64 "
            "gpu image is built for the GH200, compute capability 9.0")
        assert no_gpu_reason(None, found["reason"]) == found["reason"]
    else:
        assert found["compute_capability"] == f"{major}.{minor}"


def test_the_reason_for_an_image_without_gpu4pyscf_is_passed_through_unchanged():
    assert no_gpu_reason(None, NO_GPU4PYSCF) == NO_GPU4PYSCF


def test_a_probe_failure_is_reported_as_no_nvidia_gpu_with_the_probe_reason():
    assert no_gpu_reason(None, "no CUDA devices") == (
        "no NVIDIA GPU was found (probe: no CUDA devices)")
