"""The crystals of a periodic job file: reading a [[crystal]] entry from a CIF, POSCAR, extended
XYZ or structure record file, or from the lattice and atoms written out, and writing a job's
structure as a file. The formats are the editor's (cif.py, poscar.py, extxyz.py)."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath

import numpy as np
from pydantic import ValidationError

from ..core.cell import to_cartesian
from ..core.crystal import BULK, SLAB, PeriodicStructure, StructureOrigin
from ..core.elastic import strain_components, strain_tensor
from ..core.elastic_sets import (
    ElasticConstantsRequest,
    ElasticSymmetry,
    elastic_force_threshold,
    elastic_settings,
    elastic_symmetry,
    strain_text,
    strain_values,
)
from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from ..core.eos_sets import (
    EquationOfStateRequest,
    eos_settings,
    percent_text,
    volume_fractions,
)
from ..core.errors import InputError
from ..core.inputfile import CrystalSpec, JobInput, crystal_file
from ..core.magnetism import (
    MagnetismRequest,
    StartingMoments,
    given_moments,
    orders_to_compare,
    symmetry_labels,
)
from ..core.molecule import StructureRecord
from ..core.periodic import (
    PeriodicJob,
    PeriodicRequest,
    PeriodicTask,
    prepare_periodic_job,
)
from ..core.setting import ResolvedSetting
from ..editor.errors import FileError
from ..editor.files import VASP_NAMES
from ..editor.structure import Structure, from_record
from ..runner.periodic.symmetry import forces_vanish
from .cif import read_cif, write_cif
from .extxyz import read_extxyz, write_extxyz
from .poscar import read_poscar, write_poscar

WRITERS: dict[str, Callable[[Structure], str]] = {
    "cif": write_cif, "poscar": write_poscar, "extxyz": write_extxyz}
SUFFIXES = {"cif": ".cif", "poscar": ".vasp", "extxyz": ".extxyz"}


def _message(exc: ValidationError) -> str:
    return "; ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())


def _record(structure: Structure) -> StructureRecord:
    return StructureRecord(
        name=structure.name, elements=structure.elements,
        coordinates_angstrom=structure.coordinates, charge=structure.charge,
        multiplicity=structure.multiplicity, lattice=structure.lattice, pbc=structure.pbc,
        groups=structure.groups or None)


def read_crystal_file(name: str, data: bytes) -> tuple[StructureRecord, StructureOrigin]:
    """The one structure of a crystal file and where it came from. The format follows the file's
    name; InputError when the file is not a crystal or holds several."""
    path = PurePosixPath(name)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{name} is not UTF-8 text: {exc}") from exc
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            record = StructureRecord.model_validate_json(text)
            return record, StructureOrigin(source_format="built", source_name=name)
        if suffix == ".cif":
            source, found = "cif", read_cif(text, path.stem).structures
        elif suffix in (".vasp", ".poscar") or path.name.upper().startswith(VASP_NAMES):
            source, found = "poscar", read_poscar(text).structures
        elif suffix == ".extxyz":
            source, found = "extxyz", read_extxyz(text, path.stem).structures
        else:
            raise InputError(f"{name} is not a crystal file; a [[crystal]] table reads .cif, "
                             "POSCAR or CONTCAR, .vasp, .extxyz and .json files")
    except FileError as exc:
        raise InputError(f"{name}: {exc}") from exc
    except ValidationError as exc:
        raise InputError(f"{name} is not a structure record: {_message(exc)}") from exc
    if len(found) != 1:
        raise InputError(f"{name} holds {len(found)} structures; a [[crystal]] table takes one")
    return _record(found[0]), StructureOrigin(
        source_format=source, source_name=name, source_sha256=hashlib.sha256(data).hexdigest())


def build_crystal(spec: CrystalSpec, data: bytes | None, source: str) -> PeriodicStructure:
    """The structure of a [[crystal]] entry; `data` is its file's content. An entry's own name,
    fixed atoms and slab flag take the place of the file's."""
    try:
        if spec.file is not None:
            record, origin = read_crystal_file(spec.file, data or b"")
            if record.lattice is None:
                raise InputError(f"{spec.file} has no lattice, so it is not a crystal")
            structure = {
                "lattice_vectors_angstrom": record.lattice, "periodic": record.periodic,
                "elements": record.elements,
                "coordinates_angstrom": record.coordinates_angstrom, "charge": record.charge,
                "multiplicity": record.multiplicity, "origin": origin,
                "fixed_atoms": record.annotations().group("fixed") or (),
                "name": record.name or PurePosixPath(spec.file).stem,
                "parent_hash": record.parent_hash}
        else:
            rows = [row[1:] for row in spec.atoms]
            if spec.fractional:
                rows = [tuple(float(x) for x in r) for r in to_cartesian(rows, spec.lattice)]
            structure = {"lattice_vectors_angstrom": spec.lattice, "periodic": BULK,
                         "elements": [normalise_symbol(row[0]) for row in spec.atoms],
                         "coordinates_angstrom": rows, "name": spec.name,
                         "origin": StructureOrigin(source_format="built")}
        if spec.name is not None:
            structure["name"] = spec.name
        if spec.slab is not None:
            structure["periodic"] = SLAB if spec.slab else BULK
        if spec.fixed_atoms is not None:
            structure["fixed_atoms"] = spec.fixed_atoms
        return PeriodicStructure.model_validate(structure)
    except ValidationError as exc:
        raise InputError(f"{source}: the crystal {spec.name or spec.file or ''} cannot run: "
                         f"{_message(exc)}") from exc
    except InputError as exc:
        raise InputError(f"{source}: {exc}") from exc


