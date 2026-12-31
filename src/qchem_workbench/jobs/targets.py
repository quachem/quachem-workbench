"""Compute-target settings, saved in targets.json in the workbench's data folder.

A target's kind names the executor that runs its jobs: "local-docker" runs the engine image in
Docker on this computer; "stub" runs the stub engine (executors/stub.py), which writes labelled
stand-in results without running a calculation (docs/decisions.md, "The demonstration
target"); "ssh" is a Linux workstation reached over SSH; and "slurm" is a Slurm cluster reached
over SSH whose jobs run the engine with Apptainer or with Pyxis and enroot (spec section 3).
Defaults marked "provisional" are the project's own technical choices, recorded in
docs/decisions.md.
"""

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..core.gpu_memory import MAX_LIMIT_GB, MIN_LIMIT_GB, GpuMemoryRequest
from ..storage.files import replace_text
from .windows import RunWindow, parse_window

if TYPE_CHECKING:
    from ..executors.base import Executor

# Spec section 3: the app polls a target no more often than every two minutes.
MIN_POLL_SECONDS = 120.0
# Absolute POSIX paths of plain names, so remote commands need no quoting
# (docs/decisions.md, "Remote commands").
REMOTE_PATH_PATTERN = r"^/(?:[A-Za-z0-9_.+-]+/)*[A-Za-z0-9_.+-]+$"
USERNAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_.-]{0,63}$"
HOST_PATTERN = r"^(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|[0-9A-Fa-f:]{2,39})$"
SLURM_NAME_PATTERN = r"^[A-Za-z0-9_.+-]{1,64}$"
MODULE_PATTERN = r"^[A-Za-z0-9_.+/-]{1,100}$"
# sbatch --time: minutes, minutes:seconds, hours:minutes:seconds, days-hours,
# days-hours:minutes and days-hours:minutes:seconds (sbatch man page, Slurm 26.11).
TIME_LIMIT_PATTERN = r"^(?:\d{1,3}-\d{1,2}(?::\d{2}){0,2}|\d{1,5}(?::\d{2}){0,2})$"
MEMORY_PATTERN = r"^\d{1,7}[KMGT]?$"
# sbatch --mail-user takes "a full email address or a username" (sbatch man page).
MAIL_USER_PATTERN = r"^[A-Za-z0-9_.+-]{1,64}(?:@[A-Za-z0-9.-]{1,253})?$"
SOURCE_ADDRESS_PATTERN = r"^[0-9A-Fa-f.:*/]{1,43}$"
# The widest from= range the workbench writes: the Alliance Automation page requires one at
# least as narrow as x.y.z.*, which is 256 IPv4 addresses; an IPv6 range is held to the same
# 256 addresses (/120).
MAX_IPV4_PREFIX, MAX_IPV6_PREFIX = 24, 120
DIRECTIVE_PATTERN = r"^--[a-z][a-z-]{0,40}=[A-Za-z0-9_@%+=:,./-]{1,200}$"
IMAGE_PATTERN = r"^[A-Za-z0-9_@%+=:,./-]{1,1024}$"
# A local Docker image reference as the workbench passes it to docker: it starts with a letter
# or digit, so it can never be read as an option.
LOCAL_IMAGE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,511}$"
# Options the workbench writes into every batch script itself (remote/jobscript.py), and
# options that would run a job more than once (--array, --requeue), out of the view of
# squeue -u and sacct -j on this cluster (--clusters, --cluster-constraint, --uid, --gid), or
# change what sbatch prints and waits for (--test-only, --wait). DIRECTIVE_PATTERN admits only
# --name=value, so short forms such as -M and Slurm's "#SBATCH hetjob" separator lines never
# pass; the heterogeneous-job options are listed as well.
RESERVED_DIRECTIVES = frozenset({
    "--job-name", "--output", "--error", "--chdir", "--begin", "--parsable", "--wrap",
    "--export", "--nodes", "--ntasks", "--cpus-per-task", "--time", "--mem", "--partition",
    "--account", "--gres", "--gpus", "--mail-type", "--mail-user", "--no-requeue",
    "--array", "--requeue", "--clusters", "--cluster", "--cluster-constraint", "--uid",
    "--gid", "--test-only", "--wait", "--het-group", "--hetjob", "--packjob"})

