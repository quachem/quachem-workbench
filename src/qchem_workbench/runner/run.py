import os
import platform
import sys
import traceback
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, distribution, distributions, version
from pathlib import Path

from .. import __version__
from ..core.bundle import (
    LOG_FILE,
    OUTPUT_DIR,
    RESULT_FILE,
    EngineEnvironment,
    EngineImage,
    JobBundle,
    runs_in,
)
from ..core.calculation import Task
from ..core.engine_commits import engine_commits
from ..core.engine_features import refusal as engine_refusal
from ..core.gpu import job_wants_gpu
from ..core.ids import new_id
from ..core.progress import PROGRESS_FILE, ProgressWriter
from ..core.result import EnginePatch, Failure, Provenance, Result, write_result
from .device import (
    GPU_ASSIGNED_VAR,
    JobDevices,
    apply_gpu_mode,
    choose_job_devices,
    cpu_fallback_warning,
    probe_gpu_detailed,
    start_gpu,
)
from .errors import CalculationFailed, DeviceUnavailable, GpuUnavailable
from .gpu_memory import describe, request_from_environment
from .memory import job_engine_memory
from .patches import installed_patches
from .runtime_patches import apply_runtime_patches


def merge_patches(recorded, applied):
    """The image's recorded patches, then the runtime patches it does not already list."""
    names = {p.name for p in recorded}
    return tuple(recorded) + tuple(p for p in applied if p.name not in names)


IMAGE_REFERENCE_VAR = "QCW_IMAGE_REFERENCE"
IMAGE_DIGEST_VAR = "QCW_IMAGE_DIGEST"
# Set by the job script of a target with runtime "cluster" (remote/jobscript.py): the venv or
# conda environment it activated, its kind and the modules it loaded, separated by spaces.
ENVIRONMENT_PATH_VAR = "QCW_ENVIRONMENT_PATH"
ENVIRONMENT_KIND_VAR = "QCW_ENVIRONMENT_KIND"
ENVIRONMENT_MODULES_VAR = "QCW_ENVIRONMENT_MODULES"
ENVIRONMENT_SETUP_VAR = "QCW_ENVIRONMENT_SETUP"

# The engine image installs GPU4PySCF and CuPy as gpu4pyscf-cuda12x and cupy-cuda12x from
# PyPI; a cluster's wheel collection names them gpu4pyscf and cupy.
ENGINE_PACKAGES = (
    "pyscf", "gpu4pyscf-cuda12x", "gpu4pyscf", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x",
    "cupy", "cutensor-cu12", "pyscf-dispersion", "dftd4", "basis-set-exchange", "geometric",
    "pyscf-properties", "numpy", "scipy",
    # The QM/MM layer of the full images.
    "openmm", "pdbfixer", "propka", "openff-forcefields",
    # The Materials layer of the full images.
    "ase", "spglib",
)


def _engine_commits() -> dict[str, str]:
    """The commit of each installed engine package that came from a repository, from its
    direct_url.json (core/engine_commits.py)."""
    texts = {}
    for name in ENGINE_PACKAGES:
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            continue
        texts[name] = dist.read_text("direct_url.json")
    return engine_commits(texts)


def _engine_versions() -> dict[str, str]:
    versions = {}
    for name in ENGINE_PACKAGES:
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            continue
    return versions


def _image_from_environment() -> EngineImage:
    """The image this runner is running in. The environment is the only source, so the
    recorded digest is never invented or copied from a bundle that could be stale."""
    reference = os.environ.get(IMAGE_REFERENCE_VAR)
    digest = os.environ.get(IMAGE_DIGEST_VAR)
    missing = [name for name, value in ((IMAGE_REFERENCE_VAR, reference),
                                        (IMAGE_DIGEST_VAR, digest)) if not value]
    if missing:
        raise ValueError(f"{' and '.join(missing)} must be set for the runner to record the "
                         "engine image in the result")
    return EngineImage(reference=reference, digest=digest)


def installed_packages() -> dict[str, str]:
    """Every installed Python distribution, by its lower-case name, sorted by name."""
    found: dict[str, str] = {}
    for dist in distributions():
        name = dist.metadata["Name"]
        if name:
            found.setdefault(name.lower(), dist.version)
    return dict(sorted(found.items()))


