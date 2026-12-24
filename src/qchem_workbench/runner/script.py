"""Run a script job: the researcher's own Python script, as a child process of the runner.

The runner starts the script in output/files with its standard output and error in
output/script.log, and stops it at its time limit or when the runner is asked to stop (a
cancel). Stopping sends SIGTERM to the script's process group, waits STOP_GRACE_SECONDS, and
then kills every process the script started: its process group, and on Linux also any process
that left the group, because the runner registers as the child subreaper so that those
processes become its children. The runner then checks that the script left the runner's own
files in output/ alone, reads what the script reported through qcw_script, lists the files in
output/files without following a symbolic link, and writes a ScriptResult to
output/result.json.

The runner runs on Linux inside the engine image, so the process-group and /proc calls are
POSIX-only; the module still imports on Windows for the host's tests and tools."""

import contextlib
import ctypes
import hashlib
import json
import math
import os
import platform
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from .. import __version__
from ..core.bundle import (
    FILES_DIR,
    INPUTS_DIR,
    LOG_FILE,
    OUTPUT_DIR,
    RESULT_FILE,
    SCRIPT_DIR,
    SCRIPT_LOG,
    STRUCTURE_DIR,
    STRUCTURE_XYZ,
    EngineEnvironment,
    EngineImage,
    JobBundle,
)
from ..core.ids import new_id
from ..core.processes import hidden_window_options
from ..core.progress import PROGRESS_FILE, ProgressWriter
from ..core.result import EnginePatch, write_result
from ..core.script import ScriptInput
from ..core.script_result import (
    MAX_REPORTED_STRUCTURES,
    OutputFile,
    Reported,
    ReportedEnergy,
    ReportedStructure,
    ReportedValue,
    ScriptFailure,
    ScriptProvenance,
    ScriptResult,
)
from .device import DeviceChoice, choose_script_device, probe_gpu_detailed
from .errors import DeviceUnavailable
from .memory import job_engine_memory
from .patches import installed_patches
from .run import (
    PatchRecordInvalid,
    _engine_versions,
    _output_to,
    installed_packages,
    merge_patches,
    runs_in_fields,
)
from .runtime_patches import pending_patches

SCRIPT_REPORT = "script-report.jsonl"
RESERVED = (RESULT_FILE, PROGRESS_FILE, LOG_FILE, SCRIPT_LOG, SCRIPT_REPORT)
STOP_GRACE_SECONDS = 30
POLL_SECONDS = 0.5

# The bounds of what the runner reads and lists (provisional, chosen to keep a result file
# small enough to read whole): the report's first 10,000 lines, each of at most 1 MiB and 32 MiB
# in all, at most 10,000 output files, and at most 50 warnings.
REPORT_MAX_LINES = 10_000
REPORT_LINE_MAX_BYTES = 1024 * 1024
REPORT_MAX_BYTES = 32 * 1024 * 1024
MAX_LISTED_FILES = 10_000
MAX_WARNINGS = 50
LOG_TAIL_LINES = 20
LOG_TAIL_CHARS = 300
_LOG_TAIL_READ_BYTES = 256 * 1024

# prctl(2) options for the child subreaper (linux/prctl.h).
_PR_SET_CHILD_SUBREAPER = 36
_PR_GET_CHILD_SUBREAPER = 37


def script_environment(bundle_dir: Path, base: Mapping[str, str], *, memory_mb: int | None,
                       synchronous: bool, has_structure: bool,
                       private_home: bool = True) -> dict[str, str]:
    """The script's environment: `base` with the job's memory for PySCF, the paths qcw_script
    reads, a non-interactive Matplotlib backend, and synchronous CUDA launches when the GPU
    needs them. In the engine image (private_home) the home and CuPy's cache are in /tmp; on a
    cluster's own software the script keeps the researcher's home and the CuPy cache the job
    script set in the job folder."""
    bundle_dir = Path(bundle_dir)
    out = bundle_dir / OUTPUT_DIR
    env = dict(base)
    if memory_mb is not None:
        env["PYSCF_MAX_MEMORY"] = str(memory_mb)
    if private_home:
        env.update({"HOME": "/tmp", "CUPY_CACHE_DIR": "/tmp/qcw-cupy"})
    env.update({
        "MPLBACKEND": "Agg",
        "QCW_SCRIPT_REPORT": (out / SCRIPT_REPORT).as_posix(),
        "QCW_SCRIPT_PROGRESS": (out / PROGRESS_FILE).as_posix(),
        "QCW_SCRIPT_INPUTS": (bundle_dir / INPUTS_DIR).as_posix(),
        "QCW_SCRIPT_STRUCTURE": ((bundle_dir / STRUCTURE_DIR / STRUCTURE_XYZ).as_posix()
                                 if has_structure else ""),
    })
    if synchronous:
        env["CUDA_LAUNCH_BLOCKING"] = "1"
    return env


