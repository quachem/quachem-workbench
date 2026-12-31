"""A project as one self-contained archive (spec section 4, "Sharing"): its inputs, results,
provenance and raw engine output as the project folder holds them, plus METHODS.md with the
generated methods paragraph and references of every completed result, and README.txt, which says
what the archive holds. Unfinished temporary folders (".tmp-" names) are left out.

What goes in is decided by the project layout (storage/layout.py), never by a walk of whatever
the folder holds: project.json, sets/*.json and, for each job folder whose name is a plain
identifier, its files. A link is never followed, in any part of a path (a symbolic link or a
Windows junction in a folder name, a file that is a link, or a file with more than one hard
link, which may be a second name for a file elsewhere). Each file is opened without following
links and checked, on the open file, to be the file that the listing found, so a file swapped
in between is left out. In a script job's output/files folder, only the files the job's result
lists are archived, each while its size and SHA-256 match the result's record and checked again
as it is copied (storage/output_files.py). A file named like a credential is left out, and a
project folder that
holds the service's own data folder is refused, so the token and the sign-in files cannot reach
an archive. The total size is capped.

A file whose name a ZIP archive cannot hold safely (a colon, a backslash or a control character,
or bytes that are not UTF-8) is stored under a cleaned name, and METHODS.md lists the original
and the stored name. A file dated before 1980, which ZIP cannot record, is stored with the date
1980-01-01.
"""

import hashlib
import json
import os
import queue
import re
import stat
import threading
import time
import weakref
import zipfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from ..core.bundle import FILES_DIR, OUTPUT_DIR
from ..core.ids import is_plain_id
from ..core.methods_text import (
    citations_for,
    methods_paragraph,
    script_citations,
    script_methods_paragraph,
)
from ..core.periodic_methods import periodic_citations, periodic_methods_paragraph
from ..core.periodic_result import PHASE_LABEL, PeriodicResult
from ..core.qmmm_methods import qmmm_citations, qmmm_methods_paragraph
from ..core.qmmm_result import QmmmResult
from ..core.result import Result, step_failed_line
from ..core.script_result import (
    TRUST_LABEL,
    AnyResult,
    OutputFile,
    ScriptResult,
    read_job_result,
)
from ..core.validation_status import custom_script_capabilities
from ..jobs.model import JobSpec
from .layout import BUNDLE_DIR, JOB_FILE, JOBS_DIR, PROJECT_FILE, SETS_DIR, TMP_PREFIX
from .output_files import OutputFileRefused, file_digest, open_inside

RESULT = Path(BUNDLE_DIR) / OUTPUT_DIR / "result.json"
# A script job's output files, inside a job folder.
OUTPUT_FILES = f"{BUNDLE_DIR}/{OUTPUT_DIR}/{FILES_DIR}/"
# The sum of the sizes of the files to archive. Workbench choice, provisional: a project of
# result files and engine output is megabytes; this stops a folder that holds something else.
MAX_ARCHIVE_BYTES = 2 * 1024**3
CHUNK = 1024 * 1024
# Names that are credentials or the service's own files wherever they appear (lower case).
_CREDENTIAL_NAMES = {"token", "service.json", "settings.json", ".env", ".netrc", "known_hosts",
                     "authorized_keys"}
_CREDENTIAL_PREFIXES = ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "signin-", "credential",
                        "secret")
