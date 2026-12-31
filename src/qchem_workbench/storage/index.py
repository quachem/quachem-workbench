"""The search index: a SQLite cache of project, set and job records (spec section 4, Storage).

The project folders hold every record, so the index can be deleted and rebuilt at any time.
Each job row keeps its spec and folded status as JSON, which the storage layer returns as is.
"""

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from ..jobs.model import JobSpec, JobState, JobStatus
from .records import JobSetRecord, ProjectRecord

# Version 2 added the search column, version 3 the kind column (calculation or script) and version
# 4 the reaction_members table. An index of another version is rebuilt from the folders.
SCHEMA_VERSION = "4"
_TABLES = ("meta", "projects", "sets", "reaction_members", "jobs")
_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE projects (project_id TEXT PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL,
                       record_json TEXT NOT NULL);
CREATE TABLE sets (set_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, created_at TEXT NOT NULL,
                   record_json TEXT NOT NULL);
CREATE TABLE reaction_members (set_id TEXT NOT NULL, job_id TEXT NOT NULL,
                               PRIMARY KEY (set_id, job_id));
CREATE TABLE jobs (job_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, set_id TEXT,
                   target TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL,
                   position REAL NOT NULL, search TEXT NOT NULL, kind TEXT NOT NULL,
                   spec_json TEXT NOT NULL, status_json TEXT NOT NULL);
