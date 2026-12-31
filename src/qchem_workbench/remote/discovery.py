"""What the login node says about a Slurm cluster: the read-only checks behind "set up a cluster
from its address" (docs/decisions.md, "Setting up a cluster from its address").

Each check is a list of attempts. An attempt is one bash login command with its own time limit
and a parser. The first attempt that gives an answer decides the check; when none does, the
check is "unknown" and keeps each attempt's reason, and the next check runs. No failure of a
check ever stops the others. Every command only reads: `sbatch --test-only` asks Slurm whether
it would take a job and submits nothing.

The formats are those of Slurm 23.11 and 26.05. sinfo prints one line for each group of equal
nodes, a "*" after the default partition's name, and "32094+" for a group whose nodes have at
least that memory.
"""

import re
import shlex
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from ..jobs.targets import REMOTE_PATH_PATTERN, SLURM_NAME_PATTERN

CHECK_SECONDS = 20.0  # provisional: slurmdbd can be slow, and the next attempt waits for this
FOLDER_SECONDS = 30.0  # provisional
CHANNEL_GRACE_SECONDS = 10.0  # the login shell's own start, before the command's limit
MAX_REASON = 300
BEGIN, EXIT = "QCW-BEGIN", "QCW-EXIT"
SINFO_FORMAT = "%P|%a|%l|%D|%c|%m|%G|%f|%T"
ASSOC_FORMAT = "Cluster,Account,Partition,QOS,DefaultQOS,GrpTRES,MaxJobs,MaxWall"
CONFIG_KEYS = ("AccountingStorageEnforce", "AccountingStorageType", "ClusterName",
               "DefMemPerCPU", "DefMemPerNode", "EnforcePartLimits", "MaxMemPerCPU",
               "MaxMemPerNode", "SelectType", "SelectTypeParameters", "SLURM_VERSION")
# The start of each node state that takes no jobs. A node that Slurm has powered down starts
# again for a job ("powered_down", "idle~"), so it counts as up.
_DOWN = ("down", "drain", "drng", "fail", "maint", "unk", "inval", "no_respond")


class NoAnswer(Exception):
    """An attempt gave nothing that decides the check; the message says why."""


@dataclass(frozen=True)
class SlurmFacts:
    version: str | None
    config: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Account:
    name: str
    cluster: str = ""
    partitions: tuple[str, ...] = ()  # () means every partition
    qos: tuple[str, ...] = ()
    default_qos: str | None = None
    max_minutes: int | None = None


@dataclass(frozen=True)
class AccountsFacts:
    accounts: tuple[Account, ...] = ()
    # False when Slurm accepted a test without an account, True when it refused one.
    required: bool | None = None


@dataclass(frozen=True)
class GpuGroup:
    type: str | None  # the GRES type; None for "gpu:4"
    count: int


@dataclass(frozen=True)
class NodeGroup:
    nodes: int
    cpus: int
    memory_mb: int
    gpus: tuple[GpuGroup, ...] = ()
    up: bool = True


@dataclass(frozen=True)
class Partition:
    name: str
    default: bool = False
    up: bool = True
    max_minutes: int | None = None  # None: no limit, or not known (limit_known)
    limit_known: bool = True
    nodes: tuple[NodeGroup, ...] = ()
    allow_accounts: tuple[str, ...] | None = None  # None: every account
    deny_accounts: tuple[str, ...] = ()
    allow_groups: tuple[str, ...] | None = None
    allow_qos: tuple[str, ...] | None = None
    root_only: bool = False
    max_mem_per_node_mb: int | None = None
    max_mem_per_cpu_mb: int | None = None

    @property
    def up_nodes(self) -> tuple[NodeGroup, ...]:
        return tuple(g for g in self.nodes if g.up)

    @property
    def gpus(self) -> tuple[GpuGroup, ...]:
        return tuple(dict.fromkeys(g for group in self.up_nodes for g in group.gpus))


@dataclass(frozen=True)
class Folder:
    label: str
    path: str
    state: Literal["ok", "missing", "not_writable", "odd_name"]
    real: str | None = None
    free_kb: int | None = None


CheckId = Literal["slurm", "accounts", "partitions", "partition_rules", "qos", "groups",
                  "folders", "quota", "software", "containers"]


