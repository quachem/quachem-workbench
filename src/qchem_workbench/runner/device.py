import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Literal

from ..core.calculation import Task
from ..core.gpu import (  # noqa: F401  (MIN_COMPUTE_CAPABILITY and GpuProbe are re-exported)
    MIN_COMPUTE_CAPABILITY,
    GpuProbe,
    gpu_is_usable,
    launch_mode,
    no_gpu_reason,
    parse_probe_output,
)
from ..core.methods import MethodSpec
from ..core.processes import hidden_window_options
from ..core.result import EnginePatch, GpuInfo
from .errors import DeviceUnavailable, GpuUnavailable


@dataclass(frozen=True)
class DeviceChoice:
    device: Literal["cpu", "gpu"]
    gpu: GpuInfo | None
    gpu_mode: Literal["normal", "synchronous"] | None
    reason: str


def probe_gpu_detailed() -> GpuProbe:
    """Run the probe child process. It never raises: each failure gives gpu=None and a reason."""
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "qchem_workbench.runner.gpuprobe"],
            capture_output=True, text=True, timeout=180, check=False, **hidden_window_options(),
        )
    except subprocess.TimeoutExpired:
        return GpuProbe(None, "the GPU probe timed out after 180 seconds")
    except OSError as exc:
        return GpuProbe(None, f"the GPU probe could not start: {type(exc).__name__}: {exc}")
    return parse_probe_output(proc.stdout)


def probe_gpu() -> GpuInfo | None:
    return probe_gpu_detailed().gpu


def _gpu(gpu: GpuInfo, reason: str, patches: tuple[EnginePatch, ...]) -> DeviceChoice:
    return DeviceChoice("gpu", gpu, launch_mode(gpu, patches), reason)


def cpu_cannot_run(method: MethodSpec, task: Task) -> bool:
    """True when the method has no CPU gradients and the task needs them."""
    return task != Task.SINGLE_POINT and not method.cpu_gradients


_USE_AUTO_OR_CPU = 'Set device = "auto" or "cpu".'


def _needs_gpu_error(method: MethodSpec, gpu: GpuInfo | None,
                     probe_reason: str | None) -> DeviceUnavailable:
    return DeviceUnavailable(
        f"{method.display} optimisations and frequencies run only on a GPU, and "
        f"{no_gpu_reason(gpu, probe_reason)}. This calculation needs an NVIDIA GPU (compute "
        f"capability 7.0 or later): {method.cpu_gradients_source}. Run a single point "
        "instead, or choose ωB97X-3c, which runs on the CPU.",
        suggestions=(
            "Run a single point (task = \"single-point\"), which runs on the CPU.",
            "Choose method = \"wb97x-3c\", which runs optimisations and frequencies on the CPU.",
            "Run on a target with an NVIDIA GPU of compute capability 7.0 or later.",
        ),
    )


def _cpu_request_error(method: MethodSpec, gpu: GpuInfo | None, usable: bool,
                       probe_reason: str | None) -> DeviceUnavailable:
    if not usable:
        return _needs_gpu_error(method, gpu, probe_reason)
    return DeviceUnavailable(
        f"{method.display} optimisations and frequencies cannot run on the CPU: "
        f"{method.cpu_gradients_source}. Set device = \"auto\" or \"gpu\" to use the GPU "
        "that is present.",
        suggestions=('Set device = "auto" or "gpu" to use the GPU that is present.',),
    )


def choose_device(requested: str, method: MethodSpec, gpu: GpuInfo | None,
                  task: Task, *, probe_reason: str | None = None,
                  patches: tuple[EnginePatch, ...] = ()) -> DeviceChoice:
    """patches: the image's patch record (runner/patches.py), which decides the launch mode on
    a GPU without concurrent managed access."""
    usable = gpu_is_usable(gpu)
    if requested == "cpu":
        if cpu_cannot_run(method, task):
            raise _cpu_request_error(method, gpu, usable, probe_reason)
        return DeviceChoice("cpu", None, None, "the CPU was requested")
    if requested == "gpu":
        if not usable:
            raise DeviceUnavailable(
                f"the GPU was requested but {no_gpu_reason(gpu, probe_reason)}",
                suggestions=(_USE_AUTO_OR_CPU,),
            )
        if not method.gpu_enabled:
            raise DeviceUnavailable(
                f"{method.display} is not enabled on the GPU for the pinned engine: "
                f"{method.gpu_source}",
                suggestions=(_USE_AUTO_OR_CPU,),
            )
        return _gpu(gpu, "the GPU was requested", patches)
    # An auto job for a method not enabled on the GPU runs on the CPU whatever the GPU is, so
    # the runner does not probe for it (run.py, _needs_probe) and the reason names the method.
    if not method.gpu_enabled and not cpu_cannot_run(method, task):
        return DeviceChoice(
            "cpu", None, None, f"{method.display} is not enabled on the GPU: {method.gpu_source}"
        )
    if not usable:
        if cpu_cannot_run(method, task):
            raise _needs_gpu_error(method, gpu, probe_reason)
        return DeviceChoice("cpu", None, None, no_gpu_reason(gpu, probe_reason))
    return _gpu(gpu, "a usable GPU is present and the method is enabled on it", patches)


def apply_gpu_mode(choice: DeviceChoice) -> None:
    """Set the CUDA launch mode. It must run before CuPy creates a CUDA context."""
    if choice.gpu_mode != "synchronous":
        return
    if os.environ.get("CUDA_LAUNCH_BLOCKING") == "1":
        return
    if "cupy" in sys.modules:
        raise RuntimeError("CuPy was imported before the GPU launch mode was chosen")
    os.environ["CUDA_LAUNCH_BLOCKING"] = "1"


# CuPy's error classes for a failed CUDA runtime or driver call (cupy_backends.cuda.api), matched
# by name so that the CPU path never imports CuPy.
CUDA_ERRORS = ("CUDARuntimeError", "CUDADriverError")


def _cuda_error(exc: BaseException) -> BaseException | None:
    """The CUDA error that caused exc, directly or through its chain of causes, or None."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if type(exc).__name__ in CUDA_ERRORS:
            return exc
        exc = exc.__cause__ or exc.__context__
    return None


def start_gpu() -> None:
    """Import GPU4PySCF and ask CUDA for the device's free memory, which creates the CUDA
    context, before the calculation starts. GPU4PySCF calls cudaMemGetInfo when it is imported
    (gpu4pyscf/__config__.py), so a GPU that CUDA refuses at this point fails here. A CUDA error
    raises GpuUnavailable; any other error propagates unchanged. It must run after
    apply_gpu_mode, because CUDA reads CUDA_LAUNCH_BLOCKING when it creates the context."""
    try:
        import cupy
        import gpu4pyscf  # noqa: F401

        cupy.cuda.runtime.memGetInfo()
    except Exception as exc:
        cuda = _cuda_error(exc)
        if cuda is None:
            raise
        raise GpuUnavailable(f"{type(cuda).__name__}: {cuda}") from exc
