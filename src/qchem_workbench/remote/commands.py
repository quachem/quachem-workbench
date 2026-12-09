"""The remote command vocabulary (docs/decisions.md, "Remote commands").

Every command the executors send is a list of words from a small character set, joined by
single spaces. No word needs quoting in any login shell, and the guard script on an automation
host (remote/scripts/qcw-remote-guard) checks the words one by one. allowed_on_automation() is
the same grammar in Python: the hub refuses to send any other command to an automation host,
and tests/unit/test_guard_script.py checks that the script and this function agree.
"""

import re
import shlex
from collections.abc import Sequence
from dataclasses import dataclass

WORD = re.compile(r"^[A-Za-z0-9_@%+=:,./-]+$")
JOB_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SLURM_ID = re.compile(r"^[0-9]{1,12}$")
SLURM_IDS = re.compile(r"^[0-9]{1,12}(?:,[0-9]{1,12}){0,999}$")
SQUEUE_FORMAT = "%i:%j:%T:%r"
SACCT_FIELDS = "JobID,JobName,State,ExitCode,Reason"
STATE_DIR = "qcw-state"
OUTPUT_DIR = "output"
JOB_SCRIPT = "job.sh"
WS_HELPER = "qcw-ws.sh"
GUARD = "qcw-remote-guard"
# The version of remote/scripts/qcw-remote-guard, which the script states as GUARD_VERSION.
# Version 2 added the progress read (tail_progress), and version 3 the sacct that lists each
# job's steps (sacct with steps=True); copies installed before version 2 carry no version and are
# version 1.
GUARD_VERSION = 3
# The guard version that first allows each command the workbench sends only when the guard does.
PROGRESS_READ_GUARD = 2
SACCT_STEPS_GUARD = 3
# Provisional: the largest Nice value the workbench sets (Slurm allows up to 2147483645). Any
# positive value lowers a job against every other user's jobs, so the workbench never needs more
# than enough to order the researcher's own jobs (docs/decisions.md, "Polling Slurm and
# reconciling after a drop").
NICE_LIMIT = 10000
START_TIME = re.compile(r"^StartTime=now(?:\+[0-9]{1,9})?$")
BEGIN = re.compile(r"^--begin=now\+[0-9]{1,9}$")
NICE = re.compile(r"^Nice=[0-9]{1,5}$")
TAIL_START = re.compile(r"^\+[0-9]{1,12}$")
PROGRESS_PATH = f"/{OUTPUT_DIR}/progress.jsonl"  # core/progress.py, PROGRESS_FILE


class UnsafeCommand(ValueError):
    """A command word is outside the safe character set, or a value has the wrong form."""


def _word(value: str) -> str:
    if not WORD.fullmatch(value):
        raise UnsafeCommand(f"{value!r} is not a plain command word (letters, digits and "
                            "_@%+=:,./- only)")
    return value


def job_name(job_id: str) -> str:
    return f"qcw-{job_id}"


def job_dir(root: str, job_id: str) -> str:
    if not JOB_ID.fullmatch(job_id):
        raise UnsafeCommand(f"{job_id!r} is not a job ID in UUID form")
    return f"{_word(root)}/jobs/{job_id}"


def mkdir(path: str) -> list[str]:
    return ["mkdir", "-p", _word(path)]


def untar_into(directory: str) -> list[str]:
    return ["tar", "-xf", "-", "-C", _word(directory)]


def tar_out(directory: str) -> list[str]:
    return ["tar", "-cf", "-", "-C", _word(directory), OUTPUT_DIR, STATE_DIR]


def tail_progress(directory: str, offset: int) -> list[str]:
    """tail -c +<offset + 1> <job folder>/output/progress.jsonl: the job's progress records
    from byte `offset` (docs/decisions.md, "Live progress of running jobs")."""
    if not isinstance(offset, int) or not 0 <= offset < 10**12 - 1:
        raise UnsafeCommand(f"{offset!r} is not a byte offset")
    return ["tail", "-c", f"+{offset + 1}", _word(directory) + PROGRESS_PATH]


def sbatch(root: str, job_id: str, begin_seconds: int | None = None) -> list[str]:
    """sbatch --parsable [--begin=now+<seconds>] <job folder>/job.sh. The begin time is given
    on the command line, relative and computed just before sbatch runs, so the time the
    upload took does not delay the start (an option on the command line overrides #SBATCH)."""
    words = ["sbatch", "--parsable"]
    if begin_seconds is not None:
        if not isinstance(begin_seconds, int) or not 0 < begin_seconds < 10**9:
            raise UnsafeCommand(f"{begin_seconds!r} is not a whole number of seconds ahead")
        words.append(f"--begin=now+{begin_seconds}")
    return [*words, f"{job_dir(root, job_id)}/{JOB_SCRIPT}"]


