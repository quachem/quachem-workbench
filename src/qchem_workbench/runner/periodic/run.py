"""Run a periodic job bundle (docs/superpowers/specs/2026-12-08-periodic-dft-design.md, section
5.2) and write its PeriodicResult: the SCF, the forces and the stress, the band edges, the
density of states and the Mulliken charges of the crystal or slab."""

import importlib.util
import math
import os
import sys
import traceback
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ... import __version__
from ...core.bundle import (
    LOG_FILE,
    OUTPUT_DIR,
    RESULT_FILE,
    EngineEnvironment,
    EngineImage,
    JobBundle,
)
from ...core.crystal import PeriodicStructure
from ...core.ids import new_id
from ...core.magnetism import StartingMoments, moment_warning
from ...core.periodic import PeriodicJob, PeriodicMethod, PeriodicTask, ResolvedPeriodic
from ...core.periodic_cost import periodic_cost
from ...core.periodic_gpu import GPU4PYSCF_FLOOR, gpu_untested, periodic_wants_gpu
from ...core.periodic_result import (
    BandGapStep,
    Magnetism,
    PeriodicProvenance,
    PeriodicResult,
    RelaxationStep,
    SpaceGroup,
    phase_of,
)
from ...core.progress import PROGRESS_FILE, ProgressWriter
from ...core.result import Failure, write_result
from ...core.units import HARTREE_TO_EV, HARTREE_TO_KJ_PER_MOL
from ..device import (
    GPU_ASSIGNED_VAR,
    DeviceChoice,
    StepDeviceRule,
    apply_gpu_mode,
    choose_rule_device,
    probe_gpu_detailed,
    start_gpu,
)
from ..envcheck import version_tuple
from ..errors import CalculationFailed, DeviceUnavailable, GpuUnavailable
from ..gpu_memory import request_from_environment
from ..memory import job_engine_memory
from ..patches import installed_patches

# The k-point SCF, its gradients and its stress were built and checked on this version.
PYSCF_FLOOR = "2.15"
# Provisional: a tenth of the default force threshold of a relaxation.
MAX_NET_FORCE_EV_PER_ANGSTROM = 0.0023
AMU_PER_CUBIC_ANGSTROM_TO_G_PER_CM3 = 1.66053906892  # CODATA 2022, atomic mass constant


def run_periodic_bundle(bundle: JobBundle, image: EngineImage | EngineEnvironment,
                        bundle_dir: Path) -> int:
    """0 for a completed result, 2 for a failed one, 1 when no result could be written."""
    from ..run import _output_to

    out = Path(bundle_dir) / OUTPUT_DIR
    if (out / RESULT_FILE).exists():
        print(f"{out / RESULT_FILE} already exists; a result is never overwritten",
              file=sys.stderr)
        return 1
    out.mkdir(exist_ok=True)
    with _output_to(out / LOG_FILE):
        return _run(bundle, image, out)


@dataclass(frozen=True)
class PeriodicDevices:
    main: DeviceChoice
    step: DeviceChoice | None  # the band-gap step's

    @property
    def first_gpu(self) -> DeviceChoice | None:
        return next((c for c in (self.main, self.step) if c is not None and c.device == "gpu"),
                    None)


def device_rule(job: PeriodicJob, method: PeriodicMethod,
                versions: dict[str, str]) -> StepDeviceRule:
    untested = gpu_untested(job, method)
    found = versions.get("gpu4pyscf")
    if untested is None and found and version_tuple(found) < version_tuple(GPU4PYSCF_FLOOR):
        untested = (f"the GPU-against-CPU tests ran with GPU4PySCF {GPU4PYSCF_FLOOR}, and this "
                    f"environment has {found}")
    return StepDeviceRule(f"Periodic {method.display} calculations", untested is None,
                          untested or method.gpu_evidence)


