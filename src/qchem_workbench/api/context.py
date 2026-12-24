"""What the API's handlers work with: the service's storage, job manager, settings and
credentials, and facts about the running service."""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from secrets import token_hex
from typing import Any

from ..editor.sessions import EditorSessions
from ..jobs.approval import ScriptRules
from ..jobs.manager import JobManager
from ..service.auth import Credentials
from ..service.home import Home
from ..service.policy import Policy, script_rules
from ..service.settings import SettingsStore
from ..service.signin import SignInFiles
from ..storage.base import RebuildReport
from ..storage.folders import FolderStorage
from .downloads import DownloadTokens
from .events import EventBus


def code_folder() -> str:
    """The resolved folder this process loaded the qchem_workbench package from."""
    return str(Path(__file__).resolve().parent.parent)


@dataclass(frozen=True)
class ServiceInfo:
    version: str
    pid: int
    port: int
    started_at: datetime
    # A random name for this run of the service, written to service.json and answered by
    # GET /health. It is not secret: /health gives it to anyone. What proves the service is
    # the health proof, an HMAC of the caller's nonce, this instance and the port under the
    # token (service/auth.py, health_proof), which only a holder of the token can make.
    instance: str = field(default_factory=lambda: token_hex(16))
    # The folder of the code this service runs. The command line compares it with its own
    # (cli/client.py, code_mismatch): two installs can share a version string, and a service
    # started from a worktree that was deleted afterwards keeps running the old code.
    code_dir: str = field(default_factory=code_folder)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def _no_shutdown() -> None:
    return None


@dataclass
class ApiContext:
    home: Home
    storage: FolderStorage
    manager: JobManager
    settings: SettingsStore
    credentials: Credentials
    bus: EventBus
    info: ServiceInfo
    inhibitor: Any  # status() -> str (service/inhibit.py)
    notifier: Any  # status() -> str (service/notify.py, Task 11)
    sign_in_files: SignInFiles
    shutdown: Callable[[], None] = field(default=_no_shutdown)
    startup_report: RebuildReport | None = None
    # RemoteServices (remote/services.py): the connection hub and the image provisioner. None
    # in tests without remote targets; the service always has them.
    remote: Any = None
    # TargetEvents (api/app.py, start_target_events), which the service stops when it stops.
    target_events: Any = None
    pubchem: Any = None  # chem.pubchem.PubChemClient, for the name lookup
    # Single-use links for the downloads a browser starts by navigating (api/downloads.py).
    downloads: DownloadTokens = field(default_factory=DownloadTokens)
    # True while the scheduler thread rebuilds the search index after an unclean stop. The API
    # answers GET /health, GET /service and POST /service/stop meanwhile, and 503 not_ready to
    # everything else, so a start never waits for the rebuild (service/host.py).
    rebuilding_index: bool = False
    # True when the start-up rebuild raised: the index is then not trusted to be complete, and a
    # stop leaves it marked unclean so the next start rebuilds it.
    rebuild_failed: bool = False
    # Held while targets.json is read, changed and saved, so concurrent changes are not lost.
    targets_lock: threading.Lock = field(default_factory=threading.Lock)
    # The 3D editor's open sessions (api/editor.py), kept in memory: each run of the service
    # starts with none.
    editor_sessions: EditorSessions = field(default_factory=EditorSessions)
    # The administrator's policy file as the service read it when it started, and why the file
    # could not be used, if it could not (service/policy.py, load_policy).
    policy: Policy = field(default_factory=Policy)
    policy_problem: str | None = None

    def script_rules(self) -> ScriptRules:
        """The rules for script jobs now, from the settings and the policy; the job manager
        reads them through JobManager.script_rules."""
        return script_rules(self.settings.load(), self.policy)