_CREDENTIAL_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".ppk", ".kdbx")
_UNSAFE_CHARS = re.compile(r'[\x00-\x1f\x7f\\:*?"<>|]')
README = """This archive holds one Quachem Workbench project folder.

project.json            the project
sets/<set id>.json      job sets, such as isomers compared by energy
jobs/<job id>/job.json  each job's molecule and fully resolved settings, and for a structure
                        edited in the 3D editor, the structure it started from and the commands
jobs/<job id>/events.jsonl   each job's history
jobs/<job id>/bundle/   the job bundle: its input, and in output/ the result (result.json),
                        its provenance and the raw engine output
jobs/<job id>/script-inputs/   a script job's input files
jobs/<job id>/bundle/output/files/   the files a script job wrote: each file its result lists,
                        while its size and SHA-256 match the result's record
jobs/<job id>/researcher/ir.json   the measured IR peaks, measured spectrum, scale factor and
                        line width saved from the job page (absent when none were saved)
METHODS.md             the methods paragraph and references of every completed result, and of
                        every job whose UV-Vis step failed after its ground-state task finished

All results of preset calculations are gas-phase values. A script job's result is labelled
"Computed by your script": the workbench checks no method, basis set or number in a script. A
result is never changed after it is written; a re-run is a new job. To work with the project in
Quachem Workbench, unpack the archive and add the folder with "Add an existing project folder"
or qcw project register.
"""


class ArchiveRefused(Exception):
    """The folder cannot be archived safely."""


class ArchiveTooLarge(Exception):
    """The project's files are larger than the archive limit."""


@dataclass(frozen=True)
class ArchiveReport:
    files: int
    results: int
    skipped: int = 0  # files that changed or were swapped after they were listed


@dataclass(frozen=True)
class Listed:
    path: Path
    inside: str  # the path inside the project folder, with "/" between parts
    identity: tuple[int, int]  # st_dev and st_ino when the file was listed
    size: int
    # The SHA-256 the job's result records, for a script job's output file; checked again as
    # the file is copied.
    sha256: str | None = None


def is_credential_name(name: str) -> bool:
    lower = name.lower()
    return (lower in _CREDENTIAL_NAMES or lower.startswith(_CREDENTIAL_PREFIXES)
            or lower.endswith(_CREDENTIAL_SUFFIXES))


def is_safe_member(name: str, root: str) -> bool:
    """True when an archive member's name is a relative path of at least one part below `root`,
    with no "..", no backslash, no drive, no control character and no empty part."""
    if _UNSAFE_CHARS.search(name.replace("/", "")) or name.startswith("/"):
        return False
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    parts = PurePosixPath(name).parts
    return (len(parts) >= 2 and parts[0] == root and name == "/".join(parts)
            and all(part not in ("", ".", "..") for part in parts))


def clean_part(part: str) -> str:
    """One path part with every character a ZIP archive should not carry replaced by "_"."""
    text = part.encode("utf-8", errors="replace").decode("utf-8")
    return _UNSAFE_CHARS.sub("_", text) or "_"


def _is_link(path: Path) -> bool:
    """A symbolic link, or on Windows any reparse point (a junction, for example)."""
    try:
        info = path.lstat()
    except OSError:
        return True
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & reparse)


def _links_ok(path: Path, info: os.stat_result) -> bool:
    """True for a file with one name. The one exception is a result.json with two names, one of
    them the temporary file it was linked from: write_result creates a result by linking its
    temporary file, and a crash between the link and the removal of the temporary leaves both."""
    if info.st_nlink <= 1:
        return True
    if info.st_nlink != 2 or path.name != "result.json":
        return False
    try:
        siblings = list(path.parent.iterdir())
    except OSError:
        return False
    for other in siblings:
        if other != path and other.name.endswith(".tmp"):
            try:
                twin = other.lstat()
            except OSError:
                continue
            if (twin.st_dev, twin.st_ino) == (info.st_dev, info.st_ino):
                return True
    return False


