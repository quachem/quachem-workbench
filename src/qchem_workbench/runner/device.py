import os
import subprocess
import sys
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from ..core.calculation import ResolvedCalculation, Task
from ..core.gpu import (  # noqa: F401  (MIN_COMPUTE_CAPABILITY and GpuProbe are re-exported)
    MIN_COMPUTE_CAPABILITY,
    GpuProbe,
    gpu_is_usable,
    launch_mode,
    no_gpu_reason,
    parse_probe_output,
    uv_vis_gpu_enabled,
)
from ..core.methods import (
    METHODS,
    NMR_METHODS,
    UV_VIS_METHODS,
    MethodSpec,
    NmrMethod,
    UvVisMethod,
    gpu_enabled_with,
    gpu_patch_missing,
)
from ..core.processes import hidden_window_options
from ..core.result import EnginePatch, GpuInfo
from .errors import DeviceUnavailable, GpuUnavailable

if TYPE_CHECKING:
    from ..core.gpu_memory import GpuMemoryRequest
    from .gpu_memory import GpuMemoryCap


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
    a GPU without concurrent managed access, and whether a method that needs a patch on the
    GPU (MethodSpec.gpu_patch) runs there."""
    usable = gpu_is_usable(gpu)
    enabled = gpu_enabled_with(method, {p.name for p in patches})
    why_not = (f"{method.display} is not enabled on the GPU: {method.gpu_source}"
               if not method.gpu_enabled else gpu_patch_missing(method))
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
        if not enabled:
            raise DeviceUnavailable(
                f"{method.display} is not enabled on the GPU for the pinned engine: "
                f"{method.gpu_source}" if not method.gpu_enabled else
                f"the GPU was requested, but {gpu_patch_missing(method)}",
                suggestions=(_USE_AUTO_OR_CPU,),
            )
        return _gpu(gpu, "the GPU was requested", patches)
    # An auto job for a method not enabled on the GPU runs on the CPU whatever the GPU is, so
    # the runner does not probe for it (run.py, _needs_probe) and the reason names the method.
    if not method.gpu_enabled and not cpu_cannot_run(method, task):
        return DeviceChoice("cpu", None, None, why_not)
    if not usable:
        if cpu_cannot_run(method, task):
            raise _needs_gpu_error(method, gpu, probe_reason)
        return DeviceChoice("cpu", None, None, no_gpu_reason(gpu, probe_reason))
    # A usable GPU, but the method needs an engine patch there that this engine lacks.
    if not enabled and not cpu_cannot_run(method, task):
        return DeviceChoice("cpu", None, None, why_not)
    return _gpu(gpu, "a usable GPU is present and the method is enabled on it", patches)


def choose_script_device(requested: Literal["cpu", "gpu"], gpu: GpuInfo | None, *,
                         probe_reason: str | None,
                         patches: tuple[EnginePatch, ...]) -> DeviceChoice:
    """A script job's device: the CPU when the script asked for it, and otherwise the GPU with
    the launch mode a calculation on that GPU would use. A GPU script is refused before it
    starts when no usable GPU is found."""
    if requested == "cpu":
        return DeviceChoice("cpu", None, None, "the script asked for the CPU")
    if not gpu_is_usable(gpu):
        raise DeviceUnavailable(
            f"The script asked for the GPU, but {no_gpu_reason(gpu, probe_reason)}, so the "
            "script did not start.",
            suggestions=('Set device = "cpu" in the [script] table, or run the job on a '
                         "target with an NVIDIA GPU of compute capability 7.0 or later.",),
        )
    return _gpu(gpu, "the script asked for the GPU", patches)


def _step_gpu_evidence(method: UvVisMethod, solvated: bool) -> str:
    """Why the step's method does not run on the GPU in this phase, with its evidence."""
    if not method.gpu_enabled:
        return (f"{method.display} excitations are not enabled on the GPU: "
                f"{method.gpu_source}")
    return (f"{method.display} excitations with PCM are not enabled on the GPU: "
            f"{method.pcm_gpu_source}")