def choose_periodic_devices(job: PeriodicJob, probe, patches,
                            versions: dict[str, str]) -> PeriodicDevices:
    """The device of the job and of its band-gap step, chosen before either runs, with one
    launch mode for both."""
    resolved = job.resolved

    def choose(method: PeriodicMethod) -> DeviceChoice:
        return choose_rule_device(resolved.value("device"), device_rule(job, method, versions),
                                  probe.gpu if probe else None,
                                  probe_reason=probe.reason if probe else None, patches=patches)

    main = choose(resolved.method)
    step = None if resolved.band_gap is None else choose(resolved.band_gap_method)
    if step is not None and main.device == step.device == "gpu" and main.gpu_mode != step.gpu_mode:
        main, step = (replace(c, gpu_mode="synchronous") for c in (main, step))
    return PeriodicDevices(main, step)


def fallback_warning(requested: str, devices: PeriodicDevices) -> str | None:
    """The warning for an auto job that its target gave a GPU but that ran on the CPU."""
    if requested != "auto" or os.environ.get(GPU_ASSIGNED_VAR) != "1":
        return None
    sentences = [f"{what} ran on the CPU although the target gave the job a GPU, because "
                 f"{choice.reason}."
                 for what, choice in (("The calculation", devices.main),
                                      ("The band-gap step", devices.step))
                 if choice is not None and choice.device == "cpu"]
    return " ".join(sentences) or None


def unsupported_environment(versions: dict[str, str]) -> str | None:
    """Why this engine cannot run periodic jobs, or None. The engine image has everything; a
    cluster's own environment may not."""
    if version_tuple(versions.get("pyscf", "0")) < version_tuple(PYSCF_FLOOR):
        return (f"Periodic jobs need PySCF {PYSCF_FLOOR} or later, on which they were built and "
                f"checked; this environment has {versions.get('pyscf', 'none')}.")
    missing = [name for name in ("ase", "spglib") if importlib.util.find_spec(name) is None]
    if missing:
        return (f"Periodic jobs need {' and '.join(missing)}, which this environment does not "
                "have; the full engine images (cpu-full, gpu-full) carry both.")
    return None


def refuse_without_memory(structure: PeriodicStructure, resolved: ResolvedPeriodic,
                          available_gb: float | None) -> None:
    """Fail before the first SCF when the job's memory cannot hold the arrays over the plane-wave
    mesh that its forces and stress need, because the job would otherwise run for hours first."""
    cost = periodic_cost(structure, resolved.value("basis"), resolved.value("kmesh"),
                         resolved.value("pw_cutoff_hartree"),
                         resolved.value("force_cutoff_hartree"),
                         magnetic=resolved.magnetism is not None)
    if available_gb is None or cost.memory_gb <= available_gb:
        return
    mesh = " × ".join(str(n) for n in cost.size.pw_mesh)
    raise CalculationFailed(
        "not_enough_memory",
        f"{cost.size.hardest_element} needs a plane-wave mesh of {mesh} points in this cell, for "
        f"which the job needs about {cost.memory_gb:.0f} GB by the workbench's estimate. This "
        f"job can use {available_gb:.1f} GB.",
        suggestions=[f"Give the target's jobs at least {math.ceil(cost.memory_gb)} GB of memory.",
                     "Use a smaller cell."])


def mesh_warning(net_force_ev_per_angstrom: float) -> str | None:
    """The warning for forces that do not add up to zero."""
    if net_force_ev_per_angstrom <= MAX_NET_FORCE_EV_PER_ANGSTROM:
        return None
    return (f"The forces add up to {net_force_ev_per_angstrom:.4f} eV/Å where they should add up "
            "to zero, so the plane-wave mesh is too coarse for this cell. Raise "
            "pw_cutoff_hartree in the [periodic] table.")


def _tensor(values: np.ndarray) -> tuple[tuple[float, ...], ...]:
    return tuple(tuple(float(x) for x in row) for row in values)