@dataclass(frozen=True)
class CheckResult:
    id: str
    label: str
    optional: bool
    state: Literal["known", "unknown"]
    value: Any = None
    source: str | None = None  # the attempt that answered
    # (attempt, why it gave no answer), in order; also kept when a later attempt answered
    failed: tuple[tuple[str, str], ...] = ()

    @property
    def reason(self) -> str:
        return " ".join(f"{name}: {_sentence(why)}" for name, why in self.failed)


def _sentence(text: str) -> str:
    return text if text.endswith((".", "!", "?")) else text + "."


@dataclass(frozen=True)
class Attempt:
    name: str  # what the researcher reads, such as "sacctmgr"
    script: str  # the bash lines
    parse: Callable[[str, int], Any]  # (output, exit status) -> value, or raises NoAnswer
    seconds: float = CHECK_SECONDS

    def command(self, check: str) -> str:
        """One bash login command. The markers separate the answer from what the site's login
        scripts print, and the header line names the attempt."""
        return "bash -lc " + shlex.quote(
            f"# qcw-discover {check}/{self.name}\nexport LC_ALL=C\necho {BEGIN}\n"
            f"(\n{self.script}\n) 2>&1\necho \"{EXIT} $?\"")


@dataclass(frozen=True)
class Check:
    id: str
    label: str
    attempts: tuple[Attempt, ...]
    optional: bool = False


def unwrap(text: str) -> tuple[str, int]:
    """The answer between the markers and its exit status."""
    _, begin, rest = text.partition(f"{BEGIN}\n")
    body, end, status = rest.rpartition(f"{EXIT} ")
    if not begin or not end or not status.strip().isdigit():
        raise NoAnswer("the command stopped before it answered")
    return body, int(status.strip())


def first_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0][:MAX_REASON] if lines else ""


def _ok(output: str, status: int) -> str:
    if status == 124:  # coreutils timeout
        raise NoAnswer(f"it did not answer within {CHECK_SECONDS:g} seconds")
    if status == 127 or "failed to run command" in output:
        raise NoAnswer("the command is not on this cluster")
    if status != 0:
        raise NoAnswer(first_line(output) or f"it ended with exit code {status}")
    if not output.strip():
        raise NoAnswer("it printed nothing")
    return output


# Values ------------------------------------------------------------------------------------

def parse_minutes(text: str) -> tuple[int | None, bool]:
    """(minutes, known). A limit of "infinite", "UNLIMITED" or "" is (None, True); a text that
    is no time is (None, False). Seconds round down."""
    value = text.strip().lower()
    if value in ("", "infinite", "unlimited", "none", "n/a", "partition_limit"):
        return None, value != "n/a"
    match = re.fullmatch(r"(?:(\d+)-)?(\d+)(?::(\d+))?(?::(\d+))?", value)
    if match is None:
        return None, False
    days, a, b, c = match.groups()
    if days is not None:  # days-hours[:minutes[:seconds]]
        return int(days) * 1440 + int(a) * 60 + int(b or 0), True
    if c is not None:  # hours:minutes:seconds
        return int(a) * 60 + int(b), True
    return int(a), True  # minutes[:seconds]


def time_text(minutes: int) -> str:
    """Minutes as sbatch --time takes them: 24:00:00, or 7-00:00:00 above one day."""
    days, rest = divmod(minutes, 1440)
    if days and minutes != 1440:
        return f"{days}-{rest // 60:02d}:{rest % 60:02d}:00"
    return f"{minutes // 60:02d}:{minutes % 60:02d}:00"


def _number(text: str) -> int:
    """32 or "32094+" (a group's smallest value) as a whole number; 0 when it is neither."""
    match = re.match(r"\d+", text.strip())
    return int(match.group()) if match else 0


def _limit_mb(text: str | None) -> int | None:
    return int(text) if text and text.isdigit() and int(text) > 0 else None


def parse_gres(text: str) -> tuple[GpuGroup, ...]:
    """The GPUs in a GRES text such as "gpu:a100:4(S:0-1),shard:a100:16". Shards are slices of
    the GPUs already listed, so they are left out."""
    groups = []
    for item in re.sub(r"\([^)]*\)", "", text).split(","):
        parts = item.strip().split(":")
        if parts[0] != "gpu":
            continue
        count = parts[-1] if len(parts) > 1 else "1"
        if count.isdigit():
            name = ":".join(parts[1:-1]) or None
            groups.append(GpuGroup(name, int(count)))
        else:
            groups.append(GpuGroup(":".join(parts[1:]) or None, 1))
    return tuple(groups)


# Parsers -----------------------------------------------------------------------------------