def _plain_file(path: Path) -> bool:
    """A regular file that is neither a link nor reachable under a second name."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return not _is_link(path) and stat.S_ISREG(info.st_mode) and _links_ok(path, info)


def _plain_dir(path: Path) -> bool:
    return not _is_link(path) and stat.S_ISDIR(path.lstat().st_mode)


def _no_links_between(root: Path, path: Path) -> bool:
    """True when no part of `path` below `root` is a link, so that reading it stays inside
    `root`."""
    current = root
    for part in path.relative_to(root).parts:
        current = current / part
        if _is_link(current):
            return False
    return True


def _tree(folder: Path) -> Iterator[tuple[Path, Path]]:
    """Every plain file below `folder` as (path, path relative to folder), without following a
    link and without temporary folders or credential-named files."""
    for current, dirs, names in os.walk(folder, followlinks=False):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs
                         if not d.startswith(TMP_PREFIX) and _plain_dir(here / d))
        for name in sorted(names):
            path = here / name
            if not is_credential_name(name) and _plain_file(path):
                yield path, path.relative_to(folder)


def left_out_files(project_path: Path) -> list[str]:
    """The files of the project's records and job folders that are not archived because they are
    not plain files: a link, or a file with a second name. A credential-named file and a
    temporary folder are left out on purpose and not listed."""
    project_path = Path(project_path)
    names: list[str] = []
    roots = [(project_path / SETS_DIR, SETS_DIR)]
    jobs = project_path / JOBS_DIR
    if _plain_dir(jobs):
        roots += [(job, f"{JOBS_DIR}/{job.name}") for job in sorted(jobs.iterdir())
                  if is_plain_id(job.name) and not job.name.startswith(TMP_PREFIX)
                  and _plain_dir(job)]
    record = project_path / PROJECT_FILE
    if os.path.lexists(record) and not _plain_file(record):
        names.append(PROJECT_FILE)
    for folder, prefix in roots:
        if not _plain_dir(folder):
            continue
        for current, dirs, files in os.walk(folder, followlinks=False):
            here = Path(current)
            dirs[:] = sorted(d for d in dirs
                             if not d.startswith(TMP_PREFIX) and _plain_dir(here / d))
            for name in sorted(files):
                path = here / name
                if not is_credential_name(name) and not _plain_file(path):
                    names.append(f"{prefix}/{path.relative_to(folder).as_posix()}")
    return names


def _listed(path: Path, inside: str) -> Listed:
    info = path.lstat()
    return Listed(path, inside, (info.st_dev, info.st_ino), info.st_size)


def project_files(project_path: Path) -> list[Listed]:
    """The files of a project to archive, with the identity each had when it was listed."""
    project_path = Path(project_path)
    found: list[Listed] = []
    record = project_path / PROJECT_FILE
    if _plain_file(record):
        found.append(_listed(record, PROJECT_FILE))
    sets = project_path / SETS_DIR
    if _plain_dir(sets):
        found += [_listed(p, f"{SETS_DIR}/{p.name}") for p, rel in _tree(sets)
                  if len(rel.parts) == 1]
    jobs = project_path / JOBS_DIR
    if _plain_dir(jobs):
        for job in sorted(jobs.iterdir()):
            if job.name.startswith(TMP_PREFIX) or not is_plain_id(job.name) or not _plain_dir(job):
                continue
            found += [_listed(p, f"{JOBS_DIR}/{job.name}/{rel.as_posix()}")
                      for p, rel in _tree(job)]
    return found


def _job_name(project_path: Path, job_dir: Path) -> str:
    path = job_dir / "job.json"
    try:
        if not _no_links_between(project_path, path) or not _plain_file(path):
            return job_dir.name
        return json.loads(path.read_text(encoding="utf-8")).get("name", job_dir.name)
    except (OSError, ValueError, AttributeError):
        return job_dir.name


def _job_result(project_path: Path, job_dir: Path) -> AnyResult:
    """The result file of a job folder, of either kind. OSError when it is missing or not a
    plain file reached without a link; another exception when it cannot be read."""
    path = job_dir / RESULT
    if not _no_links_between(project_path, path) or not _plain_file(path):
        raise OSError(f"{path} is not a plain file")
    return read_job_result(path)


def _script_notes(project_path: Path, job_dir: Path) -> list[str]:
    """The notes of a script job's unvalidated capabilities from its job record, otherwise those
    every script job carries."""
    path = job_dir / JOB_FILE
    try:
        if _no_links_between(project_path, path) and _plain_file(path):
            spec = JobSpec.model_validate_json(path.read_text(encoding="utf-8"))
            return [u.note for u in spec.unvalidated_notes()]
    except (OSError, ValueError):
        pass
    return [u.note for u in custom_script_capabilities()]


def _script_section(heading: str, result: ScriptResult, notes: list[str]) -> str:
    refs = "\n".join(f"{i}. {c.full}" for i, c in enumerate(script_citations(result), 1))
    warnings = "".join(f"Warning: {note}\n" for note in notes)
    body = f"{heading}{TRUST_LABEL}.\n{warnings}\n{script_methods_paragraph(result)}\n"
    return body + (f"\nReferences:\n\n{refs}\n" if refs else "")


def _other_kind(result) -> tuple[str, list] | None:
    """The methods paragraph and citations of a periodic or QM/MM result, ("", []) for one that
    has none to print (a failed job or a protein preparation), or None for a molecular
    calculation."""
    if isinstance(result, Result):
        return None
    if result.status == "completed":
        if isinstance(result, PeriodicResult):
            return (f"{PHASE_LABEL[result.phase]}. {periodic_methods_paragraph(result)}",
                    periodic_citations(result))
        if isinstance(result, QmmmResult):
            return qmmm_methods_paragraph(result), qmmm_citations(result)
    return "", []


def methods_document(project_path: Path, renamed: Iterable[tuple[str, str]] = (),
                     skipped: Iterable[str] = ()) -> tuple[str, int]:
    """METHODS.md and the number of completed results in it. `renamed` lists the files stored
    under a cleaned name, as (original, stored); `skipped` lists the files left out."""
    project_path = Path(project_path)
    sections = ["# Methods\n\nAll results are gas-phase values.\n"]
    scripts = kinds = False
    count = 0
    jobs = project_path / JOBS_DIR
    for job_dir in sorted(jobs.glob("*")) if _plain_dir(jobs) else []:
        path = job_dir / RESULT
        if (job_dir.name.startswith(TMP_PREFIX) or not is_plain_id(job_dir.name)
                or not _plain_dir(job_dir) or not os.path.lexists(path)):
            continue
        heading = f"## {_job_name(project_path, job_dir)} (job {job_dir.name})\n\n"
        if not _no_links_between(project_path, path) or not _plain_file(path):
            sections.append(heading + "The result file could not be read: it is not a plain "
                            "file.\n")
            continue
        try:
            result = read_job_result(path)
        except Exception as error:  # a damaged result is named, and does not stop the export
            sections.append(heading + f"The result file could not be read ({type(error).__name__})"
                            ".\n")
            continue
        if isinstance(result, ScriptResult):
            if result.status == "completed":
                count += 1
                scripts = True
                sections.append(_script_section(heading, result,
                                                _script_notes(project_path, job_dir)))
            continue
        other = _other_kind(result)
        if other is not None:
            text, citations = other
            if text:
                count += 1
                kinds = True
                refs = "\n".join(f"{i}. {c.full}" for i, c in enumerate(citations, 1))
                sections.append(f"{heading}{text}\n\nReferences:\n\n{refs}\n")
            continue
        if result.status != "completed" and not result.keeps_ground_state:
            continue
        count += 1
        refs = "\n".join(f"{i}. {c.full}" for i, c in enumerate(citations_for(result), 1))
        step = f"{step_failed_line(result)}\n\n" if result.keeps_ground_state else ""
        body = f"{heading}{step}{methods_paragraph(result)}\n"
        sections.append(body + (f"\nReferences:\n\n{refs}\n" if refs else ""))
    lines = "\n".join(f"- {original} is stored as {stored}" for original, stored in renamed)
    if lines:
        sections.append("## Files stored under another name\n\nThese file names cannot be stored "
                        f"safely in a ZIP archive:\n\n{lines}\n")
    left_out = "\n".join(f"- {path}" for path in skipped)
    if left_out:
        sections.append("## Files left out\n\nThese files are not in the archive because they are "
                        "not plain files, can be reached under a second name (hard links), or were "
                        f"swapped for another file while the archive was planned, or are in a "
                        "script job's output/files folder without being a file its result lists "
                        f"with a matching size and SHA-256:\n\n{left_out}\n")
    if scripts:
        sections[0] = ("# Methods\n\nAll results of preset calculations are gas-phase values. "
                       f"Script results are labelled \"{TRUST_LABEL}\": the workbench checks "
                       "no method, basis set or number in a script.\n")
    if kinds:
        sections[0] += ("\nPeriodic solids and slabs and QM/MM systems are not gas-phase values; "
                        "their own sections say what they are.\n")
    return "\n".join(sections), count


def _inside(inner: Path, outer: Path) -> bool:
    return inner == outer or outer in inner.parents


def _stored_names(root: str, files: list[Listed]) -> tuple[str, list[str], list[tuple[str, str]]]:
    """The folder name and the member name of each file, cleaned so that a ZIP archive can hold
    them, with the (original, stored) pairs that changed. A name that collides gets a number."""
    renamed: list[tuple[str, str]] = []
    folder = clean_part(root)
    if folder != root:
        renamed.append((ascii(root), folder))
    used: set[str] = {f"{folder}/METHODS.md", f"{folder}/README.txt"}
    names = []
    for listed in files:
        parts = [clean_part(part) for part in listed.inside.split("/")]
        name = "/".join([folder, *parts])
        number = 2
        stem = name
        while name in used:
            head, dot, tail = stem.rpartition(".")
            name = f"{head}_{number}.{tail}" if dot and "/" not in tail else f"{stem}_{number}"
            number += 1
        used.add(name)
        if name != f"{root}/{listed.inside}":
            renamed.append((ascii(listed.inside), name.split("/", 1)[1]))
        names.append(name)
    return folder, names, renamed


def _zip_date(mtime: float) -> tuple[int, int, int, int, int, int]:
    """The ZIP date of a file time; ZIP records only 1980 to 2107, so another date is clamped."""
    try:
        moment = time.localtime(mtime)[:6]
    except (OverflowError, OSError, ValueError):
        return (1980, 1, 1, 0, 0, 0)
    if moment[0] < 1980:
        return (1980, 1, 1, 0, 0, 0)
    if moment[0] > 2107:
        return (2107, 12, 31, 23, 59, 58)
    return moment


class ArchiveChanged(Exception):
    """A file changed or was swapped after the archive began, so the archive cannot be trusted."""


class ArchiveAborted(Exception):
    """The reader of a streamed archive went away, or stopped reading."""


def _open_plain(listed: Listed):
    """Open a listed file without following a link and check, on the open file, that it is the
    regular, singly linked (or result-and-temporary-twin) file that was listed. The open file, or
    None when it is not."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(listed.path, flags)
    except OSError:
        return None
    source = os.fdopen(fd, "rb")
    info = os.fstat(source.fileno())
    if (not stat.S_ISREG(info.st_mode) or not _links_ok(listed.path, info)
            or (info.st_dev, info.st_ino) != listed.identity):
        source.close()
        return None
    return source