def choose_step_device(requested: str, method: UvVisMethod, solvated: bool,
                       gpu: GpuInfo | None, *, probe_reason: str | None,
                       patches: tuple[EnginePatch, ...]) -> DeviceChoice:
    """The UV-Vis step's device, by the job's requested device: "cpu" runs on the CPU, "gpu"
    is refused unless the GPU is usable and the method is enabled on it (with PCM when
    solvated), and "auto" uses the GPU when both hold and otherwise the CPU, with a reason that
    names the method and its evidence. Every method runs its excitations on the CPU, so the
    step has no CPU refusal."""
    enabled = uv_vis_gpu_enabled(method, solvated)
    if requested == "cpu":
        return DeviceChoice("cpu", None, None, "the CPU was requested")
    usable = gpu_is_usable(gpu)
    if requested == "gpu":
        if not usable:
            raise DeviceUnavailable(
                f"the GPU was requested but {no_gpu_reason(gpu, probe_reason)}",
                suggestions=(_USE_AUTO_OR_CPU,),
            )
        if not enabled:
            raise DeviceUnavailable(
                f"the GPU was requested, but {_step_gpu_evidence(method, solvated)}",
                suggestions=(_USE_AUTO_OR_CPU,),
            )
        return _gpu(gpu, "the GPU was requested", patches)
    if not enabled:
        return DeviceChoice("cpu", None, None, _step_gpu_evidence(method, solvated))
    if not usable:
        return DeviceChoice("cpu", None, None, no_gpu_reason(gpu, probe_reason))
    return _gpu(gpu, "a usable GPU is present and the method is enabled on it", patches)


@dataclass(frozen=True)
class StepDeviceRule:
    """Whether a property step's method may run on the GPU, and the evidence either way."""

    display: str
    gpu_enabled: bool
    gpu_source: str


def nmr_rule(method: NmrMethod) -> StepDeviceRule:
    """The NMR step's rule: the GPU only for a method with shielding code there whose
    GPU-against-CPU engine test passed."""
    return StepDeviceRule(f"{method.display} shieldings",
                          method.gpu_supported and method.gpu_enabled, method.gpu_source)


def choose_rule_device(requested: str, rule: StepDeviceRule, gpu: GpuInfo | None, *,
                       probe_reason: str | None,
                       patches: tuple[EnginePatch, ...]) -> DeviceChoice:
    """A property step's device by its rule, as choose_step_device chooses the UV-Vis step's:
    "cpu" runs on the CPU, "gpu" is refused unless the GPU is usable and the rule allows it,
    and "auto" uses the GPU when both hold and otherwise the CPU with the rule's evidence."""
    if requested == "cpu":
        return DeviceChoice("cpu", None, None, "the CPU was requested")
    usable = gpu_is_usable(gpu)
    why_not = f"{rule.display} are not enabled on the GPU: {rule.gpu_source}"
    if requested == "gpu":
        if not usable:
            raise DeviceUnavailable(
                f"the GPU was requested but {no_gpu_reason(gpu, probe_reason)}",
                suggestions=(_USE_AUTO_OR_CPU,),
            )
        if not rule.gpu_enabled:
            raise DeviceUnavailable(f"the GPU was requested, but {why_not}",
                                    suggestions=(_USE_AUTO_OR_CPU,))
        return _gpu(gpu, "the GPU was requested", patches)
    if not rule.gpu_enabled:
        return DeviceChoice("cpu", None, None, why_not)
    if not usable:
        return DeviceChoice("cpu", None, None, no_gpu_reason(gpu, probe_reason))
    return _gpu(gpu, "a usable GPU is present and the method is enabled on it", patches)


@dataclass(frozen=True)
class JobDevices:
    """The devices of a job's ground-state task, of its UV-Vis step and of its NMR step (None
    without one)."""

    ground: DeviceChoice
    step: DeviceChoice | None
    nmr: DeviceChoice | None = None

    @property
    def first_gpu(self) -> DeviceChoice | None:
        """The first GPU choice in the order the job runs, whose launch mode the job applies."""
        return next((c for c in (self.ground, self.step, self.nmr)
                     if c is not None and c.device == "gpu"), None)