MailType = Literal["BEGIN", "END", "FAIL", "REQUEUE", "ALL"]
DelayedHandover = Literal["early", "at_start"]
# The caveat of each choice, in the words the command line, the targets page and the interface
# show (docs/decisions.md, "Delayed starts on Slurm").
DELAYED_HANDOVER_CAVEATS: dict[str, str] = {
    "early": ("Slurm gets the job at once with its start time, so the job starts even if this "
              "computer is off or asleep then. It counts against this target's limit of jobs at "
              "once from now until it ends, so jobs submitted later may wait behind it."),
    "at_start": ("The workbench keeps the job and hands it to Slurm at its start time, so it "
                 "takes no place in the limit of jobs at once before then. This computer must be "
                 "on, awake and running the workbench at that time, or the job starts late."),
}


class MailConfig(BaseModel):
    """Slurm's own email notices (sbatch --mail-type and --mail-user), offered for researchers
    who want them (spec section 3). Slurm sends these emails; the workbench does not."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user: str = Field(pattern=MAIL_USER_PATTERN)
    types: tuple[MailType, ...] = Field(default=("END", "FAIL"), min_length=1)


# Provisional: the memory a new Slurm target's jobs ask for (sbatch --mem). By the project's
# estimate, 16 GB holds the frequency calculation of a molecule of about 50 atoms in a
# triple-zeta basis set, and with the default 8 CPUs it is 2 GB per CPU, below the memory per
# core of typical cluster nodes (docs/decisions.md, "Job memory").
DEFAULT_MEM_PER_JOB = "16G"


class SlurmConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    partition: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    account: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    # Provisional: one day, the project's own choice for molecules of up to about 50 atoms.
    time_limit: str = Field(default="24:00:00", pattern=TIME_LIMIT_PATTERN)
    # Provisional (docs/decisions.md, "Job memory"). None sends no --mem, so the job gets the
    # cluster's default, which can be as little as 500 MB.
    mem_per_job: str | None = Field(default=DEFAULT_MEM_PER_JOB, pattern=MEMORY_PATTERN)
    gpus_per_job: int = Field(default=0, ge=0, le=8)
    gpu_type: str | None = Field(default=None, pattern=SLURM_NAME_PATTERN)
    mail: MailConfig | None = None
    extra_directives: tuple[str, ...] = Field(default=(), max_length=20)
    # How a job with a later start time reaches Slurm; DELAYED_HANDOVER_CAVEATS says what each
    # choice costs. The researcher chooses (the project's rule for options with caveats).
    delayed_handover: DelayedHandover = Field(
        default="early", description=" ".join(f"{k}: {v}" for k, v in
                                              DELAYED_HANDOVER_CAVEATS.items()))

    @field_validator("extra_directives")
    @classmethod
    def _directives(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for directive in value:
            if not re.fullmatch(DIRECTIVE_PATTERN, directive):
                raise ValueError(f"extra directive {directive!r} must have the form "
                                 "--name=value, with a value of letters, digits and _@%+=:,./-")
            if directive.split("=", 1)[0] in RESERVED_DIRECTIVES:
                raise ValueError(f"extra directive {directive!r} sets an option that the "
                                 "workbench sets itself in every batch script")
        return value


def _narrow(address: str) -> bool:
    """Whether a from= entry names at most 256 addresses: an address, x.y.z.* (the only
    pattern), or a CIDR range of at least /24 (IPv4) or /120 (IPv6)."""
    import ipaddress

    if "*" in address:
        parts = address.split(".")
        return (len(parts) == 4 and parts[3] == "*"
                and all(p.isdigit() and int(p) <= 255 for p in parts[:3]))
    try:
        network = ipaddress.ip_network(address, strict=False)
    except ValueError:
        return False
    limit = MAX_IPV4_PREFIX if network.version == 4 else MAX_IPV6_PREFIX
    return network.prefixlen >= limit


class AutomationConfig(BaseModel):
    """An unattended host with a restricted key (spec section 3), such as an Alliance
    automation node. Jobs with an actor label never use it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    host: str = Field(pattern=HOST_PATTERN)
    port: int = Field(default=22, ge=1, le=65535)
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)  # None: the login's
    identity_file: str = Field(min_length=1, max_length=4096)
    # The key's from= restriction: the researcher's fixed public addresses.
    source_addresses: tuple[str, ...] = Field(min_length=1, max_length=8)
    # Connect over IPv4 or IPv6 only, so the address the cluster sees matches from= (the
    # Alliance Automation page describes connections arriving over IPv6 when the key lists an
    # IPv4 range).
    address_family: Literal["any", "ipv4", "ipv6"] = "any"

    @field_validator("source_addresses")
    @classmethod
    def _addresses(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for address in value:
            if not re.fullmatch(SOURCE_ADDRESS_PATTERN, address) or not _narrow(address):
                raise ValueError(
                    f"source address {address!r} must be one IPv4 or IPv6 address, an IPv4 "
                    "pattern no wider than x.y.z.* such as 203.0.113.*, or a range no wider "
                    f"than /{MAX_IPV4_PREFIX} (IPv4) or /{MAX_IPV6_PREFIX} (IPv6), as the "
                    "Alliance Automation page requires")
        return value


class RemoteConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # "local": the workbench runs on the cluster itself, for example started from Open OnDemand,
    # and calls Slurm without SSH (remote/local_session.py). "portal": through the cluster's Open
    # OnDemand portal in the researcher's own browser (remote/portal_session.py). For both, host
    # only names the cluster in messages, and the SSH settings below are not used.
    connection: Literal["ssh", "local", "portal"] = Field(default="ssh", description=(
        "How the workbench reaches the target: ssh, portal for the cluster's Open OnDemand "
        "website, or local when the workbench itself runs on the cluster and calls Slurm "
        "directly."))
    portal_url: str | None = Field(default=None, max_length=1024, description=(
        "With connection portal: the address of the cluster's Open OnDemand website, for example "
        "https://ondemand.example.edu."))
    portal_description: str | None = Field(default=None, min_length=1, max_length=4096,
                                           description=(
        "With connection portal: a file on this computer that describes the portal's version, "
        "for a version the workbench does not know yet (qcw portal check). None: the "
        "workbench's own descriptions."))
    host: str = Field(pattern=HOST_PATTERN)
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(pattern=USERNAME_PATTERN)
    identity_file: str | None = Field(default=None, min_length=1, max_length=4096)
    use_agent: bool = True
    use_ssh_config: bool = True  # read ~/.ssh/config, for example for ProxyJump
    remote_root: str = Field(pattern=REMOTE_PATH_PATTERN, max_length=1024)
    # "enroot" runs jobs with Pyxis (srun --container-image) and only on a Slurm target.
    # "cluster" runs jobs with the host's own Python and PySCF, after `module load` and the
    # environment's activation, with no image (docs/decisions.md, "Cluster software on Slurm").
    runtime: Literal["apptainer", "docker", "enroot", "cluster"] = "apptainer"
    # An absolute SIF path (Apptainer), an absolute .sqsh path (enroot) or an image reference
    # (Docker) on the remote host. None: the image that `qcw targets image build` puts under
    # <remote_root>/images.
    image: str | None = Field(default=None, pattern=IMAGE_PATTERN)
    # The engine image variant for this target. auto chooses gpu for a workstation with NVIDIA
    # GPUs or a cluster whose jobs ask for GPUs, where a gpu image exists for the target's
    # architecture, and cpu otherwise (executors/arch.py, choose_variant); -full adds the QM/MM
    # and Materials add-ons.
    image_variant: Literal["auto", "cpu", "gpu", "cpu-full", "gpu-full"] = Field(
        default="auto", description=(
            "The engine image variant: auto chooses gpu for a workstation with NVIDIA GPUs or "
            "a cluster whose jobs ask for GPUs, where a gpu image exists for the target's "
            "architecture, and cpu otherwise; cpu-full and gpu-full add the QM/MM and "
            "Materials add-ons."))
    modules: tuple[str, ...] = Field(default=(), max_length=10)  # `module load` before the run
    # Runtime "cluster": the venv or conda environment that holds PySCF on the host, as an
    # absolute path. None: the environment the workbench sets up in ~/quachem/env.
    environment: str | None = Field(default=None, pattern=REMOTE_PATH_PATTERN, max_length=1024)
    environment_kind: Literal["venv", "conda"] = "venv"
    # Runtime "cluster", how the workbench sets up ~/quachem/env (remote/environment.py):
    # "cluster" loads the site's python module and installs from its wheel collection or PyPI;
    # "uv" installs a pinned uv, uv's own Python and the engine image's locked packages, with
    # their hashes checked, and loads no module. An environment of your own (environment) is
    # used as it is, whatever this says. "module" sets up nothing: jobs load engine_module, which
    # the cluster's operators installed for every user (cluster-module/README.md), and modules
    # is left alone for the other setups.
    setup: Literal["cluster", "uv", "module"] = "cluster"
    engine_module: str | None = Field(default=None, pattern=MODULE_PATTERN, max_length=256,
                                      description=(
        "With setup module: the module that holds PySCF for every user of the cluster, for "
        "example quachem-engine/0.11.0."))
    # apptainer --net --network none, or srun --container-unshare=net with enroot
    isolate_network: bool = True
    # Reconnect by itself after a drop, never answering a prompt. Off by default: spec section
    # 3 opens no new unattended connections to an interactive login host.
    auto_reconnect: bool = False
    poll_seconds: float = Field(default=MIN_POLL_SECONDS, ge=MIN_POLL_SECONDS, le=3600)
    # Provisional: the longest interval while nothing changes (docs/decisions.md, "Polling
    # Slurm and reconciling after a drop").
    max_poll_seconds: float = Field(default=600.0, ge=MIN_POLL_SECONDS, le=7200)
    # Provisional: a remote command that takes longer is stopped (only its channel is closed;
    # the login stays open). Copies of a job's output have no total limit; they stop only
    # when no data arrives for 120 s (executors/remote_common.py).
    command_timeout_seconds: float = Field(default=60.0, ge=5, le=600)
    # Provisional: the largest output archive the workbench copies back from one job. A larger
    # one is refused with a message that names this setting (docs/decisions.md, "Polling
    # Slurm and reconciling after a drop").
    max_output_mb: int = Field(default=512, ge=1, le=1_000_000)
    slurm: SlurmConfig | None = None
    automation: AutomationConfig | None = None

    @field_validator("remote_root")
    @classmethod
    def _root(cls, value: str) -> str:
        if any(part in (".", "..") for part in value.split("/")):
            raise ValueError("remote_root must not contain '.' or '..' parts")
        return value

    @field_validator("modules")
    @classmethod
    def _modules(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for module in value:
            if not re.fullmatch(MODULE_PATTERN, module):
                raise ValueError(f"module {module!r} must be a plain module name such as "
                                 "apptainer/1.4.5 or gcc/13")
        return value

    @field_validator("environment")
    @classmethod
    def _environment(cls, value: str | None) -> str | None:
        if value is not None and any(part in (".", "..") for part in value.split("/")):
            raise ValueError("environment must not contain '.' or '..' parts")
        return value

    @field_validator("portal_url")
    @classmethod
    def _portal_address(cls, value: str | None) -> str | None:
        from ..remote.portals import origin_of

        return None if value is None else origin_of(value)

    @model_validator(mode="after")
    def _portal(self) -> "RemoteConfig":
        if (self.connection == "portal") != (self.portal_url is not None):
            raise ValueError("connection portal and portal_url, the portal's address, go "
                             "together")
        if self.portal_description is not None and self.connection != "portal":
            raise ValueError("portal_description is only for connection portal")
        return self

    @model_validator(mode="after")
    def _shared_module(self) -> "RemoteConfig":
        if self.setup == "module" and self.engine_module is None:
            raise ValueError("setup module needs engine_module, the name of the cluster's "
                             "module, for example quachem-engine/0.11.0")
        return self

    @model_validator(mode="after")
    def _backoff(self) -> "RemoteConfig":
        if self.max_poll_seconds < self.poll_seconds:
            raise ValueError("max_poll_seconds must be at least poll_seconds")
        return self


# A target's name is also the name of its folder in the data folder (remote/hub.py).
TARGET_NAME_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"  # with at most 64 characters
# Plan 2b's kinds ("local-docker", and "stub" for the demonstration target) and Plan 3's
# remote kinds.
TargetKind = Literal["local-docker", "stub", "ssh", "slurm"]


class TargetConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=64, pattern=TARGET_NAME_PATTERN)
    kind: TargetKind = "local-docker"
    # For an ssh or slurm target, "stub" runs a remote job whose script only sleeps, and the
    # workbench writes the stand-in result (executors/stub.py) when it copies the output back.
    # A local demonstration target uses kind "stub" instead.
    engine: Literal["real", "stub"] = "real"
    max_concurrent: int = Field(default=1, ge=1, le=64)
    # None: the engine's CPU count divided by max_concurrent. Required for a Slurm target.
    cpus_per_job: int | None = Field(default=None, ge=1)
    # None: every GPU the executor finds. Not allowed for a Slurm target.
    gpu_devices: tuple[str, ...] | None = None
    # How many GPU jobs share one GPU at once. 1 gives each GPU job a GPU of its own. The
    # default share of the GPU's memory is divided among them (gpu_memory_request;
    # docs/decisions.md, "Several jobs on one GPU"). A Slurm target leaves GPUs to the
    # cluster and keeps 1.
    jobs_per_gpu: int = Field(default=1, ge=1, le=16)
    # Each GPU job's share of its GPU's memory, in GB. None: the default, which leaves room for
    # the desktop on a local target (core/gpu_memory.py; docs/decisions.md, "GPU memory per
    # job").
    gpu_memory_gb: float | None = Field(default=None, ge=MIN_LIMIT_GB, le=MAX_LIMIT_GB)
    run_windows: tuple[str, ...] = ()
    min_free_disk_mb: int = Field(default=1024, ge=0)
    remote: RemoteConfig | None = None

    @field_validator("run_windows")
    @classmethod
    def _windows_parse(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for text in value:
            parse_window(text)
        return value

    @model_validator(mode="after")
    def _kind_settings(self) -> "TargetConfig":
        if self.kind in ("local-docker", "stub"):
            if self.remote is not None:
                raise ValueError("a local target has no remote settings")
            if self.engine != "real":
                raise ValueError("a local target runs the stub engine with kind stub, not "
                                 "engine stub")
            return self
        if self.remote is None:
            raise ValueError(f"a {self.kind} target needs its remote settings")
        if self.remote.connection == "local":
            if self.kind != "slurm":
                raise ValueError("only a slurm target can use a local connection; this "
                                 "computer's own target is kind local-docker")
            if self.remote.automation is not None:
                raise ValueError("a target with a local connection needs no automation host, "
                                 "because it never logs in")
        if self.remote.connection == "portal":
            if self.kind != "slurm":
                raise ValueError("only a slurm target can be reached through a portal")
            if self.remote.automation is not None:
                raise ValueError("a target reached through a portal has no automation host, "
                                 "because every sign-in to a portal needs you")
        if self.kind == "ssh":
            if self.remote.slurm is not None:
                raise ValueError("an ssh target has no Slurm settings; use kind slurm")
            if self.remote.automation is not None:
                raise ValueError("only a Slurm target can name an automation host")
            if self.remote.runtime == "enroot":
                raise ValueError("an ssh target runs the engine with Docker, Apptainer or the "
                                 "host's own software; Pyxis and enroot run jobs only through "
                                 "Slurm")
            return self
        if self.remote.slurm is None:
            raise ValueError("a slurm target needs its Slurm settings")
        if self.remote.runtime not in ("apptainer", "enroot", "cluster"):
            raise ValueError("a slurm target runs jobs with the cluster's own software, with "
                             "Apptainer or with Pyxis and enroot (runtime cluster, apptainer "
                             "or enroot)")
        if self.cpus_per_job is None:
            raise ValueError("a slurm target must set cpus_per_job, the CPUs each job asks for")
        if self.jobs_per_gpu != 1:
            raise ValueError("a slurm target cannot set jobs_per_gpu, because the cluster "
                             "allocates GPUs")
        if self.gpu_devices is not None:
            raise ValueError("a slurm target cannot list gpu_devices, because the cluster "
                             "allocates GPUs; set gpus_per_job in its Slurm settings")
        return self

    def windows(self) -> tuple[RunWindow, ...]:
        return tuple(parse_window(text) for text in self.run_windows)

    def job_memory_gb(self) -> float | None:
        """The memory this target gives each job, in GB, or None when the workbench does not know
        it: only a Slurm target names it (sbatch --mem, in megabytes without a unit)."""
        slurm = self.remote.slurm if self.remote is not None else None
        if slurm is None or slurm.mem_per_job is None:
            return None
        text = slurm.mem_per_job
        unit = text[-1] if text[-1].isalpha() else "M"
        return int(text.rstrip("KMGT")) * {"K": 1 / 1024**2, "M": 1 / 1024, "G": 1,
                                           "T": 1024}[unit]

    def gpu_memory_request(self) -> GpuMemoryRequest:
        """What a GPU job on this target asks of its GPU's memory. A local target's GPU usually
        drives the desktop as well, so its default leaves room for it."""
        return GpuMemoryRequest(limit_gb=self.gpu_memory_gb, jobs_per_gpu=self.jobs_per_gpu,
                                desktop=self.kind == "local-docker")


class TargetsFileError(Exception):
    """targets.json cannot be read; the message names the file."""


DEFAULT_TARGETS: dict[str, TargetConfig] = {"local": TargetConfig(name="local")}
# The demonstration target (Plan 2b). Stub jobs need no disk space beyond their small result
# files and take a few seconds each, so several run at once and the disk check is off.
DEMO_TARGET = TargetConfig(name="stub", kind="stub", max_concurrent=4, min_free_disk_mb=0)


def load_targets(path: Path, *, demo: bool = False) -> dict[str, TargetConfig]:
    """The targets in targets.json, or the default local target when the file does not exist.
    With demo=True the demonstration target is added for this run unless the file already names
    a target "stub"; it is not written to the file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        targets = dict(DEFAULT_TARGETS)
    except ValueError as exc:
        raise TargetsFileError(f"the compute-target settings {path} are not valid JSON "
                               f"({exc}); correct the file, or delete it to return to the "
                               "default local target") from exc
    else:
        targets = {}
        try:
            for entry in data["targets"]:
                config = TargetConfig.model_validate(entry)
                targets[config.name] = config
        except (ValueError, KeyError, TypeError) as exc:  # ValidationError is a ValueError
            raise TargetsFileError(f"the compute-target settings {path} hold an entry that is "
                                   f"not a valid target ({type(exc).__name__}: {exc}); correct "
                                   "the file, or delete it to return to the default local "
                                   "target") from exc
    if demo:
        targets.setdefault(DEMO_TARGET.name, DEMO_TARGET)
    return targets


def save_targets(path: Path, targets: dict[str, TargetConfig]) -> None:
    document = {"schema_version": 1,
                "targets": [t.model_dump(mode="json") for t in targets.values()]}
    replace_text(Path(path), json.dumps(document, indent=2))


def build_executor(config: TargetConfig, engine_image: str, *, hub=None,
                   bundle_dir_of=None) -> "Executor":
    """The executor for one target, chosen by its kind. A remote kind needs the service's
    connection hub (remote/hub.py), which then holds the target's settings, and the function
    that names a job's bundle folder; its executor uses the hub's clock."""
    from ..executors.local import LocalDockerExecutor
    from ..executors.stub import StubExecutor, demo_run_seconds

    if config.kind == "stub":
        return StubExecutor(run_seconds=demo_run_seconds())
    if config.kind == "local-docker":
        return LocalDockerExecutor(engine_image)
    if hub is None or bundle_dir_of is None:
        raise ValueError(f"target {config.name} is a {config.kind} target; the service needs "
                         "its connection hub to run it")
    from ..executors.slurm import SlurmExecutor
    from ..executors.ssh import SshWorkstationExecutor

    hub.set_config(config)
    kind = SlurmExecutor if config.kind == "slurm" else SshWorkstationExecutor
    return kind(config.name, hub, bundle_dir_of, clock=hub.clock)


def build_executors(targets: dict[str, TargetConfig], engine_image: str, *, hub=None,
                    bundle_dir_of=None) -> dict[str, "Executor"]:
    """One executor for each target, chosen by the target's kind. Without a hub, a remote
    target (ssh or slurm) gets no executor, so the manager shows it as unavailable and keeps
    its jobs queued, and it never runs on this computer's Docker; the service always passes
    its hub."""
    return {name: build_executor(config, engine_image, hub=hub, bundle_dir_of=bundle_dir_of)
            for name, config in targets.items()
            if hub is not None or config.kind in ("stub", "local-docker")}
