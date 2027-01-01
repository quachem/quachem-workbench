"""Validation jobs run one by one, so that a Slurm cluster can run each as a batch job of its own
in a Python environment, without Docker or a workbench service.

The steps share one runs folder:

- ``plan`` asks the tiers of a profile which jobs they need, writes each job's input into
  ``<runs>/jobs/<key>/input.toml`` with the molecule's coordinates fixed (a SMILES is embedded
  once, here, so every engine computes the same structure), and lists the jobs that have no
  outcome yet in ``todo-cpu.txt`` and ``todo-gpu.txt``.
- ``run-jobs`` runs jobs from such a list in this environment (``python -m
  qchem_workbench.runner``) or, with ``--engine service``, through a workbench service and the
  engine image, as ``run`` does. Each job writes ``<runs>/jobs/<key>/outcome.json``.
- ``gather`` builds ``results-<profile>.json`` from the outcomes, as ``run`` would, and ``report``
  publishes it.

A tier whose later jobs depend on earlier results (tier C of NMR computes shieldings at the
structures its optimisations find) adds those jobs when ``plan`` runs again after the earlier
ones finish. A job's key comes from its tier's input and not from the engine, so jobs that ran
in different environments meet in one results file, and the report names each environment.
"""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from .. import __version__
from ..core.bundle import (
    OUTPUT_DIR,
    RESULT_FILE,
    EngineEnvironment,
    JobBundle,
    engine_key,
    runs_in_text,
)
from ..core.ids import new_id
from ..core.molecule import Molecule
from ..core.processes import hidden_window_options
from ..core.result import Result, read_result
from .jobs import INPUT_FILE, JobOutcome, JobSpec, _write_atomically

BATCH_SCHEMA = "qcw.validation-batch.v1"
PLAN_FILE = "plan.json"
JOBS_DIR = "jobs"
OUTCOME_FILE = "outcome.json"
SPEC_FILE = "job.json"
BUNDLE_DIR = "bundle"
TODO_FILES = {"cpu": "todo-cpu.txt", "gpu": "todo-gpu.txt"}
# A job's key is computed from its input with this in place of an engine digest, so the key does
# not depend on where the job runs.
KEY_SALT = "batch"
NOT_RUN = {"reason": "not_run", "message": "the job has no outcome in the runs folder yet"}


def batch_key(spec: JobSpec, version: str | None = None) -> str:
    """The job's folder name: its key with the workbench version the runs folder was planned
    with (plan.json), so a later workbench release still finds the jobs it planned."""
    return spec.key(KEY_SALT, version)


def planned_version(runs_dir: Path) -> str:
    """The workbench version a runs folder was first planned with, or this one's."""
    path = Path(runs_dir) / PLAN_FILE
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))["workbench_version"]
        except (ValueError, KeyError):
            pass
    return __version__


def spec_device(spec: JobSpec) -> str:
    """Where a job must run: "gpu" for a job that asks for the GPU, otherwise "cpu" (a job left
    on auto runs on the CPU of a host without a GPU)."""
    return "gpu" if dict(spec.calculation).get("device") == "gpu" else "cpu"


def fixed_molecule(spec: JobSpec) -> JobSpec:
    """The spec with its SMILES embedded into coordinates, as qcw run would embed it."""
    if not isinstance(spec.molecule, str):
        return spec
    from ..chem.materialise import build_molecules
    from ..core.inputfile import parse_job_input

    job = parse_job_input(spec.input_toml(), Path(INPUT_FILE))
    [molecule] = build_molecules(job)
    return replace(spec, molecule=molecule)


def engine_label(result: Result) -> str:
    """The engine key of a result (core/bundle.py), which fitted regressions are tied to: the
    image digest, or for a host environment "environment:" and its packages' versions."""
    return engine_key(result.provenance)


@dataclass(frozen=True)
class SuppliedCommit:
    """A package commit that results from before the runner recorded commits lack, supplied by
    hand for the jobs that ran in one environment, with where the value was read. ``gather``
    applies it only to results from that environment that record no commit for the package,
    and the results say so."""

    package: str
    commit: str
    environment: str  # the environment's path, as the results' provenance records it
    source: str

    def __post_init__(self):
        if not re.fullmatch(r"[0-9a-f]{40}", self.commit):
            raise ValueError(f"the supplied commit {self.commit!r} is not 40 lower-case "
                             "hexadecimal digits")
        if not self.source.strip():
            raise ValueError("say where the supplied commit was read")


