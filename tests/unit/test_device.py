import json
import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.methods import METHODS, UV_VIS_METHODS
from qchem_workbench.core.result import GpuInfo
from qchem_workbench.runner.device import (
    DeviceChoice,
    apply_gpu_mode,
    choose_device,
    choose_job_devices,
    choose_step_device,
    gpu_is_usable,
    probe_gpu_detailed,
)
from qchem_workbench.runner.errors import DeviceUnavailable

SP, OPT = Task.SINGLE_POINT, Task.OPT_FREQ

RTX3070_WSL2 = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                       total_memory_bytes=8589410304, concurrent_managed_access=False,
                       driver_version=12080, runtime_version=12060)
A100_LINUX = RTX3070_WSL2.model_copy(update={"name": "NVIDIA A100", "compute_capability": "8.0",
                                             "concurrent_managed_access": True})
GTX1080 = RTX3070_WSL2.model_copy(update={"name": "NVIDIA GeForce GTX 1080",
                                          "compute_capability": "6.1"})


def test_auto_uses_the_gpu_for_a_gpu_enabled_method():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], A100_LINUX, OPT)
    assert choice.device == "gpu" and choice.gpu_mode == "normal"


def test_auto_uses_synchronous_launches_without_concurrent_managed_access():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], RTX3070_WSL2, OPT)
    assert choice.device == "gpu" and choice.gpu_mode == "synchronous"


def test_auto_uses_the_cpu_for_r2scan3c_and_says_why():
    choice = choose_device("auto", METHODS["r2scan-3c"], A100_LINUX, OPT)
    assert choice.device == "cpu" and choice.gpu_mode is None
    assert "not enabled on the GPU" in choice.reason


def test_auto_uses_the_cpu_when_no_gpu_is_present():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], None, OPT)
    assert choice.device == "cpu" and "no NVIDIA GPU" in choice.reason


def test_gpu_below_compute_capability_7_is_not_usable():
    assert gpu_is_usable(GTX1080) is False
    assert choose_device("auto", METHODS["hf"], GTX1080, OPT).device == "cpu"


def test_gpu_with_a_two_digit_compute_capability_is_usable():
    future_gpu = A100_LINUX.model_copy(update={"compute_capability": "12.0"})
    assert gpu_is_usable(future_gpu) is True


def test_explicit_gpu_request_for_r2scan3c_is_refused():
    with pytest.raises(DeviceUnavailable, match="r2SCAN-3c is not enabled on the GPU"):
        choose_device("gpu", METHODS["r2scan-3c"], A100_LINUX, SP)


def test_explicit_gpu_request_without_a_gpu_is_refused():
    with pytest.raises(DeviceUnavailable, match="GPU was requested but no NVIDIA GPU was found"):
        choose_device("gpu", METHODS["hf"], None, SP)


def test_explicit_cpu_request_is_honoured_even_with_a_gpu():
    assert choose_device("cpu", METHODS["hf"], A100_LINUX, OPT).device == "cpu"


def test_wb97x_v_optimisation_uses_the_gpu_when_one_is_usable():
    assert choose_device("auto", METHODS["wb97x-v"], A100_LINUX, OPT).device == "gpu"


def test_wb97x_v_optimisation_without_a_gpu_is_refused_and_suggests_wb97x_3c():
    with pytest.raises(DeviceUnavailable, match="needs an NVIDIA GPU.*ωB97X-3c"):
        choose_device("auto", METHODS["wb97x-v"], None, OPT)


def test_wb97x_v_optimisation_on_the_cpu_by_request_without_a_gpu_is_refused():
    with pytest.raises(DeviceUnavailable, match="needs an NVIDIA GPU"):
        choose_device("cpu", METHODS["wb97x-v"], None, OPT)


def test_wb97x_v_single_point_runs_on_the_cpu_without_a_gpu():
    assert choose_device("auto", METHODS["wb97x-v"], None, SP).device == "cpu"


def _choice(mode):
    return DeviceChoice("gpu", RTX3070_WSL2, mode, "test")


def test_synchronous_mode_sets_cuda_launch_blocking(monkeypatch):
    # setenv records the variable's original state, so monkeypatch restores it (or removes the
    # value apply_gpu_mode sets) after the test; delenv alone records nothing when it is unset.
    monkeypatch.setenv("CUDA_LAUNCH_BLOCKING", "0")
    monkeypatch.delenv("CUDA_LAUNCH_BLOCKING")
    monkeypatch.delitem(sys.modules, "cupy", raising=False)
    apply_gpu_mode(_choice("synchronous"))
    import os
    assert os.environ["CUDA_LAUNCH_BLOCKING"] == "1"


