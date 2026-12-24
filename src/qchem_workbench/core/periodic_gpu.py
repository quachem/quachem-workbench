"""When a periodic calculation may run on the GPU.

A method is enabled on the GPU by its gpu_enabled flag, whose gpu_evidence names the
GPU-against-CPU cases that passed (core/periodic.py). Some crystals and settings of an enabled
method have no such case, and they run on the CPU until one passes
(docs/evidence/2026-12-23-periodic-gpu)."""

from .elements import METALS
from .gth import BASIS_DISPLAY
from .periodic import PeriodicJob, PeriodicMethod

# The GPU4PySCF release the cases ran with.
GPU4PYSCF_FLOOR = "1.9.2"
# The cases hold H, B, C, N, O, Al and Si, and the tightest function in them is oxygen's in the
# default basis set. The pseudopotentials of most metals keep semicore or d electrons, and those
# metals, helium, fluorine and neon can have tighter functions or f functions. The other elements,
# such as P, S and Cl, have no case of their own; they are allowed because they have neither
# (tests/unit/test_periodic_gpu.py).
UNTESTED_ELEMENTS = (METALS - {"Al"}) | {"He", "F", "Ne"}
# Basis sets that give an allowed element a tighter function or an f function.
UNTESTED_BASES = frozenset({"gth-cc-tzvp", "gth-tzv2p-molopt"})


def gpu_untested(job: PeriodicJob, method: PeriodicMethod) -> str | None:
    """Why this job's calculation with `method` (the job's own, or its band-gap step's) is not
    enabled on the GPU, or None when it is."""
    if not method.gpu_enabled:
        return method.gpu_evidence
    present = sorted(set(job.structure.elements) & UNTESTED_ELEMENTS)
    if present:
        return f"no GPU-against-CPU test covers crystals with {', '.join(present)} yet"
    basis = job.resolved.value("basis")
    if basis in UNTESTED_BASES:
        return f"no GPU-against-CPU test covers the basis set {BASIS_DISPLAY[basis]} yet"
    if method.hybrid and job.resolved.value("smearing") is not None:
        return "no GPU-against-CPU test covers a hybrid functional with smearing yet"
    return None


def periodic_wants_gpu(job: PeriodicJob) -> bool:
    """True when a periodic job may run on the GPU: the GPU was requested (the probe explains a
    refusal), or the device is auto and the calculation or its band-gap step is enabled there."""
    device, step = job.resolved.value("device"), job.resolved.band_gap_method
    return device == "gpu" or (device == "auto" and any(
        gpu_untested(job, m) is None for m in (job.resolved.method, step) if m is not None))
