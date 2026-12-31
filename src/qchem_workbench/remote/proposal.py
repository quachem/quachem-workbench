"""The settings proposed for a cluster from what the login node said (remote/discovery.py;
docs/decisions.md, "Setting up a cluster from its address").

propose() applies fixed rules. Each setting has a value, one plain sentence of reason and the
options found. When the evidence does not decide a setting, its value is None and needs_choice
is True, and settings_config() refuses to build a target until the researcher has chosen.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..core.gpu import MIN_COMPUTE_CAPABILITY
from ..jobs.targets import (
    DEFAULT_MEM_PER_JOB,
    MEMORY_PATTERN,
    REMOTE_PATH_PATTERN,
    SLURM_NAME_PATTERN,
    TIME_LIMIT_PATTERN,
    SlurmConfig,
    TargetConfig,
)
from .discovery import (
    Account,
    AccountsFacts,
    CheckResult,
    Folder,
    NodeGroup,
    Partition,
    merge_partitions,
    parse_minutes,
    time_text,
)
from .environment import (
    EnvironmentFacts,
    SetupPlan,
    newest_engine_problem,
    propose_setup,
    status,
)
from .gpu_models import gpu_support

DEFAULT_CPUS = 8  # provisional: the default of qcw targets add-slurm
DEFAULT_MAX_CONCURRENT = 4  # provisional, as DEFAULT_CPUS
DEFAULT_MINUTES = parse_minutes(SlurmConfig().time_limit)[0]
DEFAULT_MEM_MB = 16 * 1024  # DEFAULT_MEM_PER_JOB
MIN_FREE_KB = 5 * 1024**2  # provisional: 5 GB
NODE_MEMORY_SHARE = 0.9  # provisional: the system keeps some of each node's memory
ROOT_NAME = "qcw"
CAPABILITY = ".".join(map(str, MIN_COMPUTE_CAPABILITY))
SCRATCH, HOME, PROJECT = ("$SCRATCH", "scratch"), ("home",), ("$PROJECT", "project", "$WORK",
                                                              "work")


class ClusterSettings(BaseModel):
    """The settings a researcher can change in a proposal. A field that is left out keeps the
    proposed value; null for partition, account, qos, memory or gpu_type sends no such option."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    account: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    partition: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    qos: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    remote_root: str | None = Field(default=None, pattern=REMOTE_PATH_PATTERN, max_length=1024)
    time_limit: str | None = Field(default=None, pattern=TIME_LIMIT_PATTERN)
    cpus_per_job: int | None = Field(default=None, ge=1, le=1024)
    mem_per_job: str | None = Field(default=None, pattern=MEMORY_PATTERN)
    gpus_per_job: int | None = Field(default=None, ge=0, le=8)
    gpu_type: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    setup: str | None = Field(default=None, pattern="^(cluster|uv|module)$")
    max_concurrent: int | None = Field(default=None, ge=1, le=64)


LABELS = {
    "account": "Account to charge", "partition": "Partition", "qos": "QOS",
    "remote_root": "The workbench's folder there", "time_limit": "Time limit per job",
    "cpus_per_job": "CPUs per job", "mem_per_job": "Memory per job",
    "gpus_per_job": "GPUs per job", "gpu_type": "GPU type", "setup": "Python and PySCF",
    "max_concurrent": "Jobs at once",
}
REQUIRED = ("remote_root", "time_limit", "cpus_per_job", "gpus_per_job", "setup",
            "max_concurrent")


class ChoiceNeeded(ValueError):
    """A setting that the evidence does not decide has no choice yet."""


@dataclass(frozen=True)
class Option:
    value: Any
    label: str
    # Other settings that go with this option, such as the partition that has the GPUs.
    also: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Setting:
    key: str
    value: Any
    reason: str
    options: tuple[Option, ...] = ()
    needs_choice: bool = False

    @property
    def label(self) -> str:
        return LABELS[self.key]


@dataclass(frozen=True)
class Proposal:
    settings: tuple[Setting, ...]
    # What the cluster lacks for jobs to run, each a sentence for the support report.
    missing: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    plan: SetupPlan | None = None
    # The cluster's newest quachem-engine module, when it can run jobs.
    engine_module: str | None = None

    def get(self, key: str) -> Setting:
        return next(s for s in self.settings if s.key == key)