class _Warnings:
    """Warnings in plain language, at most MAX_WARNINGS, then one line that counts the rest."""

    def __init__(self) -> None:
        self.items: list[str] = []
        self.dropped = 0

    def add(self, text: str) -> None:
        if len(self.items) < MAX_WARNINGS:
            self.items.append(text)
        else:
            self.dropped += 1

    def result(self) -> tuple[str, ...]:
        if self.dropped:
            return (*self.items, f"{self.dropped} more warnings were not recorded")
        return tuple(self.items)


def _open_regular(path: Path):
    """A binary file object for the regular file at `path`, never following a symbolic link,
    or None when there is no regular file there."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        return None
    except OSError:
        return False
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        return False
    return os.fdopen(fd, "rb")


def _reject_constant(name: str):
    raise ValueError(f"{name} is not JSON")


def _all_finite(value) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_all_finite(v) for v in value)
    if isinstance(value, dict):
        return all(_all_finite(v) for v in value.values())
    return True


_REPORT_MODELS = {"energy": ReportedEnergy, "structure": ReportedStructure,
                  "value": ReportedValue}


def read_report(path: Path) -> tuple[Reported, tuple[str, ...]]:
    """The values the script reported through qcw_script, and a warning for each line the
    runner could not read. The runner reads at most REPORT_MAX_LINES lines of at most
    REPORT_LINE_MAX_BYTES each and REPORT_MAX_BYTES in all, keeps at most
    MAX_REPORTED_STRUCTURES structures, and never follows a symbolic link. A report never
    fails a job."""
    warnings = _Warnings()
    fh = _open_regular(Path(path))
    if fh is None:
        return Reported(), ()
    if fh is False:
        return Reported(), ("the script's report is not a regular file; it was not read",)
    found: dict[str, list] = {"energy": [], "structure": [], "value": []}
    read_bytes = 0
    with fh:
        number = 0
        while True:
            line_limit = REPORT_LINE_MAX_BYTES
            raw = fh.readline(line_limit + 1)
            if not raw:
                break
            number += 1
            if number > REPORT_MAX_LINES:
                warnings.add(f"the script's report has more than {REPORT_MAX_LINES} lines; the "
                             f"lines after line {REPORT_MAX_LINES} were not read")
                break
            read_bytes += len(raw)
            if len(raw) > line_limit:
                while raw and not raw.endswith(b"\n") and read_bytes <= REPORT_MAX_BYTES:
                    raw = fh.readline(line_limit)
                    read_bytes += len(raw)
                warnings.add(f"line {number} of the script's report is longer than "
                             f"{line_limit} bytes; it was skipped")
            elif raw.strip():
                _read_line(raw, number, found, warnings)
            if read_bytes > REPORT_MAX_BYTES:
                warnings.add(f"the script's report is larger than {REPORT_MAX_BYTES} bytes; "
                             f"the lines after line {number} were not read")
                break
    return (Reported(energies=tuple(found["energy"]), structures=tuple(found["structure"]),
                     values=tuple(found["value"])), warnings.result())


def _read_line(raw: bytes, number: int, found: dict[str, list], warnings: _Warnings) -> None:
    where = f"line {number} of the script's report"
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    except ValueError:  # UnicodeDecodeError and JSONDecodeError are both ValueErrors
        warnings.add(f"{where} is not JSON; it was skipped")
        return
    kind = data.get("type") if isinstance(data, dict) else None
    if kind not in _REPORT_MODELS:
        warnings.add(f"{where} has no known type; it was skipped")
        return
    if not _all_finite(data):
        warnings.add(f"{where} holds a number that is not finite; it was skipped")
        return
    if kind == "structure" and len(found["structure"]) >= MAX_REPORTED_STRUCTURES:
        warnings.add(f"{where} is a structure beyond the first {MAX_REPORTED_STRUCTURES}; it "
                     "was skipped")
        return
    fields = {k: v for k, v in data.items() if k != "type"}
    try:
        found[kind].append(_REPORT_MODELS[kind].model_validate(fields))
    except ValidationError as exc:
        error = exc.errors()[0]
        place = ".".join(str(part) for part in error["loc"])
        warnings.add(f"{where} is not a valid {kind}: {place + ': ' if place else ''}"
                     f"{error['msg']}; it was skipped")


def _plain_name(name: str) -> bool:
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\\" not in name and not any(ord(c) < 0x20 for c in name)


def _hash_file(fd: int) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    with os.fdopen(fd, "rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def list_output_files(files_dir: Path) -> tuple[tuple[OutputFile, ...], tuple[str, ...]]:
    """Every regular file under output/files by its relative path, sorted, with its size and
    SHA-256, and a warning for each entry the runner left out: a symbolic link (never
    followed), anything else that is not a file or folder, or a name the result cannot hold.
    At most MAX_LISTED_FILES files are listed."""
    files: list[OutputFile] = []
    warnings = _Warnings()
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)

    def walk(folder: Path, prefix: str) -> bool:
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError as exc:
            warnings.add(f"output/files/{prefix} could not be read ({exc.strerror}); its "
                         "files were not listed")
            return True
        for entry in entries:
            if not _plain_name(entry.name):
                warnings.add(f"output/files/{prefix}{entry.name!r} has a name the result cannot"
                             " hold; it was not listed")
                continue
            relative = prefix + entry.name
            if entry.is_symlink():
                warnings.add(f"output/files/{relative} is a symbolic link; it was not listed")
            elif entry.is_dir(follow_symlinks=False):
                if not walk(Path(entry.path), relative + "/"):
                    return False
            elif entry.is_file(follow_symlinks=False):
                if len(files) >= MAX_LISTED_FILES:
                    warnings.add(f"output/files holds more than {MAX_LISTED_FILES} files; the "
                                 "rest were not listed")
                    return False
                try:
                    fd = os.open(entry.path, flags)
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        os.close(fd)
                        raise OSError(0, "not a regular file")
                    size, digest = _hash_file(fd)
                except OSError as exc:
                    warnings.add(f"output/files/{relative} could not be read ({exc.strerror}); "
                                 "it was not listed")
                    continue
                files.append(OutputFile(path=relative, bytes=size, sha256=digest))
            else:
                warnings.add(f"output/files/{relative} is not a regular file; it was not "
                             "listed")
        return True

    walk(Path(files_dir), "")
    return tuple(sorted(files, key=lambda f: f.path)), warnings.result()


def log_tail(path: Path) -> tuple[str, ...]:
    """The last LOG_TAIL_LINES lines of the script's log, each cut to LOG_TAIL_CHARS
    characters; () when the log is missing or is not a regular file."""
    fh = _open_regular(path)
    if not fh:
        return ()
    with fh:
        size = os.fstat(fh.fileno()).st_size
        fh.seek(max(0, size - _LOG_TAIL_READ_BYTES))
        text = fh.read().decode("utf-8", errors="replace")
    lines = text.splitlines()
    if size > _LOG_TAIL_READ_BYTES and lines:
        lines = lines[1:]  # the first line read may have started earlier in the file
    return tuple(line[:LOG_TAIL_CHARS] for line in lines[-LOG_TAIL_LINES:])


# --- Stopping the script and every process it started -------------------------------------


def _set_subreaper(on: bool) -> bool | None:
    """Make this process the child subreaper (prctl(2)), so that a process the script starts
    becomes this process's child when its parent ends, even after it leaves the script's
    process group. Returns the earlier setting, or None where prctl is unavailable."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        earlier = ctypes.c_int(0)
        if libc.prctl(_PR_GET_CHILD_SUBREAPER, ctypes.byref(earlier), 0, 0, 0) != 0:
            return None
        if libc.prctl(_PR_SET_CHILD_SUBREAPER, int(on), 0, 0, 0) != 0:
            return None
        return bool(earlier.value)
    except (OSError, AttributeError):
        return None