def _add(archive: zipfile.ZipFile, source, name: str, budget: list[int],
         cancelled: Callable[[], bool], listed: Listed | None = None) -> None:
    """Copy one open file into the archive. `budget` holds the bytes the archive may still take.
    A file with a recorded SHA-256 that no longer matches it stops the archive with
    ArchiveChanged."""
    sha = hashlib.sha256()
    info = os.fstat(source.fileno())
    entry = zipfile.ZipInfo(name, _zip_date(info.st_mtime))
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.external_attr = 0o644 << 16
    entry.file_size = info.st_size
    with archive.open(entry, "w") as target:
        while chunk := source.read(CHUNK):
            if cancelled():
                raise ArchiveAborted("the archive was stopped")
            budget[0] -= len(chunk)
            if budget[0] < 0:
                raise ArchiveTooLarge("the project's files grew past the archive limit while "
                                      "they were copied; copy the project folder instead")
            sha.update(chunk)
            target.write(chunk)
    if listed is not None and listed.sha256 is not None and sha.hexdigest() != listed.sha256:
        raise ArchiveChanged(f"{listed.inside} changed while the archive was being written; "
                             "make the archive again")


@dataclass(frozen=True)
class ExportPlan:
    """What an archive will hold, decided before anything is written: the checks that can refuse
    the export (a folder that holds the service's data, too many bytes, an unsafe name) have run,
    and each file has been opened once and checked, so the files that will be left out are known
    and can be reported before the first byte goes out."""

    project_path: Path
    root: str
    entries: tuple[tuple[Listed, str], ...]
    skipped: tuple[str, ...]  # paths inside the project left out: not plain files, or swapped
    renamed: tuple[tuple[str, str], ...]
    max_bytes: int

    @property
    def files(self) -> int:
        return len(self.entries)


