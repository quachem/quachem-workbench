"""FolderStorage: the one storage interface (spec section 4, Storage).

Every other part of the workbench reads and writes projects, job sets and jobs through this
class, so a shared or synchronised store can replace it later. The folders hold the data; the
index caches it for queries. projects.json, beside the index in the workbench's own data folder,
lists the registered project folders, so a lost index is rebuilt from that list.
"""

import json
import logging
import os
import shutil
import sqlite3
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..core.ids import is_plain_id, new_id
from ..core.prepare import PREPARE_DIR
from ..core.qmmm_job import QMMM_DIR
from ..core.script import sha256_hex
from ..jobs.model import EventRoute, JobEvent, JobSpec, JobStatus, Route
from ..jobs.statemachine import CorruptJobHistory, IllegalTransition, apply_event, fold
from .base import CorruptRecord, NotFound, ProjectExists, RebuildReport, StorageFull
from .eventlog import append_event, read_events
from .files import replace_text, write_new_text
from .index import Index, SetFacts
from .layout import (
    BUNDLE_DIR,
    EVENTS_FILE,
    INPUTS_FOLDER,
    JOB_FILE,
    JOBS_DIR,
    PROJECT_FILE,
    SETS_DIR,
    TMP_PREFIX,
    job_dir,
    set_file,
)
from .records import JobSetRecord, ProjectInfo, ProjectRecord

log = logging.getLogger("qchem_workbench.storage")


def utc_now() -> datetime:
    return datetime.now(UTC)


def _remove(path: Path) -> None:
    """Remove a temporary file or folder; a failure leaves a TMP_PREFIX name that every reader
    skips."""
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("the temporary %s could not be removed: %s", path, exc)