def _children() -> set[int]:
    """The process IDs whose parent is this process, from /proc."""
    me, found = os.getpid(), set()
    try:
        names = os.listdir("/proc")
    except OSError:
        return found
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat", "rb") as fh:
                fields = fh.read().rsplit(b")", 1)[1].split()
        except (OSError, IndexError):
            continue
        if len(fields) > 1 and int(fields[1]) == me:
            found.add(int(name))
    return found


def _signal_group(pgid: int, sig: int) -> bool:
    """Send `sig` to the process group; False when the group has no process left."""
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _kill_everything(proc: "subprocess.Popen[bytes]", keep: set[int]) -> None:
    """Kill the script's process group and every child of this process that the script left
    behind (keep: the children this process had before the script started), and reap them,
    until none is left."""
    for _ in range(200):
        group_left = _signal_group(proc.pid, signal.SIGKILL)
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        strays = _children() - keep - {proc.pid}
        for pid in strays:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            with contextlib.suppress(ChildProcessError):
                os.waitpid(pid, 0)
        if not strays and not group_left:
            return
        time.sleep(0.02)
    print("[qcw] note: some processes the script started could not be stopped")


def _stop(proc: "subprocess.Popen[bytes]", keep: set[int]) -> None:
    """SIGTERM to the script's process group, STOP_GRACE_SECONDS for the script to end, then
    kill everything it started."""
    _signal_group(proc.pid, signal.SIGTERM)
    with contextlib.suppress(subprocess.TimeoutExpired):
        proc.wait(timeout=STOP_GRACE_SECONDS)
    _kill_everything(proc, keep)