def squeue(user: str) -> list[str]:
    return ["squeue", "-u", _word(user), "-h", "-o", SQUEUE_FORMAT]


def sacct(slurm_ids: Sequence[str], *, steps: bool = True) -> list[str]:
    """The accounting lines of the jobs, with a line for each job step after the job's own
    line unless steps is False (-X). A step's state is the only place Slurm reports that the
    step was killed for using too much memory when the job itself shows FAILED."""
    ids = ",".join(slurm_ids)
    if not SLURM_IDS.fullmatch(ids):
        raise UnsafeCommand(f"{ids!r} is not a list of Slurm job IDs")
    return ["sacct", "-j", ids, *([] if steps else ["-X"]), "-n", "-P", "-o", SACCT_FIELDS]


def _slurm_id(value: str) -> str:
    if not SLURM_ID.fullmatch(value):
        raise UnsafeCommand(f"{value!r} is not a Slurm job ID")
    return value


def scontrol_show(slurm_id: str) -> list[str]:
    return ["scontrol", "-o", "show", "job", _slurm_id(slurm_id)]


def scancel(slurm_id: str) -> list[str]:
    return ["scancel", _slurm_id(slurm_id)]


def scontrol_start_time(slurm_id: str, seconds: int | None) -> list[str]:
    """Move the begin time of a pending job: StartTime=now+<seconds>, relative for the same
    reason as sbatch --begin (the cluster's time zone is not known), or StartTime=now."""
    if seconds is not None and (not isinstance(seconds, int) or not 0 < seconds < 10**9):
        raise UnsafeCommand(f"{seconds!r} is not a whole number of seconds ahead")
    value = "now" if seconds is None else f"now+{seconds}"
    return ["scontrol", "update", f"JobId={_slurm_id(slurm_id)}", f"StartTime={value}"]


def scontrol_nice(slurm_id: str, nice: int) -> list[str]:
    if not isinstance(nice, int) or not 0 <= nice <= NICE_LIMIT:
        raise UnsafeCommand(f"{nice!r} is not a Nice value from 0 to {NICE_LIMIT}")
    return ["scontrol", "update", f"JobId={_slurm_id(slurm_id)}", f"Nice={nice}"]


def ws(root: str, job_id: str, verb: str) -> list[str]:
    """The workstation helper in the job's folder (remote/scripts/qcw-ws.sh)."""
    if verb not in ("start", "status", "cancel"):
        raise UnsafeCommand(f"{verb!r} is not a verb of {WS_HELPER}")
    return ["sh", f"{job_dir(root, job_id)}/{WS_HELPER}", verb]


def to_command(argv: Sequence[str]) -> str:
    return " ".join(_word(word) for word in argv)


def _is_job_dir(path: str, root: str) -> bool:
    prefix = f"{root}/jobs/"
    return path.startswith(prefix) and bool(JOB_ID.fullmatch(path[len(prefix):]))


def allowed_on_automation(argv: Sequence[str], root: str, user: str) -> bool:
    """True only for the commands that qcw-remote-guard allows (spec section 3)."""
    if not argv or not all(WORD.fullmatch(w) for w in argv):
        return False
    match list(argv):
        case ["mkdir", "-p", path]:
            return _is_job_dir(path, root)
        case ["tar", "-xf", "-", "-C", path]:
            return _is_job_dir(path, root)
        case ["tar", "-cf", "-", "-C", path, "output", "qcw-state"]:
            return _is_job_dir(path, root)
        case ["tail", "-c", start, path]:
            return (bool(TAIL_START.fullmatch(start)) and path.endswith(PROGRESS_PATH)
                    and _is_job_dir(path[: -len(PROGRESS_PATH)], root))
        case ["sbatch", "--parsable", script]:
            suffix = "/" + JOB_SCRIPT
            return script.endswith(suffix) and _is_job_dir(script[: -len(suffix)], root)
        case ["sbatch", "--parsable", begin, script]:
            suffix = "/" + JOB_SCRIPT
            return (bool(BEGIN.fullmatch(begin)) and script.endswith(suffix)
                    and _is_job_dir(script[: -len(suffix)], root))
        case ["squeue", "-u", who, "-h", "-o", fmt]:
            return who == user and fmt == SQUEUE_FORMAT
        case ["sacct", "-j", ids, "-n", "-P", "-o", fields]:
            return bool(SLURM_IDS.fullmatch(ids)) and fields == SACCT_FIELDS
        case ["sacct", "-j", ids, "-X", "-n", "-P", "-o", fields]:
            return bool(SLURM_IDS.fullmatch(ids)) and fields == SACCT_FIELDS
        case ["scancel", slurm_id]:
            return bool(SLURM_ID.fullmatch(slurm_id))
        case ["scontrol", "-o", "show", "job", slurm_id]:
            return bool(SLURM_ID.fullmatch(slurm_id))
        case ["scontrol", "update", job, change]:
            slurm_id = job.removeprefix("JobId=")
            if job == slurm_id or not SLURM_ID.fullmatch(slurm_id):
                return False
            if NICE.fullmatch(change):
                return int(change.removeprefix("Nice=")) <= NICE_LIMIT
            return bool(START_TIME.fullmatch(change))
    return False