# Pieces ------------------------------------------------------------------------------------

def _gb(kb: int) -> str:
    return f"{kb / 1024**2:,.0f} GB"


def duration(minutes: int | None) -> str:
    if minutes is None:
        return "no time limit"
    if minutes % 1440 == 0 and minutes > 1440:
        return f"up to {minutes // 1440} days"
    if minutes % 60 == 0:
        return f"up to {minutes // 60} hour{'' if minutes == 60 else 's'}"
    return f"up to {minutes} minutes"


def describe(p: Partition) -> str:
    """A partition in words, for a menu."""
    nodes = sum(g.nodes for g in p.up_nodes)
    parts = [f"{nodes} node{'' if nodes == 1 else 's'} running" if p.nodes else "nodes unknown"]
    if p.up_nodes:
        parts.append(f"up to {max(g.cpus for g in p.up_nodes)} CPUs and "
                     f"{max(g.memory_mb for g in p.up_nodes) // 1024} GB per node")
    gpus = [g.type or "GPU" for g in p.gpus]
    if gpus:
        parts.append("GPUs: " + ", ".join(dict.fromkeys(gpus)))
    parts.append(duration(p.max_minutes) if p.limit_known else "time limit unknown")
    return f"{p.name} ({'; '.join(parts)})"


def _in(names: tuple[str, ...], name: str) -> bool:
    return name.lower() in (n.lower() for n in names)


def open_to(p: Partition, account: Account | None, groups: tuple[str, ...]) -> bool:
    """Whether the partition's rules let the account and the user's groups in, as far as they
    are known. Slurm itself decides when a job is submitted."""
    if not p.up or p.root_only:
        return False
    if p.allow_groups is not None and groups and not set(p.allow_groups) & set(groups):
        return False
    if account is None:
        return True
    if p.allow_accounts is not None and not _in(p.allow_accounts, account.name):
        return False
    if _in(p.deny_accounts, account.name):
        return False
    return not account.partitions or _in(account.partitions, p.name)


def _account(facts: AccountsFacts | None, cluster: str | None
             ) -> tuple[Setting, tuple[Account, ...]]:
    if facts is None:
        return Setting("account", None, "The workbench could not read your accounts. Leave this "
                       "empty to use Slurm's default, or enter the account your group uses."
                       ), ()
    accounts = facts.accounts
    # One accounting database can serve several clusters, and lists the accounts of each.
    here = tuple(a for a in accounts if cluster and a.cluster.lower() == cluster.lower())
    accounts = here or accounts
    unique = tuple({a.name: a for a in accounts}.values())
    if len(unique) == 1:
        return Setting("account", unique[0].name, "It is the only account you have on this "
                       "cluster.", (Option(unique[0].name, unique[0].name),)), unique
    if unique:
        return Setting("account", None, f"You have {len(unique)} accounts, and each job is "
                       "charged to one of them. Choose the one to charge.",
                       tuple(Option(a.name, a.name) for a in unique), needs_choice=True), unique
    if facts.required:
        return Setting("account", None, "Slurm refused a test without an account, and the "
                       "workbench found no account of yours. Enter the account your group "
                       "uses.", needs_choice=True), ()
    return Setting("account", None, "Slurm accepts your jobs without an account."), ()


def _partition(partitions: tuple[Partition, ...], account: Account | None,
               groups: tuple[str, ...]) -> tuple[Setting, tuple[Partition, ...]]:
    if not partitions:
        return Setting("partition", None, "The workbench could not read the partitions. Leave "
                       "this empty to use Slurm's default partition."), ()
    usable = tuple(p for p in partitions if open_to(p, account, groups))
    listed = tuple(Option(p.name, describe(p)) for p in usable)
    default = next((p for p in partitions if p.default), None)
    if default is not None and default in usable:
        return Setting("partition", default.name, "It is the cluster's default partition.",
                       (*listed, Option(None, "Let Slurm choose"))), usable
    if len(usable) == 1:
        return Setting("partition", usable[0].name, "It is the only partition that is open to "
                       "you.", listed), usable
    if not usable:
        return Setting("partition", None, "No partition is open to you, as far as the workbench "
                       "can tell.", tuple(Option(p.name, describe(p)) for p in partitions),
                       needs_choice=True), ()
    why = ("The cluster has no default partition." if default is None else
           f"The default partition, {default.name}, is not open to you now.")
    return Setting("partition", None, f"{why} Choose where your jobs run.", listed,
                   needs_choice=True), usable


