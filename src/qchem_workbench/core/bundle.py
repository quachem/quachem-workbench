import json
import os
import re
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .calculation import ResolvedCalculation
from .molecule import Molecule, format_xyz
from .periodic import PeriodicJob
from .prepare import PrepareJob
from .qmmm_job import QmmmJob
from .script import ScriptJob, sha256_hex

BUNDLE_FILE = "bundle.json"
OUTPUT_DIR = "output"
RESULT_FILE = "result.json"
LOG_FILE = "engine.log"
# A Docker image ID or registry digest: the algorithm and 64 lower-case hexadecimal digits.
DIGEST_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")
# A script job's bundle also holds its script, its input files and, when it has a molecule, the
# molecule as structure.xyz and structure.json, each in its own folder.
SCRIPT_DIR, INPUTS_DIR, STRUCTURE_DIR = "script", "inputs", "structure"
STRUCTURE_XYZ, STRUCTURE_JSON = "structure.xyz", "structure.json"
# A script job writes its files in output/files, and the runner keeps its output in
# output/script.log.
FILES_DIR, SCRIPT_LOG = "files", "script.log"


def check_job_contents(molecule: Molecule | None, calculation: ResolvedCalculation | None,
                       script: ScriptJob | None, qmmm: QmmmJob | None = None,
                       prepare: PrepareJob | None = None,
                       periodic: PeriodicJob | None = None) -> None:
    """A job holds a calculation, a script, a protein preparation or a periodic calculation. A
    calculation needs a molecule, except in a QM/MM job, whose calculation is its quantum
    region's and whose system is in its own files."""
    if periodic is not None:
        if any(x is not None for x in (calculation, script, molecule, qmmm, prepare)):
            raise ValueError("a periodic job holds only its crystal and its periodic settings")
        return
    if prepare is not None:
        if calculation is not None or script is not None or molecule is not None or qmmm:
            raise ValueError("a preparation job holds only its preparation")
        return
    if (calculation is None) == (script is None):
        raise ValueError("a job holds either a calculation or a script, and not both")
    if qmmm is not None:
        if calculation is None or molecule is not None:
            raise ValueError("a QM/MM job holds the quantum region's calculation and no "
                             "molecule")
        return
    if calculation is not None and molecule is None:
        raise ValueError("a calculation job needs a molecule")


def structure_files(molecule: Molecule) -> dict[str, bytes]:
    """The molecule as XYZ text, with its name, charge and multiplicity on the comment line
    (qcw_script reads them there outside the workbench), and as JSON."""
    data = {"elements": list(molecule.elements),
            "coordinates_angstrom": [list(row) for row in molecule.coordinates_angstrom],
            "charge": molecule.charge, "multiplicity": molecule.multiplicity,
            "name": molecule.name}
    comment = " ".join(filter(None, [
        molecule.name, f"charge={molecule.charge}", f"multiplicity={molecule.multiplicity}"]))
    xyz = format_xyz(comment, molecule.elements, molecule.coordinates_angstrom)
    return {STRUCTURE_XYZ: xyz.encode("utf-8"),
            STRUCTURE_JSON: (json.dumps(data, indent=2) + "\n").encode("utf-8")}


def write_bundle_files(directory: Path, files: Mapping[str, bytes]) -> None:
    """Write each file at its relative POSIX path under `directory`, readable by everyone
    (mode 0o644). A file that is already there with the same bytes stays, so a job that starts
    again writes its bundle again; a file with other bytes raises FileExistsError."""
    for name, data in files.items():
        parts = PurePosixPath(name).parts
        if (not parts or "\\" in name or ":" in name or PurePosixPath(name).is_absolute()
                or any(part in ("", ".", "..") for part in parts)):
            raise ValueError(f"the bundle file name {name!r} is not a relative path inside the "
                             "bundle")
        path = directory.joinpath(*parts)
        if path.exists():
            if path.read_bytes() != data:
                raise FileExistsError(f"{path} is already in the bundle with other contents")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "xb") as fh:
            fh.write(data)
        os.chmod(path, 0o644)


class EngineImage(BaseModel):
    model_config = ConfigDict(frozen=True)

    reference: str
    digest: str

    @field_validator("digest")
    @classmethod
    def _sha256(cls, value: str) -> str:
        if not DIGEST_PATTERN.fullmatch(value):
            raise ValueError("the engine image digest must have the form sha256:<64 lower-case "
                             f"hexadecimal digits>, got {value!r}")
        return value