class _OutputFiles:
    """Which files of the jobs' output/files folders go into the archive: only those a script
    job's result lists, while their size and SHA-256 match its record."""

    def __init__(self, project_path: Path):
        self._project = project_path
        self._listed: dict[str, dict[str, OutputFile]] = {}

    def _records(self, job_id: str) -> dict[str, OutputFile]:
        if job_id not in self._listed:
            try:
                result = _job_result(self._project, self._project / JOBS_DIR / job_id)
            except Exception:  # no readable result: no output file is listed
                result = None
            self._listed[job_id] = ({f.path: f for f in result.files}
                                    if isinstance(result, ScriptResult) else {})
        return self._listed[job_id]

    def check(self, entry: Listed) -> Listed | None:
        """The entry, with the SHA-256 to check as it is copied for an output file; None for an
        output file to leave out."""
        parts = entry.inside.split("/", 2)
        if len(parts) < 3 or parts[0] != JOBS_DIR or not parts[2].startswith(OUTPUT_FILES):
            return entry
        job_id, path = parts[1], parts[2].removeprefix(OUTPUT_FILES)
        record = self._records(job_id).get(path)
        if record is None:
            return None
        output = self._project / JOBS_DIR / job_id / BUNDLE_DIR / OUTPUT_DIR
        try:
            fd, size = open_inside(output, [FILES_DIR, *path.split("/")])
        except OutputFileRefused:
            return None
        try:
            if size != record.bytes or file_digest(fd) != record.sha256:
                return None
        finally:
            os.close(fd)
        return replace(entry, sha256=record.sha256)