class BatchRunner:
    """A runner for the tiers that answers each job from its saved outcome in the runs folder,
    and records the jobs that have none (``missing``), which ``plan`` writes out."""

    def __init__(self, runs_dir: Path, supplied: SuppliedCommit | None = None):
        self.runs_dir = Path(runs_dir).resolve()
        self.key_version = planned_version(self.runs_dir)
        self.image_digest = "batch"
        self.environment: dict = {}
        self.job_times: dict = {}
        self.jobs_run = 0
        self.jobs_reused = 0
        self.missing: list[JobSpec] = []
        self.engines: dict[str, str] = {}  # engine label -> where it ran, in words
        self._seen: set[str] = set()
        self.supplied = supplied
        self.supplied_to: set[str] = set()  # keys of the jobs the supplied commit was applied to

    def folder(self, spec: JobSpec) -> Path:
        return self.runs_dir / JOBS_DIR / self.key(spec)

    def key(self, spec: JobSpec) -> str:
        return batch_key(spec, self.key_version)

    def run(self, spec: JobSpec) -> JobOutcome:
        key = self.key(spec)
        folder = self.folder(spec)
        outcome = read_outcome(folder, spec)
        if outcome is None:
            if key not in self._seen:
                self.missing.append(spec)
            self._seen.add(key)
            return JobOutcome(spec, "failed", folder, None, dict(NOT_RUN))
        if key not in self._seen:
            self.jobs_reused += 1
            self._seen.add(key)
        if outcome.result is not None and self.supplied is not None:
            outcome = self._supply(key, outcome)
        if outcome.result is not None:
            self._record(outcome.result)
            self.job_times[key] = (outcome.result.provenance.started_at,
                                   outcome.result.provenance.finished_at)
        return outcome

    def _supply(self, key: str, outcome: JobOutcome) -> JobOutcome:
        s = self.supplied
        p = outcome.result.provenance
        if (p.environment is None or p.environment.path != s.environment
                or s.package in p.engine_commits):
            return outcome
        self.supplied_to.add(key)
        provenance = p.model_copy(update={"engine_commits": {**p.engine_commits,
                                                             s.package: s.commit}})
        return replace(outcome, result=outcome.result.model_copy(
            update={"provenance": provenance}))

    def _record(self, result: Result) -> None:
        p = result.provenance
        env = self.environment
        env.setdefault("workbench_version", p.workbench_version)
        env.setdefault("engine_versions", p.engine_versions)
        self.engines.setdefault(engine_label(result), runs_in_text(p))
        env["engines"] = [{"key": k, "where": v} for k, v in sorted(self.engines.items())]
        env["target"] = ", ".join(sorted({*env.get("target", "").split(", "), p.target} - {""}))
        if p.gpu is not None:
            gpu = {**p.gpu.model_dump(), "mode": p.gpu_mode}
            if gpu not in env.setdefault("gpus", []):
                env["gpus"].append(gpu)

    def digest(self) -> str:
        """The engine key the results carry: the one engine's, or every engine's joined."""
        return " + ".join(sorted(self.engines)) or "none"


def read_outcome(folder: Path, spec: JobSpec | None = None) -> JobOutcome | None:
    """The saved outcome of a job, or None when it has none or it cannot be read."""
    path = folder / OUTCOME_FILE
    if not path.is_file():
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        result_path = folder / saved["result"] if saved.get("result") else None
        result = read_result(result_path) if result_path is not None else None
    except Exception:  # a partly written or damaged outcome counts as no outcome
        return None
    if saved.get("status") not in ("completed", "failed"):
        return None
    if spec is None:
        spec = read_spec(folder)
    return JobOutcome(spec, saved["status"], folder, result, saved.get("failure"))


def write_job(folder: Path, spec: JobSpec, key: str | None = None) -> None:
    """Write a job's input (with fixed coordinates) and its description, once: a job already
    planned keeps the structure it was first given."""
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / INPUT_FILE).is_file() and (folder / SPEC_FILE).is_file():
        return
    fixed = fixed_molecule(spec)
    _write_atomically(folder / INPUT_FILE, fixed.input_toml())
    _write_atomically(folder / SPEC_FILE, json.dumps(
        {"tier": spec.tier, "label": spec.label, "device": spec_device(spec),
         "key": key or batch_key(spec)}, indent=2))