def _time(p: Partition | None, account: Account | None,
          qos: Mapping[str, int | None]) -> Setting:
    limits = []
    if p is not None and p.max_minutes is not None:
        limits.append((p.max_minutes, f"partition {p.name} allows"))
    if account is not None and account.max_minutes is not None:
        limits.append((account.max_minutes, f"account {account.name} allows"))
    if account is not None:
        name = account.default_qos or (account.qos[0] if len(account.qos) == 1 else None)
        if name and qos.get(name) is not None:
            limits.append((qos[name], f"QOS {name} allows"))
    limits = [x for x in limits if 0 < x[0] < DEFAULT_MINUTES]
    if limits:
        minutes, who = min(limits)
        return Setting("time_limit", time_text(minutes), f"It is the longest time that {who}.")
    known = p is not None and p.limit_known
    return Setting("time_limit", time_text(DEFAULT_MINUTES), "It is the workbench's own "
                   "default of 24 hours" + ("; the cluster allows it." if known else "."))


def _fits(g: NodeGroup, p: Partition) -> bool:
    return g.cpus >= DEFAULT_CPUS and _room(g, p, DEFAULT_CPUS) >= DEFAULT_MEM_MB


def _room(g: NodeGroup, p: Partition, cpus: int) -> int:
    """The memory in MB that a job with these CPUs can ask for on such a node."""
    room = [g.memory_mb]
    if p.max_mem_per_node_mb:
        room.append(p.max_mem_per_node_mb)
    if p.max_mem_per_cpu_mb:
        room.append(p.max_mem_per_cpu_mb * cpus)
    return min(room)


def _size(p: Partition | None) -> tuple[Setting, Setting]:
    default = "It is the workbench's own default"
    groups = tuple(g for g in (p.up_nodes if p else ()) if g.cpus and g.memory_mb)
    if not groups:
        why = f"{default}. The workbench could not read the size of the nodes."
        return (Setting("cpus_per_job", DEFAULT_CPUS, why),
                Setting("mem_per_job", DEFAULT_MEM_PER_JOB, why))
    if any(_fits(g, p) for g in groups):
        why = f"{default}, and the nodes of {p.name} have room for it."
        return (Setting("cpus_per_job", DEFAULT_CPUS, why),
                Setting("mem_per_job", DEFAULT_MEM_PER_JOB, why))
    best = max(groups, key=lambda g: (g.memory_mb, g.cpus))
    cpus = min(DEFAULT_CPUS, best.cpus)
    memory = min(DEFAULT_MEM_MB, _room(best, p, cpus), int(best.memory_mb * NODE_MEMORY_SHARE))
    return (Setting("cpus_per_job", cpus,
                    f"{default}." if cpus == DEFAULT_CPUS else
                    f"The largest nodes of {p.name} have {best.cpus} CPUs."),
            Setting("mem_per_job", f"{memory}M", f"{p.name} cannot give a job the workbench's "
                    f"default of {DEFAULT_MEM_PER_JOB}, so this is what fits its largest nodes."
                    ))


def _gpu_reason(p: Partition) -> str:
    """Why jobs in the partition do not use its GPUs."""
    for g in p.gpus:
        support = gpu_support(g.type)
        if support.state == "too_old":
            have = ".".join(map(str, support.compute_capability))
            return (f"The GPUs here ({g.type}) are too old for GPU4PySCF: they have compute "
                    f"capability {have}, and it needs {CAPABILITY} or later. Jobs use CPUs.")
        if support.state == "not_nvidia":
            return (f"The GPUs here ({g.type}) are not from NVIDIA, and the workbench's GPU "
                    "jobs need an NVIDIA GPU. Jobs use CPUs.")
    names = ", ".join(dict.fromkeys(g.type or "a GPU without a model name" for g in p.gpus))
    return (f"The workbench does not know whether GPU4PySCF can use the GPUs here ({names}), so "
            "jobs use CPUs. Choose 1 GPU and run the test job to find out.")