def _magnetism(mf, start: StartingMoments, smeared: bool) -> Magnetism:
    """The moments and each spin's band edges of a converged unrestricted SCF."""
    from .bands import atom_moments, spin_edges
    from .magnetism import total_moment
    from .scf import spin_levels

    up, down = spin_levels(mf)
    return Magnetism(
        starting_moments=start.atom_moments, order=start.order,
        total_moment_rule="free" if smeared else "fixed",
        total_moment=round(total_moment(mf), 6) + 0.0, atom_moments=atom_moments(mf),
        spin_up_edges=spin_edges(up), spin_down_edges=spin_edges(down))


def _warn(fields: dict, warning: str | None) -> None:
    if warning is not None:
        fields["warnings"] = (*fields.get("warnings", ()), warning)


def _properties(mf, structure: PeriodicStructure, resolved: ResolvedPeriodic, energy: float,
                fields: dict, evaluated=None) -> None:
    """Record everything a converged SCF at the final structure gives. evaluated: its energy,
    forces and stress when a relaxation already has them; relax-atoms has no stress yet, so it
    gives none."""
    from .bands import band_edges, fermi_level, mulliken_charges, scf_dos
    from .forces import (
        HARTREE_PER_BOHR3_TO_GPA,
        HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM,
        energy_forces_stress,
    )
    from .relax import starting_moments
    from .scf import spin_levels
    from .slab import check_dipole

    found = spin_levels(mf)
    kpoints = found[0].kpoints
    fields["kpoints"] = _tensor(np.round(kpoints, 9) + 0.0)
    fields["kpoint_weights"] = (1 / len(kpoints),) * len(kpoints)
    charges = mulliken_charges(mf)
    check_dipole(structure, charges, energy)
    fields["mulliken_charges"] = charges
    fields["band_edges"] = edges = band_edges(mf)
    width = resolved.settings.get("smearing_width_ev")
    if width is not None:
        fields["fermi_level_ev"] = fermi_level(
            [e * HARTREE_TO_EV for spin in found for e in spin.energies],
            mf.cell.tot_electrons(), width.value)
    if resolved.magnetism is not None:
        fields["magnetism"] = moments = _magnetism(mf, resolved.magnetism, width is not None)
        _warn(fields, moment_warning(moments.starting_moments, moments.atom_moments,
                                     structure.elements))
    if evaluated is None:
        evaluated = energy_forces_stress(
            mf, energy, resolved.method,
            force_cutoff_hartree=resolved.value("force_cutoff_hartree"),
            starting_moments=starting_moments(resolved))
    _warn(fields, mesh_warning(evaluated.net_force_hartree_per_bohr
                               * HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM))
    atoms = len(structure.elements)
    fields["energy_hartree"] = evaluated.energy_hartree
    fields["energy_per_atom_ev"] = evaluated.energy_hartree * HARTREE_TO_EV / atoms
    fields["energy_per_formula_unit_kj_mol"] = (
        evaluated.energy_hartree * HARTREE_TO_KJ_PER_MOL / structure.formula_units)
    fields["dispersion_hartree"] = evaluated.dispersion_hartree
    if width is not None:
        fields["energy_zero_width_hartree"] = (float(mf.e_zero)
                                               + (evaluated.dispersion_hartree or 0.0))
    fields["forces_ev_per_angstrom"] = _tensor(
        evaluated.forces_hartree_per_bohr * HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM)
    if evaluated.stress_hartree_per_bohr3 is not None:
        fields["stress_gpa"] = _tensor(evaluated.stress_hartree_per_bohr3
                                       * HARTREE_PER_BOHR3_TO_GPA)
    fields["dos"] = scf_dos(mf, resolved.value("dos_broadening_ev"), edges.vbm_ev)
    fields["lattice"] = lattice = structure.lattice_parameters()
    fields["density_g_per_cm3"] = (
        float(mf.cell.atom_mass_list(isotope_avg=True).sum())
        * AMU_PER_CUBIC_ANGSTROM_TO_G_PER_CM3 / lattice.volume_angstrom3)