def test_normal_mode_leaves_cuda_launch_blocking_unset(monkeypatch):
    monkeypatch.delenv("CUDA_LAUNCH_BLOCKING", raising=False)
    apply_gpu_mode(_choice("normal"))
    import os
    assert "CUDA_LAUNCH_BLOCKING" not in os.environ


def test_synchronous_mode_after_cupy_import_raises(monkeypatch):
    monkeypatch.delenv("CUDA_LAUNCH_BLOCKING", raising=False)
    monkeypatch.setitem(sys.modules, "cupy", SimpleNamespace())
    with pytest.raises(RuntimeError, match="CuPy was imported"):
        apply_gpu_mode(_choice("synchronous"))


def test_synchronous_mode_is_idempotent_when_already_set(monkeypatch):
    monkeypatch.setenv("CUDA_LAUNCH_BLOCKING", "1")
    monkeypatch.setitem(sys.modules, "cupy", SimpleNamespace())
    apply_gpu_mode(_choice("synchronous"))


def _fake_run(stdout="", exc=None):
    def run(*args, **kwargs):
        if exc is not None:
            raise exc
        return SimpleNamespace(stdout=stdout, stderr="", returncode=0)
    return run


def _probe(monkeypatch, **kw):
    monkeypatch.setattr(subprocess, "run", _fake_run(**kw))
    return probe_gpu_detailed()


def test_probe_reports_a_timeout_as_no_gpu_with_reason(monkeypatch):
    result = _probe(monkeypatch, exc=subprocess.TimeoutExpired("probe", 180))
    assert result.gpu is None and "timed out" in result.reason


def test_probe_reports_empty_output_as_no_gpu_with_reason(monkeypatch):
    result = _probe(monkeypatch, stdout="\n")
    assert result.gpu is None and "no output" in result.reason


def test_probe_reports_non_object_json_as_no_gpu_with_reason(monkeypatch):
    result = _probe(monkeypatch, stdout="[1, 2]\n")
    assert result.gpu is None and "not a JSON object" in result.reason


def test_probe_passes_the_child_reason_through(monkeypatch):
    out = json.dumps({"available": False, "reason": "CUDARuntimeError: no driver"})
    result = _probe(monkeypatch, stdout=out + "\n")
    assert result.gpu is None and result.reason == "CUDARuntimeError: no driver"


def test_probe_parses_the_last_line_after_noise(monkeypatch):
    info = {"available": True, **RTX3070_WSL2.model_dump()}
    result = _probe(monkeypatch, stdout="warning: noise\n" + json.dumps(info) + "\n")
    assert result.gpu == RTX3070_WSL2


def test_probe_reports_missing_fields_as_no_gpu_with_reason(monkeypatch):
    result = _probe(monkeypatch, stdout=json.dumps({"available": True, "name": "x"}) + "\n")
    assert result.gpu is None and "unexpected fields" in result.reason


def test_gpu_is_usable_returns_false_for_no_gpu():
    assert gpu_is_usable(None) is False


def test_explicit_gpu_request_on_a_compute_capability_6_gpu_names_the_gpu():
    with pytest.raises(DeviceUnavailable, match=r"GeForce GTX 1080.*6\.1"):
        choose_device("gpu", METHODS["hf"], GTX1080, SP)


def test_auto_cpu_reason_for_gtx1080_names_compute_capability_6_1():
    choice = choose_device("auto", METHODS["hf"], GTX1080, SP)
    assert choice.device == "cpu" and "6.1" in choice.reason


def test_cpu_request_for_wb97x_v_optimisation_with_a_usable_gpu_says_to_use_the_gpu():
    message = r"cannot run on the CPU.*Set device = \"auto\" or \"gpu\" to use the GPU"
    with pytest.raises(DeviceUnavailable, match=message):
        choose_device("cpu", METHODS["wb97x-v"], A100_LINUX, OPT)


def test_probe_reason_appears_when_no_gpu_was_found():
    reason = "CUDARuntimeError: no driver"
    choice = choose_device("auto", METHODS["hf"], None, SP, probe_reason=reason)
    assert reason in choice.reason
    with pytest.raises(DeviceUnavailable, match="no driver"):
        choose_device("gpu", METHODS["hf"], None, SP, probe_reason=reason)