def _gpu(p: Partition | None, usable: tuple[Partition, ...]) -> tuple[Setting, Setting]:
    options = [Option(0, "No GPU: jobs run on CPUs", {"gpu_type": None})]
    for q in ((p,) if p else ()) + tuple(q for q in usable if q is not p):
        for g in q.gpus:
            state = gpu_support(g.type).state
            if state in ("supported", "unknown"):
                where = "" if q is p else f" in partition {q.name}"
                unsure = "" if state == "supported" else ", which the workbench does not know"
                also = {"gpu_type": g.type} if q is p else {"gpu_type": g.type,
                                                            "partition": q.name}
                options.append(Option(1, f"1 GPU ({g.type or 'any model'}{unsure}){where}",
                                      also))
    here = next((g for g in (p.gpus if p else ()) if gpu_support(g.type).state == "supported"),
                None)
    if here is not None:
        return (Setting("gpus_per_job", 1, f"Partition {p.name} has GPUs that GPU4PySCF supports "
                        f"({here.type}).", tuple(options)),
                Setting("gpu_type", here.type, "It is a supported GPU model of this partition."))
    if p is not None and p.gpus:
        reason = _gpu_reason(p)
    elif any(o.value for o in options):
        reason = ("The proposed partition has no GPUs. Another partition has, and you can choose "
                  "it here.")
    elif p is None:
        reason = "The workbench does not know the partition's GPUs, so jobs use CPUs."
    else:
        reason = "The workbench found no GPUs here, so jobs use CPUs."
    return (Setting("gpus_per_job", 0, reason, tuple(options)),
            Setting("gpu_type", None, "Jobs ask for no GPU."))


def _folder(folders: tuple[Folder, ...] | None) -> tuple[Setting, tuple[str, ...]]:
    """The folder setting and notes about folders a site variable names that cannot be used."""
    notes = tuple(f"{f.label} names {f.path}, "
                  + ("which does not exist." if f.state == "missing" else
                     "which you cannot write to." if f.state == "not_writable" else
                     "which has characters the workbench cannot use in a path.")
                  for f in folders or () if f.label.startswith("$") and f.state != "ok")
    good = [f for f in folders or () if f.state == "ok"]
    options = tuple(Option(f"{f.path}/{ROOT_NAME}", f"{f.path}/{ROOT_NAME}"
                           + (f" ({_gb(f.free_kb)} free)" if f.free_kb is not None else ""))
                    for f in good)
    roomy = [f for f in good if f.free_kb is None or f.free_kb >= MIN_FREE_KB]
    ranked = [f for kind in (SCRATCH, HOME, PROJECT) for f in roomy if f.label in kind]
    if not ranked:
        why = ("The workbench found no folder of yours that it can write to with at least 5 GB "
               "free." if folders else "The workbench could not look at your folders.")
        return Setting("remote_root", None, f"{why} Enter a folder that the login node and the "
                       "compute nodes share.", options, needs_choice=True), notes
    best = ranked[0]
    kind = ("your scratch folder" if best.label in SCRATCH else "your home folder"
            if best.label in HOME else "your project folder")
    free = (f"{_gb(best.free_kb)} are free on its disk; your own quota may be smaller"
            if best.free_kb is not None else "The free space is not known")
    scratch = (" Clusters often delete old files in scratch; the workbench copies each result "
               "back when its job ends." if best.label in SCRATCH else "")
    return Setting("remote_root", f"{best.path}/{ROOT_NAME}", f"It is in {kind}, which exists "
                   f"and which you can write to. {free}.{scratch}", options), notes


def _probe_config(gpus: int, setup: str) -> TargetConfig:
    """A target with these GPUs and this setup, for remote/environment.py's rules."""
    return TargetConfig.model_validate({
        "name": "proposal", "kind": "slurm", "cpus_per_job": 1,
        "remote": {"host": "h", "username": "u", "remote_root": "/r", "runtime": "cluster",
                   "setup": setup, "slurm": {"gpus_per_job": gpus}}})


