"""Validation jobs, run through the workbench's own command line and service so results carry
provenance.

Each job is one ``qcw run`` of a one-molecule input file against the suite's own service (see
service.py). A job's folder is named by a key computed from its input file, the workbench
version and the engine image digest, and the ``qcw.run.v1`` document that ``qcw run --json``
printed is saved in it, so a run that stops
part-way resumes where it stopped and never repeats a finished job.
"""

import hashlib
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .. import __version__
from ..core.bundle import OUTPUT_DIR, RESULT_FILE, engine_key
from ..core.molecule import Molecule
from ..core.result import Result, read_result

ACTOR = "validation-suite"
RUN_DOCUMENT = "qcw-run.json"
INPUT_FILE = "input.toml"
# The folder of the one project that holds every validation job in the suite's service home.
PROJECT_FOLDER = "validation-jobs"
# qcw run exit codes: 0 every job completed, 3 a job failed. Both leave a result. qcw jobs wait
# exits with the same codes.
_FINISHED_CODES = (0, 3)
# The states of a job an earlier session submitted that a resumed session follows instead of
# submitting the job again.
_FOLLOWED_STATES = ("queued", "submitted", "running", "finished", "failed")
# The failure reason of a job that a run with --devices left for another run.
NOT_RUN = "not-run"
# Tier B jobs can run for hours, so a job is cut off only after two days by default.
DEFAULT_TIMEOUT_S = 48 * 3600
# How long a child that was sent Ctrl-C gets to cancel its own container before it is killed.
GRACE_S = 60


class JobRunError(Exception):
    """qcw run could not run a job (an input error, the engine or the service is unavailable, or
    the job used another engine image than the pinned one)."""


def _toml_value(value: object, name: str = "value") -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"setting {name!r} is {value!r}; TOML input needs a finite number")
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=True)
    raise TypeError(f"cannot write {value!r} as a TOML value")


@dataclass(frozen=True)
class JobSpec:
    """One calculation on one molecule.

    ``molecule`` is either a Molecule (written as inline XYZ with its charge) or a SMILES
    string, which qcw run embeds with the workbench's fixed seed.
    """

    tier: str
    label: str
    molecule: Molecule | str
    calculation: tuple[tuple[str, object], ...]  # sorted (key, value) pairs of [calculation]
    # Sorted (key, value) pairs of [calculation.uv_vis], [calculation.nmr] and [calculation.ts],
    # each None for a job without that table.
    uv_vis: tuple[tuple[str, object], ...] | None = None
    nmr: tuple[tuple[str, object], ...] | None = None
    ts: tuple[tuple[str, object], ...] | None = None

    @property
    def device(self) -> str | None:
        """The device the job asks for, or None when it names none."""
        value = dict(self.calculation).get("device")
        return None if value is None else str(value)

    @staticmethod
    def make(tier: str, label: str, molecule: Molecule | str, uv_vis: dict | None = None,
             nmr: dict | None = None, ts: dict | None = None, **calculation) -> "JobSpec":
        return JobSpec(tier, label, molecule, tuple(sorted(calculation.items())),
                       None if uv_vis is None else tuple(sorted(uv_vis.items())),
                       None if nmr is None else tuple(sorted(nmr.items())),
                       None if ts is None else tuple(sorted(ts.items())))

    def input_toml(self) -> str:
        lines = ["# Written by the qchem-workbench validation suite.", "[calculation]"]
        lines += [f"{key} = {_toml_value(value, key)}" for key, value in self.calculation]
        for step, settings in (("uv_vis", self.uv_vis), ("nmr", self.nmr), ("ts", self.ts)):
            if settings is not None:
                lines += ["", f"[calculation.{step}]"]
                lines += [f"{key} = {_toml_value(value, key)}" for key, value in settings]
        lines += ["", "[[molecule]]", f"name = {_toml_value(self.label)}"]
        if isinstance(self.molecule, str):
            lines.append(f"smiles = {_toml_value(self.molecule)}")
        else:
            lines.append(f"charge = {self.molecule.charge}")
            lines.append(f"multiplicity = {self.molecule.multiplicity}")
            lines += ['xyz = """', self.molecule.to_xyz().rstrip("\n"), '"""']
        return "\n".join(lines) + "\n"

    def key(self, image_digest: str, version: str | None = None) -> str:
        # The workbench version is part of the key because it decides how qcw builds a job. The
        # host GPU model is not (docs/decisions.md): provenance records it with each result.
        # validation/batch.py passes the version its runs folder was planned with.
        text = f"{image_digest}\n{version or __version__}\n{self.input_toml()}"
        return hashlib.sha256(text.encode()).hexdigest()[:20]


