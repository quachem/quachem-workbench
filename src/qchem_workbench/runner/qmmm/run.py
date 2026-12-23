"""Run a QM/MM job bundle (QM/MM design, "How it runs"): read the system, setup and topology
from the bundle's qmmm folder, check the setup again, build the classical system, run the single
point or the optimisation, and write a QmmmResult with the structures beside it:
output/system.pdb and output/system.cif (the whole system at the end) and
output/quantum-region.xyz (the quantum atoms and link atoms).
"""

import hashlib
import importlib.util
import os
import sys
import traceback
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
from ...core.engine_features import refusal as engine_refusal
from ...core.ids import new_id
from ...core.molecule import format_xyz
from ...core.progress import PROGRESS_FILE, ProgressWriter
from ...core.protein import ProteinSystem
from ...core.qmmm import check_setup
from ...core.qmmm_job import QMMM_DIR, SYSTEM_FILE, TOPOLOGY_FILE
from ...core.qmmm_result import (
    ForceFieldFile,
    QmmmEnergies,
    QmmmProvenance,
    QmmmResult,
    partition_hash,
    qmmm_warnings,
)
from ...core.result import Failure, write_result
from ..errors import CalculationFailed, DeviceUnavailable, GpuUnavailable

SYSTEM_PDB, SYSTEM_CIF, QUANTUM_XYZ = "system.pdb", "system.cif", "quantum-region.xyz"