CREATE INDEX jobs_by_project ON jobs (project_id, created_at);
CREATE INDEX jobs_by_state ON jobs (state, target);
CREATE INDEX jobs_by_set ON jobs (set_id);
CREATE INDEX reaction_members_by_job ON reaction_members (job_id);
"""


_FIELD_SEPARATOR = "\x1f"  # a control character, which a search text never contains


def search_text(spec: JobSpec) -> str:
    """What a job search matches: the job's name, its molecule's name and formula, a script
    job's script name, and its ID, case-folded so that the match ignores case in every
    script."""
    molecule = ((spec.molecule.name or "", spec.molecule.formula) if spec.molecule is not None
                else ())
    if spec.periodic is not None:
        crystal = spec.periodic.structure
        molecule = (crystal.name or "", crystal.formula, crystal.reduced_formula)
    script = (spec.script.name,) if spec.script is not None else ()
    fields = (spec.name, *molecule, *script, spec.job_id)
    return _FIELD_SEPARATOR.join(fields).casefold()


def like_pattern(text: str) -> str:
    """A LIKE pattern, used with ESCAPE '\\', that matches text anywhere, with % and _ in it
    taken literally."""
    escaped = text.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@dataclass
class SetFacts:
    """What Index.set_facts reads for one job set."""

    state_counts: dict[str, int] = field(default_factory=dict)
    not_minimum: int = 0
    targets: list[str] = field(default_factory=list)
    # (task, method, basis, UV-Vis step as stored JSON or None) of each different calculation, in
    # the order of submission. The step is read from each job's stored spec, so an index built
    # before the step was shown needs no migration. A script job adds none.
    calculations: list[tuple[str, str, str, str | None]] = field(default_factory=list)
    # The kinds of the set's jobs ("calculation", "script"), in the order of submission.
    kinds: list[str] = field(default_factory=list)


class Index:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.recreated = False
        self._db: sqlite3.Connection | None = None
        try:
            self._db = self._connect()
            ok = self._schema_ok()
        except sqlite3.DatabaseError:
            # Not a SQLite database, for example a damaged file: replace it.
            self._discard()
            self._db = self._connect()
            ok = False
        if not ok:
            self.reset()
            self.recreated = True

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
        except BaseException:
            db.close()  # Windows cannot delete a file that a connection holds open
            raise
        return db

    def _discard(self) -> None:
        if self._db is not None:
            try:
                self._db.close()
            except sqlite3.Error:
                pass
            self._db = None
        for suffix in ("", "-wal", "-shm"):
            Path(f"{self.path}{suffix}").unlink(missing_ok=True)

    def _schema_ok(self) -> bool:
        try:
            row = self._db.execute(
                "SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        except sqlite3.OperationalError:
            return False
        return row is not None and row[0] == SCHEMA_VERSION

    def reset(self) -> None:
        with self.transaction():
            for table in _TABLES:
                self._db.execute(f"DROP TABLE IF EXISTS {table}")
            for statement in _SCHEMA.strip().split(";"):
                if statement.strip():
                    self._db.execute(statement)
            self._db.execute("INSERT INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
            # Not clean until a clean stop marks it so: a rebuild that a crash or a stop cuts
            # short must be redone at the next start.
            self._db.execute("INSERT INTO meta VALUES ('clean', '0')")

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def set_clean(self, clean: bool) -> None:
        self._db.execute("UPDATE meta SET value = ? WHERE key = 'clean'", ("1" if clean else "0",))

    def is_clean(self) -> bool:
        row = self._db.execute("SELECT value FROM meta WHERE key = 'clean'").fetchone()
        return row is not None and row[0] == "1"

    def upsert_project(self, record: ProjectRecord, path: Path) -> None:
        self._db.execute("INSERT OR REPLACE INTO projects VALUES (?, ?, ?, ?)",
                         (record.project_id, record.name, str(path), record.model_dump_json()))

    def upsert_set(self, record: JobSetRecord) -> None:
        self._db.execute("INSERT OR REPLACE INTO sets VALUES (?, ?, ?, ?)",
                         (record.set_id, record.project_id, record.created_at.isoformat(),
                          record.model_dump_json()))
        # A reaction set can be assembled from jobs that already exist, whose own records name
        # no set or another one, so its members are found here (docs/decisions.md, "Reaction
        # sets"). The jobs of every other set name it themselves.
        self._db.execute("DELETE FROM reaction_members WHERE set_id = ?", (record.set_id,))
        if record.kind == "reaction":
            self._db.executemany("INSERT INTO reaction_members VALUES (?, ?)",
                                 [(record.set_id, job_id) for job_id in record.job_ids])

    def upsert_job(self, spec: JobSpec, status: JobStatus) -> None:
        self._db.execute("INSERT OR REPLACE INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (spec.job_id, spec.project_id, spec.set_id, spec.target,
                          status.state.value, spec.created_at.isoformat(), spec.position,
                          search_text(spec), spec.kind, spec.model_dump_json(),
                          status.model_dump_json()))

    def project_rows(self) -> list[tuple[ProjectRecord, Path]]:
        rows = self._db.execute("SELECT record_json, path FROM projects").fetchall()
        return [(ProjectRecord.model_validate_json(r), Path(p)) for r, p in rows]

    def job(self, job_id: str) -> tuple[JobSpec, JobStatus] | None:
        row = self._db.execute("SELECT spec_json, status_json FROM jobs WHERE job_id = ?",
                               (job_id,)).fetchone()
        if row is None:
            return None
        return JobSpec.model_validate_json(row[0]), JobStatus.model_validate_json(row[1])

    @staticmethod
    def _job_filters(project_id: str | None, set_id: str | None,
                     states: Iterable[JobState] | None, target: str | None,
                     q: str | None = None, job_ids: Iterable[str] | None = None,
                     set_ids: Iterable[str] | None = None,
                     kind: str | None = None) -> tuple[str, list]:
        where, args = [], []
        for column, values in (("job_id", job_ids), ("set_id", set_ids)):
            if values is not None:
                values = list(values)
                where.append(f"{column} IN ({', '.join('?' * len(values))})")
                args.extend(values)
        if q:
            where.append("search LIKE ? ESCAPE '\\'")
            args.append(like_pattern(q))
        if set_id is not None:
            where.append("(set_id = ? OR job_id IN "
                         "(SELECT job_id FROM reaction_members WHERE set_id = ?))")
            args += [set_id, set_id]
        for column, value in (("project_id", project_id), ("target", target), ("kind", kind)):
            if value is not None:
                where.append(f"{column} = ?")
                args.append(value)
        if states is not None:
            states = [JobState(s).value for s in states]
            where.append(f"state IN ({', '.join('?' * len(states))})")
            args.extend(states)
        return (" WHERE " + " AND ".join(where)) if where else "", args

    def jobs(self, project_id: str | None = None, set_id: str | None = None,
             states: Iterable[JobState] | None = None, target: str | None = None,
             limit: int | None = None, offset: int = 0,
             newest_first: bool = False, q: str | None = None,
             job_ids: Iterable[str] | None = None,
             set_ids: Iterable[str] | None = None,
             kind: str | None = None) -> list[tuple[JobSpec, JobStatus]]:
        """Matching jobs in submission order (creation time, then the order within one
        submission), or with newest_first in the order listings show: creation time, latest
        first, then the order within one submission, then job ID. The position column holds
        the JobSpec's position, which is written once, so it keeps the submission order after a
        job is moved in its queue. kind: only calculation jobs or only script jobs."""
        where, args = self._job_filters(project_id, set_id, states, target, q, job_ids, set_ids,
                                        kind)
        order = ("created_at DESC, position, job_id" if newest_first
                 else "created_at, position, job_id")
        sql = f"SELECT spec_json, status_json FROM jobs{where} ORDER BY {order} LIMIT ? OFFSET ?"
        args += [-1 if limit is None else limit, offset]
        return [(JobSpec.model_validate_json(s), JobStatus.model_validate_json(t))
                for s, t in self._db.execute(sql, args).fetchall()]

    def job_count(self, project_id: str | None = None, set_id: str | None = None,
                  states: Iterable[JobState] | None = None, target: str | None = None,
                  q: str | None = None, job_ids: Iterable[str] | None = None,
                  set_ids: Iterable[str] | None = None, kind: str | None = None) -> int:
        where, args = self._job_filters(project_id, set_id, states, target, q, job_ids, set_ids,
                                        kind)
        return self._db.execute(f"SELECT COUNT(*) FROM jobs{where}", args).fetchone()[0]

    # One entry per job outside a set and one per set with at least one matching job. The second
    # part adds the reaction sets assembled from jobs that belong to no set or to another one;
    # those jobs keep their own entries too.
    _ENTRY_KEYS = ("SELECT CASE WHEN set_id IS NULL THEN 'job' ELSE 'set' END AS entry, "
                   "COALESCE(set_id, job_id) AS key, MAX(created_at) AS at, "
                   "MAX(position) AS pos FROM jobs{where} GROUP BY entry, key "
                   "UNION ALL SELECT 'set', s.set_id, s.created_at, 0 FROM sets s "
                   "WHERE s.set_id IN (SELECT m.set_id FROM reaction_members m "
                   "WHERE m.job_id IN (SELECT job_id FROM jobs{where})) "
                   "AND NOT EXISTS (SELECT 1 FROM jobs own WHERE own.set_id = s.set_id)")

    def entries(self, project_id: str | None = None, states: Iterable[JobState] | None = None,
                q: str | None = None, limit: int | None = None,
                offset: int = 0) -> list[tuple[str, str]]:
        """The listing entries of the matching jobs, newest first: ("job", job_id) for a job
        outside a set and ("set", set_id) for a set that has a matching job. An entry's place
        in the order is its newest matching job's created_at (the jobs of one set share it),
        then the position within the submission, then the key in descending order."""
        where, args = self._job_filters(project_id, None, states, None, q)
        sql = (self._ENTRY_KEYS.format(where=where)
               + " ORDER BY at DESC, pos ASC, key DESC LIMIT ? OFFSET ?")
        args = args * 2 + [-1 if limit is None else limit, offset]
        return [(kind, key) for kind, key, _, _ in self._db.execute(sql, args).fetchall()]

    def entry_count(self, project_id: str | None = None,
                    states: Iterable[JobState] | None = None, q: str | None = None) -> int:
        where, args = self._job_filters(project_id, None, states, None, q)
        sql = f"SELECT COUNT(*) FROM ({self._ENTRY_KEYS.format(where=where)})"
        return self._db.execute(sql, args * 2).fetchone()[0]

    def set_facts(self, set_ids: Iterable[str]) -> dict[str, "SetFacts"]:
        """For each given set: how many of its jobs are in each state, how many finished
        structures are not minima (a transition-state search that ended with one imaginary
        frequency is not counted), and the targets and calculations its jobs use. Two queries
        however many sets and jobs there are. A job that finished before its minimum marking
        was recorded with its event (minimum_recorded false) is not counted as not a minimum."""
        ids = list(set_ids)
        facts = {i: SetFacts() for i in ids}
        if not ids:
            return facts
        marks = ", ".join("?" * len(ids))
        members = ("(SELECT set_id AS of_set, job_id AS member FROM jobs "
                   f"WHERE set_id IN ({marks}) UNION SELECT set_id, job_id "
                   f"FROM reaction_members WHERE set_id IN ({marks})) "
                   "JOIN jobs ON jobs.job_id = member")
        for set_id, state, count, not_minimum in self._db.execute(
                "SELECT of_set, state, COUNT(*), SUM(CASE WHEN state = 'finished' AND "
                "json_extract(status_json, '$.outcome') = 'completed' AND "
                "json_extract(status_json, '$.is_minimum') = 0 AND NOT ("
                "COALESCE(json_extract(spec_json, '$.calculation.task'), '') = 'ts' AND "
                "COALESCE(json_extract(status_json, '$.imaginary_count'), 0) = 1) "
                "THEN 1 ELSE 0 END) "
                f"FROM {members} GROUP BY of_set, state", ids + ids):
            facts[set_id].state_counts[state] = count
            facts[set_id].not_minimum += not_minimum
        for set_id, target, kind, task, method, basis, uv_vis in self._db.execute(
                "SELECT DISTINCT of_set, target, kind, "
                "json_extract(spec_json, '$.calculation.task'), "
                "json_extract(spec_json, '$.calculation.settings.method.value'), "
                "json_extract(spec_json, '$.calculation.settings.basis.value'), "
                "json_extract(spec_json, '$.calculation.uv_vis') "
                f"FROM {members} ORDER BY of_set, position", ids + ids):
            fact = facts[set_id]
            if target not in fact.targets:
                fact.targets.append(target)
            if kind not in fact.kinds:
                fact.kinds.append(kind)
            if task is not None and (task, method, basis, uv_vis) not in fact.calculations:
                fact.calculations.append((task, method, basis, uv_vis))
        return facts

    def job_sets(self, set_ids: Iterable[str]) -> dict[str, JobSetRecord]:
        """The records of the given sets, by set ID, in one query per 500 sets."""
        ids = list(set_ids)
        records: dict[str, JobSetRecord] = {}
        for start in range(0, len(ids), 500):  # SQLite limits the variables in one statement
            chunk = ids[start:start + 500]
            for (text,) in self._db.execute(
                    f"SELECT record_json FROM sets WHERE set_id IN ({','.join('?' * len(chunk))})",
                    chunk).fetchall():
                record = JobSetRecord.model_validate_json(text)
                records[record.set_id] = record
        return records

    def job_set(self, set_id: str) -> JobSetRecord | None:
        row = self._db.execute("SELECT record_json FROM sets WHERE set_id = ?",
                               (set_id,)).fetchone()
        return JobSetRecord.model_validate_json(row[0]) if row else None

    def reaction_sets_of(self, job_id: str) -> list[JobSetRecord]:
        """The reaction sets that hold the job, oldest first."""
        rows = self._db.execute(
            "SELECT record_json FROM sets WHERE set_id IN (SELECT set_id FROM reaction_members "
            "WHERE job_id = ?) ORDER BY created_at, set_id", (job_id,)).fetchall()
        return [JobSetRecord.model_validate_json(r[0]) for r in rows]

    def set_names(self, set_ids: Iterable[str]) -> dict[str, str]:
        ids = list(set_ids)
        names: dict[str, str] = {}
        for start in range(0, len(ids), 500):  # SQLite limits the variables in one statement
            chunk = ids[start:start + 500]
            rows = self._db.execute(
                f"SELECT record_json FROM sets WHERE set_id IN ({','.join('?' * len(chunk))})",
                chunk).fetchall()
            for (text,) in rows:
                record = JobSetRecord.model_validate_json(text)
                names[record.set_id] = record.name
        return names

    def set_count(self, project_id: str | None = None) -> int:
        if project_id is None:
            return self._db.execute("SELECT COUNT(*) FROM sets").fetchone()[0]
        return self._db.execute("SELECT COUNT(*) FROM sets WHERE project_id = ?",
                                (project_id,)).fetchone()[0]

    def sets(self, project_id: str, *, newest_first: bool = False, limit: int | None = None,
             offset: int = 0) -> list[JobSetRecord]:
        order = "created_at DESC, set_id DESC" if newest_first else "created_at, set_id"
        rows = self._db.execute(f"SELECT record_json FROM sets WHERE project_id = ? "
                                f"ORDER BY {order} LIMIT ? OFFSET ?",
                                (project_id, -1 if limit is None else limit, offset)).fetchall()
        return [JobSetRecord.model_validate_json(r[0]) for r in rows]

    def close(self) -> None:
        self._db.close()