def choose_job_devices(requested: str, calc: ResolvedCalculation, gpu: GpuInfo | None, *,
                       probe_reason: str | None,
                       patches: tuple[EnginePatch, ...]) -> JobDevices:
    """Every choice of a job, before any part runs. CUDA reads the launch mode once, when CuPy
    creates its context, so the job applies one mode: when the GPU choices would need different
    modes, every GPU part uses synchronous launches and records it."""
    ground = choose_device(requested, METHODS[calc.value("method")], gpu, calc.task,
                           probe_reason=probe_reason, patches=patches)
    step = None if calc.uv_vis is None else choose_step_device(
        requested, UV_VIS_METHODS[calc.uv_vis["method"].value],
        calc.uv_vis["solvent"].value is not None, gpu, probe_reason=probe_reason,
        patches=patches,
    )
    nmr = None if calc.nmr is None else choose_rule_device(
        requested, nmr_rule(NMR_METHODS[calc.nmr["method"].value]), gpu,
        probe_reason=probe_reason, patches=patches,
    )
    parts = [c for c in (ground, step, nmr) if c is not None]
    if len({c.gpu_mode for c in parts if c.device == "gpu"}) > 1:
        ground, step, nmr = (
            replace(c, gpu_mode="synchronous") if c is not None and c.device == "gpu" else c
            for c in (ground, step, nmr))
    return JobDevices(ground, step, nmr)


# The executors set this to "1" in the engine container when they give the job a GPU
# (executors/local.py, remote/jobscript.py), so the runner can tell a CPU fallback on a target
# with a GPU from a job on a target without one.
GPU_ASSIGNED_VAR = "QCW_GPU_ASSIGNED"


def cpu_fallback_warning(requested: str, devices: JobDevices, *,
                         gpu_assigned: bool) -> str | None:
    """The warning for an auto job that its target gave a GPU but whose ground-state
    calculation or UV-Vis step ran on the CPU, with the runner's reason for each part; None
    otherwise. A job that asked for the CPU, or whose target gave it no GPU, runs on the CPU as
    expected and gets no warning."""
    if requested != "auto" or not gpu_assigned:
        return None
    sentences = [f"{what} ran on the CPU although the target gave the job a GPU, because "
                 f"{choice.reason}."
                 for what, choice in (("The calculation", devices.ground),
                                      ("The UV-Vis step", devices.step),
                                      ("The NMR step", devices.nmr))
                 if choice is not None and choice.device == "cpu"]
    return " ".join(sentences) or None


def apply_gpu_mode(choice: DeviceChoice | None) -> None:
    """Set the CUDA launch mode. It must run before CuPy creates a CUDA context. None (no GPU
    choice) leaves the mode unchanged."""
    if choice is None or choice.gpu_mode != "synchronous":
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


def start_gpu(request: "GpuMemoryRequest") -> "GpuMemoryCap":
    """Import GPU4PySCF and ask CUDA for the device's free memory, which creates the CUDA
    context, before the calculation starts, then hold the job to its share of the GPU's memory
    (runner/gpu_memory.py). GPU4PySCF calls cudaMemGetInfo when it is imported
    (gpu4pyscf/__config__.py), so a GPU that CUDA refuses at this point fails here. A CUDA error
    raises GpuUnavailable; any other error propagates unchanged. It must run after
    apply_gpu_mode, because CUDA reads CUDA_LAUNCH_BLOCKING when it creates the context."""
    from .gpu_memory import apply_gpu_memory

    try:
        import cupy
        import gpu4pyscf  # noqa: F401

        cupy.cuda.runtime.memGetInfo()
        return apply_gpu_memory(request)
    except Exception as exc:
        cuda = _cuda_error(exc)
        if cuda is None:
            raise
        raise GpuUnavailable(f"{type(cuda).__name__}: {cuda}") from exc
