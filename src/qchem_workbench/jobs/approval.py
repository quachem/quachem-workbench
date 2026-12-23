"""Approval limits for command-line submissions (spec section 4, "Approval for compute").

When a job submitted from the command line goes over a limit, the workbench holds it until the
researcher approves it in the workbench window. The workbench never holds a submission from the
interface, because the researcher made it. The researcher sets the limits to catch mistakes,
such as an agent submitting a far larger batch than the researcher meant. Any program that runs
under the researcher's account can change the settings file, so a program that sets out to get
round the limits can do so.

Each job carries only its own reasons (job_reasons: its molecule's size and its target), and the
submission's reason (submission_reasons: how many jobs it holds) is recorded once for the
submission. A job waits when its own reason applies or when a reason of its submission applies,
and a reason of the submission holds every job of that submission. A job of a submission whose
own molecule and target are within the limits, in a submission within the job count, starts
without approval even when another job of the same submission waits.

Script jobs run the researcher's own code, so they have their own rules (script_reasons), which
the job manager applies to every script submission whatever its route: a script that a request
with an actor label submits waits while the approval of agent scripts is on (the default), and
with scripts_from_cli on every command-line script waits.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from ..core.crystal import PeriodicStructure
from ..core.molecule import Molecule


class ApprovalLimits(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_jobs_per_submission: int = Field(default=20, ge=1)
    # The spec's molecule-size target: up to about 50 atoms on an 8 GB GPU (section 4).
    max_atoms: int = Field(default=50, ge=1)
    # At most 64 target names of at most 64 characters, the limits of a target name and of a
    # target list in the HTTP API (docs/decisions.md, "The HTTP API contract and its request
    # size limits").
    targets_requiring_approval: tuple[Annotated[str, Field(min_length=1, max_length=64)], ...] = (
        Field(default=(), max_length=64))
    # True: every script submitted from the command line waits, with or without an actor label.
    scripts_from_cli: bool = False


Route = Literal["cli", "interface", "service"]


def job_reasons(molecule: Molecule | PeriodicStructure | None, target: str,
                limits: ApprovalLimits) -> tuple[str, ...]:
    """Why one job of a command-line submission waits: its molecule is above the atom limit, or
    its target always needs approval. A script job without a molecule (None) has no atom
    limit."""
    reasons = []
    atoms = len(molecule.elements) if molecule is not None else 0
    if atoms > limits.max_atoms:
        unit = "atom" if limits.max_atoms == 1 else "atoms"
        what = "crystal" if isinstance(molecule, PeriodicStructure) else "molecule"
        reasons.append(f"a {what} with {atoms} atoms is above the limit of "
                       f"{limits.max_atoms} {unit}")
    if target in limits.targets_requiring_approval:
        reasons.append(f"jobs on target {target} always need approval")
    return tuple(reasons)


def submission_reasons(count: int, limits: ApprovalLimits) -> tuple[str, ...]:
    """Why a command-line submission of `count` jobs waits as a whole."""
    if count > limits.max_jobs_per_submission:
        return (f"{count} jobs in one submission is above the limit of "
                f"{limits.max_jobs_per_submission}",)
    return ()


class _Held(Protocol):
    approval_reasons: tuple[str, ...]
    submission_reasons: tuple[str, ...]


def held_reasons(jobs: Iterable[_Held]) -> tuple[str, ...]:
    """Why the jobs that wait for approval wait, each reason once: the submission's reasons,
    then each job's own reasons in submission order. Give only the jobs that wait."""
    return tuple(dict.fromkeys(r for j in jobs for r in (*j.submission_reasons,
                                                          *j.approval_reasons)))


def approval_reasons(route: Route,
                     molecules: Sequence[Molecule | PeriodicStructure | None], target: str,
                     limits: ApprovalLimits) -> tuple[str, ...]:
    """Every reason a submission's jobs wait, each once, as the submission's answer lists them:
    the submission's own reason, then each job's reasons in submission order. Equal to
    held_reasons of the jobs the submission records."""
    if route not in ("cli", "interface", "service"):
        raise ValueError(f"unknown route {route!r}; expected cli, interface or service")
    if route == "interface":
        return ()
    return tuple(dict.fromkeys([*submission_reasons(len(molecules), limits),
                                *(r for m in molecules for r in job_reasons(m, target, limits))]))


def script_reasons(route: Route, actor: str | None, limits: ApprovalLimits, *,
                   agent_approval: bool = True) -> tuple[str, ...]:
    """Why a script submission waits as a whole. A request with an actor label waits on every
    route while agent_approval (the effective approval of agent scripts: on when the policy file
    forces it, else Settings.agent_script_approval) is on. With limits.scripts_from_cli on, every
    script from the command line waits, labelled or not."""
    if route not in ("cli", "interface", "service"):
        raise ValueError(f"unknown route {route!r}; expected cli, interface or service")
    reasons = []
    if actor is not None and agent_approval:
        reasons.append(f"a script submitted by {actor!r} always needs your approval")
    if route == "cli" and limits.scripts_from_cli:
        reasons.append("scripts from the command line always need approval")
    return tuple(reasons)


@dataclass(frozen=True)
class ScriptRules:
    """The rules for script jobs that hold at one moment, from the settings and the policy file
    (service/policy.py, script_rules). The defaults are those of the settings: script jobs on,
    and the approval of agent scripts on."""

    # The sentence that says script jobs are switched off, or None while they are on.
    off_reason: str | None = None
    agent_approval: bool = True
    limits: ApprovalLimits = ApprovalLimits()