@contextlib.contextmanager
def _cancel_flag():
    """An event that is set when the runner receives SIGTERM (a cancel). Outside the main
    thread no handler can be installed, and the event is never set."""
    event = threading.Event()
    earlier = None
    installed = False
    if threading.current_thread() is threading.main_thread():
        earlier = signal.signal(signal.SIGTERM, lambda signum, frame: event.set())
        installed = True
    try:
        yield event
    finally:
        if installed:
            signal.signal(signal.SIGTERM, earlier)


# --- The runner's own files in output/ -----------------------------------------------------


def _identity(path: Path) -> tuple[int, int, int] | None:
    """The device, inode and file type of the entry at `path`, without following a link. A
    file system can give a new entry the inode of one just removed, so the type is part of it:
    a reserved file that becomes a link or a folder always counts as changed."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    return st.st_dev, st.st_ino, stat.S_IFMT(st.st_mode)


def _remove(path: Path) -> None:
    """Remove a file, link or folder at `path` without following a link."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISDIR(st.st_mode):
        shutil.rmtree(path)
    else:
        os.unlink(path)


def _create_file(path: Path, *, truncate: bool) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
    os.close(os.open(path, flags | (os.O_TRUNC if truncate else 0), 0o644))


def _prepare_output(out: Path) -> None:
    """Remove anything that is not a regular file under a reserved name (other than the
    result, which the runner refuses before this), and anything at output/files that is not a
    folder, left by an earlier start of the job."""
    for name in RESERVED[1:]:
        try:
            mode = os.lstat(out / name).st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode):
            _remove(out / name)
    files = out / FILES_DIR
    if os.path.lexists(files) and (os.path.islink(files) or not files.is_dir()):
        _remove(files)


def _changed_reserved(out: Path, expected: Mapping[str, tuple[int, int, int] | None]
                      ) -> list[str]:
    """The reserved names in output/ (and output/files) that the script created, replaced or
    removed."""
    changed = []
    if os.path.lexists(out / RESULT_FILE):
        changed.append(RESULT_FILE)
    for name, identity in expected.items():
        if _identity(out / name) != identity:
            changed.append(name)
    return changed


# --- Running the script --------------------------------------------------------------------


def _failure(reason, message, exit_code=None, tail=()) -> ScriptFailure:
    return ScriptFailure(reason=reason, message=message, exit_code=exit_code, log_tail=tail)


def _exit_message(code: int) -> str:
    if code < 0:
        try:
            name = signal.Signals(-code).name
        except ValueError:
            name = f"signal {-code}"
        return f"The script was stopped by {name}."
    return f"The script ended with exit code {code}."