def _software(facts: EnvironmentFacts | None, full: bool, gpus: int
              ) -> tuple[Setting, SetupPlan | None, str | None, str | None]:
    """(setting, plan, what is missing, why GPU jobs cannot be set up)."""
    options = [Option("cluster", "The cluster's own Python and packages")]
    if facts is None or not full:
        return (Setting("setup", "cluster", "Jobs use the cluster's own Python and PySCF. The "
                        "workbench could not check them; it checks again after you save.",
                        tuple(options)), None, None, None)
    plan = propose_setup(facts, _probe_config(gpus, "cluster"))
    no_gpu = None
    if plan.problem and gpus:
        cpu_plan = propose_setup(facts, _probe_config(0, "cluster"))
        if cpu_plan.problem is None:
            plan, gpus, no_gpu = cpu_plan, 0, plan.problem
    uv = propose_setup(facts, _probe_config(gpus, "uv"))
    if uv.problem is None:
        options.append(Option("uv", "PySCF installed with uv from the internet"))
    if plan.problem is None:
        config = _probe_config(gpus, "cluster")
        ready = status(config, facts).state == "ready"
        how = f"loads {' and '.join(plan.modules)}" if plan.modules else "uses its python3"
        rest = ("The environment ~/quachem/env is already there." if ready else
                "PySCF is not set up yet; the workbench offers that after you save.")
        return (Setting("setup", "cluster", "Jobs use the cluster's own software, and no "
                        f"container image. The workbench {how}. {rest}", tuple(options)),
                plan, None, no_gpu)
    if uv.problem is None:
        return (Setting("setup", "uv", f"{plan.problem} The login node reaches the internet, so "
                        "the workbench can install its own Python and PySCF in your home "
                        "folder with uv.", tuple(options)), uv, None, no_gpu)
    return (Setting("setup", "cluster", plan.problem, tuple(options)), plan, plan.problem,
            no_gpu)


def _engine_module(facts: EnvironmentFacts | None, full: bool, gpus: int, setup: Setting,
                   lacking: str | None, no_gpu: str | None
                   ) -> tuple[str | None, Setting, str | None, str | None]:
    """(the module, setting, what is missing, why GPU jobs cannot be set up), with the module
    that the cluster's operators installed for every user proposed first when it can run the
    jobs. A module without GPU packages is proposed for a GPU partition only when nothing else
    can be set up."""
    if facts is None or not full or not facts.engine_modules:
        return None, setup, lacking, no_gpu
    module = facts.engine_modules[-1]
    problem = newest_engine_problem(facts, gpu=False)
    if problem is not None:
        return None, replace(setup, reason=f"{setup.reason} The cluster also has the module "
                             f"{module}, which cannot run jobs: {problem}"), lacking, no_gpu
    options = (Option("module", f"The cluster's module {module}"), *setup.options)
    no_gpu_packages = newest_engine_problem(facts, gpu=True) if gpus else None
    if no_gpu_packages is not None and lacking is None:
        return module, replace(setup, options=options, reason=(
            f"{setup.reason} The cluster's module {module} is for CPU jobs only.")
            ), lacking, no_gpu
    return module, Setting("setup", "module", (
        f"The cluster's operators installed {module} for every user, with PySCF "
        f"{facts.newest_engine_packages['pyscf']}. Jobs load it, and the workbench installs "
        "nothing but its job runner in your home folder."), options), None, no_gpu_packages


# The proposal ------------------------------------------------------------------------------

def _value(checks: Mapping[str, CheckResult], key: str) -> Any:
    result = checks.get(key)
    return result.value if result is not None and result.state == "known" else None


