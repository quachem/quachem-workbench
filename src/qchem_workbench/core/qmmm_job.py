"""A QM/MM job's record and its files (QM/MM design, "The QM/MM job").

A QM/MM job is a calculation without a molecule: JobSpec.calculation holds the quantum region's
resolved calculation, and JobSpec.qmmm holds the setup, the QM/MM settings and the SHA-256 of
the files the job folder keeps beside it: the ProteinSystem as qmmm/system.json and, for a
system from the researcher's own topology, the Amber topology as qmmm/topology.prmtop. The
bundle carries the same files and the setup as qmmm/setup.json.
"""

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .calculation import ResolvedCalculation
from .errors import InputError
from .protein import ProteinSystem
from .qmmm import (
    QmmmRequest,
    QmmmSetup,
    ResolvedQmmm,
    check_setup,
    metal_note,
    open_shell_metal_note,
    resolve_qmmm,
)
from .script import sha256_hex
from .setting import ResolvedSetting

QMMM_DIR = "qmmm"
SYSTEM_FILE, SETUP_FILE, TOPOLOGY_FILE = "system.json", "setup.json", "topology.prmtop"
# Provisional limits that fit the HTTP API's request limit: a 20,000-atom system is about 3 MB
# of JSON, and Amber topologies of that size are a few MB.
MAX_SYSTEM_BYTES = 12 * 1024 * 1024
MAX_TOPOLOGY_BYTES = 10 * 1024 * 1024
# QmmmFile has a field called bytes, which hides the built-in type inside its class body.
Data = bytes


class QmmmFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def of(cls, name: str, data: Data) -> "QmmmFile":
        return cls(name=name, bytes=len(data), sha256=sha256_hex(data))

    def check(self, data: Data | None, job_id: str) -> Data:
        if data is None:
            raise ValueError(f"the file {self.name} of QM/MM job {job_id} is missing")
        if len(data) != self.bytes or sha256_hex(data) != self.sha256:
            raise ValueError(f"the file {self.name} of QM/MM job {job_id} does not match the "
                             "SHA-256 recorded when the job was submitted")
        return data


class QmmmJob(BaseModel):
    """The QM/MM part of a job record and bundle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    setup: QmmmSetup
    settings: dict[str, ResolvedSetting]
    system: QmmmFile
    topology: QmmmFile | None = None
    # The standing metal note, when the quantum region holds a metal.
    metal_note: str | None = None
    # The warning for a high-spin transition metal in the quantum region (core/qmmm.py).
    open_shell_note: str | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def _names(self) -> "QmmmJob":
        if self.system.name != SYSTEM_FILE:
            raise ValueError(f"the system file is recorded as {SYSTEM_FILE}")
        if self.topology is not None and self.topology.name != TOPOLOGY_FILE:
            raise ValueError(f"the topology file is recorded as {TOPOLOGY_FILE}")
        return self

    def resolved(self, calculation: ResolvedCalculation) -> ResolvedQmmm:
        return ResolvedQmmm(calculation=calculation, settings=self.settings)

    def files(self, inputs: Mapping[str, bytes], job_id: str) -> dict[str, bytes]:
        """The job's bundle files by their path, each checked against its recorded SHA-256."""
        files = {f"{QMMM_DIR}/{SYSTEM_FILE}": self.system.check(inputs.get(SYSTEM_FILE), job_id),
                 f"{QMMM_DIR}/{SETUP_FILE}": (self.setup.model_dump_json(indent=2)
                                              + "\n").encode("utf-8")}
        if self.topology is not None:
            files[f"{QMMM_DIR}/{TOPOLOGY_FILE}"] = self.topology.check(
                inputs.get(TOPOLOGY_FILE), job_id)
        return files

    def recorded_files(self) -> tuple[QmmmFile, ...]:
        return (self.system,) + ((self.topology,) if self.topology is not None else ())


def prepare_qmmm_job(system_data: bytes, setup: QmmmSetup, request: QmmmRequest,
                     topology: bytes | None = None, source: str = "the job input"
                     ) -> tuple[ResolvedQmmm, QmmmJob, ProteinSystem, dict[str, bytes]]:
    """Check a QM/MM submission and build its record: the system must be a ProteinSystem, the
    setup must pass check_setup with the request's movable radius, and a topology comes exactly
    when the system's force field is amber-prmtop, with the SHA-256 the system records. Ligands
    without van der Waals parameters get them from Sage 2.3.0 (core/sage_vdw.py) here, because
    RDKit is part of the application and not of the engine. Returns the resolved settings, the
    job record, the system and the files the job folder keeps, by name. Raises InputError with
    every problem."""
    if len(system_data) > MAX_SYSTEM_BYTES:
        raise InputError(f"{source}: the system file is {len(system_data)} bytes, and a QM/MM "
                         f"job takes at most {MAX_SYSTEM_BYTES} bytes")
    try:
        system = ProteinSystem.model_validate_json(system_data)
    except ValueError as exc:
        raise InputError(f"{source}: the system file is not a ProteinSystem record: {exc}"
                         ) from exc
    if system.force_field.name == "amber-prmtop":
        if topology is None:
            raise InputError(f"{source}: the system uses an Amber topology, so the [qmmm] table "
                             "needs topology = \"<file>.prmtop\"")
        if len(topology) > MAX_TOPOLOGY_BYTES:
            raise InputError(f"{source}: the topology file is {len(topology)} bytes, and a "
                             f"QM/MM job takes at most {MAX_TOPOLOGY_BYTES} bytes")
        if sha256_hex(topology) != system.force_field.prmtop_sha256:
            raise InputError(f"{source}: the topology file's SHA-256 is not the one the system "
                             "records")
    elif topology is not None:
        raise InputError(f"{source}: the system uses {system.force_field.name}, so the [qmmm] "
                         "table takes no topology")
    if any(not ligand.vdw for ligand in system.ligands):
        system = with_ligand_vdw(system)
        system_data = (system.model_dump_json(indent=1) + "\n").encode("utf-8")
    resolved = resolve_qmmm(request)
    problems = check_setup(system, setup,
                           movable_radius=resolved.value("movable_radius_angstrom"))
    if problems:
        raise InputError(f"{source}: the QM/MM setup cannot run: " + " ".join(problems))
    files = {SYSTEM_FILE: system_data}
    if topology is not None:
        files[TOPOLOGY_FILE] = topology
    job = QmmmJob(setup=setup, settings=resolved.settings,
                  system=QmmmFile.of(SYSTEM_FILE, system_data),
                  topology=QmmmFile.of(TOPOLOGY_FILE, topology) if topology is not None else None,
                  metal_note=metal_note(system, setup),
                  open_shell_note=open_shell_metal_note(system, setup))
    return resolved, job, system, files


def with_ligand_vdw(system: ProteinSystem) -> ProteinSystem:
    """The system with Sage van der Waals parameters on every ligand that has none."""
    from .sage_vdw import assign_vdw

    ligands = []
    for ligand in system.ligands:
        if ligand.vdw:
            ligands.append(ligand)
            continue
        members = system.ligand_atoms(ligand)
        local = {index: k for k, index in enumerate(members)}
        bonds = [(local[a], local[b], order) for a, b, order in ligand.bond_orders]
        vdw = assign_vdw([system.atoms[i].element for i in members], ligand.formal_charges, bonds)
        ligands.append(ligand.model_copy(update={"vdw": vdw}))
    return system.model_copy(update={"ligands": tuple(ligands)})
