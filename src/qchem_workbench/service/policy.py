"""The administrator's policy file, which can force the approval of scripts that agents submit
on this computer. The researcher's settings cannot override it.

The file is JSON at a fixed path per platform (POLICY_PATHS), which only an administrator can
write on a computer set up as its owner intends. The service reads it when it starts. A missing
file restricts nothing. A file that cannot be read or is not a valid policy makes every
restriction it could make, because an administrator who wrote it meant to restrict something;
the reason is written to the service log and given in GET /service.
"""

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from ..jobs.approval import ScriptRules
from .settings import Settings

POLICY_PATHS = {"win32": r"%ProgramData%\Quachem\policy.json",
                "darwin": "/Library/Application Support/Quachem/policy.json",
                "linux": "/etc/quachem/policy.json"}

AgentApprovalState = Literal["on", "off", "forced_by_policy"]


class Policy(BaseModel):
    # extra="ignore", so a policy file written for a newer workbench still reads.
    model_config = ConfigDict(frozen=True, extra="ignore")

    # True forces the approval of scripts that agents submit; the researcher cannot turn it
    # off. False leaves the choice to the researcher.
    agent_script_approval: bool = False


# What an unreadable or invalid policy file means: every restriction it could make.
STRICTEST = Policy(agent_script_approval=True)


def policy_path(platform: str = sys.platform, environ: Mapping[str, str] = os.environ) -> Path:
    """The policy file's path on this platform; any platform other than Windows and macOS uses
    the Linux path. On Windows the path follows the ProgramData environment variable."""
    if platform == "win32":
        root = environ.get("ProgramData") or r"C:\ProgramData"
        return Path(root) / "Quachem" / "policy.json"
    return Path(POLICY_PATHS.get(platform, POLICY_PATHS["linux"]))


def load_policy(path: Path | None = None) -> tuple[Policy, str | None]:
    """The policy and, when the file cannot be used, why: (Policy(), None) without a file, and
    (STRICTEST, the reason) for a file that cannot be read or is not a valid policy."""
    path = Path(path) if path is not None else policy_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Policy(), None
    except (OSError, UnicodeDecodeError) as exc:
        return STRICTEST, f"the policy file {path} cannot be read ({exc})"
    try:
        data = json.loads(text)
    except ValueError as exc:
        return STRICTEST, f"the policy file {path} is not valid JSON ({exc})"
    if not isinstance(data, dict):
        return STRICTEST, f"the policy file {path} does not hold a JSON object"
    try:
        return Policy.model_validate(data), None
    except ValidationError as exc:
        return STRICTEST, (f"the policy file {path} is not a valid policy "
                           f"({exc.error_count()} errors)")


def agent_approval_state(settings: Settings, policy: Policy) -> AgentApprovalState:
    if policy.agent_script_approval:
        return "forced_by_policy"
    return "on" if settings.agent_script_approval else "off"


def script_rules(settings: Settings, policy: Policy) -> ScriptRules:
    """The rules the job manager applies to script jobs (jobs/approval.py, ScriptRules)."""
    return ScriptRules(agent_approval=agent_approval_state(settings, policy) != "off",
                       limits=settings.approval)