def run_script_bundle(bundle: JobBundle, image: EngineImage | EngineEnvironment, bundle_dir: Path,
                      *, clock: Callable[[], float] = time.monotonic) -> int:
    """Run a script job's bundle. Returns 0 for a completed result, 2 for a failed result and 1
    when no result is written: output/ already holds one, the job was cancelled, or the result
    cannot be built or written. The runner's own messages go to output/engine.log."""
    bundle_dir = Path(bundle_dir)
    out = bundle_dir / OUTPUT_DIR
    if os.path.lexists(out / RESULT_FILE):
        print(f"{out / RESULT_FILE} already exists; a result is never overwritten",
              file=sys.stderr)
        return 1
    out.mkdir(exist_ok=True)
    _prepare_output(out)
    written: list[tuple[int, int, int] | None] = []
    with _cancel_flag() as cancelled, _output_to(out / LOG_FILE):
        try:
            return _run_script(bundle, image, bundle_dir, out, clock, cancelled, written)
        finally:
            _remove_foreign_result(out, written)


def _remove_foreign_result(out: Path, written: list[tuple[int, int, int] | None]) -> None:
    """Remove output/result.json unless it is the file the runner wrote (its identity is in
    `written`). Runs on every way out of the runner, a cancel and an error included, so a
    result the script wrote before it stopped the runner is never left for the service."""
    found = _identity(out / RESULT_FILE)
    if found is not None and (not written or found != written[0]):
        print("[qcw] removing output/result.json, which the runner did not write")
        _remove(out / RESULT_FILE)


def _run_script(bundle: JobBundle, image: EngineImage | EngineEnvironment, bundle_dir: Path,
                out: Path,
                clock: Callable[[], float], cancelled: threading.Event,
                written: list[tuple[int, int, int] | None]) -> int:
    script = bundle.script
    assert script is not None
    started = datetime.now(UTC)
    limit_minutes = script.time_limit_minutes.value
    files_dir = out / FILES_DIR
    choice: DeviceChoice | None = None
    patches: tuple[EnginePatch, ...] = ()
    failure: ScriptFailure | None = None
    exit_code: int | None = None
    reported, files, warnings = Reported(), (), ()
    memory = job_engine_memory()
    try:
        try:
            patches = installed_patches()
        except ValueError as exc:
            raise PatchRecordInvalid(str(exc)) from exc
        # The script's bootstrap applies these in the script's process (runner/scriptboot.py).
        patches = merge_patches(patches, pending_patches())
        probe = probe_gpu_detailed() if script.device == "gpu" else None
        choice = choose_script_device(script.device, probe.gpu if probe else None,
                                      probe_reason=probe.reason if probe else None,
                                      patches=patches)
        print(f"[qcw] device: {choice.device} ({choice.reason}); mode: {choice.gpu_mode}")
        if memory is not None:
            print(f"[qcw] memory: max_memory {memory.max_memory_mb} MB of {memory.limit_mb} MB "
                  f"({memory.source})")
        print(f"[qcw] script: {script.name} (sha256 {script.sha256}), time limit "
              f"{limit_minutes} minutes")
    except PatchRecordInvalid as exc:
        failure = _failure("engine_patch_record_invalid",
                           f"The engine image's patch record cannot be trusted: {exc}. Rebuild "
                           "the engine image with `qcw engine build`.")
    except DeviceUnavailable as exc:
        failure = _failure("device_unavailable", str(exc))

    if failure is None:
        if cancelled.is_set():
            print("[qcw] the job was cancelled before the script started")
            return 1
        outcome = _start_and_wait(bundle, bundle_dir, out, files_dir, choice, memory, clock,
                                  cancelled, limit_minutes)
        if outcome is None:
            return 1
        exit_code, failure, expected = outcome
        if exit_code is not None:
            changed = _changed_reserved(out, expected)
            if changed:
                for name in changed:
                    _remove(out / name)
                names = ", ".join(f"output/{name}" for name in changed)
                failure = _failure(
                    "script_wrote_reserved_file",
                    f"The script created, replaced or removed {names}, which the workbench "
                    "keeps for its own records, so the job failed. Write your files in the "
                    "working folder (output/files) and report values with qcw_script.",
                    exit_code, log_tail(out / SCRIPT_LOG))
            else:
                reported, report_warnings = read_report(out / SCRIPT_REPORT)
                files, file_warnings = list_output_files(files_dir)
                warnings = report_warnings + file_warnings
    try:
        provenance = ScriptProvenance(
            workbench_version=__version__, engine_versions=_engine_versions(),
            python_packages=installed_packages(), python_version=platform.python_version(),
            **runs_in_fields(image), engine_patches=patches,
            device=choice.device if choice and exit_code is not None else None,
            gpu=choice.gpu if choice and exit_code is not None else None,
            gpu_mode=choice.gpu_mode if choice and exit_code is not None else None,
            memory=memory,
            script=ScriptInput(name=script.name, bytes=len(script.text.encode("utf-8")),
                               sha256=script.sha256),
            inputs=script.inputs,
            molecule_hash=bundle.molecule.content_hash if bundle.molecule else None,
            time_limit_minutes=limit_minutes,
            network="none" if isinstance(image, EngineImage) else "host",
            target=bundle.target, route=bundle.route,
            actor=bundle.actor, started_at=started, finished_at=datetime.now(UTC),
        )
        result = ScriptResult(
            result_id=new_id(), job_id=bundle.job_id,
            status="failed" if failure else "completed", exit_code=exit_code,
            failure=failure, reported=reported, files=files, warnings=warnings,
            provenance=provenance,
        )
        write_result(out / RESULT_FILE, result)
        written.append(_identity(out / RESULT_FILE))
    except Exception:
        traceback.print_exc()
        return 1
    return 2 if failure else 0