def _without(structure: PeriodicStructure, keep: list[int], name: str) -> PeriodicStructure:
    fixed = [k for k, i in enumerate(keep) if i in structure.fixed_atoms]
    return PeriodicStructure.model_validate({
        **structure.model_dump(), "name": name,
        "elements": [structure.elements[i] for i in keep],
        "coordinates_angstrom": [structure.coordinates_angstrom[i] for i in keep],
        "fixed_atoms": fixed, "parent_hash": structure.content_hash})


def adsorption_jobs(structure: PeriodicStructure, adsorbate: tuple[int, ...],
                    request: PeriodicRequest, source: str) -> list[PeriodicJob]:
    """The three jobs of an adsorption energy: the slab with its adsorbate, the slab alone and
    the adsorbate alone in the same cell, all with the same settings."""
    count = len(structure.elements)
    chosen = sorted(set(adsorbate))
    if chosen and not 0 <= chosen[0] <= chosen[-1] < count:
        raise InputError(f"{source}: adsorbate_atoms names an atom outside 0 to {count - 1}")
    rest = [i for i in range(count) if i not in chosen]
    if not chosen or not rest:
        raise InputError(f"{source}: adsorbate_atoms must name some of the atoms, and not all")
    if not structure.is_slab:
        raise InputError(f"{source}: an adsorption energy needs a slab (slab = true)")
    name = structure.name or "slab"
    try:
        parts = (("combined", structure.model_copy(update={"name": f"{name} with adsorbate"})),
                 ("slab", _without(structure, rest, f"{name} alone")),
                 ("adsorbate", _without(structure, chosen, f"{name} adsorbate")))
    except ValidationError as exc:
        raise InputError(f"{source}: a part of the adsorption set cannot run: "
                         f"{_message(exc)}") from exc
    if request.pw_cutoff_hartree is None:
        # The parts hold different elements, and their energies are subtracted, so all three use
        # the cutoff of the whole.
        whole = prepare_periodic_job(parts[0][1], request).resolved.settings
        shared = {key: whole[key] for key in ("pw_cutoff_hartree", "force_cutoff_hartree")}
        jobs = [(role, prepare_periodic_job(s, request)) for role, s in parts]
        return [job.model_copy(update={"role": role, "resolved": job.resolved.model_copy(update={
            "settings": {**job.resolved.settings, **shared}})})
                for role, job in jobs]
    return [prepare_periodic_job(s, request).model_copy(update={"role": role})
            for role, s in parts]


@dataclass(frozen=True)
class EquationOfStatePlan:
    """The jobs of an equation of state, smallest volume first, with each one's volume as a
    fraction of the crystal's, and the settings of the [equation_of_state] table."""

    jobs: tuple[PeriodicJob, ...]
    fractions: tuple[float, ...]
    settings: dict[str, ResolvedSetting]


def _with_settings(job: PeriodicJob, **settings: ResolvedSetting) -> PeriodicJob:
    return job.model_copy(update={"resolved": job.resolved.model_copy(update={
        "settings": {**job.resolved.settings, **settings}})})