def read_spec(folder: Path) -> JobSpec:
    """The job a planned folder holds, rebuilt from its input file with fixed coordinates."""
    import tomllib

    described = json.loads((folder / SPEC_FILE).read_text(encoding="utf-8"))
    data = tomllib.loads((folder / INPUT_FILE).read_text(encoding="utf-8"))
    [entry] = data["molecule"]
    molecule = Molecule.from_xyz(entry["xyz"], charge=entry.get("charge", 0),
                                 multiplicity=entry.get("multiplicity", 1), name=entry["name"])
    calculation = dict(data["calculation"])
    uv_vis = calculation.pop("uv_vis", None)
    nmr = calculation.pop("nmr", None)
    ts = calculation.pop("ts", None)
    return JobSpec.make(described["tier"], described["label"], molecule, uv_vis=uv_vis, nmr=nmr,
                        ts=ts, **calculation)


def plan(profile, fetcher, tiers: tuple[str, ...], runs_dir: Path,
         uv_vis_device: str | None = None) -> dict:
    """Write every job the tiers need that has no outcome yet, and the to-do lists. Returns the
    plan document."""
    from .suite import run_profile

    runner = BatchRunner(runs_dir)
    run_profile(profile, fetcher, runner, tiers, uv_vis_device=uv_vis_device)
    runs = runner.runs_dir
    todo: dict[str, list[str]] = {"cpu": [], "gpu": []}
    jobs = []
    for spec in runner.missing:
        key = runner.key(spec)
        write_job(runner.folder(spec), spec, key)
        device = spec_device(spec)
        todo[device].append(key)
        jobs.append({"key": key, "tier": spec.tier, "label": spec.label, "device": device})
    for device, name in TODO_FILES.items():
        (runs / name).write_text("".join(f"{k}\n" for k in todo[device]), encoding="utf-8")
    document = {"schema": BATCH_SCHEMA, "profile": profile.name, "tiers": list(tiers),
                "workbench_version": runner.key_version, "rdkit_version": _rdkit_version(),
                "planned_at": datetime.now(UTC).isoformat(),
                "done": runner.jobs_reused, "to_do": jobs}
    _write_atomically(runs / PLAN_FILE, json.dumps(document, indent=2))
    return document


def gather(profile, fetcher, tiers: tuple[str, ...], runs_dir: Path,
           supplied: SuppliedCommit | None = None, uv_vis_device: str | None = None) -> dict:
    """The results document of the profile from the saved outcomes. A job without an outcome
    counts as failed with reason not_run, so the report lists it. ``supplied`` fills in a
    package commit that results from one environment lack, and the results record it."""
    from .suite import run_profile

    runner = BatchRunner(runs_dir, supplied)
    results = run_profile(profile, fetcher, runner, tiers, uv_vis_device=uv_vis_device)
    results["image_digest"] = runner.digest()
    results["batch"] = {"jobs_done": runner.jobs_reused, "jobs_not_run": len(runner.missing)}
    if supplied is not None:
        results["batch"]["supplied_commit"] = {
            "package": supplied.package, "commit": supplied.commit,
            "environment": supplied.environment, "source": supplied.source,
            "jobs": len(runner.supplied_to)}
    planned = runner.runs_dir / PLAN_FILE
    if planned.is_file():
        version = json.loads(planned.read_text(encoding="utf-8")).get("rdkit_version")
        # A plan written before the version was recorded has none, and is not compared.
        if version is not None and version != _rdkit_version():
            # Starting structures come from RDKit, so another version can give other inputs,
            # whose jobs then count as not run.
            results["batch"]["rdkit_warning"] = (
                f"the jobs were planned with RDKit {version} and gathered with RDKit "
                f"{_rdkit_version()}; plan and gather in the same environment")
    return results


def _rdkit_version() -> str | None:
    try:
        import rdkit
    except ImportError:
        return None
    return rdkit.__version__


def _host_environment() -> EngineEnvironment:
    """This interpreter's environment, as the job script of a cluster target describes it."""
    conda = os.environ.get("CONDA_PREFIX")
    kind = "conda" if conda and Path(conda).resolve() == Path(sys.prefix).resolve() else "venv"
    modules = tuple(m for m in os.environ.get("LOADEDMODULES", "").split(":") if m)
    return EngineEnvironment(modules=modules, path=sys.prefix, kind=kind, setup="own")


def _threads() -> str:
    return (os.environ.get("OMP_NUM_THREADS") or os.environ.get("SLURM_CPUS_PER_TASK")
            or str(os.cpu_count() or 1))