class FolderStorage:
    def __init__(self, index_path: Path, registry_path: Path, *,
                 clock: Callable[[], datetime] = utc_now):
        self._lock = threading.RLock()
        self._clock = clock
        self.registry_path = Path(registry_path)
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.index = Index(index_path)
        self.index_stale = self.index.recreated

    # The registry of project folders ------------------------------------------------------

    def _registry(self) -> list[dict[str, str]]:
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            return [{"project_id": str(e["project_id"]), "path": str(e["path"])}
                    for e in data["projects"]]
        except FileNotFoundError:
            return []
        except (ValueError, KeyError, TypeError) as exc:
            raise CorruptRecord(f"the list of registered projects, {self.registry_path}, cannot "
                                f"be read ({type(exc).__name__}: {exc}); restore it from a "
                                "backup, or move it aside and register each project folder "
                                "again") from exc

    def _save_registry(self, entries: list[dict[str, str]]) -> None:
        replace_text(self.registry_path, json.dumps({"schema_version": 1, "projects": entries},
                                                    indent=2))

    def _register(self, record: ProjectRecord, path: Path) -> None:
        entries = [e for e in self._registry() if e["project_id"] != record.project_id]
        entries.append({"project_id": record.project_id, "path": str(path)})
        self._save_registry(entries)
        self._index_write(self.index.upsert_project, record, path)

    # Projects -------------------------------------------------------------------------------

    def create_project(self, name: str, path: Path, *, route: Route,
                       actor: str | None = None) -> ProjectInfo:
        with self._lock:
            path = Path(path).resolve()
            if path.exists() and any(path.iterdir()):
                raise ProjectExists(f"{path} already exists and is not empty; choose a new "
                                    "folder, or register an existing project folder")
            for info in self.projects():
                if info.record.name.lower() == name.lower():
                    raise ProjectExists(f"a project named {info.record.name!r} already exists "
                                        f"({info.record.project_id})")
            record = ProjectRecord(project_id=new_id(), name=name, created_at=self._clock(),
                                   route=route, actor=actor)
            path.mkdir(parents=True, exist_ok=True)
            (path / JOBS_DIR).mkdir()
            (path / SETS_DIR).mkdir()
            write_new_text(path / PROJECT_FILE, record.model_dump_json(indent=2))
            self._register(record, path)
            return ProjectInfo(record=record, path=path, available=True)

    def register_project(self, path: Path) -> ProjectInfo:
        """Register an existing project folder, for example one that was moved or copied in."""
        with self._lock:
            path = Path(path).resolve()
            try:
                record = ProjectRecord.model_validate_json(
                    (path / PROJECT_FILE).read_text(encoding="utf-8"))
            except FileNotFoundError:
                raise NotFound(f"{path} holds no {PROJECT_FILE}, so it is not a project "
                               "folder") from None
            self._register(record, path)
            self._index_project(record, path, [])
            return ProjectInfo(record=record, path=path, available=True)

    def rename_project(self, name_or_id: str, new_name: str) -> ProjectInfo:
        """Change a project's name in its record (project.json) and in the index. The folder
        keeps its name. Another project's name, in any letter case, refuses the change."""
        with self._lock:
            info = self.find_project(name_or_id)
            for other in self.projects():
                if (other.record.project_id != info.record.project_id
                        and other.record.name.lower() == new_name.lower()):
                    raise ProjectExists(f"a project named {new_name} already exists")
            if not info.available:
                raise NotFound(f"the folder of project {info.record.name}, {info.path}, cannot "
                               "be found; register its new path first")
            record = info.record.model_copy(update={"name": new_name})
            replace_text(info.path / PROJECT_FILE, record.model_dump_json(indent=2))
            try:
                with self.index.transaction():
                    self.index.upsert_project(record, info.path)
            except sqlite3.Error as exc:
                self.index_stale = True
                log.warning("the search index could not be updated (%s); it will be rebuilt", exc)
            return ProjectInfo(record=record, path=info.path, available=True)

    def registered_projects(self) -> int:
        """How many project folders the registry lists, read without the index."""
        with self._lock:
            return len(self._registry())

    def projects(self) -> list[ProjectInfo]:
        with self._lock:
            records = {r.project_id: r for r, _ in self.index.project_rows()}
            out = []
            for entry in self._registry():
                path = Path(entry["path"])
                record = records.get(entry["project_id"])
                if record is None:
                    try:
                        record = ProjectRecord.model_validate_json(
                            (path / PROJECT_FILE).read_text(encoding="utf-8"))
                    except (OSError, ValidationError):
                        continue
                out.append(ProjectInfo(record=record, path=path,
                                       available=(path / PROJECT_FILE).is_file()))
            return sorted(out, key=lambda p: (p.record.created_at, p.record.project_id))

    def project(self, project_id: str) -> ProjectInfo:
        for info in self.projects():
            if info.record.project_id == project_id:
                return info
        raise NotFound(f"no project has the identifier {project_id}")

    def find_project(self, name_or_id: str) -> ProjectInfo:
        for info in self.projects():
            if name_or_id in (info.record.project_id, info.record.name) or (
                    info.record.name.lower() == name_or_id.lower()):
                return info
        raise NotFound(f"no project is named {name_or_id!r} or has that identifier")

    def project_path(self, project_id: str) -> Path:
        return self.project(project_id).path

    def project_paths(self) -> dict[str, Path]:
        """Every registered project's folder by project ID, read once."""
        return {info.record.project_id: info.path for info in self.projects()}

    def project_names(self) -> dict[str, str]:
        """Every registered project's name by project ID, read once."""
        return {info.record.project_id: info.record.name for info in self.projects()}

    # Jobs and sets --------------------------------------------------------------------------

    def create_jobs(self, specs: Sequence[JobSpec], job_set: JobSetRecord | None = None,
                    script_inputs: Mapping[str, bytes] | None = None) -> list[JobStatus]:
        """Write each job's folder and the set file, all or none. A script job's folder also
        holds its input files (`script_inputs`, by name), which script_inputs() reads back."""
        with self._lock:
            if not specs:
                return []
            project_ids = {s.project_id for s in specs}
            if len(project_ids) != 1:
                raise ValueError("the jobs of one submission belong to one project")
            root = self.project_path(project_ids.pop())
            # Everything that needs disk space is written under temporary names first: each
            # job folder, then the set file. Only then is each renamed into place, which needs
            # no space, so a full disk leaves none of the submission behind.
            staged: list[tuple[Path, Path]] = []  # (temporary, final)
            statuses = []
            try:
                for spec in specs:
                    final = job_dir(root, spec.job_id)
                    tmp = final.with_name(TMP_PREFIX + spec.job_id)
                    tmp.mkdir(parents=True)
                    staged.append((tmp, final))
                    write_new_text(tmp / JOB_FILE, spec.model_dump_json(indent=2))
                    if spec.script is not None:
                        self._write_script_inputs(tmp, spec, script_inputs or {})
                    if spec.qmmm is not None or spec.prepare is not None:
                        self._write_qmmm_files(tmp, spec, script_inputs or {})
                    created = JobEvent(seq=0, at=spec.created_at, kind="created",
                                       route=spec.route, actor=spec.actor)
                    append_event(tmp / EVENTS_FILE, created)
                    statuses.append(fold(spec, [created]))
                if job_set is not None:
                    final = set_file(root, job_set.set_id)
                    final.parent.mkdir(parents=True, exist_ok=True)
                    # The temporary name does not end in .json, so a rebuild never reads it.
                    tmp = final.with_name(f"{TMP_PREFIX}{job_set.set_id}.json.part")
                    staged.append((tmp, final))
                    write_new_text(tmp, job_set.model_dump_json(indent=2))
            except BaseException:
                for tmp, _ in staged:
                    _remove(tmp)
                raise
            done: list[tuple[Path, Path]] = []
            try:
                for tmp, final in staged:
                    if final.exists():
                        raise FileExistsError(final)
                    os.rename(tmp, final)
                    done.append((tmp, final))
            except BaseException:
                for tmp, final in reversed(done):
                    try:
                        os.rename(final, tmp)
                    except OSError as exc:  # must not replace the error being raised
                        log.error("%s could not be withdrawn after a failed submission: %s",
                                  final, exc)
                for tmp, _ in staged:
                    _remove(tmp)
                raise
            for spec, status in zip(specs, statuses, strict=True):
                self._index_write(self.index.upsert_job, spec, status)
            if job_set is not None:
                self._index_write(self.index.upsert_set, job_set)
            return statuses

    def create_set(self, record: JobSetRecord) -> None:
        """Write the file of a set whose jobs already exist in its project. The jobs' own
        records do not change."""
        with self._lock:
            root = self.project_path(record.project_id)
            final = set_file(root, record.set_id)
            final.parent.mkdir(parents=True, exist_ok=True)
            tmp = final.with_name(f"{TMP_PREFIX}{record.set_id}.json.part")
            try:
                write_new_text(tmp, record.model_dump_json(indent=2))
                os.rename(tmp, final)
            except BaseException:
                _remove(tmp)
                raise
            self._index_write(self.index.upsert_set, record)

    @staticmethod
    def _write_script_inputs(folder: Path, spec: JobSpec, inputs: Mapping[str, bytes]) -> None:
        """Write each input the script records, after checking it against its SHA-256."""
        if spec.script is None or not spec.script.inputs:
            return
        names = {item.name for item in spec.script.inputs}
        if set(inputs) != names:
            raise ValueError(f"the input files sent ({', '.join(sorted(inputs)) or 'none'}) are "
                             f"not those the script records ({', '.join(sorted(names))})")
        target = folder / INPUTS_FOLDER
        target.mkdir()
        for item in spec.script.inputs:
            data = inputs[item.name]
            if len(data) != item.bytes or sha256_hex(data) != item.sha256:
                raise ValueError(f"the input file {item.name} does not match its recorded "
                                 "SHA-256")
            with open(target / item.name, "xb") as fh:
                fh.write(data)

    @staticmethod
    def _write_qmmm_files(folder: Path, spec: JobSpec, files: Mapping[str, bytes]) -> None:
        """Write a QM/MM job's system and topology in its qmmm folder, after checking each
        against its recorded SHA-256."""
        target = folder / (QMMM_DIR if spec.qmmm is not None else PREPARE_DIR)
        target.mkdir()
        items = (spec.qmmm.recorded_files() if spec.qmmm is not None
                 else (spec.prepare.structure,))
        for item in items:
            data = item.check(files.get(item.name), spec.job_id)
            with open(target / item.name, "xb") as fh:
                fh.write(data)

    def script_inputs(self, job_id: str) -> dict[str, bytes]:
        """A script job's input files by name, each checked against the size and SHA-256 its
        job record holds; {} for a calculation job. A file that is missing or changed raises
        ValueError, which names it."""
        spec = self.spec(job_id)
        if spec.qmmm is not None or spec.prepare is not None:
            # A QM/MM job's system and topology, or a preparation's structure, each checked in
            # the same way.
            qmmm = spec.qmmm is not None
            folder = self.job_path(job_id) / (QMMM_DIR if qmmm else PREPARE_DIR)
            found = {}
            for item in (spec.qmmm.recorded_files() if qmmm else (spec.prepare.structure,)):
                path = folder / item.name
                found[item.name] = item.check(path.read_bytes() if path.is_file() else None,
                                              job_id)
            return found
        if spec.script is None:
            return {}
        folder = self.job_path(job_id) / INPUTS_FOLDER
        found: dict[str, bytes] = {}
        for item in spec.script.inputs:
            try:
                data = (folder / item.name).read_bytes()
            except FileNotFoundError:
                raise ValueError(f"the input file {item.name} of job {job_id} is missing from "
                                 "its job folder") from None
            if len(data) != item.bytes or sha256_hex(data) != item.sha256:
                raise ValueError(f"the input file {item.name} of job {job_id} was changed after "
                                 "the job was submitted: it no longer matches its recorded "
                                 "SHA-256")
            found[item.name] = data
        return found

    def append(self, job_id: str, kind: str, *, route: EventRoute, actor: str | None = None,
               data: dict[str, Any] | None = None, at: datetime | None = None) -> JobStatus:
        """Record one event. The event is checked against the current status before anything is
        written, so an illegal transition leaves the job unchanged."""
        with self._lock:
            spec, current = self._load(job_id)
            event = JobEvent(seq=current.last_seq + 1, at=at or self._clock(), kind=kind,
                             route=route, actor=actor, data=data or {})
            new = apply_event(current, event)
            append_event(self.job_path(job_id) / EVENTS_FILE, event)
            self._index_write(self.index.upsert_job, spec, new)
            return new

    def spec(self, job_id: str) -> JobSpec:
        return self._load(job_id)[0]

    def status(self, job_id: str) -> JobStatus:
        return self._load(job_id)[1]

    def jobs(self, **filters) -> list[tuple[JobSpec, JobStatus]]:
        with self._lock:
            self._refresh()
            return self.index.jobs(**filters)

    def job_count(self, **filters) -> int:
        with self._lock:
            self._refresh()
            return self.index.job_count(**filters)

    def entries(self, **filters) -> list[tuple[str, str]]:
        """The grouped listing's entries (Index.entries)."""
        with self._lock:
            self._refresh()
            return self.index.entries(**filters)

    def entry_count(self, **filters) -> int:
        with self._lock:
            self._refresh()
            return self.index.entry_count(**filters)

    def set_facts(self, set_ids: Iterable[str]) -> dict[str, SetFacts]:
        """State counts, non-minima, targets and calculations of the given sets (Index)."""
        with self._lock:
            self._refresh()
            return self.index.set_facts(set_ids)

    def job_sets(self, set_ids: Iterable[str]) -> dict[str, JobSetRecord]:
        with self._lock:
            self._refresh()
            return self.index.job_sets(set_ids)

    def job_set(self, set_id: str) -> JobSetRecord:
        with self._lock:
            self._refresh()
            record = self.index.job_set(set_id)
            if record is None:
                raise NotFound(f"no job set has the identifier {set_id}")
            return record

    def reaction_sets_of(self, job_id: str) -> list[JobSetRecord]:
        """The reaction sets that hold the job: the one it was submitted in, and those the
        researcher assembled from finished jobs."""
        with self._lock:
            self._refresh()
            return self.index.reaction_sets_of(job_id)

    def set_names(self, set_ids: Iterable[str]) -> dict[str, str]:
        """The names of the given job sets by set ID, read in one pass."""
        with self._lock:
            self._refresh()
            return self.index.set_names(set_ids)

    def sets(self, project_id: str, **options) -> list[JobSetRecord]:
        with self._lock:
            self._refresh()
            return self.index.sets(project_id, **options)

    def set_count(self, project_id: str) -> int:
        with self._lock:
            self._refresh()
            return self.index.set_count(project_id)

    def job_path(self, job_id: str) -> Path:
        if not is_plain_id(job_id):  # a job ID never names a folder outside jobs/
            raise NotFound(f"no job has the identifier {job_id!r}")
        with self._lock:
            row = None if self.index_stale else self.index.job(job_id)
            if row is not None:
                return job_dir(self.project_path(row[0].project_id), job_id)
            for info in self.projects():
                candidate = job_dir(info.path, job_id)
                if (candidate / JOB_FILE).is_file():
                    return candidate
            raise NotFound(f"no job has the identifier {job_id}")

    def bundle_dir(self, job_id: str) -> Path:
        return self.job_path(job_id) / BUNDLE_DIR

    # The index ------------------------------------------------------------------------------

    def _load(self, job_id: str) -> tuple[JobSpec, JobStatus]:
        with self._lock:
            if not self.index_stale:
                row = self.index.job(job_id)
                if row is not None:
                    return row
            folder = self.job_path(job_id)
            try:
                spec = JobSpec.model_validate_json(
                    (folder / JOB_FILE).read_text(encoding="utf-8"))
            except ValueError as exc:  # ValidationError is a ValueError
                raise CorruptRecord(f"the job record {folder / JOB_FILE} cannot be read "
                                    f"({type(exc).__name__}: {exc})") from exc
            # A history that cannot be read raises CorruptJobHistory, which names the file.
            return spec, fold(spec, read_events(folder / EVENTS_FILE))

    def _index_write(self, method, *args) -> None:
        """Write to the index. A failure leaves the folders correct, so it only marks the index
        stale; the next query rebuilds it."""
        try:
            method(*args)
        except sqlite3.Error as exc:
            self.index_stale = True
            log.warning("the search index could not be updated (%s); it will be rebuilt", exc)

    def _refresh(self) -> None:
        if self.index_stale:
            self.rebuild_index()

    def _index_project(self, record: ProjectRecord, path: Path, problems: list[str]) -> int:
        self.index.upsert_project(record, path)
        jobs = 0
        for folder in sorted((path / JOBS_DIR).iterdir()) if (path / JOBS_DIR).is_dir() else []:
            if not folder.is_dir() or folder.name.startswith(TMP_PREFIX):
                continue
            try:
                spec = JobSpec.model_validate_json(
                    (folder / JOB_FILE).read_text(encoding="utf-8"))
                status = fold(spec, read_events(folder / EVENTS_FILE))
            except (OSError, ValidationError, CorruptJobHistory, IllegalTransition,
                    KeyError) as exc:
                problems.append(f"{folder}: {exc}")
                continue
            self.index.upsert_job(spec, status)
            jobs += 1
        for path_ in sorted((path / SETS_DIR).glob("*.json")):
            try:
                self.index.upsert_set(
                    JobSetRecord.model_validate_json(path_.read_text(encoding="utf-8")))
            except (OSError, ValidationError) as exc:
                problems.append(f"{path_}: {exc}")
        return jobs

    def rebuild_index(self) -> RebuildReport:
        with self._lock:
            try:
                self.index.reset()
                problems: list[str] = []
                projects = jobs = 0
                with self.index.transaction():
                    for entry in self._registry():
                        path = Path(entry["path"])
                        try:
                            record = ProjectRecord.model_validate_json(
                                (path / PROJECT_FILE).read_text(encoding="utf-8"))
                        except FileNotFoundError:
                            problems.append(f"project folder {path} is missing (registered as "
                                            f"{entry['project_id']})")
                            continue
                        except (OSError, ValidationError) as exc:
                            problems.append(f"{path / PROJECT_FILE}: {exc}")
                            continue
                        projects += 1
                        jobs += self._index_project(record, path, problems)
                sets = self.index.set_count()
            except sqlite3.OperationalError as exc:
                self.index_stale = True
                raise StorageFull(f"the search index could not be rebuilt ({exc})") from exc
            self.index_stale = False
            for problem in problems:
                log.warning("index rebuild: %s", problem)
            return RebuildReport(projects=projects, jobs=jobs, sets=sets,
                                 problems=tuple(problems))

    def index_clean(self) -> bool:
        return not self.index_stale and self.index.is_clean()

    def mark_clean(self, clean: bool) -> None:
        self._index_write(self.index.set_clean, clean)

    def close(self) -> None:
        self.index.close()