def _execute(structure: PeriodicStructure, resolved: ResolvedPeriodic, devices: PeriodicDevices,
             fields: dict, engine: dict, progress: ProgressWriter) -> None:
    """Run the job, recording each finished part in `fields`, and what the engine used in
    `engine` for the provenance, so that a later failure still leaves the earlier parts."""
    from .scf import (
        build_cell,
        build_kscf,
        density_fitting,
        density_fitting_correction,
        dropped_functions,
        run_kscf,
    )
    from .symmetry import space_group

    device = devices.main.device
    fields["space_group_initial"] = space_group(structure)
    relaxed = None
    if resolved.task is not PeriodicTask.SINGLE_POINT:
        progress.stage("relaxation")
        relaxed = _relax(structure, resolved, device, fields, progress)
        structure = relaxed.structure
    cell = build_cell(structure, resolved, device)
    engine["pw_mesh"] = tuple(int(n) for n in cell.mesh)
    evaluated = None
    # The relaxation kept its first plane-wave mesh. When the final cell has the same one, the
    # last step already is the calculation at the final structure.
    reused = relaxed is not None and tuple(relaxed.mf.cell.mesh) == tuple(cell.mesh)
    mf = relaxed.mf if reused else build_kscf(cell, resolved, device)
    engine["density_fitting"] = density_fitting(mf, resolved.method, device)
    if device == "cpu":
        engine["density_fitting_correction"] = density_fitting_correction(mf)
    if reused:
        energy = relaxed.scf_energy
        if resolved.task is PeriodicTask.RELAX_CELL:
            evaluated = relaxed.values
    else:
        progress.stage("scf" if relaxed is None else "final_scf")
        # A magnetic crystal has several solutions, so the last calculation starts from the one
        # that the relaxation followed.
        start = (relaxed.mf.make_rdm1() if relaxed is not None
                 and resolved.magnetism is not None else None)
        energy = run_kscf(mf, resolved, start)
    engine["dropped_basis_functions"] = dropped_functions(mf, resolved.value("overlap_threshold"))
    fields["scf_converged"] = True
    fields["final_structure"] = structure
    fields["space_group_final"] = space_group(structure)
    _properties(mf, structure, resolved, energy, fields, evaluated)
    if resolved.bands:
        _bands(mf, structure, resolved, fields, progress)
    if resolved.band_gap is not None:
        progress.stage("band_gap_step")
        fields["band_gap_step"] = step = _band_gap_step(cell, resolved, devices.step)
        if (found := step.magnetism) is not None and (warning := moment_warning(
                found.starting_moments, found.atom_moments, structure.elements)) is not None:
            _warn(fields, f"The band-gap step: {warning}")


def _bands(mf, structure: PeriodicStructure, resolved: ResolvedPeriodic, fields: dict,
           progress: ProgressWriter) -> None:
    """The band path. A cell in which ASE finds no standard lattice leaves a warning, because the
    rest of the result does not need the path."""
    from .bands import band_path, standard_path

    density = resolved.value("band_points_per_inverse_angstrom")
    try:
        standard_path(structure, density)
    except (RuntimeError, ValueError) as exc:
        _warn(fields, "The job has no band structure, because ASE found no standard path for this "
                      f"cell: {exc}")
        return
    progress.stage("bands")
    fields["bands"] = band_path(mf, structure, density, resolved.value("overlap_threshold"),
                                fields["band_edges"].vbm_ev)


