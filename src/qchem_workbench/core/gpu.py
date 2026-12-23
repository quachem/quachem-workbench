"""The GPU probe's output and what it means for a job, shared by the runner and `qcw engine info`.

The probe itself (runner/gpuprobe.py) runs inside the engine container, because only the
container has CuPy and the CUDA libraries.
"""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from .calculation import ResolvedCalculation, Task
from .methods import METHODS, UV_VIS_METHODS, UvVisMethod, gpu_enabled_with
from .patches import has_libxc_host_memory_patch
from .periodic import PeriodicJob
from .result import EnginePatch, GpuInfo
from .script import ScriptJob

# Published GPU4PySCF wheels are built for compute capability 7.0 and later
# (pyscf/gpu4pyscf .github/workflows/pypi_wheel.yml, read 2026-11-23).
MIN_COMPUTE_CAPABILITY = (7, 0)

# The arm64 gpu image builds GPU4PySCF and Libxc for the GH200 only (sm_90 machine code and PTX,
# container/engine/Dockerfile), so its kernels run on compute capability 9.0 and later.
ARM64_MIN_COMPUTE_CAPABILITY = (9, 0)

# The start of the probe's reason when the engine image has no GPU4PySCF (the cpu image) or no
# kernels for the GPU; no_gpu_reason() passes such a reason through unchanged.
NO_GPU_SUPPORT = "this engine image has no GPU support"


@dataclass(frozen=True)
class GpuProbe:
    gpu: GpuInfo | None
    reason: str
    # The image's patch record, which the probe reads in the container for `qcw engine info`.
    patches: tuple[EnginePatch, ...] = ()
    # Why the record could not be read, when it is damaged; the GPU fields are still valid.
    patch_error: str | None = None


def parse_probe_output(stdout: str) -> GpuProbe:
    """Read the probe's last output line. It never raises: each problem gives gpu=None and a
    reason."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        return GpuProbe(None, "the GPU probe produced no output")
    try:
        data = json.loads(lines[-1])
    except json.JSONDecodeError:
        return GpuProbe(None, f"the GPU probe's last line was not valid JSON: {lines[-1][:200]}")
    if not isinstance(data, dict):
        return GpuProbe(None, "the GPU probe's output was not a JSON object")
    patch_error = data.pop("engine_patch_error", None)
    try:
        patches = tuple(EnginePatch(**p) for p in data.pop("engine_patches", []))
    except (TypeError, ValidationError):
        patches, patch_error = (), "the GPU probe returned engine patches it could not read"
    if not data.pop("available", False):
        return GpuProbe(None, str(data.get("reason", "the GPU probe reported no GPU")), patches,
                        patch_error)
    try:
        return GpuProbe(GpuInfo(**data), "a GPU was found", patches, patch_error)
    except ValidationError as exc:
        return GpuProbe(None, f"the GPU probe returned unexpected fields: {exc.error_count()} "
                              "validation errors")


def gpu_is_usable(gpu: GpuInfo | None) -> bool:
    if gpu is None:
        return False
    major, minor = (int(part) for part in gpu.compute_capability.split("."))
    return (major, minor) >= MIN_COMPUTE_CAPABILITY


def no_gpu_reason(gpu: GpuInfo | None, probe_reason: str | None) -> str:
    """Why no usable GPU is available, for a GPU that is missing or too old."""
    if gpu is None:
        if probe_reason and probe_reason.startswith(NO_GPU_SUPPORT):
            return probe_reason
        base = "no NVIDIA GPU was found"
        return f"{base} (probe: {probe_reason})" if probe_reason else base
    return (f"{gpu.name} has compute capability {gpu.compute_capability}; "
            "GPU4PySCF needs 7.0 or later")


def launch_mode(gpu: GpuInfo,
                patches: tuple[EnginePatch, ...]) -> Literal["normal", "synchronous"]:
    """Synchronous kernel launches where the GPU lacks concurrent managed access (spec section
    9, GPU capability finding), unless the image's record says its Libxc carries the
    host-memory patch, which keeps the host from reading managed memory (docs/decisions.md)."""
    if gpu.concurrent_managed_access or has_libxc_host_memory_patch(patches):
        return "normal"
    return "synchronous"


def cuda_version_text(version: int) -> str:
    """CUDA's integer version (1000 * major + 10 * minor) as text, for example 13030 -> 13.3."""
    return f"{version // 1000}.{version % 1000 // 10}"


