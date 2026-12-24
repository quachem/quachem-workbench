"""A short plain text that the researcher can send to the cluster's support when something is
missing. It names no user, host, home folder, internal address or environment variable."""

import re
from collections.abc import Mapping

from .discovery import CheckResult
from .proposal import Proposal

REPOSITORY = "https://github.com/quachem/quachem-workbench"
INTRODUCTION = (
    "Hello,\n\n"
    "I would like to run quantum-chemistry jobs on the cluster with Quachem Workbench, an "
    f"open-source program ({REPOSITORY}). It connects over SSH as me and submits ordinary Slurm "
    "jobs that use the cluster's own Python and PySCF.")
QUESTION = ("Could you tell me which settings to use, or whether what is missing can be added?\n\n"
            "Thank you.")
_ADDRESS = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b")


def redact(text: str, *, user: str, host: str, homes: tuple[str, ...]) -> str:
    for home in sorted((h for h in homes if h and h != "/"), key=len, reverse=True):
        text = text.replace(home, "~")
    for word, stand_in in ((user, "<user>"), (host, "<login node>")):
        if word:
            text = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", stand_in, text)
    return _ADDRESS.sub("<address>", text)


def support_report(checks: Mapping[str, CheckResult], proposal: Proposal, *,
                   missing: tuple[str, ...], slurm_message: str | None,
                   values: Mapping[str, object], user: str, host: str) -> str | None:
    """The text, or None when nothing is missing."""
    if not missing and not slurm_message:
        return None

    def known(key: str):
        result = checks.get(key)
        return result.value if result is not None and result.state == "known" else None

    found = []
    slurm, software = known("slurm"), known("software")
    if slurm is not None and slurm.version:
        found.append(f"Slurm {slurm.version}")
    for key, words in (("partition", "Partition"), ("account", "Account"),
                       ("time_limit", "Time limit"), ("cpus_per_job", "CPUs per job"),
                       ("mem_per_job", "Memory per job")):
        if values.get(key):
            found.append(f"{words}: {values[key]}")
    if values.get("gpus_per_job"):
        found.append(f"GPUs per job: {values['gpus_per_job']} "
                     f"({values.get('gpu_type') or 'any model'})")
    if software is not None:
        if software.python_modules:
            found.append("Python modules: " + ", ".join(software.python_modules))
        elif software.system_python:
            found.append(f"Python on the login node: {software.system_python}")
    silent = [f"{r.label}: {r.reason}" for r in checks.values()
              if r.state == "unknown" and not r.optional]
    parts = [INTRODUCTION]
    if missing:
        parts.append("What is missing:\n" + "\n".join(f"- {m}" for m in missing))
    if slurm_message:
        parts.append(f"Slurm's message:\n{slurm_message}")
    if found:
        parts.append("What the program found:\n" + "\n".join(f"- {f}" for f in found))
    if silent:
        parts.append("What it could not read:\n" + "\n".join(f"- {s}" for s in silent))
    parts.append(QUESTION)
    homes = [software.home] if software is not None and software.home else []
    for folder in known("folders") or ():
        if folder.label == "home":
            homes += [folder.path, folder.real or ""]
    return redact("\n\n".join(parts), user=user, host=host, homes=tuple(homes)) + "\n"