def _with_mesh(job: PeriodicJob, mesh: ResolvedSetting, capped: bool) -> PeriodicJob:
    job = _with_settings(job, kmesh=mesh)
    return job.model_copy(update={"resolved": job.resolved.model_copy(update={
        "kmesh_capped": capped})})


def _scaled(structure: PeriodicStructure, fraction: float, name: str) -> PeriodicStructure:
    """The crystal at a fraction of its volume, its cell and atoms scaled evenly."""
    scale = fraction ** (1 / 3)
    return structure.moved(
        [[x * scale for x in row] for row in structure.coordinates_angstrom],
        [[x * scale for x in row] for row in structure.lattice_vectors_angstrom],
    ).model_copy(update={"name": f"{name}, {percent_text(fraction)} volume"})


def equation_of_state_plan(structure: PeriodicStructure, eos: EquationOfStateRequest,
                           request: PeriodicRequest, source: str,
                           magnetism: StartingMoments | None = None) -> EquationOfStatePlan:
    """One job for each volume, all with the same settings, the same starting moments and the
    same k-mesh: the mesh that the k-point density gives at the smallest volume, which needs the
    most points."""
    if structure.is_slab:
        raise InputError(f"{source}: an equation of state takes no slab, because the vacuum "
                         "would count as part of the volume")
    free = not forces_vanish(structure.lattice_vectors_angstrom,
                             structure.fractional_coordinates(),
                             symmetry_labels(
                                 [ATOMIC_NUMBER[e] for e in structure.elements],
                                 None if magnetism is None else magnetism.atom_moments))
    settings = eos_settings(eos, free)
    task = PeriodicTask.RELAX_ATOMS if settings["relax_atoms"].value else PeriodicTask.SINGLE_POINT
    request = PeriodicRequest.model_validate({**request.model_dump(), "task": task})
    fractions = volume_fractions(settings["points"].value, settings["range_percent"].value)
    name = structure.name or structure.reduced_formula
    try:
        cells = [_scaled(structure, f, name) for f in fractions]
    except ValidationError as exc:
        raise InputError(f"{source}: the crystal cannot run at every volume: "
                         f"{_message(exc)}") from exc
    jobs = [prepare_periodic_job(cell, request, magnetism) for cell in cells]
    if request.kmesh is None:
        smallest = jobs[0].resolved
        mesh = smallest.settings["kmesh"]
        mesh = mesh.model_copy(update={"source": mesh.source.replace(
            "each cell length", "each cell length at the smallest volume", 1)})
        jobs = [_with_mesh(job, mesh, smallest.kmesh_capped) for job in jobs]
    return EquationOfStatePlan(jobs=tuple(jobs), fractions=fractions, settings=settings)


@dataclass(frozen=True)
class ElasticConstantsPlan:
    """The jobs of a set of elastic constants, with the strained component (1 to 6, in Voigt's
    order) and the strain of each, the starting crystal's symmetry and the settings of the
    [elastic_constants] table."""

    jobs: tuple[PeriodicJob, ...]
    strains: tuple[tuple[int, float], ...]
    symmetry: ElasticSymmetry
    settings: dict[str, ResolvedSetting]


def _strained(structure: PeriodicStructure, symmetry: ElasticSymmetry, component: int,
              strain: float, name: str) -> PeriodicStructure:
    """The crystal with its cell and atoms multiplied by 1 + ε, where ε is given in the axes of
    the conventional cell and the crystal keeps its own orientation."""
    axes = np.array(symmetry.axes)
    change = np.eye(3) + axes.T @ strain_tensor(component, strain) @ axes
    return structure.moved(
        np.array(structure.coordinates_angstrom) @ change,
        np.array(structure.lattice_vectors_angstrom) @ change,
    ).model_copy(update={"name": f"{name}, {strain_text(component, strain)}"})