def _band_gap_step(cell, resolved: ResolvedPeriodic, choice: DeviceChoice) -> BandGapStep:
    """The hybrid single point at the final structure: its gap and density of states."""
    from .bands import band_edges, scf_dos
    from .scf import build_kscf, density_fitting, run_kscf

    method = resolved.band_gap_method
    mf = build_kscf(cell, resolved, choice.device, hybrid_step=True)
    energy = run_kscf(mf, resolved)
    edges = band_edges(mf)
    return BandGapStep(
        method=method.name, settings=resolved.band_gap, energy_hartree=energy, band_edges=edges,
        dos=scf_dos(mf, resolved.value("dos_broadening_ev"), edges.vbm_ev),
        density_fitting=density_fitting(mf, method, choice.device), device=choice.device,
        device_reason=choice.reason,
        magnetism=None if resolved.magnetism is None else _magnetism(
            mf, resolved.magnetism, resolved.value("smearing") is not None))


def _relax(structure: PeriodicStructure, resolved: ResolvedPeriodic, device, fields: dict,
           progress: ProgressWriter):
    """Relax the structure. Each step and the structure it reached are in `fields` as soon as it
    is done, so a relaxation that fails keeps them."""
    from .forces import HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM
    from .relax import Evaluator, relax

    steps: list[RelaxationStep] = []
    fields["relaxation_trajectory"] = steps
    fields["relaxation_converged"] = False

    def on_step(step: RelaxationStep, reached: PeriodicStructure) -> None:
        steps.append(step)
        fields["final_structure"], fields["lattice"] = reached, step.lattice
        progress.relaxation_step(
            step.step, step.energy_hartree,
            step.max_force_ev_per_angstrom / HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM,
            step.max_stress_gpa)

    found = relax(structure, resolved, Evaluator(resolved, device), on_step)
    fields["relaxation_converged"] = True
    return found


def symmetry_warning(initial: SpaceGroup | None, final: SpaceGroup | None) -> str | None:
    """The warning for a relaxation that changed the space group."""
    if initial is None or final is None or initial.number == final.number:
        return None
    return (f"The relaxation changed the space group from {initial.symbol} ({initial.number}) to "
            f"{final.symbol} ({final.number}).")


# What a failed job keeps: the structure it reached with its steps, never the properties of a
# calculation that did not finish.
KEPT_ON_FAILURE = ("space_group_initial", "final_structure", "lattice", "relaxation_trajectory",
                   "scf_converged", "relaxation_converged")