class EngineEnvironment(BaseModel):
    """The host's own Python environment, which runs a job on a target with runtime "cluster"
    in place of the engine image (docs/decisions.md, "Cluster software on Slurm"). The bundle
    names the modules and the environment the job script loads; the runner adds the
    interpreter, the Python version and every installed package with its version, which the
    result records."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    modules: tuple[str, ...] = ()
    path: str = Field(min_length=1, description="The venv or conda environment, or the folder "
                      "of the shared module's Python, an absolute path on the host.")
    kind: Literal["venv", "conda", "module"] = "venv"
    setup: Literal["cluster", "uv", "module", "own"] | None = Field(default=None, description=(
        "How the environment was made: cluster (the workbench's setup from the cluster's "
        "python module and packages), uv (the workbench's setup with uv, its own Python and "
        "the engine image's locked packages), module (a module the cluster's operators "
        "installed for every user) or own (an environment the researcher named). "
        "None for results from before the workbench recorded it."))
    python: str | None = Field(default=None, description="The interpreter that ran the job.")
    python_version: str | None = None
    # Every installed Python distribution, lower-case name -> version.
    packages: dict[str, str] = Field(default_factory=dict)

    @property
    def pyscf_version(self) -> str | None:
        return self.packages.get("pyscf")

    def describe(self) -> str:
        """The environment in one phrase, for messages and the methods paragraph."""
        modules = f" after module load {' '.join(self.modules)}" if self.modules else ""
        if self.kind == "module":
            python = f", Python {self.python_version}" if self.python_version else ""
            return f"the cluster's module {' '.join(self.modules)}{python}"
        made = " made with uv" if self.setup == "uv" else ""
        python = f", Python {self.python_version}" if self.python_version else ""
        return f"the {self.kind} {self.path}{made}{modules}{python}"


def check_runs_in(image: "EngineImage | None", environment: EngineEnvironment | None) -> None:
    """A job runs in exactly one of the engine image and the host's own environment."""
    if (image is None) == (environment is None):
        raise ValueError("a job names either the engine image or the host's environment, and "
                         "not both")


def runs_in(where: "EngineImage | EngineEnvironment") -> dict:
    """The bundle or provenance fields for an image or an environment."""
    if isinstance(where, EngineEnvironment):
        return {"image": None, "environment": where}
    return {"image": where, "environment": None}


def engine_key(provenance) -> str:
    """The key of the engine a result ran on, which fitted scale factors and validation runs
    are tied to: the image digest, or for the host's own environment "environment:" and the
    versions of its packages (docs/decisions.md, "Cluster software on Slurm")."""
    if provenance.image is not None:
        return provenance.image.digest
    packages = provenance.environment.packages
    return "environment:" + ",".join(f"{k}={v}" for k, v in sorted(packages.items()))


def runs_in_text(provenance) -> str:
    """Where a result ran, in words: the engine image and its digest, or the environment."""
    if provenance.image is not None:
        return f"the engine image {provenance.image.reference} ({provenance.image.digest})"
    return provenance.environment.describe()


class JobBundle(BaseModel):
    """Everything the runner needs for one job: one calculation on one molecule, or one script
    with its inputs and an optional molecule (the script's files are in the bundle's folders,
    from files())."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    job_id: str
    created_at: datetime
    molecule: Molecule | None
    calculation: ResolvedCalculation | None
    # Left out of bundle.json when None, so a calculation job's bundle keeps its earlier form.
    script: ScriptJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # A QM/MM job's setup, settings and files (core/qmmm_job.py); left out when None.
    qmmm: QmmmJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # A protein preparation's request and structure file (core/prepare.py); left out when None.
    prepare: PrepareJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # A periodic job's crystal or slab and its settings (core/periodic.py); left out when None.
    periodic: PeriodicJob | None = Field(default=None, exclude_if=lambda v: v is None)
    # The engine image, or for runtime "cluster" the host's environment; exactly one is set.
    image: EngineImage | None = None
    environment: EngineEnvironment | None = Field(default=None,
                                                  exclude_if=lambda v: v is None)
    target: str = "local"
    route: Literal["cli", "interface"] = "cli"
    actor: str | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> "JobBundle":
        check_job_contents(self.molecule, self.calculation, self.script, self.qmmm,
                           self.prepare, self.periodic)
        check_runs_in(self.image, self.environment)
        return self

    def files(self, inputs: Mapping[str, bytes]) -> dict[str, bytes]:
        """The script job's files by their path in the bundle: the script, each input file
        (checked against its recorded SHA-256) and the molecule's structure files. A QM/MM
        job's system, setup and topology (core/qmmm_job.py). Empty for a calculation job."""
        if self.qmmm is not None:
            return self.qmmm.files(inputs, self.job_id)
        if self.prepare is not None:
            return self.prepare.files(inputs, self.job_id)
        if self.script is None:
            return {}
        files = {f"{SCRIPT_DIR}/{self.script.name}": self.script.text.encode("utf-8")}
        for item in self.script.inputs:
            data = inputs.get(item.name)
            if data is None:
                raise ValueError(f"the input file {item.name} of job {self.job_id} is missing")
            if len(data) != item.bytes or sha256_hex(data) != item.sha256:
                raise ValueError(f"the input file {item.name} of job {self.job_id} does not "
                                 "match the SHA-256 recorded when the job was submitted")
            files[f"{INPUTS_DIR}/{item.name}"] = data
        if self.molecule is not None:
            for name, data in structure_files(self.molecule).items():
                files[f"{STRUCTURE_DIR}/{name}"] = data
        return files

    def write(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=False)
        path = directory / BUNDLE_FILE
        with open(path, "x", encoding="utf-8") as fh:
            fh.write(self.model_dump_json(indent=2))
        return path

    @classmethod
    def read(cls, directory: Path) -> "JobBundle":
        return cls.model_validate_json((directory / BUNDLE_FILE).read_text(encoding="utf-8"))