def run_on_host(folder: Path, spec: JobSpec, log=print) -> dict:
    """Run one planned job with this environment's runner; returns the outcome to save."""
    from ..chem.materialise import build_molecules
    from ..core.calculation import resolve
    from ..core.inputfile import parse_job_input
    from ..runner.run import (
        ENVIRONMENT_KIND_VAR,
        ENVIRONMENT_MODULES_VAR,
        ENVIRONMENT_PATH_VAR,
        ENVIRONMENT_SETUP_VAR,
    )

    job = parse_job_input((folder / INPUT_FILE).read_text(encoding="utf-8"), folder / INPUT_FILE)
    [molecule] = build_molecules(job)
    environment = _host_environment()
    bundle_dir = folder / BUNDLE_DIR
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)  # an earlier attempt that stopped part-way
    JobBundle(job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
              calculation=resolve(job.calculation), environment=environment,
              target="validation-batch", actor="validation-suite").write(bundle_dir)
    threads = _threads()
    env = {**os.environ, "PYTHONUTF8": "1", ENVIRONMENT_PATH_VAR: environment.path,
           ENVIRONMENT_KIND_VAR: environment.kind,
           ENVIRONMENT_MODULES_VAR: " ".join(environment.modules),
           ENVIRONMENT_SETUP_VAR: "own", "OMP_NUM_THREADS": threads,
           "MKL_NUM_THREADS": threads, "OPENBLAS_NUM_THREADS": threads}
    log(f"running {spec.tier} {spec.label} with {threads} threads on {platform.node()}")
    proc = subprocess.run([sys.executable, "-m", "qchem_workbench.runner", str(bundle_dir)],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", **hidden_window_options())
    result_path = bundle_dir / OUTPUT_DIR / RESULT_FILE
    if proc.returncode in (0, 2) and result_path.is_file():
        result = read_result(result_path)
        failure = None if result.failure is None else {
            "reason": result.failure.reason, "message": result.failure.message}
        return {"status": result.status, "result": result_path.relative_to(folder).as_posix(),
                "failure": failure}
    return {"status": "failed", "result": None,
            "failure": {"reason": "runner_error",
                        "message": f"the runner exited with code {proc.returncode}: "
                                   f"{proc.stdout.strip()[-2000:]}"}}


class ServiceEngine:
    """Runs planned jobs through a workbench service and the engine image (validation run's
    route), for the jobs that need the local GPU."""

    def __init__(self, runs_dir: Path, image: str, service_home: Path | None = None):
        self.runs_dir = Path(runs_dir).resolve()
        self.image = image
        self.service_home = service_home or self.runs_dir / "service-home"
        self._session = None
        self._runner = None

    def __enter__(self):
        from ..executors.local import LocalDockerExecutor
        from .jobs import QcwRunner
        from .service import ServiceSession

        digest = LocalDockerExecutor(self.image).image_reference().digest
        self._session = ServiceSession(self.service_home, self.image)
        session = self._session.__enter__()
        self._runner = QcwRunner(self.runs_dir / "service-jobs", self.image, digest,
                                 env=session.env)
        return self

    def __exit__(self, *exc):
        return self._session.__exit__(*exc)

    def run(self, folder: Path, spec: JobSpec, log=print) -> dict:
        outcome = self._runner.run(spec)
        result_path = outcome.directory / OUTPUT_DIR / RESULT_FILE
        return {"status": outcome.status,
                "result": os.path.relpath(result_path, folder) if outcome.result else None,
                "failure": outcome.failure}


def todo_keys(runs_dir: Path, list_file: Path, index: int | None, per_task: int) -> list[str]:
    """The keys of a to-do list, or the slice a Slurm array task takes: lines index*per_task to
    (index+1)*per_task - 1."""
    keys = [line.strip() for line in Path(list_file).read_text(encoding="utf-8").splitlines()
            if line.strip()]
    if index is None:
        return keys
    return keys[index * per_task:(index + 1) * per_task]


def run_jobs(runs_dir: Path, keys: list[str], engine=None, retry_failed: bool = False,
             log=print) -> int:
    """Run planned jobs by key. A job with a completed outcome is skipped, and one with a
    failed outcome too unless ``retry_failed``. Returns the number of jobs that failed."""
    runs = Path(runs_dir).resolve()
    failed = 0
    for key in keys:
        folder = runs / JOBS_DIR / key
        if not (folder / SPEC_FILE).is_file():
            raise FileNotFoundError(f"{folder} holds no planned job; run plan first")
        saved = read_outcome(folder)
        if saved is not None and (saved.status == "completed" or not retry_failed):
            log(f"{key}: already {saved.status}")
            failed += saved.status == "failed"
            continue
        spec = read_spec(folder)
        outcome = (engine.run(folder, spec, log) if engine is not None
                   else run_on_host(folder, spec, log))
        _write_atomically(folder / OUTCOME_FILE, json.dumps(outcome, indent=2))
        log(f"{key}: {outcome['status']}" + (
            f" ({outcome['failure']['reason']})" if outcome.get("failure") else ""))
        failed += outcome["status"] != "completed"
    return failed