def parse_config(output: str, status: int) -> SlurmFacts:
    pairs = {}
    for line in _ok(output, status).splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in CONFIG_KEYS:
            pairs[key.strip()] = value.strip()
    if not pairs:
        raise NoAnswer(first_line(output))
    return SlurmFacts(pairs.get("SLURM_VERSION"), pairs)


def parse_version(output: str, status: int) -> SlurmFacts:
    match = re.search(r"slurm\S* (\S+)", _ok(output, status))
    if match is None:
        raise NoAnswer(first_line(output))
    return SlurmFacts(match.group(1))


def _names(text: str) -> tuple[str, ...]:
    return tuple(n for n in text.split(",") if n)


def parse_sacctmgr(output: str, status: int) -> AccountsFacts:
    found: dict[tuple[str, str], Account] = {}
    limited: dict[tuple[str, str], bool] = {}
    for line in _ok(output, status).splitlines():
        parts = line.strip().split("|")
        if len(parts) != 8 or not re.fullmatch(SLURM_NAME_PATTERN, parts[1]):
            continue
        cluster, name, partition, qos, default_qos, _, _, wall = parts
        key = (cluster, name)
        old = found.get(key, Account(name, cluster))
        # One line per association: an association without a partition covers every one.
        limited[key] = limited.get(key, True) and bool(partition)
        found[key] = replace(
            old, partitions=(*old.partitions, *_names(partition)),
            qos=tuple(dict.fromkeys((*old.qos, *_names(qos)))),
            default_qos=old.default_qos or default_qos or None,
            max_minutes=old.max_minutes or parse_minutes(wall)[0])
    if not found:
        raise NoAnswer("it lists no account for you")
    return AccountsFacts(tuple(a if limited[k] else replace(a, partitions=())
                               for k, a in found.items()))


def parse_sshare(output: str, status: int) -> AccountsFacts:
    names = dict.fromkeys(
        parts[0].strip() for line in _ok(output, status).splitlines()
        if len(parts := line.split("|")) == 3 and parts[1].strip()
        and re.fullmatch(SLURM_NAME_PATTERN, parts[0].strip()))
    if not names:
        raise NoAnswer("it lists no account for you")
    return AccountsFacts(tuple(Account(n) for n in names))


def parse_test_only(output: str, status: int) -> AccountsFacts:
    if status == 0 and "to start at" in output:
        return AccountsFacts(required=False)
    if status not in (0, 124, 127) and re.search(r"account", output, re.I):
        return AccountsFacts(required=True)
    _ok(output, status)
    raise NoAnswer(first_line(output))


def parse_sinfo(output: str, status: int) -> tuple[Partition, ...]:
    found: dict[str, Partition] = {}
    for line in _ok(output, status).splitlines():
        parts = line.strip().split("|")
        if len(parts) != 9:
            continue
        name = parts[0].removesuffix("*")
        if not re.fullmatch(SLURM_NAME_PATTERN, name):
            continue
        minutes, known = parse_minutes(parts[2])
        state = parts[8].lower()
        group = NodeGroup(_number(parts[3]), _number(parts[4]), _number(parts[5]),
                          parse_gres(parts[6]), up=not state.startswith(_DOWN))
        old = found.get(name)
        found[name] = (replace(old, nodes=(*old.nodes, group)) if old else
                       Partition(name, default=parts[0].endswith("*"),
                                 up=parts[1].lower() == "up", max_minutes=minutes,
                                 limit_known=known, nodes=(group,)))
    if not found:
        raise NoAnswer(first_line(output))
    return tuple(found.values())


_PAIR = re.compile(r"(\w+)=(\S*)")


def _allowed(value: str | None) -> tuple[str, ...] | None:
    return None if value in (None, "", "ALL", "(null)") else _names(value)