def uv_vis_gpu_enabled(method: UvVisMethod, solvated: bool) -> bool:
    """True when the UV-Vis method's excitations are enabled on the GPU, with PCM when the step
    names a solvent."""
    return method.gpu_enabled and (method.pcm_gpu_enabled or not solvated)


def uv_vis_step_wants_gpu(calc: ResolvedCalculation) -> bool:
    """True when the calculation has a UV-Vis step that may run on the GPU: the GPU was
    requested (the probe explains a refusal), or the device is auto and the step's method is
    enabled on the GPU for its phase (runner/device.py, choose_step_device)."""
    if calc.uv_vis is None:
        return False
    device = calc.value("device")
    method = UV_VIS_METHODS[calc.uv_vis["method"].value]
    solvated = calc.uv_vis["solvent"].value is not None
    return device == "gpu" or (device == "auto" and uv_vis_gpu_enabled(method, solvated))


def nmr_step_wants_gpu(calc: ResolvedCalculation) -> bool:
    """True when the calculation has an NMR step that may run on the GPU: the GPU was requested
    (the probe explains a refusal), or the device is auto and the step's method has shielding
    code on the GPU and is enabled there (runner/device.py, nmr_rule)."""
    from .methods import NMR_METHODS

    if calc.nmr is None:
        return False
    device = calc.value("device")
    method = NMR_METHODS[calc.nmr["method"].value]
    return device == "gpu" or (device == "auto" and method.gpu_supported and method.gpu_enabled)


def calculation_wants_gpu(calc: ResolvedCalculation, patch_names=None) -> bool:
    """True when the runner probes or uses the GPU for this calculation (runner/run.py,
    _needs_probe): the GPU was requested (the probe explains a refusal), the device is auto and
    the method is enabled on the GPU, the method has no CPU gradients for the task (the probe
    explains the refusal), or the UV-Vis or NMR step may run on the GPU. patch_names: the engine
    patches the target's engine has (None: the engine image's, which has every patch), so an
    auto job whose method needs a missing patch on the GPU does not ask for one."""
    device, spec = calc.value("device"), METHODS[calc.value("method")]
    enabled = (spec.gpu_enabled if patch_names is None
               else gpu_enabled_with(spec, patch_names))
    return (device == "gpu" or (device == "auto" and enabled)
            or (calc.task != Task.SINGLE_POINT and not spec.cpu_gradients)
            or uv_vis_step_wants_gpu(calc) or nmr_step_wants_gpu(calc))


def periodic_wants_gpu(periodic: PeriodicJob) -> bool:
    """True when a periodic job may run on the GPU: the GPU was requested (the probe explains a
    refusal), or the device is auto and the method or the band-gap step's method is enabled on
    the GPU."""
    resolved = periodic.resolved
    device, step = resolved.value("device"), resolved.band_gap_method
    return device == "gpu" or (device == "auto" and (
        resolved.method.gpu_enabled or (step is not None and step.gpu_enabled)))


def job_wants_gpu(calculation: ResolvedCalculation | None, script: ScriptJob | None,
                  patch_names=None, periodic: PeriodicJob | None = None) -> bool:
    """True when the job uses the GPU: a script job that asked for the GPU, a periodic job by
    periodic_wants_gpu, or a calculation by calculation_wants_gpu."""
    if periodic is not None:
        return periodic_wants_gpu(periodic)
    if script is not None:
        return script.device == "gpu"
    return calculation is not None and calculation_wants_gpu(calculation, patch_names)
