"""The short test job of a cluster setup: what only a compute node can show (docs/decisions.md,
"Setting up a cluster from its address").

The job asks for 1 CPU, 2 minutes and 500 MB, and one GPU when the settings use GPUs. It runs
the environment check's own lines (remote/environment.py) on the node, which also try
github.com and pypi.org, and lists the GPUs. The researcher sees the script before it is
submitted. acceptance_script() holds the options of a real job; `sbatch --test-only` reads it,
so Slurm says whether it takes those settings without running anything.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..jobs.targets import SlurmConfig, TargetConfig
from ..runner.envcheck import PYTHON_FLOOR, version_tuple
from .commands import WORD, UnsafeCommand
from .discovery import memory_mb, parse_minutes, time_text
from .environment import EnvironmentFacts, check_lines, parse_check
from .gpu_models import gpu_support
from .jobscript import MODULE_INIT, resource_directives
from .proposal import CAPABILITY, Option, Proposal

JOB_NAME = "qcw-setup-test"
TEST_FOLDER = "setup-test"  # under the workbench's folder on the cluster
TEST_CPUS, TEST_MINUTES, TEST_MEMORY = 1, 2, "500M"
STARTED, FINISHED = "qcw_test=started", "qcw_test=finished"


def output_folder(config: TargetConfig) -> str:
    return f"{config.remote.remote_root}/{TEST_FOLDER}"


def output_path(config: TargetConfig, slurm_id: str) -> str:
    return f"{output_folder(config)}/test-{slurm_id}.out"


def _checked(lines: list[str]) -> list[str]:
    """The settings are validated when they are loaded; this check holds for any caller."""
    for line in lines:
        if not all(WORD.fullmatch(word) for word in line.removeprefix("#").split(" ")):
            raise UnsafeCommand(f"{line!r} has a value that is not a plain word")
    return lines


def _header(slurm: SlurmConfig, cpus: int, gpus: int) -> list[str]:
    return _checked([f"#SBATCH --job-name={JOB_NAME}", "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
                     "#SBATCH --no-requeue", *resource_directives(slurm, cpus, gpus),
                     *(f"#SBATCH {d}" for d in slurm.extra_directives)])


def node_script(config: TargetConfig) -> str:
    slurm = config.remote.slurm.model_copy(update={
        "time_limit": time_text(TEST_MINUTES), "mem_per_job": TEST_MEMORY, "mail": None})
    gpus = min(1, slurm.gpus_per_job)
    output = _checked([f"#SBATCH --output={output_folder(config)}/test-%j.out"])
    lines = ["#!/bin/bash", *_header(slurm, TEST_CPUS, gpus), *output,
             "# Written by Quachem Workbench to test this cluster's settings. It only reads.",
             f"echo {STARTED}", *MODULE_INIT, *check_lines(config, wheels=False)]
    if gpus:
        lines += ["if command -v nvidia-smi >/dev/null 2>&1; then",
                  "  nvidia-smi --query-gpu=name --format=csv,noheader | sed 's/^/gpu_name=/'",
                  "fi"]
    return "\n".join([*lines, f"echo {FINISHED}"]) + "\n"


def acceptance_script(config: TargetConfig) -> str:
    slurm = config.remote.slurm
    return "\n".join(["#!/bin/bash", *_header(slurm, config.cpus_per_job, slurm.gpus_per_job),
                      "true"]) + "\n"


# A refusal in plain words -------------------------------------------------------------------

@dataclass(frozen=True)
class Alternative:
    text: str
    changes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Refusal:
    kind: str
    message: str


# Slurm's error texts (slurm_strerror, src/common/slurm_errno.c) and what they mean. The first
# match wins.
_POLICY = "A limit on your account or its QOS does not allow this job now."
_REFUSALS: tuple[tuple[str, str, str], ...] = (
    (r"invalid qos", "qos", "Slurm does not let this account use that QOS (class of job)."),
    (r"invalid account|account/partition combination|(specify|need|require).{0,40}account"
     r"|account.{0,40}(required|must be|not specified)", "account",
     "Slurm did not accept this account with this partition."),
    (r"no partition specified|invalid partition|group not permitted to use this partition"
     r"|partition.{0,40}(not available|inactive|down)", "partition",
     "Slurm did not accept this partition."),
    (r"accounting/qos policy", "policy", _POLICY),
    (r"time limit", "time", "Slurm does not allow a job this long here."),
    (r"generic resource|\bgres\b", "gpu", "Slurm cannot give a job these GPUs here."),
    (r"memory specification|memory required", "memory",
     "Slurm cannot give a job this much memory here."),
    (r"more processors requested|node configuration is not available|cpu count", "size",
     "No node here has this many CPUs, this much memory and these GPUs together."),
    (r"limit", "policy", _POLICY),
    (r"permission denied|access.{0,10}denied", "permission",
     "Slurm does not allow you to submit jobs here."),
    (r"unable to contact|connection refused|socket timed out|controller", "controller",
     "Slurm's controller did not answer. This often passes; try again in a few minutes."),
)


def refusal(message: str) -> Refusal:
    for pattern, kind, words in _REFUSALS:
        if re.search(pattern, message, re.I):
            return Refusal(kind, words)
    return Refusal("other", "Slurm did not accept the job.")


def next_alternative(kind: str, proposal: Proposal, values: dict[str, Any],
                     tried: list[dict[str, Any]],
                     outcome: Callable[[dict[str, Any]], dict[str, Any]]) -> Alternative | None:
    """The next settings to try after a refusal of `kind`, or None when the evidence offers no
    more. tried holds the values of every attempt so far, the refused one included. outcome
    gives the values that result from a change, because an account also decides others."""
    def new(changes: dict[str, Any]) -> bool:
        return outcome(changes) not in tried

    def others(key: str, words: Callable[[Any], str]) -> Alternative | None:
        setting = next((s for s in proposal.settings if s.key == key), None)
        if setting is None:
            return None
        # The proposed value comes first, for a researcher who changed it.
        proposed = () if setting.needs_choice else (Option(setting.value, ""),)
        for option in (*proposed, *setting.options):
            changes = {key: option.value, **option.also}
            if new(changes):
                return Alternative(words(option.value), changes)
        return None

    def partition(v: Any) -> str:
        return f"Try partition {v}." if v else "Let Slurm choose the partition."

    def account(v: Any) -> str:
        return f"Try account {v}."

    if kind == "account":
        return others("account", account) or others("partition", partition)
    if kind == "qos":
        return others("qos", lambda v: f"Try QOS {v}." if v else "Let Slurm choose the QOS.")
    if kind == "time":
        minutes = parse_minutes(str(values["time_limit"]))[0]
        for shorter in (720, 180, 60):
            changes = {"time_limit": time_text(shorter)}
            if (minutes is None or shorter < minutes) and new(changes):
                return Alternative(f"Try a time limit of {time_text(shorter)}.", changes)
        return others("partition", partition)
    if kind == "gpu" or (kind == "size" and values.get("gpus_per_job")):
        if values.get("gpu_type") and new({"gpu_type": None}):
            return Alternative("Try any GPU model.", {"gpu_type": None})
        changes = {"gpus_per_job": 0, "gpu_type": None}
        if values.get("gpus_per_job") and new(changes):
            return Alternative("Try jobs that use CPUs only.", changes)
    if kind in ("memory", "size"):
        asked = memory_mb(values.get("mem_per_job") or "")
        for cpus, gb in ((4, 8), (2, 4), (1, 2)):
            changes = {"cpus_per_job": min(cpus, values["cpus_per_job"]), "mem_per_job": f"{gb}G"}
            if (not asked or gb * 1024 < asked) and new(changes):
                return Alternative(f"Try {changes['cpus_per_job']} CPUs and {gb} GB of memory.",
                                   changes)
    if kind in ("partition", "memory", "size", "policy", "gpu"):
        return others("partition", partition) or (others("account", account)
                                                  if kind == "policy" else None)
    return None


# The result ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class NodeFindings:
    complete: bool
    environment: EnvironmentFacts | None
    gpus: tuple[str, ...]


def parse_output(text: str, at: datetime) -> NodeFindings | None:
    """What the job printed, or None when it has not started to write."""
    if STARTED not in text.splitlines():
        return None
    gpus = tuple(line.removeprefix("gpu_name=").strip() for line in text.splitlines()
                 if line.startswith("gpu_name="))
    return NodeFindings(FINISHED in text.splitlines(), parse_check(text, at), gpus)


def describe(findings: NodeFindings, config: TargetConfig) -> tuple[list[str], list[str]]:
    """(what the test showed, what is missing), in plain sentences."""
    env, slurm = findings.environment, config.remote.slurm
    said, missing = ["A job ran on a compute node with this account and partition, and wrote to "
                     f"{config.remote.remote_root}."], []
    if env.problem:
        missing.append(f"On the compute node, {env.problem}.")
    elif env.environment_exists and env.packages.get("pyscf"):
        said.append(f"The node has Python {env.python_version} and PySCF "
                    f"{env.packages['pyscf']} in {env.loaded_module or '~/quachem/env'}.")
    elif config.remote.setup == "uv":
        said.append("PySCF is not set up yet. The uv setup brings its own Python.")
    elif config.remote.modules:
        if env.module_system is None:
            missing.append("The compute node has no module command, which the login node has.")
        else:
            absent = [m for m in config.remote.modules
                      if m.startswith("python/") and m not in env.python_modules]
            if absent:
                missing.append(f"The compute node does not list the module {absent[0]}.")
            else:
                said.append(f"The node has the module {config.remote.modules[0]}. PySCF is not "
                            "set up yet.")
    elif version_tuple(env.system_python or "")[:2] >= PYTHON_FLOOR:
        said.append(f"The node has Python {env.system_python}. PySCF is not set up yet.")
    else:
        found = f"Python {env.system_python}" if env.system_python else "no python3"
        missing.append(f"The compute node has {found}, and the workbench needs "
                       f"{'.'.join(map(str, PYTHON_FLOOR))} or later.")
    if env.reaches_pypi is not None or env.reaches_github is not None:
        reaches = env.reaches_pypi or env.reaches_github
        said.append("Compute nodes reach the internet." if reaches else
                    "Compute nodes do not reach the internet. Jobs do not need it.")
    if slurm.gpus_per_job:
        if not findings.gpus:
            missing.append("The job asked for a GPU, and nvidia-smi listed none on the node.")
        for name in dict.fromkeys(findings.gpus):
            support = gpu_support(name)
            if support.state == "supported":
                said.append(f"The node's GPU is {name}, which GPU4PySCF supports.")
            elif support.state == "unknown":
                said.append(f"The node's GPU is {name}, which the workbench does not know. "
                            f"GPU4PySCF needs compute capability {CAPABILITY} or later.")
            else:
                missing.append(f"The node's GPU is {name}, which GPU4PySCF does not support.")
    return said, missing