def elastic_constants_plan(structure: PeriodicStructure, elastic: ElasticConstantsRequest,
                           request: PeriodicRequest, source: str) -> ElasticConstantsPlan:
    """Four strained cells for each strain component that the crystal's symmetry needs. Every job
    relaxes the atoms in its fixed cell, with the same settings and the k-mesh of the starting
    crystal, which keeps that crystal's symmetry."""
    if structure.is_slab:
        raise InputError(f"{source}: elastic constants take no slab, because the stress would "
                         "count the vacuum as part of the crystal")
    if structure.fixed_atoms:
        raise InputError(f"{source}: elastic constants take no fixed atoms, because every atom "
                         "must be free to follow the strain")
    try:
        symmetry = elastic_symmetry(structure)
    except ValueError as exc:
        raise InputError(f"{source}: the symmetry that elastic constants need is missing: "
                         f"{exc}") from exc
    settings = elastic_settings(elastic)
    own_threshold = request.force_threshold_ev_per_angstrom is not None
    request = PeriodicRequest.model_validate({
        **request.model_dump(), "task": PeriodicTask.RELAX_ATOMS})
    strains = tuple((c, e) for c in strain_components(symmetry.constants())
                    for e in strain_values(settings["max_strain_percent"].value))
    name = structure.name or structure.reduced_formula
    try:
        cells = [_strained(structure, symmetry, c, e, name) for c, e in strains]
    except ValidationError as exc:
        raise InputError(f"{source}: the crystal cannot run at every strain: "
                         f"{_message(exc)}") from exc
    jobs = [prepare_periodic_job(cell, request) for cell in cells]
    if not own_threshold:
        jobs = [_with_settings(job, force_threshold_ev_per_angstrom=elastic_force_threshold())
                for job in jobs]
    if request.kmesh is None:
        start = prepare_periodic_job(structure, request).resolved
        mesh = start.settings["kmesh"]
        mesh = mesh.model_copy(update={"source": mesh.source.replace(
            "each cell length", "each cell length of the starting crystal", 1)})
        jobs = [_with_mesh(job, mesh, start.kmesh_capped) for job in jobs]
    return ElasticConstantsPlan(jobs=tuple(jobs), strains=strains, symmetry=symmetry,
                                settings=settings)


def magnetic_order_jobs(structure: PeriodicStructure, magnetism: MagnetismRequest,
                        request: PeriodicRequest) -> list[PeriodicJob]:
    """One job for each magnetic order, in the same cell with the same settings."""
    name = structure.name or structure.reduced_formula
    return [prepare_periodic_job(structure.model_copy(update={"name": f"{name}, {order.order}"}),
                                 request, order)
            for order in orders_to_compare(magnetism, structure.elements)]


def periodic_plan(job: JobInput, device: str | None = None
                  ) -> tuple[list[PeriodicJob], EquationOfStatePlan | ElasticConstantsPlan | None]:
    """The jobs of a [periodic] job file: one for each [[crystal]] entry, three for an entry with
    adsorbate_atoms, one for each magnetic order of a comparison, or one for each volume of an
    equation of state or each strained cell of a set of elastic constants, whose plan comes with
    them. `device` replaces the table's device."""
    request, source = job.periodic, str(job.source_path)
    if device is not None:
        request = PeriodicRequest.model_validate({**request.model_dump(), "device": device})
    jobs: list[PeriodicJob] = []
    for spec in job.crystals:
        data = crystal_file(job, spec) if spec.file is not None else None
        structure = build_crystal(spec, data, source)
        try:
            if spec.adsorbate_atoms is not None:
                jobs += adsorption_jobs(structure, spec.adsorbate_atoms, request, source)
                continue
            if job.magnetism is not None and job.magnetism.compare_orders:
                return magnetic_order_jobs(structure, job.magnetism, request), None
            moments = None if job.magnetism is None else StartingMoments(
                atom_moments=given_moments(job.magnetism, structure.elements))
            if job.equation_of_state is not None:
                plan = equation_of_state_plan(structure, job.equation_of_state, request, source,
                                              moments)
                return list(plan.jobs), plan
            if job.elastic_constants is not None:
                plan = elastic_constants_plan(structure, job.elastic_constants, request, source)
                return list(plan.jobs), plan
            jobs.append(prepare_periodic_job(structure, request, moments))
        except InputError as exc:
            if str(exc).startswith(source):
                raise
            raise InputError(f"{source}: {structure.name or 'the crystal'}: {exc}") from exc
    return jobs, None


def periodic_jobs(job: JobInput, device: str | None = None) -> list[PeriodicJob]:
    return periodic_plan(job, device)[0]


def write_crystal(structure: PeriodicStructure, format: str) -> str:
    """The structure as a P 1 CIF, a VASP 5 POSCAR or an extended XYZ file."""
    return WRITERS[format](from_record(structure.to_record()))