def parse_rules(output: str, status: int) -> tuple[Partition, ...]:
    """scontrol show partition --oneliner. The node groups are averages of the partition's
    totals, which sinfo's own groups replace when sinfo answers (merge_partitions)."""
    found = []
    for line in _ok(output, status).splitlines():
        f = dict(_PAIR.findall(line))
        name = f.get("PartitionName", "")
        if not re.fullmatch(SLURM_NAME_PATTERN, name):
            continue
        minutes, known = parse_minutes(f.get("MaxTime", "n/a"))
        nodes = _number(f.get("TotalNodes", "0"))
        tres = dict(item.split("=", 1) for item in f.get("TRES", "").split(",") if "=" in item)
        gpus = tuple(GpuGroup(key.removeprefix("gres/gpu:"), _number(value))
                     for key, value in tres.items() if key.startswith("gres/gpu:"))
        if not gpus and _number(tres.get("gres/gpu", "0")):
            gpus = (GpuGroup(None, _number(tres["gres/gpu"])),)
        group = (NodeGroup(nodes, _number(f.get("TotalCPUs", "0")) // nodes,
                           memory_mb(tres.get("mem", "")) // nodes, gpus),) if nodes else ()
        found.append(Partition(
            name, default=f.get("Default") == "YES", up=f.get("State") == "UP",
            max_minutes=minutes, limit_known=known, nodes=group,
            allow_accounts=_allowed(f.get("AllowAccounts")),
            deny_accounts=_names(f.get("DenyAccounts", "")),
            allow_groups=_allowed(f.get("AllowGroups")), allow_qos=_allowed(f.get("AllowQos")),
            root_only=f.get("RootOnly") == "YES",
            max_mem_per_node_mb=_limit_mb(f.get("MaxMemPerNode")),
            max_mem_per_cpu_mb=_limit_mb(f.get("MaxMemPerCPU"))))
    if not found:
        raise NoAnswer(first_line(output))
    return tuple(found)


def memory_mb(text: str) -> int:
    """16G, 500M or 643935M in MB; 0 when the text is no size."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([KMGTP]?)", text)
    if match is None:
        return 0
    scale = {"K": 1 / 1024, "": 1, "M": 1, "G": 1024, "T": 1024**2, "P": 1024**3}
    return int(float(match.group(1)) * scale[match.group(2)])


def parse_qos(output: str, status: int) -> dict[str, int | None]:
    limits = {}
    for line in _ok(output, status).splitlines():
        parts = line.strip().split("|")
        if len(parts) == 2 and re.fullmatch(SLURM_NAME_PATTERN, parts[0]):
            limits[parts[0]] = parse_minutes(parts[1])[0]
    if not limits:
        raise NoAnswer(first_line(output))
    return limits


def parse_groups(output: str, status: int) -> tuple[str, ...]:
    return tuple(_ok(output, status).split())


def parse_folders(output: str, status: int) -> tuple[Folder, ...]:
    """The folders the script looked at, each real folder once, by the first name found."""
    found: list[Folder] = []
    seen: set[str] = set()
    for line in _ok(output, status).splitlines():
        parts = line.removeprefix("folder=").split("|")
        if not line.startswith("folder=") or len(parts) != 6:
            continue
        label, path, exists, writable, real, free = parts
        path = re.sub(r"(?<=.)/+$", "", path)
        if (real or path) in seen:
            continue
        seen.add(real or path)
        # Such a path cannot be written into a job script without quoting.
        odd = (not re.fullmatch(REMOTE_PATH_PATTERN, path)
               or any(p in (".", "..") for p in path.split("/")))
        state = ("missing" if exists != "yes" else "odd_name" if odd
                 else "ok" if writable == "yes" else "not_writable")
        found.append(Folder(label, path, state, real or None,
                            int(free) if free.isdigit() else None))
    if not found:
        raise NoAnswer(first_line(output))
    return tuple(found)


def parse_lines(output: str, status: int) -> tuple[str, ...]:
    return tuple(_ok(output, status).splitlines()[:20])


def parse_containers(output: str, status: int) -> bool:
    text = _ok(output, status)
    if "pyxis=" not in text:
        raise NoAnswer(first_line(text))
    return "pyxis=yes" in text


# The checks --------------------------------------------------------------------------------

_LOOK = """look() {
  if [ -z "$2" ]; then return; fi
  exists=no; writable=no; real=; free=
  if [ -d "$2" ]; then
    exists=yes
    if [ -w "$2" ] && [ -x "$2" ]; then writable=yes; fi
    real=$(cd "$2" 2>/dev/null && pwd -P)
    free=$(timeout 5 df -Pk "$2" 2>/dev/null | awk 'NR == 2 {print $4}')
  fi
  printf 'folder=%s|%s|%s|%s|%s|%s\\n' "$1" "$2" "$exists" "$writable" "$real" "$free"
}
look home "$HOME"
"""
_FOLDERS = _LOOK + """look '$SCRATCH' "${SCRATCH:-}"
look scratch "$HOME/scratch"
look scratch "/scratch/$(id -un)"
look '$PROJECT' "${PROJECT:-}"
look project "$HOME/project"
for d in "$HOME"/projects/*; do if [ -d "$d" ]; then look project "$d"; fi; done
look '$WORK' "${WORK:-}"
look work "$HOME/work"
"""


def _timed(command: str) -> str:
    return f"timeout {CHECK_SECONDS:g} {command}"


# Used only when the environment check itself (remote/environment.py) gives no answer.
PYTHON_ALONE = Attempt(
    "python3", "printf 'home=%s\\n' \"$HOME\"\nprintf 'system_python=%s\\n' \"$(" + _timed(
        "python3 -c 'import platform; print(platform.python_version())'") + " 2>/dev/null)\"",
    lambda output, status: _ok(output, status))

CHECKS: tuple[Check, ...] = (
    Check("slurm", "Slurm", (
        Attempt("scontrol", _timed("scontrol show config")
                + f" | grep -E '^({'|'.join(CONFIG_KEYS)}) *='", parse_config),
        Attempt("sbatch", _timed("sbatch --version"), parse_version))),
    Check("accounts", "Your accounts", (
        Attempt("sacctmgr", _timed("sacctmgr -nP show assoc user=\"$(id -un)\" "
                                   f"format={ASSOC_FORMAT}"), parse_sacctmgr),
        Attempt("sshare", _timed("sshare -nP -U -o Account,User,RawShares"), parse_sshare),
        Attempt("test-only", _timed("sbatch --test-only --time=2 --cpus-per-task=1 --mem=500M "
                                    "--wrap=true"), parse_test_only))),
    Check("partitions", "Partitions and nodes", (
        Attempt("sinfo", _timed(f"sinfo -h -o '{SINFO_FORMAT}'"), parse_sinfo),)),
    Check("partition_rules", "Partition rules", (
        Attempt("scontrol", _timed("scontrol show partition --oneliner"), parse_rules),)),
    Check("qos", "QOS limits", (
        Attempt("sacctmgr", _timed("sacctmgr -nP show qos format=Name,MaxWall"), parse_qos),),
          optional=True),
    Check("groups", "Your groups", (Attempt("id", "id -Gn", parse_groups),), optional=True),
    Check("folders", "Folders and free space", (
        Attempt("all", _FOLDERS, parse_folders, FOLDER_SECONDS),
        Attempt("home", _LOOK, parse_folders))),
    Check("quota", "Quota", (
        Attempt("quota", _timed("quota -s"), parse_lines),
        Attempt("diskusage_report", _timed("diskusage_report"), parse_lines)), optional=True),
    Check("containers", "Container tools", (
        Attempt("srun", "if " + _timed("srun --help") + " 2>&1 | grep -q -- --container-image; "
                "then echo pyxis=yes; else echo pyxis=no; fi", parse_containers),),
          optional=True),
)

Run = Callable[[str, float], str]  # (command, seconds) -> what it printed


def run_check(check: Check, run: Run) -> CheckResult:
    """Try the check's attempts in turn. Never raises: an attempt that fails in any way gives
    its reason, and the next one runs."""
    failed: list[tuple[str, str]] = []
    for attempt in check.attempts:
        try:
            output, status = unwrap(run(attempt.command(check.id),
                                        attempt.seconds + CHANNEL_GRACE_SECONDS))
            value = attempt.parse(output, status)
        except Exception as exc:  # the rule: one failed check never stops the discovery
            failed.append((attempt.name, (str(exc) or type(exc).__name__)[:MAX_REASON]))
            continue
        return CheckResult(check.id, check.label, check.optional, "known", value, attempt.name,
                           tuple(failed))
    return CheckResult(check.id, check.label, check.optional, "unknown", failed=tuple(failed))


def merge_partitions(seen: tuple[Partition, ...] | None, rules: tuple[Partition, ...] | None
                     ) -> tuple[Partition, ...]:
    """sinfo's partitions with scontrol's rules; either alone when the other gave nothing."""
    if not seen:
        return rules or ()
    by_name = {p.name: p for p in rules or ()}
    merged = []
    for p in seen:
        rule = by_name.get(p.name)
        merged.append(p if rule is None else replace(
            rule, default=p.default or rule.default, up=p.up and rule.up, nodes=p.nodes,
            max_minutes=p.max_minutes if p.limit_known else rule.max_minutes,
            limit_known=p.limit_known or rule.limit_known))
    return tuple(merged)