def plan_export(project_path: Path, *, protected: Iterable[Path] = (),
                max_bytes: int = MAX_ARCHIVE_BYTES) -> ExportPlan:
    """Decide what the archive of a project holds. `protected` lists the service's own folders
    (its data folder and its sign-in folder): a project folder that holds one, or lies inside
    one, is refused."""
    project_path = Path(project_path)
    resolved = project_path.resolve()
    for folder in protected:
        folder = Path(folder).resolve()
        if _inside(folder, resolved) or _inside(resolved, folder):
            raise ArchiveRefused(f"{project_path} holds, or lies inside, the service's own data "
                                 f"({folder}), which holds the token and the sign-in files; "
                                 "choose a project folder of its own")
    listed = project_files(project_path)
    total = sum(entry.size for entry in listed)
    if total > max_bytes:
        raise ArchiveTooLarge(f"the project's files add up to {total} bytes, over the archive "
                              f"limit of {max_bytes} bytes; copy the project folder instead")
    kept, skipped = [], list(left_out_files(project_path))
    outputs = _OutputFiles(project_path)
    for entry in listed:
        if (checked := outputs.check(entry)) is None:
            skipped.append(entry.inside)
            continue
        entry = checked
        source = _open_plain(entry)
        if source is None:
            skipped.append(entry.inside)
        else:
            source.close()
            kept.append(entry)
    root, names, renamed = _stored_names(project_path.name, kept)
    unsafe = [n for n in names if not is_safe_member(n, root)]
    if unsafe:
        raise ArchiveRefused(f"the file name {unsafe[0]!r} cannot be stored safely in a ZIP "
                             "archive; rename it and try again")
    return ExportPlan(project_path, root, tuple(zip(kept, names, strict=True)), tuple(skipped),
                      tuple(renamed), max_bytes)