def runs_in_from_environment() -> EngineImage | EngineEnvironment:
    """Where this runner runs: the engine image its container names, or the host environment
    that the job script of a cluster-software target activated, with this interpreter, its
    Python version and every installed package. The environment variables are the only
    source, so the result never copies a stale reference from the bundle."""
    if os.environ.get(IMAGE_REFERENCE_VAR) or os.environ.get(IMAGE_DIGEST_VAR):
        return _image_from_environment()
    path = os.environ.get(ENVIRONMENT_PATH_VAR)
    if not path:
        raise ValueError(f"{IMAGE_REFERENCE_VAR} and {IMAGE_DIGEST_VAR}, or "
                         f"{ENVIRONMENT_PATH_VAR}, must be set for the runner to record where "
                         "the job ran")
    kind = os.environ.get(ENVIRONMENT_KIND_VAR) or "venv"
    return EngineEnvironment(
        modules=tuple(os.environ.get(ENVIRONMENT_MODULES_VAR, "").split()), path=path,
        kind=kind, setup=os.environ.get(ENVIRONMENT_SETUP_VAR) or None,
        python=sys.executable, python_version=platform.python_version(),
        packages=installed_packages())


def runs_in_fields(where: EngineImage | EngineEnvironment) -> dict:
    """The provenance fields that say where the job ran."""
    return runs_in(where)


# The image's variant name, which container/engine/Dockerfile writes in the metadata layer.
VARIANT_FILE = Path("/opt/qcw/variant")


def _image_variant() -> str | None:
    """The engine image's variant, or None for an image without the file."""
    try:
        return VARIANT_FILE.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


@contextmanager
def _output_to(log_path: Path):
    """Send stdout and stderr to the engine log, at both the Python and the file-descriptor
    level, so PySCF, geomeTRIC and native libraries all write there. Restores both on exit."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved = (os.dup(1), os.dup(2))
    with open(log_path, "a", encoding="utf-8", buffering=1) as log:
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
        try:
            with redirect_stdout(log), redirect_stderr(log):
                yield
        finally:
            log.flush()
            os.dup2(saved[0], 1)
            os.dup2(saved[1], 2)
            os.close(saved[0])
            os.close(saved[1])


# The tasks whose SCF is one calculation at a structure the researcher gave. The final SCF of an
# optimisation keeps failing as before (docs/decisions.md, "When the SCF does not converge").
SECOND_ORDER_TASKS = (Task.SINGLE_POINT, Task.FREQ)


def _ground_state_scf(mf, task: Task, device: str, fields: dict) -> float:
    """The energy of the ground-state SCF, from the second-order solver when the first one does
    not converge and the task allows it."""
    from .engine import run_scf

    try:
        return run_scf(mf)
    except CalculationFailed as exc:
        if task not in SECOND_ORDER_TASKS or exc.reason != "scf_not_converged":
            raise
        from .scf_fallback import second_order_scf

        return second_order_scf(mf, device, exc,
                                lambda record: fields.update(scf_fallback=record))


def _execute(bundle: JobBundle, devices: JobDevices, fields: dict,
             progress: ProgressWriter) -> None:
    """Run the ground-state task, recording each finished stage in fields so that a later
    failure still leaves the earlier stages (the optimised or last structure, the energy)
    available, and each stage as it starts in the progress file (core/progress.py)."""
    from .engine import build_scf, ecp_names, energy_terms, scf_properties
    from .frequencies import harmonic_analysis_with_ir
    from .optimise import optimise

    calc, molecule = bundle.calculation, bundle.molecule
    device = devices.ground.device
    fields["optimisation_converged"] = None
    fields["ecp"] = ecp_names(molecule, calc)
    if calc.task is Task.SCAN:
        _execute_scan(bundle, device, fields, progress)
        return
    if calc.task is Task.TS:
        from .ts import search_ts

        molecule = search_ts(molecule, calc, device, progress, fields)
        fields["optimisation_converged"] = True
        fields["final_molecule"] = molecule
    optimising = calc.task in (Task.OPT, Task.OPT_FREQ)
    if optimising:
        # The list is in fields before the optimisation starts, so a failure keeps its steps.
        steps: list = []
        fields["optimisation_trajectory"] = steps
        progress.stage("optimisation")
        molecule = optimise(molecule, calc, device, progress, steps)
        fields["optimisation_converged"] = True
        fields["final_molecule"] = molecule
    progress.stage("final_scf" if optimising or calc.task is Task.TS else "scf")
    mf = build_scf(molecule, calc, device)
    fields["energy_hartree"] = _ground_state_scf(mf, calc.task, device, fields)
    fields["scf_converged"] = True
    fields["nuclear_repulsion_hartree"], fields["dispersion_hartree"] = energy_terms(mf)
    fields["dipole_debye"], fields["orbitals"] = scf_properties(mf)
    fields["dipole_origin"] = "centre_of_mass"
    fields["final_molecule"] = molecule
    if calc.task in (Task.FREQ, Task.OPT_FREQ):
        (fields["vibrations"], fields["thermochemistry"],
         fields["thermochemistry_warning"]) = harmonic_analysis_with_ir(mf, calc, device,
                                                                         progress)
    if calc.task is Task.TS:
        (fields["vibrations"], fields["thermochemistry"], fields["thermochemistry_warning"],
         hessian) = harmonic_analysis_with_ir(mf, calc, device, progress, saddle_allowed=True,
                                              return_hessian=True)
        # The IRC starts only at a first-order saddle point; at any other structure the result
        # summary explains why it was skipped (api/summary.py).
        if (calc.ts["irc"].value
                and fields["vibrations"].stationary_point == "first-order saddle"):
            from .irc import run_irc

            fields["irc"] = run_irc(molecule, calc, device, hessian, progress)


def _execute_scan(bundle: JobBundle, device: str, fields: dict,
                  progress: ProgressWriter) -> None:
    """Run a relaxed scan. The result's structure and energy are the guess point's, or the last
    point's with a structure; each point's energy comes from its own converged SCF, so there is
    no final SCF."""
    from .scan import run_scan

    scan, structure, energy = run_scan(bundle.molecule, bundle.calculation, device, progress)
    fields["scan"] = scan
    fields["final_molecule"] = structure
    fields["energy_hartree"] = energy
    fields["scf_converged"] = True


def _execute_step(bundle: JobBundle, devices: JobDevices, fields: dict,
                  progress: ProgressWriter) -> None:
    """Run the UV-Vis step at the ground-state task's final structure and record its block."""
    from .excited import excited_states

    step = devices.step
    fields["excited_states"] = excited_states(fields["final_molecule"], bundle.calculation.uv_vis,
                                              step.device, step.reason, step.gpu, step.gpu_mode,
                                              progress)