@dataclass(frozen=True)
class JobOutcome:
    spec: JobSpec
    status: Literal["completed", "failed"]
    directory: Path
    result: Result | None  # None when the engine stopped without writing a result
    failure: dict | None


def job_problems(outcomes: dict[str, JobOutcome], *, check_device: bool = True) -> list[str]:
    """Why jobs cannot be compared: failed, no result, wrong device, or not converged.

    The keys of ``outcomes`` name the jobs in the messages. With ``check_device`` the key is
    also the device the job was asked for, and a result from another device is a problem.
    Tiers that compare energies and not devices pass ``check_device=False``.
    """
    problems = []
    for name, outcome in outcomes.items():
        result = outcome.result
        if outcome.status != "completed" or result is None:
            if result is None and (outcome.failure or {}).get("reason") == "not_run":
                # A job planned by validation/batch.py that has no outcome yet.
                problems.append(f"the {name} job has not run yet")
                continue
            failure = outcome.failure
            if failure is None and result is not None and result.failure is not None:
                failure = {"reason": result.failure.reason, "message": result.failure.message}
            detail = ""
            if failure:
                detail = ": " + ": ".join(str(failure[k]) for k in ("reason", "message")
                                          if failure.get(k))
            problems.append(f"the {name} job {outcome.status}{detail}")
            continue
        if check_device and result.provenance.device != name:
            problems.append(f"the {name} job ran on {result.provenance.device}")
        problems += [f"the {name} result has {field} False"
                     for field in ("scf_converged", "optimisation_converged")
                     if getattr(result, field) is False]
    return problems


def _interrupt(proc: "subprocess.Popen") -> None:
    """Send the child what Ctrl-C would, so qcw run cancels its own jobs."""
    try:
        if sys.platform == "win32":
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            proc.send_signal(signal.SIGINT)
    except OSError:
        pass  # the child has already exited