def write_export(plan: ExportPlan, out: BinaryIO,
                 cancelled: Callable[[], bool] = lambda: False) -> ArchiveReport:
    """Write the archive of a plan to `out`, which may be a stream that cannot seek. A file that
    changed since the plan was made stops the archive with ArchiveChanged: the plan's report of
    what is left out would no longer be true."""
    budget = [plan.max_bytes]
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for listed, name in plan.entries:
            source = _open_plain(listed)
            if source is None:
                raise ArchiveChanged(f"{listed.inside} changed while the archive was being "
                                     "written; make the archive again")
            with source:
                _add(archive, source, name, budget, cancelled, listed)
        methods, results = methods_document(plan.project_path, plan.renamed, plan.skipped)
        archive.writestr(f"{plan.root}/METHODS.md", methods)
        archive.writestr(f"{plan.root}/README.txt", README)
    return ArchiveReport(files=plan.files, results=results, skipped=len(plan.skipped))


def export_project(project_path: Path, out: BinaryIO, *, protected: Iterable[Path] = (),
                   max_bytes: int = MAX_ARCHIVE_BYTES) -> ArchiveReport:
    """Plan and write the archive of a project in one step."""
    return write_export(plan_export(project_path, protected=protected, max_bytes=max_bytes), out)


# The streamed archive: chunks of 1 MiB, at most 4 waiting, and a writer that stops when the reader
# has held a chunk for 2 minutes without coming back for more. Workbench choices, provisional.
STREAM_CHUNK = 1024 * 1024
STREAM_DEPTH = 4
STREAM_IDLE_SECONDS = 120.0
_POLL_SECONDS = 0.25


class _ChunkPipe:
    """The file-like object a ZIP writer writes to when the archive is streamed: it collects the
    bytes into chunks and hands them to the reader through a queue that holds only a few, so the
    writer waits when the reader is slow, and memory stays bounded however large the archive is.
    It cannot seek, which the zipfile module allows.

    The writer ends in one way only: `finish` sets `_done`, with the error if there was one. The
    reader polls the queue and the flag, so it never waits on a writer that has gone. The reader is
    idle only while it holds a chunk and has not come back for the next; a reader waiting for a
    slow writer is not idle."""

    def __init__(self, chunk: int = STREAM_CHUNK, depth: int = STREAM_DEPTH,
                 idle_seconds: float = STREAM_IDLE_SECONDS, clock=time.monotonic):
        self._chunk = chunk
        self._queue: queue.Queue = queue.Queue(maxsize=depth)
        self._buffer = bytearray()
        self._idle = idle_seconds
        self._clock = clock
        self._holding_since: float | None = None
        self._done = threading.Event()
        self._failure: BaseException | None = None
        self.cancelled = False  # the writer must stop: the reader left, or was idle too long
        self._reader_gone = False

    def write(self, data) -> int:
        self._buffer += data
        while len(self._buffer) >= self._chunk:
            self._put(bytes(self._buffer[:self._chunk]))
            del self._buffer[:self._chunk]
        return len(data)

    def flush(self) -> None:
        return None

    def finish(self, error: BaseException | None = None) -> None:
        """The writer is done, with `error` if it failed. Always ends the stream for the reader."""
        try:
            if self._buffer and error is None:
                self._put(bytes(self._buffer))
        except ArchiveAborted as stopped:
            error = error or stopped
        finally:
            self._buffer.clear()
            self._failure = error
            self._done.set()

    def cancel(self) -> None:
        """The reader is gone or done: the writer stops at its next check."""
        self._reader_gone = True
        self.cancelled = True

    def _put(self, item: bytes) -> None:
        while True:
            held = self._holding_since
            if self.cancelled:
                raise ArchiveAborted("the archive was stopped")
            if held is not None and self._clock() - held > self._idle:
                self.cancelled = True
                raise ArchiveAborted("the archive was stopped: the download did not read it for "
                                     f"{self._idle:g} seconds")
            try:
                self._queue.put(item, timeout=_POLL_SECONDS)
                return
            except queue.Full:
                continue

    def next_chunk(self) -> bytes | None:
        """The next chunk, or None when the archive is complete or the reader cancelled. Raises the
        writer's error, so a stream that failed ends abnormally and never looks complete."""
        self._holding_since = None
        while True:
            try:
                item = self._queue.get(timeout=_POLL_SECONDS)
            except queue.Empty:
                if self._reader_gone:
                    return None
                if self._done.is_set():
                    try:
                        item = self._queue.get_nowait()  # put before the flag was set
                    except queue.Empty:
                        if self._failure is not None:
                            raise self._failure from None
                        return None
                else:
                    continue
            self._holding_since = self._clock()
            return item