@dataclass(frozen=True)
class RemoteFacts:
    """What the probe found over the interactive login (remote/hub.py runs it on connect)."""

    user: str
    cpus: int
    tools: frozenset[str]
    gpus: tuple[str, ...]
    image_stat: str | None = None  # "<size>:<mtime>" of the image file, when there is one
    image_digest: str | None = None  # the content of "<image>.digest", when there is one
    arch: str | None = None  # uname -m on the login host; None from a probe before this check
    # Whether GHCR answered an HTTP request from the login host; None without curl there. The
    # login host's answer says nothing about the compute nodes.
    registry_reachable: bool | None = None


# Reported, not required: on a Pyxis cluster the login node may lack enroot and mksquashfs
# while the compute nodes have them (docs/evidence/2026-12-03-pyxis-enroot-probes).
_TOOLS = ("sbatch", "squeue", "sacct", "scancel", "scontrol", "srun", "tar", "apptainer",
          "enroot", "mksquashfs", "docker", "setsid", "nvidia-smi")


def probe_command(modules: Sequence[str], image_path: str | None) -> str:
    """A bash login command that reports the user, CPUs, tools, GPUs and the image file. It is
    sent only over the interactive login, never to an automation host."""
    lines = ["# qcw-probe 1"]
    lines += [f"module load {_word(m)} >/dev/null 2>&1" for m in modules]
    lines += [
        "printf 'user=%s\\n' \"$(id -un)\"",
        "printf 'cpus=%s\\n' \"$(nproc 2>/dev/null || echo 0)\"",
        f"for c in {' '.join(_TOOLS)}; do",
        "  if command -v \"$c\" >/dev/null 2>&1; then printf 'tool=%s\\n' \"$c\"; fi",
        "done",
        "if command -v nvidia-smi >/dev/null 2>&1; then",
        "  nvidia-smi --query-gpu=index --format=csv,noheader 2>/dev/null | sed 's/^/gpu=/'",
        "fi",
        "printf 'arch=%s\\n' \"$(uname -m)\"",
        # GHCR answers 401 to an anonymous /v2/ request: any HTTP code means it can be reached,
        # and 000 that no answer came.
        "if command -v curl >/dev/null 2>&1; then printf 'registry=%s\\n' "
        "\"$(curl -s -o /dev/null -w %{http_code} --max-time 10 https://ghcr.io/v2/)\"; fi",
    ]
    if image_path is not None:
        path = _word(image_path)
        lines += [
            f"if [ -f {path} ]; then printf 'image_stat=%s\\n' \"$(stat -c %s:%Y {path})\"; fi",
            f"if [ -f {path}.digest ]; then printf 'image_digest=%s\\n' "
            f"\"$(cat {path}.digest)\"; fi",
        ]
    return "bash -lc " + shlex.quote("\n".join(lines))


def parse_probe(stdout: str) -> RemoteFacts:
    values: dict[str, list[str]] = {}
    for line in stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values.setdefault(key.strip(), []).append(value.strip())
    cpus = values.get("cpus", ["0"])[0]
    return RemoteFacts(
        user=values.get("user", [""])[0], cpus=int(cpus) if cpus.isdigit() else 0,
        tools=frozenset(values.get("tool", [])), gpus=tuple(values.get("gpu", [])),
        image_stat=values.get("image_stat", [None])[0],
        image_digest=values.get("image_digest", [None])[0],
        arch=values.get("arch", [None])[0] or None,
        registry_reachable=_reachable(values.get("registry", [None])[0]))


def _reachable(code: str | None) -> bool | None:
    if code is None:
        return None
    return code.isdigit() and int(code) > 0