def _stop(proc: "subprocess.Popen", grace_s: float) -> None:
    """Interrupt the child, give it grace_s to finish its cancel path, then kill it."""
    _interrupt(proc)
    try:
        proc.communicate(timeout=grace_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()


class Children:
    """The ``qcw run`` children running at once, so Ctrl-C in the suite can stop every one of
    them (a child in a process group of its own does not receive the console's Ctrl-C)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._procs: set = set()  # the running Popen objects

    def add(self, proc: "subprocess.Popen") -> None:
        with self._lock:
            self._procs.add(proc)

    def discard(self, proc: "subprocess.Popen") -> None:
        with self._lock:
            self._procs.discard(proc)

    def stop_all(self, grace_s: float = GRACE_S) -> None:
        """Interrupt every running child as Ctrl-C would, give them grace_s together to cancel
        their jobs, then kill any that still run."""
        with self._lock:
            procs = list(self._procs)
        for proc in procs:
            _interrupt(proc)
        for proc in procs:
            try:
                proc.wait(timeout=grace_s)
            except subprocess.TimeoutExpired:
                proc.kill()


def run_command(args: list[str], timeout_s: float = DEFAULT_TIMEOUT_S,
                grace_s: float = GRACE_S, env: dict | None = None,
                children: Children | None = None) -> subprocess.CompletedProcess:
    """Run args and capture its output.

    ``timeout_s`` defaults to 48 hours because tier B jobs can run for hours. When it passes,
    the child is interrupted as Ctrl-C would, given ``grace_s`` seconds to cancel its container,
    then killed, and subprocess.TimeoutExpired is raised. A KeyboardInterrupt in this process
    stops the child the same way before it is re-raised. ``env`` replaces the child's
    environment (the suite's service home is set there). ``children`` holds the child while it
    runs, so another thread can stop it.
    """
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", creationflags=flags,
                            env={**(os.environ if env is None else env), "PYTHONUTF8": "1"})
    if children is not None:
        children.add(proc)
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        _stop(proc, grace_s)
        raise
    finally:
        if children is not None:
            children.discard(proc)
    return subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)


def _write_atomically(path: Path, text: str) -> None:
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, suffix=".part",
                                         encoding="utf-8") as fh:
            tmp = Path(fh.name)
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        raise


class QcwRunner:
    """Runs JobSpecs with ``qcw run --json`` through the workbench service.

    A saved outcome is reused when its job folder and result can still be read. A saved failed
    outcome is run again only when ``retry_failed`` is set (True for every failure, or the set
    of failure reasons to run again), and at most once per session.
    ``run`` may be called from several threads at once (validation/parallel.py).
    """

    def __init__(self, runs_dir: Path, image: str, image_digest: str,
                 command: Callable[[list[str]], subprocess.CompletedProcess] | None = None,
                 log: Callable[[str], None] = print, timeout_s: float = DEFAULT_TIMEOUT_S,
                 retry_failed: bool | frozenset[str] = False, env: dict | None = None,
                 target: str = "local",
                 devices: frozenset[str] | None = None):
        self.runs_dir = Path(runs_dir).resolve()
        self.image = image
        self.image_digest = image_digest
        self.timeout_s = timeout_s
        self.env = env
        self.target = target
        # With ``devices`` (run --devices), a job that asks for another device is not run: it
        # reads as failed with the reason NOT_RUN, unless an earlier session saved its outcome.
        self.devices = devices
        # The labels of those jobs, for the run's summary.
        self.not_run: set[str] = set()
        self.children = Children()
        self.command = command or (lambda args: run_command(args, self.timeout_s, env=self.env,
                                                            children=self.children))
        self.log = log
        self.retry_failed = retry_failed
        # What the results report about where they ran, for the report's environment section.
        self.environment: dict = {}
        # Jobs this runner ran and jobs it reused from an earlier session, and each used job's
        # own (started_at, finished_at) from its result's provenance, keyed by job key.
        self.jobs_run = 0
        self.jobs_reused = 0
        self.job_times: dict[str, tuple] = {}
        # Each used job's tier and label, keyed by job key, for the per-job times.
        self.job_names: dict[str, str] = {}
        # The keys of the jobs this session ran, which are never run twice in one session.
        self._ran: set[str] = set()
        # The service's jobs that earlier sessions submitted to this runs folder, by name; read
        # once, at the first job this session would submit (_earlier_job).
        self._earlier: dict[str, dict] | None = None
        self._lock = threading.RLock()

    def folder(self, spec: JobSpec) -> Path:
        return self.runs_dir / spec.tier / spec.key(self.image_digest)

    def run(self, spec: JobSpec) -> JobOutcome:
        outcome = self.reusable(spec)
        if outcome is not None:
            left = outcome.failure is not None and outcome.failure.get("reason") == NOT_RUN
            if not left and not self.ran(spec):
                with self._lock:
                    self.jobs_reused += 1
            return outcome
        return self.execute(spec)

    def ran(self, spec: JobSpec) -> bool:
        """True when this session ran the job."""
        with self._lock:
            return spec.key(self.image_digest) in self._ran

    def reusable(self, spec: JobSpec) -> JobOutcome | None:
        """The saved outcome of the job when it can be used without running the job, else None.
        Nothing is counted, so a planning pass (validation/parallel.py) can ask freely."""
        document = self._saved_document(self.folder(spec) / RUN_DOCUMENT)
        outcome = None if document is None else self._outcome(spec, document)
        if outcome is not None and (outcome.status == "completed" or self.ran(spec)
                                    or not self._retries(outcome.failure)):
            return outcome
        if not self.runs_here(spec):
            with self._lock:
                self.not_run.add(f"{spec.tier} {spec.label}")
            return JobOutcome(spec, "failed", self.folder(spec), None, {
                "reason": NOT_RUN, "message": f"this run runs only {', '.join(sorted(
                    self.devices or ()))} jobs; a run with --devices including "
                    f"{spec.device} runs it"})
        return None

    def runs_here(self, spec: JobSpec) -> bool:
        """False when ``devices`` leaves out the device the job asks for. A job that names no
        device runs wherever the target puts it."""
        return self.devices is None or spec.device is None or spec.device in self.devices

    def execute(self, spec: JobSpec) -> JobOutcome:
        """Run the job with qcw run and save its document, whatever was saved before. A job
        that an earlier session submitted and did not save, because it was stopped while the
        job ran, is followed with qcw jobs wait instead of being submitted again."""
        folder = self.folder(spec)
        document_path = folder / RUN_DOCUMENT
        folder.mkdir(parents=True, exist_ok=True)
        (folder / INPUT_FILE).write_text(spec.input_toml(), encoding="utf-8")
        earlier = self._earlier_job(spec)
        if earlier is not None and earlier["state"] in ("finished", "failed"):
            self.log(f"using {spec.tier} {spec.label}, which an earlier session submitted")
            document = self._document_of(earlier)
        elif earlier is not None:
            self.log(f"following {spec.tier} {spec.label}, which an earlier session submitted")
            waited = self._qcw_json(spec, ["jobs", "wait", earlier["job_id"], "--json"])
            document = self._document_of(waited["jobs"][0])
        else:
            self.log(f"running {spec.tier} {spec.label}")
            document = self._qcw_json(spec, [
                "run", str(folder / INPUT_FILE), "--out", str(self.runs_dir / PROJECT_FOLDER),
                "--target", self.target, "--actor", ACTOR, "--no-approval-wait", "--json"])
        if not self._well_formed(document):
            raise JobRunError(f"the job run printed an unexpected document for {spec.label}")
        job = document["jobs"][0]
        try:
            job["directory"] = Path(job["directory"]).relative_to(self.runs_dir).as_posix()
        except ValueError:
            pass  # outside the runs folder: keep the path as printed
        # Read the outcome before saving the document, so a job that ran on another image
        # (_check_image) or left no readable result is never saved as this job's outcome.
        outcome = self._outcome(spec, document)
        if outcome is None:
            raise JobRunError(f"the job run for {spec.label} left no readable job folder or result")
        _write_atomically(document_path, json.dumps(document, indent=2))
        with self._lock:
            self._ran.add(spec.key(self.image_digest))
            self.jobs_run += 1
        return outcome

    def _qcw_json(self, spec: JobSpec, words: list[str]) -> dict:
        """The JSON document a qcw command printed for the job; a JobRunError when it did not
        finish the job (exit codes other than 0 and 3) or printed no JSON."""
        args = [sys.executable, "-m", "qchem_workbench.cli.main", *words]
        try:
            proc = self.command(args)
        except subprocess.TimeoutExpired as error:
            raise JobRunError(f"the job run for {spec.label} passed its timeout of "
                              f"{self.timeout_s:g} s and was stopped") from error
        if proc.returncode == 130:
            raise KeyboardInterrupt
        if proc.returncode not in _FINISHED_CODES:
            raise JobRunError(f"the job run exited with code {proc.returncode} for "
                              f"{spec.label}: {proc.stdout.strip() or proc.stderr.strip()}")
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as error:
            raise JobRunError(f"the job run output for {spec.label} is not valid JSON: "
                              f"{error}") from error

    def _earlier_job(self, spec: JobSpec) -> dict | None:
        """The newest job named like the spec that an earlier session submitted to this runs
        folder's project and that was not cancelled, or None. The image its result names is
        checked as for any job (_check_image)."""
        with self._lock:
            if self._earlier is None:
                self._earlier = {}
                project = (self.runs_dir / PROJECT_FOLDER).resolve()
                listed = self._qcw_json(spec, ["jobs", "list", "--all", "--json"])
                for job in listed.get("jobs", []):  # newest first
                    try:
                        inside = Path(job["bundle_dir"]).resolve().is_relative_to(project)
                    except (KeyError, TypeError, OSError):
                        inside = False
                    if (inside and job.get("actor") == ACTOR
                            and job.get("state") in _FOLLOWED_STATES
                            and self._same_image(job)):
                        self._earlier.setdefault(job["name"], []).append(job)
            candidates = self._earlier.pop(spec.label, [])
        job = next((j for j in candidates if self._same_input(j, spec)), None)
        if job is not None and job["state"] == "failed" and self._retries(job.get("failure")):
            return None
        return job

    def _retries(self, failure: dict | None) -> bool:
        """True when ``retry_failed`` asks to run a job that failed this way again: every
        failure for True, or only the failure reasons it names."""
        if isinstance(self.retry_failed, frozenset):
            return (failure or {}).get("reason") in self.retry_failed
        return bool(self.retry_failed)

    @staticmethod
    def _same_input(job: dict, spec: JobSpec) -> bool:
        """True when the job's record (job.json) holds every setting the spec's input file
        sets, with the same value: a job of the same name from a run whose input differed
        (for example another number of states) is a different job. A record that cannot be
        read is not followed."""
        try:
            record = json.loads((Path(job["bundle_dir"]).parent / "job.json").read_text(
                encoding="utf-8"))["calculation"]
            settings = record["settings"]
            for key, value in spec.calculation:
                recorded = record["task"] if key == "task" else settings[key]["value"]
                if recorded != value:
                    return False
            for step, given in (("uv_vis", spec.uv_vis), ("nmr", spec.nmr), ("ts", spec.ts)):
                for key, value in given or ():
                    if record[step][key]["value"] != value:
                        return False
        except (OSError, ValueError, KeyError, TypeError):
            return False
        return True

    def _same_image(self, job: dict) -> bool:
        """False when the job's bundle names another engine image than the pinned one: a job
        of the same name from a run on an earlier image is a different job. A bundle that does
        not name its image yet (a queued job) is followed, and its result is checked."""
        try:
            bundle = json.loads((Path(job["bundle_dir"]) / "bundle.json").read_text(
                encoding="utf-8"))
            digest = bundle["image"]["digest"]
        except (OSError, ValueError, KeyError, TypeError):
            return True
        return digest == self.image_digest

    @staticmethod
    def _document_of(job: dict) -> dict:
        """A qcw.run.v1 document for a job the service lists, as qcw run would print it."""
        completed = job.get("state") == "finished" and job.get("outcome") == "completed"
        failure = job.get("failure") or (None if completed else {
            "reason": job.get("outcome_reason") or job.get("outcome") or job.get("state"),
            "message": f"the job ended as {job.get('outcome') or job.get('state')}"})
        return {"schema": "qcw.run.v1", "jobs": [{
            "job_id": job.get("job_id"), "molecule": job.get("name"),
            "directory": job["bundle_dir"], "status": "completed" if completed else "failed",
            "failure": failure}]}

    @staticmethod
    def _well_formed(document: object) -> bool:
        if not isinstance(document, dict) or document.get("schema") != "qcw.run.v1":
            return False
        jobs = document.get("jobs")
        if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
            return False
        job = jobs[0]
        return isinstance(job.get("directory"), str) and job.get("status") in (
            "completed", "failed")

    def _saved_document(self, path: Path) -> dict | None:
        """The saved qcw.run.v1 document, or None when it is missing or unusable."""
        if not path.is_file():
            return None
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            document = None
        if not self._well_formed(document):
            self.log(f"ignoring unusable saved document {path}; running the job again")
            return None
        return document

    def _outcome(self, spec: JobSpec, document: dict) -> JobOutcome | None:
        """The outcome the document describes, or None when its folder or result is gone."""
        job = document["jobs"][0]
        directory = Path(job["directory"])
        if not directory.is_absolute():
            directory = self.runs_dir / directory
        status = job["status"]
        result_path = directory / OUTPUT_DIR / RESULT_FILE
        result = None
        try:
            if not directory.is_dir():
                raise FileNotFoundError(directory)
            if result_path.is_file():
                result = read_result(result_path)
            elif status == "completed":
                raise FileNotFoundError(result_path)
        except Exception as error:  # a missing, partly written or corrupt result
            self.log(f"saved {status} job for {spec.label} is unusable ({error}); "
                     "running it again")
            return None
        if result is not None:
            self._check_image(spec, result)
            with self._lock:
                self._record_environment(result)
                key = spec.key(self.image_digest)
                self.job_times[key] = (result.provenance.started_at,
                                       result.provenance.finished_at)
                self.job_names[key] = f"{spec.tier} {spec.label}"
        return JobOutcome(spec, status, directory, result, job.get("failure"))

    def _check_image(self, spec: JobSpec, result: Result) -> None:
        """The job's provenance must name the pinned image; a job that ran on another image
        (a moved tag, a service with another setting) must not enter the results."""
        used = engine_key(result.provenance)
        if used != self.image_digest:
            raise JobRunError(f"the job for {spec.label} ran on the engine image {used}, not "
                              f"the pinned image {self.image_digest}")

    def _record_provisional(self, provenance) -> None:
        """Collect each setting a job resolved by default or by method that the workbench marks
        provisional, with its source, from the job's provenance."""
        method = provenance.settings["method"].value
        found = self.environment.setdefault("provisional_settings", [])
        for name, setting in sorted(provenance.settings.items()):
            if not setting.provisional or setting.origin == "user":
                continue
            for entry in found:
                if (entry["setting"], entry["value"], entry["source"]) == (
                        name, setting.value, setting.source):
                    if method not in entry["methods"]:
                        entry["methods"] = sorted(entry["methods"] + [method])
                    break
            else:
                found.append({"setting": name, "value": setting.value,
                              "source": setting.source, "methods": [method]})

    def _record_environment(self, result: Result) -> None:
        p = result.provenance
        env = self.environment
        env.setdefault("workbench_version", p.workbench_version)
        env.setdefault("engine_versions", p.engine_versions)
        env.setdefault("image", p.image.model_dump())
        # Every compute target and every GPU the used jobs ran on, so that a run resumed on
        # another machine reports all of them. "target" lists the distinct targets, comma
        # separated; "gpu" and "gpu_mode" keep the first GPU for readers of older results.
        env["target"] = ", ".join(sorted({*env.get("target", "").split(", "), p.target} - {""}))
        self._record_provisional(p)
        if p.gpu is not None:
            env.setdefault("gpu", p.gpu.model_dump())
            env.setdefault("gpu_mode", p.gpu_mode)
            gpu = {**p.gpu.model_dump(), "mode": p.gpu_mode}
            if gpu not in env.setdefault("gpus", []):
                env["gpus"].append(gpu)