def _execute_nmr(bundle: JobBundle, devices: JobDevices, fields: dict,
                 progress: ProgressWriter) -> None:
    """Run the NMR step at the ground-state task's final structure and record its block."""
    from .nmr import nmr_shieldings

    choice = devices.nmr
    fields["nmr"] = nmr_shieldings(fields["final_molecule"], bundle.calculation.nmr,
                                   choice.device, choice.reason, choice.gpu, choice.gpu_mode,
                                   progress)


def run_bundle(bundle_dir: Path) -> int:
    """Run one job bundle: a calculation here, and a script job in runner/script.py. Returns 0
    for a completed result, 2 for a failed result and 1 when the bundle cannot be read, the
    image is not identified, a result already exists or the result cannot be built or
    written (and, for a script job, when it was cancelled)."""
    bundle_dir = Path(bundle_dir)
    try:
        bundle = JobBundle.read(bundle_dir)
    except Exception as exc:  # unreadable bundle: no result can be written
        print(f"cannot read the job bundle in {bundle_dir}: {exc}", file=sys.stderr)
        return 1
    try:
        image = runs_in_from_environment()
    except ValueError as exc:
        print(f"cannot identify the engine image or environment: {exc}", file=sys.stderr)
        return 1
    if bundle.script is not None:
        from .script import run_script_bundle  # script.py imports this module

        return run_script_bundle(bundle, image, bundle_dir)
    if bundle.prepare is not None:
        from .prepare_protein import run_prepare_bundle  # it imports this module

        return run_prepare_bundle(bundle, image, bundle_dir)
    if bundle.qmmm is not None:
        from .qmmm.run import run_qmmm_bundle  # qmmm/run.py imports this module

        return run_qmmm_bundle(bundle, image, bundle_dir)
    if bundle.periodic is not None:
        from .periodic.run import run_periodic_bundle  # periodic/run.py imports this module

        return run_periodic_bundle(bundle, image, bundle_dir)
    out = bundle_dir / OUTPUT_DIR
    if (out / RESULT_FILE).exists():
        print(f"{out / RESULT_FILE} already exists; a result is never overwritten",
              file=sys.stderr)
        return 1
    out.mkdir(exist_ok=True)
    with _output_to(out / LOG_FILE):
        return _run(bundle, image, out)


def _needs_probe(bundle: JobBundle) -> bool:
    """Whether choose_job_devices needs the GPU probe: an explicit GPU request (to explain a
    refusal), an auto job whose method or UV-Vis step is enabled on the GPU, or a task the CPU
    cannot run (core/gpu.py, calculation_wants_gpu). The executors apply the same rule to
    --gpus."""
    return job_wants_gpu(bundle.calculation, bundle.script, periodic=bundle.periodic)


