"""The job runner as plain Python files on a cluster-software target (docs/decisions.md,
"Cluster software on Slurm").

The runner is qchem_workbench/__init__.py and the core and runner packages, with their data
files, and qcw_script, which a script job imports; all of it is pure Python. runner_archive()
packs those files from this installation into a gzipped tar with a SHA256SUMS file, in a fixed
order with fixed times, so one workbench version always gives the same archive. ensure_runner()
copies it once per version to ~/quachem/runner/<version>/ over the interactive login: it unpacks
it into a temporary folder, checks every file against SHA256SUMS and only then renames the
folder into place. The target's folder records the version and the SHA-256 of SHA256SUMS, so a
later job skips the copy, and the job script checks the files again before each run
(remote/jobscript.py).
"""

import functools
import gzip
import hashlib
import io
import json
import secrets
import shlex
import tarfile
from pathlib import Path

from .. import __version__
from ..storage.files import replace_text

RECORD_FILE = "runner.json"
MANIFEST = "SHA256SUMS"
RUNNER_FOLDER = "quachem/runner"  # relative to the home folder
SHIP_TIMEOUT_SECONDS = 180.0  # provisional
_PACKAGES = (("qchem_workbench", "core"), ("qchem_workbench", "runner"), ("qcw_script",))
# The engine image's core locks, which the uv setup installs with their hashes checked
# (remote/environment.py). They travel in the runner's folder, under locks/, so SHA256SUMS
# covers them. A wheel carries them in qchem_workbench/engine_locks (pyproject.toml); a checkout
# keeps them in container/engine, their one source.
LOCKS = ("build.lock", "requirements.lock")
LOCK_FOLDER = "locks"


def runner_dir(home: str, version: str = __version__) -> str:
    return f"{home}/{RUNNER_FOLDER}/{version}"


def lock_path(home: str, lock: str, version: str = __version__) -> str:
    """Where a lock file is on the target, once the runner is there."""
    return f"{runner_dir(home, version)}/{LOCK_FOLDER}/{lock}"


def _source() -> Path:
    import qchem_workbench

    return Path(qchem_workbench.__file__).resolve().parent.parent


def engine_locks(src: Path | None = None) -> dict[str, bytes]:
    """The engine image's lock files by name, from the wheel or from the checkout."""
    src = _source() if src is None else src
    for folder in (src / "qchem_workbench" / "engine_locks", src.parent / "container" / "engine"):
        if all((folder / name).is_file() for name in LOCKS):
            return {name: (folder / name).read_bytes() for name in LOCKS}
    raise FileNotFoundError(f"the engine image's lock files ({', '.join(LOCKS)}) are not in "
                            "this installation")


def runner_files(src: Path | None = None) -> dict[str, bytes]:
    """The runner's files by their path relative to the folder on PYTHONPATH, with the engine
    image's lock files under locks/."""
    src = _source() if src is None else src
    files = {"qchem_workbench/__init__.py": (src / "qchem_workbench" / "__init__.py").read_bytes()}
    files |= {f"{LOCK_FOLDER}/{name}": data for name, data in engine_locks(src).items()}
    for parts in _PACKAGES:
        folder = src.joinpath(*parts)
        for path in sorted(folder.rglob("*")):
            if (path.is_file() and "__pycache__" not in path.parts
                    and path.suffix not in (".pyc", ".pyo")):
                files[path.relative_to(src).as_posix()] = path.read_bytes()
    return dict(sorted(files.items()))


def manifest(files: dict[str, bytes]) -> bytes:
    """SHA256SUMS for the files, in sha256sum's format."""
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                   for name, data in sorted(files.items())).encode()


def runner_archive(files: dict[str, bytes] | None = None) -> tuple[bytes, str]:
    """The gzipped tar of the runner with its SHA256SUMS, and the SHA-256 of SHA256SUMS."""
    files = runner_files() if files is None else files
    sums = manifest(files)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, data in [*files.items(), (MANIFEST, sums)]:
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            tar.addfile(info, io.BytesIO(data))
    packed = gzip.compress(raw.getvalue(), mtime=0)
    return packed, hashlib.sha256(sums).hexdigest()


def ship_command(target_dir: str, token: str) -> str:
    """Unpack the archive on standard input into a temporary folder, check it, and move it into
    place; an existing complete copy is kept. The script never calls exit: in a login shell,
    exit runs ~/.bash_logout, and Ubuntu's default one (clear_console -q with no terminal)
    turns the status into 1."""
    partial = f"{target_dir}.partial-{token}"
    script = "\n".join([
        "set -e",
        f"if [ -f {target_dir}/{MANIFEST} ] && (cd {target_dir} && sha256sum -c --quiet "
        f"--status {MANIFEST}); then",
        "  cat >/dev/null",
        "  echo present",
        "else",
        f"  rm -rf {partial}",
        f"  mkdir -p {partial}",
        f"  tar -xzf - -C {partial}",
        f"  (cd {partial} && sha256sum -c --quiet {MANIFEST})",
        f"  rm -rf {target_dir}",
        f"  mv {partial} {target_dir}",
        "  echo copied",
        "fi",
    ])
    return "bash -lc " + shlex.quote(script)


@functools.cache
def current_archive() -> tuple[bytes, str]:
    """runner_archive() of this installation, built once per process."""
    return runner_archive()


def _record_path(hub, name: str) -> Path:
    return hub.target_dir(name) / RECORD_FILE


def shipped(hub, name: str, home: str) -> bool:
    """Whether the target's record says this version's runner is in place, unchanged."""
    try:
        record = json.loads(_record_path(hub, name).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return False
    return (record.get("version") == __version__ and record.get("dir") == runner_dir(home)
            and record.get("manifest_sha256") == current_archive()[1])


def ensure_runner(hub, name: str, home: str) -> str:
    """The runner's folder on the target, copied there first over the interactive login when
    the target's record does not name this version. NotConnected when it must be copied and
    the interactive login is closed."""
    folder = runner_dir(home)
    if shipped(hub, name, home):
        return folder
    from .hub import NotConnected

    if not hub.interactive_open(name):
        raise NotConnected(f"The workbench's runner {__version__} is not on "
                           f"{hub.config(name).remote.host} yet, and it is copied over your "
                           "login. Connect from the workbench window.")
    archive, digest = current_archive()
    result = hub.run(name, ship_command(folder, secrets.token_hex(6)), input=archive,
                     agent=False, timeout=SHIP_TIMEOUT_SECONDS, interactive_only=True)
    if result.exit_status != 0:
        from ..executors.base import SubmissionFailed

        raise SubmissionFailed(f"The runner could not be copied to {folder} (exit "
                               f"{result.exit_status}): {result.stderr.strip()}")
    folder_path = hub.target_dir(name)
    folder_path.mkdir(parents=True, exist_ok=True)
    replace_text(_record_path(hub, name), json.dumps(
        {"version": __version__, "dir": folder, "manifest_sha256": digest}, indent=2))
    return folder
