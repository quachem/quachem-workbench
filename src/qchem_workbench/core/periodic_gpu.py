"""When a periodic calculation may run on the GPU.

A method is enabled on the GPU by its gpu_enabled flag, whose gpu_evidence names the
GPU-against-CPU cases that passed (core/periodic.py). Some crystals and settings of an enabled
method have no such case, and they run on the CPU until one passes
(docs/evidence/2026-12-23-periodic-gpu)."""

from .elements import METALS
from .gth import BASIS_DISPLAY
from .periodic import PeriodicJob, PeriodicMethod
from .periodic_cost import plane_wave_mesh

# The GPU4PySCF release the cases ran with.
GPU4PYSCF_FLOOR = "1.9.2"
# Elements that can have functions tighter than oxygen's in the default basis set, or f functions,
# and that have a case of their own (mgo, lif and zns). The cases used the default basis set, and
# GTH-SZV-MOLOPT-SR has no other primitives. In any other basis set they stay on the CPU.
CASE_ELEMENTS = frozenset({"Li", "F", "Mg", "Zn"})
CASE_BASES = frozenset({"gth-dzvp-molopt-sr", "gth-szv-molopt-sr"})
# The other metals, helium and neon have no case, and they can have such functions too: the
# pseudopotentials of most metals keep semicore or d electrons. The remaining elements either have a
# case (H, B, C, N, O, Al, Si and S) or, such as P and Cl, are allowed because they have neither
# kind of function (tests/unit/test_periodic_gpu.py).
UNTESTED_ELEMENTS = (METALS - {"Al"} - CASE_ELEMENTS) | {"He", "Ne"}
# Basis sets that give an allowed element a tighter function or an f function.
UNTESTED_BASES = frozenset({"gth-cc-tzvp", "gth-tzv2p-molopt"})

# The cases are written (tests/engine/test_engine_periodic_gpu.py) and have not passed yet.
MAGNETISM_UNTESTED = "no GPU-against-CPU test covers magnetic crystals yet"


def gpu_untested(job: PeriodicJob, method: PeriodicMethod) -> str | None:
    """Why this job's calculation with `method` (the job's own, or its band-gap step's) is not
    enabled on the GPU, or None when it is."""
    if not method.gpu_enabled:
        return method.gpu_evidence
    if job.resolved.magnetism is not None:
        return MAGNETISM_UNTESTED
    present = sorted(set(job.structure.elements) & UNTESTED_ELEMENTS)
    if present:
        return f"no GPU-against-CPU test covers crystals with {', '.join(present)} yet"
    basis = job.resolved.value("basis")
    present = sorted(set(job.structure.elements) & CASE_ELEMENTS)
    if present and basis not in CASE_BASES:
        return (f"no GPU-against-CPU test covers {', '.join(present)} in the basis set "
                f"{BASIS_DISPLAY[basis]} yet")
    if basis in UNTESTED_BASES:
        return f"no GPU-against-CPU test covers the basis set {BASIS_DISPLAY[basis]} yet"
    if method.hybrid and job.resolved.value("smearing") is not None:
        return "no GPU-against-CPU test covers a hybrid functional with smearing yet"
    return None


def gpu_mesh(job: PeriodicJob) -> tuple[int, int, int] | None:
    """The plane-wave mesh of the starting cell when the calculation runs on the GPU, which uses
    the mesh of the forces for everything, or None when it may not run there."""
    if (job.resolved.value("device") == "cpu"
            or gpu_untested(job, job.resolved.method) is not None):
        return None
    return plane_wave_mesh(job.structure.lattice_vectors_angstrom,
                           job.resolved.value("force_cutoff_hartree"))


def periodic_wants_gpu(job: PeriodicJob) -> bool:
    """True when a periodic job may run on the GPU: the GPU was requested (the probe explains a
    refusal), or the device is auto and the calculation or its band-gap step is enabled there."""
    device, step = job.resolved.value("device"), job.resolved.band_gap_method
    return device == "gpu" or (device == "auto" and any(
        gpu_untested(job, m) is None for m in (job.resolved.method, step) if m is not None))
