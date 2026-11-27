"""Approval limits for command-line submissions (spec section 4, "Approval for compute").

A submission from the command line that exceeds a limit waits until the researcher approves it
in the workbench window. Submissions from the interface never wait, because the researcher made
them. These limits protect against mistakes; an agent with full shell access could change the
settings file itself, which is a documented limit.
"""

from collections.abc import Sequence
from typing import Annotated, Literal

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


def approval_reasons(route: Route, molecules: Sequence[Molecule], target: str,
                     limits: ApprovalLimits) -> tuple[str, ...]:
    if route not in ("cli", "interface", "service"):
        raise ValueError(f"unknown route {route!r}; expected cli, interface or service")
    if route == "interface":
        return ()
    reasons = []
    if len(molecules) > limits.max_jobs_per_submission:
        reasons.append(f"{len(molecules)} jobs in one submission is above the limit of "
                       f"{limits.max_jobs_per_submission}")
    largest = max((len(m.elements) for m in molecules), default=0)
    if largest > limits.max_atoms:
        unit = "atom" if limits.max_atoms == 1 else "atoms"
        reasons.append(f"a molecule with {largest} atoms is above the limit of "
                       f"{limits.max_atoms} {unit}")
    if target in limits.targets_requiring_approval:
        reasons.append(f"jobs on target {target} always need approval")
    return tuple(reasons)