GPU_UNAVAILABLE_SUGGESTIONS = (
    "Run the job again (Run again on the job's page, or qcw jobs rerun <job id>).",
    "If it fails the same way again, check the GPU with qcw engine info and close other "
    "programs that use a lot of memory or the GPU.",
)


def gpu_unavailable_message(cuda_error: str) -> str:
    return (f"The GPU could not be used when the job started, so no calculation ran. CUDA "
            f"reported {cuda_error}. This is usually a passing state of the GPU or the "
            "computer, and running the job again usually works.")


class PatchRecordInvalid(Exception):
    """The image's patch record is damaged or names a library that is not installed."""


def _run(bundle: JobBundle, image: EngineImage | EngineEnvironment, out: Path) -> int:
    started = datetime.now(UTC)
    requested = bundle.calculation.value("device")
    devices: JobDevices | None = None  # stays None when the job is refused before a device runs it
    patches: tuple[EnginePatch, ...] = ()
    fields: dict = {}
    failure: Failure | None = None
    ground_completed = False  # the ground-state task finished; only the property steps follow
    uv_vis_completed = False  # the UV-Vis step finished, or the job has none
    progress = ProgressWriter(out / PROGRESS_FILE)
    gpu_memory = None  # the job's share of the GPU's memory, once a GPU has started
    try:
        try:
            patches = installed_patches()
        except ValueError as exc:
            raise PatchRecordInvalid(str(exc)) from exc
        runtime_patches = apply_runtime_patches()
        patches = merge_patches(patches, runtime_patches)
        unsupported = engine_refusal(bundle.calculation, _engine_versions())
        if unsupported is not None:
            raise CalculationFailed(
                "engine_version_unsupported", unsupported,
                suggestions=("Run the job on a target with the engine image.",
                             "Update the package in the cluster's environment."))
        probe = probe_gpu_detailed() if _needs_probe(bundle) else None
        # Both choices are made before either part runs, so a refused step refuses the job
        # before any calculation, and the one launch mode is applied before CuPy starts.
        devices = choose_job_devices(
            requested, bundle.calculation, probe.gpu if probe else None,
            probe_reason=probe.reason if probe else None, patches=patches,
        )
        for part, c in (("device", devices.ground), ("UV-Vis step device", devices.step),
                        ("NMR step device", devices.nmr)):
            if c is not None:
                print(f"[qcw] {part}: {c.device} ({c.reason}); mode: {c.gpu_mode}")
        fallback = cpu_fallback_warning(requested, devices,
                                        gpu_assigned=os.environ.get(GPU_ASSIGNED_VAR) == "1")
        if fallback is not None:
            print(f"[qcw] warning: {fallback}")
        if (isinstance(image, EngineImage) and bundle.image is not None
                and image.digest != bundle.image.digest):
            print(f"[qcw] note: the bundle names image {bundle.image.digest} but this runner "
                  f"is in {image.digest}; the result records the running image")
        if isinstance(image, EngineEnvironment):
            print(f"[qcw] environment: {image.describe()}, PySCF {image.pyscf_version}")
        for patch in runtime_patches:
            print(f"[qcw] runtime patch: {patch.name}")
        if (memory := job_engine_memory()) is not None:
            print(f"[qcw] memory: max_memory {memory.max_memory_mb} MB of {memory.limit_mb} MB "
                  f"({memory.source})")
        apply_gpu_mode(devices.first_gpu)
        if devices.first_gpu is not None:
            gpu_memory = start_gpu(request_from_environment())
            print(f"[qcw] {describe(gpu_memory.use())}")
        _execute(bundle, devices, fields, progress)
        ground_completed = True
        if bundle.calculation.uv_vis is not None:
            _execute_step(bundle, devices, fields, progress)
        uv_vis_completed = True
        if bundle.calculation.nmr is not None:
            _execute_nmr(bundle, devices, fields, progress)
    except PatchRecordInvalid as exc:
        failure = Failure(reason="engine_patch_record_invalid",
                          message=f"The engine image's patch record cannot be trusted: {exc}",
                          suggestions=("Rebuild the engine image with `qcw engine build`.",))
    except DeviceUnavailable as exc:
        failure = Failure(reason="device_unavailable", message=str(exc),
                          suggestions=exc.suggestions)
    except GpuUnavailable as exc:
        traceback.print_exc()
        failure = Failure(reason="gpu_unavailable", message=gpu_unavailable_message(str(exc)),
                          suggestions=GPU_UNAVAILABLE_SUGGESTIONS)
    except CalculationFailed as exc:
        failure = Failure(reason=exc.reason, message=exc.message,
                          suggestions=tuple(exc.suggestions),
                          last_energy_hartree=exc.last_energy_hartree)
        if exc.reason == "scf_not_converged":
            fields["scf_converged"] = False
        if exc.partial_molecule is not None:
            fields["final_molecule"] = exc.partial_molecule
            fields["optimisation_converged"] = False
        if exc.partial_excited_states is not None:
            fields["excited_states"] = exc.partial_excited_states
    except Exception as exc:
        traceback.print_exc()
        # Matched by class name so the CPU path never imports CuPy to name cupy's error.
        if type(exc).__name__ == "OutOfMemoryError":
            share = gpu_memory.use() if gpu_memory is not None else None
            failure = Failure(
                reason="gpu_out_of_memory",
                message="The GPU ran out of memory." + (
                    f" The job could use {share.budget_bytes / 1024**3:.3g} GB of the GPU's "
                    f"{share.card_bytes / 1024**3:.3g} GB." if share is not None else ""),
                suggestions=(f"If the GPU has room, give each job more GPU memory with qcw "
                             f"targets set {bundle.target} --gpu-memory <GB>.",
                             "Re-run with device = \"cpu\".",
                             "Run on a target with a larger GPU."))
        else:
            failure = Failure(reason="engine_error", message=f"{type(exc).__name__}: {exc}",
                              suggestions=("See output/engine.log for the traceback.",))

    if failure is not None:
        # A failure in the ground-state task keeps the structure reached and the energy of a
        # finished SCF, not properties or frequencies from a calculation that did not finish.
        # A failure in the UV-Vis step keeps everything the completed ground-state task produced
        # (docs/decisions.md, "A failed UV-Vis step"), and a failure in the NMR step keeps the
        # finished UV-Vis block too. Otherwise excited states are kept only for
        # excited_states_not_converged: the states that converged, at the final structure. A
        # failed NMR step keeps no shieldings.
        keep_states = uv_vis_completed or failure.reason == "excited_states_not_converged"
        fields.pop("nmr", None)
        if ground_completed:
            fields = {k: v for k, v in fields.items() if k != "excited_states" or keep_states}
        else:
            kept = ("energy_hartree", "nuclear_repulsion_hartree", "dispersion_hartree",
                    "final_molecule", "optimisation_converged", "scf_converged", "ecp",
                    "scf_fallback", "optimisation_trajectory", "ts_search", "scan") + (
                        ("excited_states",) if keep_states else ())
            fields = {k: v for k, v in fields.items() if k in kept}
    if fields.get("optimisation_trajectory") is not None:
        fields["optimisation_trajectory"] = tuple(fields["optimisation_trajectory"])
        fields["optimisation_steps"] = len(fields["optimisation_trajectory"])
    try:
        provenance = Provenance(
            workbench_version=__version__, engine_versions=_engine_versions(),
            engine_commits=_engine_commits(),
            **runs_in_fields(image),
            engine_variant=_image_variant() if isinstance(image, EngineImage) else None,
            task=bundle.calculation.task,
            settings=bundle.calculation.settings,
            settings_uv_vis=bundle.calculation.uv_vis,
            settings_ts=bundle.calculation.ts, settings_scan=bundle.calculation.scan,
            settings_nmr=bundle.calculation.nmr,
            device=devices.ground.device if devices else None,
            gpu=devices.ground.gpu if devices else None,
            gpu_mode=devices.ground.gpu_mode if devices else None,
            device_reason=devices.ground.reason if devices else None,
            device_warning=cpu_fallback_warning(
                requested, devices, gpu_assigned=os.environ.get(GPU_ASSIGNED_VAR) == "1",
            ) if devices else None,
            engine_patches=patches,
            ecp=fields.pop("ecp", None), memory=job_engine_memory(),
            gpu_memory=gpu_memory.use() if gpu_memory is not None else None,
            molecule_hash=bundle.molecule.content_hash, target=bundle.target,
            route=bundle.route, actor=bundle.actor, started_at=started,
            finished_at=datetime.now(UTC),
        )
        result = Result(
            result_id=new_id(), job_id=bundle.job_id,
            status="failed" if failure else "completed", failure=failure,
            ground_state_complete=ground_completed,
            failed_step=(("nmr" if uv_vis_completed else "uv_vis")
                         if failure is not None and ground_completed else None),
            provenance=provenance, **fields,
        )
        write_result(out / RESULT_FILE, result)
    except Exception:
        traceback.print_exc()
        return 1
    return 2 if failure else 0