def test_cpu_refusal_of_wb97x_v_optimisation_with_a_usable_gpu_suggests_auto_or_gpu():
    with pytest.raises(DeviceUnavailable) as caught:
        choose_device("cpu", METHODS["wb97x-v"], A100_LINUX, OPT)
    assert caught.value.suggestions == (
        'Set device = "auto" or "gpu" to use the GPU that is present.',)


def test_refusal_of_wb97x_v_optimisation_without_a_gpu_suggests_a_single_point_or_wb97x_3c():
    with pytest.raises(DeviceUnavailable) as caught:
        choose_device("auto", METHODS["wb97x-v"], None, OPT)
    assert caught.value.suggestions == (
        'Run a single point (task = "single-point"), which runs on the CPU.',
        'Choose method = "wb97x-3c", which runs optimisations and frequencies on the CPU.',
        "Run on a target with an NVIDIA GPU of compute capability 7.0 or later.",
    )


def test_auto_refusal_of_wb97x_v_optimisation_includes_the_probe_reason():
    with pytest.raises(DeviceUnavailable, match=r"no NVIDIA GPU was found \(probe: "
                       r"CUDARuntimeError: no driver\)"):
        choose_device("auto", METHODS["wb97x-v"], None, OPT,
                      probe_reason="CUDARuntimeError: no driver")


def test_gpu_request_refusal_suggests_auto_or_cpu():
    with pytest.raises(DeviceUnavailable) as caught:
        choose_device("gpu", METHODS["r2scan-3c"], A100_LINUX, SP)
    assert caught.value.suggestions == ('Set device = "auto" or "cpu".',)


def test_auto_r2scan3c_runs_on_the_cpu_without_a_probe_and_names_the_method():
    choice = choose_device("auto", METHODS["r2scan-3c"], None, OPT)
    assert choice.device == "cpu"
    assert choice.reason.startswith("r2SCAN-3c is not enabled on the GPU")


def test_probe_reports_a_child_that_cannot_start_as_no_gpu_with_the_os_error(monkeypatch):
    result = _probe(monkeypatch, exc=FileNotFoundError(2, "No such file or directory"))
    assert result.gpu is None
    assert result.reason == ("the GPU probe could not start: FileNotFoundError: [Errno 2] "
                             "No such file or directory")


def test_probe_reports_a_last_line_that_is_not_json_as_no_gpu_with_that_line(monkeypatch):
    result = _probe(monkeypatch, stdout="Segmentation fault (core dumped)\n")
    assert result.gpu is None
    assert result.reason == ("the GPU probe's last line was not valid JSON: "
                             "Segmentation fault (core dumped)")


# The UV-Vis step's device -----------------------------------------------------------------------

@pytest.fixture
def usable_gpu():
    return A100_LINUX


def test_an_auto_uv_vis_step_runs_on_the_cpu_while_its_method_is_not_enabled_on_the_gpu(
    usable_gpu,
):
    m = replace(UV_VIS_METHODS["cam-b3lyp"], gpu_enabled=False)
    choice = choose_step_device("auto", m, False, usable_gpu, probe_reason=None, patches=())
    assert choice.device == "cpu" and "CAM-B3LYP" in choice.reason


def test_an_auto_pcm_step_runs_on_the_cpu_when_only_gas_phase_excitations_are_enabled_on_the_gpu(
    usable_gpu,
):
    m = replace(UV_VIS_METHODS["cam-b3lyp"], gpu_enabled=True, pcm_gpu_enabled=False)
    assert choose_step_device("auto", m, True, usable_gpu, probe_reason=None,
                              patches=()).device == "cpu"
    assert choose_step_device("auto", m, False, usable_gpu, probe_reason=None,
                              patches=()).device == "gpu"


def test_a_gpu_uv_vis_step_for_a_method_not_enabled_on_the_gpu_is_refused_with_the_evidence(
    usable_gpu,
):
    m = replace(UV_VIS_METHODS["pbe0"], gpu_enabled=False)
    with pytest.raises(DeviceUnavailable, match="PBE0"):
        choose_step_device("gpu", m, False, usable_gpu, probe_reason=None, patches=())