def _start_and_wait(bundle: JobBundle, bundle_dir: Path, out: Path, files_dir: Path,
                    choice: DeviceChoice, memory, clock: Callable[[], float],
                    cancelled: threading.Event, limit_minutes: int):
    """Start the script and wait for it to end, for its time limit or for a cancel. Returns
    None after a cancel, and otherwise the exit code (None when the script did not start), the
    failure, and the identities of the runner's files to check afterwards."""
    script = bundle.script
    files_dir.mkdir(exist_ok=True)
    _create_file(out / PROGRESS_FILE, truncate=False)
    ProgressWriter(out / PROGRESS_FILE).stage("script")
    _create_file(out / SCRIPT_REPORT, truncate=True)
    log_flags = (os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0))
    log_fd = os.open(out / SCRIPT_LOG, log_flags, 0o644)
    expected = {name: _identity(out / name)
                for name in (PROGRESS_FILE, LOG_FILE, SCRIPT_LOG, SCRIPT_REPORT, FILES_DIR)}
    env = script_environment(bundle_dir, os.environ,
                             memory_mb=memory.max_memory_mb if memory else None,
                             synchronous=choice.gpu_mode == "synchronous",
                             has_structure=bundle.molecule is not None,
                             private_home=bundle.environment is None)
    keep = _children()
    earlier_subreaper = _set_subreaper(True)
    if earlier_subreaper is None:
        print("[qcw] note: the child subreaper is not available, so the runner stops only the "
              "script's process group")
    try:
        try:
            proc = subprocess.Popen(
                [sys.executable, "-u", "-m", "qchem_workbench.runner.scriptboot",
                 str(bundle_dir / SCRIPT_DIR / script.name)],
                cwd=files_dir, env=env, stdin=subprocess.DEVNULL, stdout=log_fd,
                stderr=subprocess.STDOUT, start_new_session=True, **hidden_window_options())
        except OSError as exc:
            return None, _failure("script_not_started", f"The script could not start: "
                                  f"{type(exc).__name__}: {exc}"), expected
        finally:
            os.close(log_fd)
        start = clock()
        limit_seconds = limit_minutes * 60
        while True:
            try:
                code = proc.wait(timeout=POLL_SECONDS)
            except subprocess.TimeoutExpired:
                pass
            else:
                _kill_everything(proc, keep)  # processes the script left running
                break
            if cancelled.is_set():
                print("[qcw] the job was cancelled; stopping the script")
                _stop(proc, keep)
                print("[qcw] the script was stopped after the cancel; no result is written")
                return None
            if clock() - start >= limit_seconds:
                print(f"[qcw] the script reached its time limit of {limit_minutes} minutes; "
                      "stopping it")
                _stop(proc, keep)
                code = proc.returncode
                plural = "minute" if limit_minutes == 1 else "minutes"
                return code, _failure(
                    "script_time_limit",
                    f"The script ran past its time limit of {limit_minutes} {plural}, so the "
                    "workbench stopped it. Set a longer time_limit_minutes in the [script] "
                    "table if the script needs more time.",
                    code, log_tail(out / SCRIPT_LOG)), expected
    finally:
        if earlier_subreaper is not None:
            _set_subreaper(earlier_subreaper)
    print(f"[qcw] the script ended with exit code {code}")
    if code != 0:
        return code, _failure("script_exited_with_error", _exit_message(code), code,
                              log_tail(out / SCRIPT_LOG)), expected
    return code, None, expected
