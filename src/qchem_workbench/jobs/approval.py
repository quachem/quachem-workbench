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
without approval even when another job of the same submission waits (docs/decisions.md,
"Approval holds each job for its own reasons and the submission's").
"""

from collections.abc import Iterable, Sequence
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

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


Route = Literal["cli", "interface", "service"]


def job_reasons(molecule: Molecule, target: str, limits: ApprovalLimits) -> tuple[str, ...]:
    """Why one job of a command-line submission waits: its molecule is above the atom limit, or
    its target always needs approval."""
    reasons = []
    atoms = len(molecule.elements)
    if atoms > limits.max_atoms:
        unit = "atom" if limits.max_atoms == 1 else "atoms"
        reasons.append(f"a molecule with {atoms} atoms is above the limit of "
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


def approval_reasons(route: Route, molecules: Sequence[Molecule], target: str,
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