def run_qmmm_bundle(bundle: JobBundle, image: EngineImage | EngineEnvironment,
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
        return _run(bundle, image, Path(bundle_dir), out)


def _force_field_files(system: ProteinSystem, files: tuple[str, ...],
                       topology: Path | None) -> tuple[ForceFieldFile, ...]:
    if topology is not None:
        return (ForceFieldFile(name=topology.name,
                               sha256=hashlib.sha256(topology.read_bytes()).hexdigest()),)
    from openmm import app

    data = Path(app.__file__).parent / "data"
    return tuple(ForceFieldFile(name=name, sha256=hashlib.sha256((data / name).read_bytes())
                                .hexdigest()) for name in files)


def _write_structures(out: Path, model, coords: np.ndarray, links: np.ndarray) -> None:
    from openmm import app, unit

    positions = (coords / 10) * unit.nanometer
    with open(out / SYSTEM_PDB, "w", encoding="utf-8") as fh:
        app.PDBFile.writeFile(model.mm.topology, positions, fh, keepIds=True)
    with open(out / SYSTEM_CIF, "w", encoding="utf-8") as fh:
        app.PDBxFile.writeFile(model.mm.topology, positions, fh, keepIds=True)
    elements = [model.elements[i] for i in model.quantum] + ["H"] * len(links)
    rows = [coords[i] for i in model.quantum] + list(links)
    (out / QUANTUM_XYZ).write_text(format_xyz("quantum region with link atoms", elements, rows),
                                   encoding="utf-8")


def _run(bundle: JobBundle, image, bundle_dir: Path, out: Path) -> int:
    from ..device import (
        GPU_ASSIGNED_VAR,
        apply_gpu_mode,
        choose_job_devices,
        cpu_fallback_warning,
        probe_gpu_detailed,
        start_gpu,
    )
    from ..engine import scf_properties
    from ..gpu_memory import request_from_environment
    from ..memory import job_engine_memory
    from ..patches import installed_patches
    from ..run import (
        _engine_versions,
        _image_variant,
        _needs_probe,
        gpu_unavailable_message,
        runs_in_fields,
    )
    from .mm import PLATFORM, build_mm_system, openmm_version
    from .optimise import optimise_qmmm
    from .total import QmmmModel

    started = datetime.now(UTC)
    calc, job = bundle.calculation, bundle.qmmm
    resolved = job.resolved(calc)
    requested = calc.value("device")
    progress = ProgressWriter(out / PROGRESS_FILE)
    folder = bundle_dir / QMMM_DIR
    system = ProteinSystem.model_validate_json((folder / SYSTEM_FILE).read_bytes())
    topology = folder / TOPOLOGY_FILE if job.topology is not None else None
    setup = job.setup
    from ...core.qmmm import movable_atoms

    movable = movable_atoms(system, setup, resolved.value("movable_radius_angstrom"))
    devices = None
    patches = ()
    failure: Failure | None = None
    fields: dict = {"scf_converged": None, "optimisation_converged": None}
    steps: list = []
    model = None
    warnings = qmmm_warnings(system, job.metal_note, job.open_shell_note)
    try:
        patches = installed_patches()
        problems = check_setup(system, setup,
                               movable_radius=resolved.value("movable_radius_angstrom"))
        if problems:
            raise CalculationFailed("qmmm_setup_invalid", " ".join(problems),
                                    suggestions=["Select the quantum region again in the 3D "
                                                 "editor."])
        unsupported = engine_refusal(calc, _engine_versions())
        if unsupported is None and importlib.util.find_spec("openmm") is None:
            # A cluster's own environment, or an engine image without the QM/MM layer.
            unsupported = ("QM/MM needs OpenMM, which this environment does not have; the "
                           "full engine images (cpu-full, gpu-full) carry it.")
        if unsupported is not None:
            raise CalculationFailed("engine_version_unsupported", unsupported)
        probe = probe_gpu_detailed() if _needs_probe(bundle) else None
        devices = choose_job_devices(requested, calc, probe.gpu if probe else None,
                                     probe_reason=probe.reason if probe else None,
                                     patches=patches)
        print(f"[qcw] device: {devices.ground.device} ({devices.ground.reason})")
        apply_gpu_mode(devices.first_gpu)
        if devices.first_gpu is not None:
            start_gpu(request_from_environment())
        progress.stage("optimisation" if calc.task == "opt" else "scf")
        mm = build_mm_system(system, topology)
        model = QmmmModel(system, setup, resolved, devices.ground.device, mm=mm)
        coords = model.coordinates
        if calc.task == "opt":
            fields["optimisation_trajectory"] = steps
            result = optimise_qmmm(model, progress)
            steps[:] = result.steps
            coords = result.coordinates
            fields["optimisation_converged"] = result.converged
            if not result.converged:
                raise CalculationFailed(
                    "optimisation_not_converged",
                    f"The QM/MM optimisation did not converge in {calc.value('opt_max_steps')} "
                    "steps.", suggestions=["Increase opt_max_steps.",
                                           "Restart from the last structure, which is saved "
                                           "with this failed result."],
                    last_energy_hartree=result.energy)
            progress.stage("final_scf")
        evaluation = model.evaluate(coords)
        fields["scf_converged"] = True
        parts = evaluation.parts
        dispersion = evaluation.mf.scf_summary.get("dispersion")
        fields["energies"] = QmmmEnergies(
            total_hartree=parts.total, embedded_quantum_hartree=parts.embedded_quantum,
            classical_hartree=parts.classical,
            classical_environment_hartree=parts.classical_environment,
            quantum_classical_lj_hartree=parts.quantum_classical_lj,
            boundary_bonded_hartree=parts.boundary_bonded,
            dispersion_hartree=None if dispersion is None else float(dispersion))
        fields["orbitals"] = scf_properties(evaluation.mf)[1]
        fields["final_movable_coordinates_angstrom"] = tuple(
            tuple(float(c) for c in coords[i]) for i in movable)
        fields["link_atoms_angstrom"] = tuple(tuple(float(c) for c in p)
                                              for p in evaluation.links)
        _write_structures(out, model, coords, evaluation.links)
    except CalculationFailed as exc:
        suggestions = tuple(exc.suggestions)
        if exc.reason == "scf_not_converged" and job.open_shell_note:
            suggestions += ("The quantum region holds a high-spin transition metal; check its "
                            "charge and multiplicity against the metal's oxidation and spin "
                            "state.",)
        failure = Failure(reason=exc.reason, message=exc.message,
                          suggestions=suggestions,
                          last_energy_hartree=exc.last_energy_hartree)
        if exc.reason == "scf_not_converged":
            fields["scf_converged"] = False
    except DeviceUnavailable as exc:
        failure = Failure(reason="device_unavailable", message=str(exc),
                          suggestions=exc.suggestions)
    except GpuUnavailable as exc:
        traceback.print_exc()
        failure = Failure(reason="gpu_unavailable", message=gpu_unavailable_message(str(exc)))
    except Exception as exc:
        traceback.print_exc()
        reason = "gpu_out_of_memory" if type(exc).__name__ == "OutOfMemoryError" \
            else "engine_error"
        failure = Failure(reason=reason, message=f"{type(exc).__name__}: {exc}",
                          suggestions=("See output/engine.log for the traceback.",))
    if failure is not None:
        fields.pop("energies", None)
        fields.pop("orbitals", None)
    fields["optimisation_trajectory"] = tuple(steps)
    try:
        versions = _engine_versions()
        try:
            versions["openmm"] = openmm_version()
        except Exception:  # OpenMM missing: the failure above says so
            pass
        provenance = QmmmProvenance(
            workbench_version=__version__, engine_versions=versions, **runs_in_fields(image),
            engine_variant=_image_variant() if isinstance(image, EngineImage) else None,
            task=str(calc.task), settings=calc.settings, settings_qmmm=job.settings,
            device=devices.ground.device if devices else None,
            gpu=devices.ground.gpu if devices else None,
            gpu_mode=devices.ground.gpu_mode if devices else None,
            device_reason=devices.ground.reason if devices else None,
            device_warning=cpu_fallback_warning(
                requested, devices, gpu_assigned=os.environ.get(GPU_ASSIGNED_VAR) == "1")
            if devices else None,
            engine_patches=patches, memory=job_engine_memory(),
            force_field=system.force_field.name,
            force_field_files=_force_field_files(system, model.mm.force_field_files, topology)
            if model is not None else (),
            openmm_version=versions.get("openmm"), openmm_platform=PLATFORM,
            system_hash=system.content_hash(), system_origin=system.origin,
            protonation=system.protonation, boundary_scheme=resolved.value("boundary_charges"),
            boundary_bonds=tuple(model.boundary) if model is not None else (),
            link_ratio=resolved.value("link_ratio"), quantum_atoms=setup.quantum_atoms,
            movable_atoms=tuple(movable), charge=setup.charge,
            multiplicity=setup.multiplicity, target=bundle.target, route=bundle.route,
            actor=bundle.actor, started_at=started, finished_at=datetime.now(UTC))
        result = QmmmResult(
            result_id=new_id(), job_id=bundle.job_id,
            status="failed" if failure else "completed", failure=failure,
            warnings=tuple(warnings),
            partition_hash=partition_hash(system, setup.quantum_atoms,
                                          resolved.value("boundary_charges"), movable),
            provenance=provenance, **fields)
        write_result(out / RESULT_FILE, result)
    except Exception:
        traceback.print_exc()
        return 1
    return 2 if failure else 0