def _run(bundle: JobBundle, image: EngineImage | EngineEnvironment, out: Path) -> int:
    from ..run import (
        GPU_UNAVAILABLE_SUGGESTIONS,
        _engine_versions,
        _image_variant,
        gpu_unavailable_message,
        merge_patches,
        runs_in_fields,
    )
    from ..runtime_patches import apply_runtime_patches

    started = datetime.now(UTC)
    structure, resolved = bundle.periodic.structure, bundle.periodic.resolved
    requested = resolved.value("device")
    progress = ProgressWriter(out / PROGRESS_FILE)
    devices: PeriodicDevices | None = None
    patches = ()
    gpu_memory = None
    failure: Failure | None = None
    fields: dict = {}
    engine: dict = {}
    versions = _engine_versions()
    try:
        patches = merge_patches(installed_patches(), apply_runtime_patches())
        if (reason := unsupported_environment(versions)) is not None:
            raise CalculationFailed("engine_version_unsupported", reason,
                                    suggestions=["Run the job on a target with the full engine "
                                                 "image."])
        probe = probe_gpu_detailed() if periodic_wants_gpu(bundle.periodic) else None
        devices = choose_periodic_devices(bundle.periodic, probe, patches, versions)
        for part, choice in (("device", devices.main), ("band-gap step device", devices.step)):
            if choice is not None:
                print(f"[qcw] {part}: {choice.device} ({choice.reason})")
        apply_gpu_mode(devices.first_gpu)
        if devices.first_gpu is not None:
            gpu_memory = start_gpu(request_from_environment())
        if devices.main.device == "cpu":
            memory = job_engine_memory()
            refuse_without_memory(structure, resolved,
                                  None if memory is None else memory.limit_mb / 1024)
        _execute(structure, resolved, devices, fields, engine, progress)
    except CalculationFailed as exc:
        failure = Failure(reason=exc.reason, message=exc.message,
                          suggestions=tuple(exc.suggestions),
                          last_energy_hartree=exc.last_energy_hartree)
        if exc.reason == "scf_not_converged":
            fields["scf_converged"] = False
    except DeviceUnavailable as exc:
        failure = Failure(reason="device_unavailable", message=str(exc),
                          suggestions=exc.suggestions)
    except GpuUnavailable as exc:
        traceback.print_exc()
        failure = Failure(reason="gpu_unavailable", message=gpu_unavailable_message(str(exc)),
                          suggestions=GPU_UNAVAILABLE_SUGGESTIONS)
    except Exception as exc:
        traceback.print_exc()
        if type(exc).__name__ == "OutOfMemoryError":
            share = gpu_memory.use() if gpu_memory is not None else None
            failure = Failure(
                reason="gpu_out_of_memory",
                message="The GPU ran out of memory." + (
                    f" The job could use {share.budget_bytes / 1024**3:.3g} GB of the GPU's "
                    f"{share.card_bytes / 1024**3:.3g} GB." if share is not None else ""),
                suggestions=(f"If the GPU has room, give each job more GPU memory with qcw "
                             f"targets set {bundle.target} --gpu-memory <GB>.",
                             "Use a smaller k-mesh or a smaller cell.",
                             "Re-run with device = \"cpu\".",
                             "Run on a target with a larger GPU."))
        else:
            failure = Failure(reason="engine_error", message=f"{type(exc).__name__}: {exc}",
                              suggestions=("See output/engine.log for the traceback.",))
    if failure is not None:
        fields = {k: v for k, v in fields.items() if k in KEPT_ON_FAILURE}
    warnings = list(fields.pop("warnings", ()))
    if resolved.kmesh_capped:
        mesh = " × ".join(str(n) for n in resolved.value("kmesh"))
        warnings.append(f"The k-mesh was limited to {mesh}: the k-point density asked for more "
                        "than 12 points along a direction. Set kmesh to use a denser mesh.")
    changed = symmetry_warning(fields.get("space_group_initial"), fields.get("space_group_final"))
    if changed is not None:
        warnings.append(changed)
    fields["relaxation_trajectory"] = tuple(fields.get("relaxation_trajectory", ()))
    try:
        main = devices.main if devices else None
        provenance = PeriodicProvenance(
            workbench_version=__version__, engine_versions=versions, **runs_in_fields(image),
            engine_variant=_image_variant() if isinstance(image, EngineImage) else None,
            task=resolved.task, settings=resolved.settings, settings_band_gap=resolved.band_gap,
            device=main.device if main else None, gpu=main.gpu if main else None,
            gpu_mode=main.gpu_mode if main else None,
            device_reason=main.reason if main else None,
            device_warning=fallback_warning(requested, devices) if devices else None,
            engine_patches=patches, memory=job_engine_memory(),
            gpu_memory=gpu_memory.use() if gpu_memory is not None else None,
            pseudopotential=resolved.value("pseudopotential"), basis=resolved.value("basis"),
            kmesh=resolved.value("kmesh"), smearing=resolved.value("smearing"), **engine,
            ase_version=versions.get("ase"), spglib_version=versions.get("spglib"),
            structure_hash=structure.content_hash, target=bundle.target, route=bundle.route,
            actor=bundle.actor, started_at=started, finished_at=datetime.now(UTC))
        result = PeriodicResult(
            result_id=new_id(), job_id=bundle.job_id,
            status="failed" if failure else "completed", failure=failure,
            warnings=tuple(warnings), phase=phase_of(structure), provenance=provenance, **fields)
        write_result(out / RESULT_FILE, result)
    except Exception:
        traceback.print_exc()
        return 1
    return 2 if failure else 0