def test_an_auto_pcm_step_on_the_cpu_names_the_pcm_evidence(usable_gpu):
    m = replace(UV_VIS_METHODS["cam-b3lyp"], gpu_enabled=True, pcm_gpu_enabled=False,
                pcm_gpu_source="PCM source X")
    choice = choose_step_device("auto", m, True, usable_gpu, probe_reason=None, patches=())
    assert "CAM-B3LYP" in choice.reason and "PCM source X" in choice.reason


def test_an_auto_uv_vis_step_without_a_usable_gpu_runs_on_the_cpu_with_the_probe_reason():
    m = replace(UV_VIS_METHODS["cam-b3lyp"], gpu_enabled=True)
    choice = choose_step_device("auto", m, False, None, probe_reason="no driver", patches=())
    assert choice.device == "cpu" and "no driver" in choice.reason


def test_a_cpu_uv_vis_step_runs_on_the_cpu_even_with_an_enabled_method_and_a_gpu(usable_gpu):
    m = replace(UV_VIS_METHODS["cam-b3lyp"], gpu_enabled=True, pcm_gpu_enabled=True)
    assert choose_step_device("cpu", m, True, usable_gpu, probe_reason=None,
                              patches=()).device == "cpu"


def _uv_calc(device, method="hf", uv_method="cam-b3lyp"):
    basis = None if method.endswith("-3c") else "def2-svp"
    return resolve(CalculationRequest(task="single-point", method=method, basis=basis,
                                      device=device, uv_vis={"method": uv_method}))


def test_a_job_with_a_cpu_ground_state_and_a_gpu_step_launches_by_the_steps_mode(monkeypatch):
    monkeypatch.setitem(UV_VIS_METHODS, "pbe0",
                        replace(UV_VIS_METHODS["pbe0"], gpu_enabled=True))
    calc = _uv_calc("auto", method="r2scan-3c", uv_method="pbe0")
    devices = choose_job_devices("auto", calc, RTX3070_WSL2, probe_reason=None, patches=())
    assert (devices.ground.device, devices.step.device) == ("cpu", "gpu")
    assert devices.first_gpu is devices.step and devices.step.gpu_mode == "synchronous"


def test_a_job_whose_two_gpu_choices_would_launch_differently_launches_both_synchronously(
    monkeypatch,
):
    from qchem_workbench.runner import device

    normal = DeviceChoice("gpu", A100_LINUX, "normal", "the step")
    monkeypatch.setattr(device, "choose_step_device", lambda *a, **k: normal)
    devices = choose_job_devices("auto", _uv_calc("auto", method="b3lyp-d3bj"), RTX3070_WSL2,
                                 probe_reason=None, patches=())
    assert (devices.ground.device, devices.step.device) == ("gpu", "gpu")
    assert (devices.ground.gpu_mode, devices.step.gpu_mode) == ("synchronous", "synchronous")


def test_a_job_whose_ground_state_launches_normally_and_step_synchronously_runs_both_synchronously(
    monkeypatch,
):
    from qchem_workbench.runner import device

    synchronous = DeviceChoice("gpu", RTX3070_WSL2, "synchronous", "the step")
    monkeypatch.setattr(device, "choose_step_device", lambda *a, **k: synchronous)
    devices = choose_job_devices("auto", _uv_calc("auto", method="b3lyp-d3bj"), A100_LINUX,
                                 probe_reason=None, patches=())
    assert (devices.ground.device, devices.step.device) == ("gpu", "gpu")
    assert (devices.ground.gpu_mode, devices.step.gpu_mode) == ("synchronous", "synchronous")


def test_a_job_without_a_uv_vis_step_chooses_no_step_device():
    calc = resolve(CalculationRequest(task="single-point", method="hf", basis="def2-svp",
                                      device="cpu"))
    devices = choose_job_devices("cpu", calc, None, probe_reason=None, patches=())
    assert devices.step is None and devices.first_gpu is None


def test_a_gpu_job_whose_step_is_not_enabled_on_the_gpu_is_refused_before_anything_runs(
    monkeypatch,
):
    monkeypatch.setitem(UV_VIS_METHODS, "cam-b3lyp",
                        replace(UV_VIS_METHODS["cam-b3lyp"], gpu_enabled=False))
    with pytest.raises(DeviceUnavailable, match="CAM-B3LYP"):
        choose_job_devices("gpu", _uv_calc("gpu"), A100_LINUX, probe_reason=None, patches=())
