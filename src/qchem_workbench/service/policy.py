"""The administrator's policy file, which can switch script jobs off and force the approval of
scripts that agents submit on this computer. The researcher's settings cannot override it.

The file is JSON at a fixed path per platform (POLICY_PATHS), which only an administrator can
write on a computer set up as its owner intends. The service reads it when it starts. A missing
file restricts nothing. A file that cannot be read or is not a valid policy makes every
restriction it could make, because an administrator who wrote it meant to restrict something;
the reason is written to the service log and given in GET /service.
"""

import json
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from ..jobs.approval import ScriptRules
from .settings import Settings

POLICY_PATHS = {"win32": r"%ProgramData%\Quachem\policy.json",
                "darwin": "/Library/Application Support/Quachem/policy.json",
                "linux": "/etc/quachem/policy.json"}

OFF_IN_SETTINGS = "Script jobs are switched off in Settings"
OFF_BY_POLICY = "Script jobs are switched off on this computer by its administrator"

ScriptJobsState = Literal["on", "off", "off_by_policy"]
AgentApprovalState = Literal["on", "off", "forced_by_policy"]


class Policy(BaseModel):
    # extra="ignore", so a policy file written for a newer workbench still reads.
    model_config = ConfigDict(frozen=True, extra="ignore")

    # False switches script jobs off; the researcher cannot switch them on.
    script_jobs: bool = True
    # True forces the approval of scripts that agents submit; the researcher cannot turn it
    # off. False leaves the choice to the researcher.
    agent_script_approval: bool = False


# What an unreadable or invalid policy file means: every restriction it could make.
STRICTEST = Policy(script_jobs=False, agent_script_approval=True)


# FOLDERID_ProgramData (KnownFolders.h): {62AB5D82-FDC1-4DC3-A9DD-070D1D495D97}.
_FOLDERID_PROGRAM_DATA = (0x62AB5D82, 0xFDC1, 0x4DC3,
                          (0xA9, 0xDD, 0x07, 0x0D, 0x1D, 0x49, 0x5D, 0x97))
_WINDOWS_FALLBACK = r"C:\ProgramData"


def known_program_data() -> str | None:
    """The ProgramData folder from the Windows known-folder API (SHGetKnownFolderPath), which a
    caller cannot change through the environment as it can %ProgramData%. None where the API is
    not available or fails."""
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        d1, d2, d3, d4 = _FOLDERID_PROGRAM_DATA
        folder_id = GUID(d1, d2, d3, (ctypes.c_ubyte * 8)(*d4))
        shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
        ole32 = ctypes.windll.ole32  # type: ignore[attr-defined]
        shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD,
                                                 wintypes.HANDLE,
                                                 ctypes.POINTER(ctypes.c_wchar_p)]
        shell32.SHGetKnownFolderPath.restype = ctypes.c_long
        found = ctypes.c_wchar_p()
        if shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None,
                                        ctypes.byref(found)) != 0:
            return None
        try:
            return found.value or None
        finally:
            ole32.CoTaskMemFree(found)
    except (AttributeError, OSError, ImportError):
        return None


def policy_path(platform: str = sys.platform) -> Path:
    """The policy file's path on this platform; any platform other than Windows and macOS uses
    the Linux path. On Windows the ProgramData folder comes from the known-folder API, and
    C:\\ProgramData only when the API is not available, never from the environment."""
    if platform == "win32":
        root = known_program_data() or _WINDOWS_FALLBACK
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


def script_jobs_state(settings: Settings, policy: Policy) -> ScriptJobsState:
    if not policy.script_jobs:
        return "off_by_policy"
    return "on" if settings.script_jobs else "off"


def agent_approval_state(settings: Settings, policy: Policy) -> AgentApprovalState:
    if policy.agent_script_approval:
        return "forced_by_policy"
    return "on" if settings.agent_script_approval else "off"


def script_rules(settings: Settings, policy: Policy) -> ScriptRules:
    """The rules the job manager applies to script jobs (jobs/approval.py, ScriptRules)."""
    off = {"on": None, "off": OFF_IN_SETTINGS,
           "off_by_policy": OFF_BY_POLICY}[script_jobs_state(settings, policy)]
    return ScriptRules(off_reason=off,
                       agent_approval=agent_approval_state(settings, policy) != "off",
                       limits=settings.approval)