class _Once:
    """A callback that runs at most once, from whichever caller gets there first."""

    def __init__(self, callback: Callable[[], None]):
        self._callback = callback
        self._lock = threading.Lock()
        self._ran = False

    def __call__(self) -> None:
        with self._lock:
            if self._ran:
                return
            self._ran = True
        self._callback()


class ExportStream:
    """The archive of a plan as chunks. The writer thread starts when the first chunk is asked for,
    so a response nobody iterates holds nothing; the first chunk can be sent as soon as the first
    file is compressed, whatever the archive's size. `on_done` runs once, when the writer ends or
    when the stream is cancelled or closed before it started, however that happens. An error while
    writing ends the stream abnormally, so a reader sees an incomplete download, never a complete
    one that is wrong."""

    def __init__(self, plan: ExportPlan, on_done: Callable[[], None] = lambda: None,
                 pipe: _ChunkPipe | None = None):
        self.plan = plan
        self._pipe = pipe or _ChunkPipe()
        self._on_done = _Once(on_done)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._closed = False
        # A stream dropped without being closed still gives its slot back.
        weakref.finalize(self, self._on_done)

    @property
    def writer(self) -> threading.Thread | None:
        return self._thread

    def _run(self) -> None:
        failure: BaseException | None = None
        pipe = self._pipe
        try:
            write_export(self.plan, pipe, cancelled=lambda: pipe.cancelled)
        except BaseException as error:  # reported to the reader, who ends the response
            failure = error
        finally:
            try:
                pipe.finish(failure)
            finally:
                self._on_done()

    def next_chunk(self) -> bytes | None:
        with self._lock:
            if self._closed:
                return None
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="archive-writer",
                                                daemon=True)
                self._thread.start()
        return self._pipe.next_chunk()

    def cancel(self) -> None:
        """Stop writing. Safe to call at any time and more than once."""
        with self._lock:
            self._closed = True
            started = self._thread is not None
        self._pipe.cancel()
        if not started:
            self._on_done()

    close = cancel

    def __iter__(self) -> Iterator[bytes]:
        try:
            while (chunk := self.next_chunk()) is not None:
                yield chunk
        finally:
            self.cancel()


def stream_export(plan: ExportPlan, on_done: Callable[[], None] = lambda: None,
                  pipe: _ChunkPipe | None = None) -> ExportStream:
    return ExportStream(plan, on_done=on_done, pipe=pipe)