def propose(checks: Mapping[str, CheckResult], chosen: Mapping[str, Any] | None = None
            ) -> Proposal:
    """The proposal from the checks. chosen holds the account or partition the researcher
    picked, so the settings that depend on them (time, size, GPUs) follow the choice."""
    chosen = chosen or {}
    slurm = _value(checks, "slurm")
    partitions = merge_partitions(_value(checks, "partitions"),
                                  _value(checks, "partition_rules"))
    groups = _value(checks, "groups") or ()
    facts = _value(checks, "accounts")
    cluster = slurm.config.get("ClusterName") if slurm else None
    account_setting, accounts = _account(facts, cluster)
    name = chosen.get("account", account_setting.value)
    account = next((a for a in accounts if a.name == name), None)
    partition_setting, usable = _partition(partitions, account, groups)
    wanted = chosen.get("partition", partition_setting.value)
    partition = next((p for p in partitions if p.name == wanted), None)
    if partition is None and wanted is None and not partition_setting.needs_choice:
        partition = next((p for p in partitions if p.default), None)
    gpus, gpu_type = _gpu(partition, usable)
    software = checks.get("software")
    environment = _value(checks, "software")
    full = software is not None and software.source == "environment check"
    setup, plan, lacking, no_gpu = _software(environment, full, gpus.value)
    engine_module, setup, lacking, no_gpu = _engine_module(environment, full, gpus.value, setup,
                                                           lacking, no_gpu)
    if no_gpu:
        gpus = replace(gpus, value=0, reason=f"The partition has supported GPUs, but the GPU "
                       f"packages cannot be installed: {no_gpu} Jobs use CPUs.")
        gpu_type = Setting("gpu_type", None, "Jobs ask for no GPU.")
    folder, notes = _folder(_value(checks, "folders"))
    cpus, memory = _size(partition)
    settings = [account_setting, partition_setting, folder,
                _time(partition, account, _value(checks, "qos") or {}), cpus, memory, gpus,
                gpu_type, setup,
                Setting("max_concurrent", DEFAULT_MAX_CONCURRENT, "It is the workbench's own "
                        "default: at most this many of your jobs are with Slurm at once.")]
    if account is not None and len(account.qos) > 1:
        settings.insert(2, Setting("qos", None, "Slurm picks the QOS (a class of job with its own "
                                   "limits) unless you name one.",
                                   (Option(None, "Let Slurm choose"),
                                    *(Option(q, q) for q in account.qos))))
    missing = [lacking] if lacking else []
    if slurm is None and not partitions and facts is None:
        missing.append("The workbench found no working Slurm commands on the login node.")
    if partitions and not usable:
        missing.append("No partition is open to this account.")
    if facts is not None and facts.required and not accounts:
        missing.append("Slurm asks for an account, and none is listed for this user.")
    if folder.needs_choice and _value(checks, "folders") is not None:
        missing.append("No folder was found that is writable and has 5 GB free.")
    if partition is not None and partition.nodes and not partition.up_nodes:
        notes = (*notes, f"No node of partition {partition.name} is running now, so jobs wait "
                         "until one is.")
    return Proposal(tuple(settings), tuple(missing), notes, plan, engine_module)


def settings_values(proposal: Proposal, changes: ClusterSettings) -> dict[str, Any]:
    """Every setting's value: the proposed ones with the researcher's changes. ChoiceNeeded
    names the settings that still need a choice."""
    given = changes.model_dump(exclude_unset=True)
    if given.get("gpus_per_job") == 0:
        given.setdefault("gpu_type", None)
    waiting = [s for s in proposal.settings if s.needs_choice and s.key not in given]
    if waiting:
        raise ChoiceNeeded("Choose first: " + ", ".join(s.label for s in waiting) + ". "
                           + " ".join(s.reason for s in waiting))
    values = {s.key: s.value for s in proposal.settings} | given
    empty = [LABELS[k] for k in REQUIRED if values.get(k) is None]
    if empty:
        raise ChoiceNeeded("These settings cannot be empty: " + ", ".join(empty) + ".")
    return values


def settings_config(base: TargetConfig, proposal: Proposal, changes: ClusterSettings
                    ) -> TargetConfig:
    """The target the settings describe, with the setup's address and login."""
    v = settings_values(proposal, changes)
    plan = proposal.plan
    modules = (plan.modules if plan is not None and plan.problem is None
               and plan.setup == "cluster" and v["setup"] == "cluster" else ())
    if v["setup"] == "module" and proposal.engine_module is None:
        raise ChoiceNeeded("This cluster has no quachem-engine module that can run jobs. Choose "
                           "another way to get Python and PySCF.")
    directives = (f"--qos={v['qos']}",) if v.get("qos") else ()
    return TargetConfig.model_validate({
        **base.model_dump(), "max_concurrent": v["max_concurrent"],
        "cpus_per_job": v["cpus_per_job"],
        "remote": {**base.remote.model_dump(), "remote_root": v["remote_root"],
                   "runtime": "cluster", "setup": v["setup"], "modules": modules,
                   "engine_module": proposal.engine_module if v["setup"] == "module" else None,
                   "slurm": {"partition": v["partition"], "account": v["account"],
                             "time_limit": v["time_limit"], "mem_per_job": v["mem_per_job"],
                             "gpus_per_job": v["gpus_per_job"], "gpu_type": v["gpu_type"],
                             "extra_directives": directives}}})
