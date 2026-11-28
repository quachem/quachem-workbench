"""The workbench's own data folder: the index, the project registry, settings, targets, the
service's address and token, its lock and its logs. Project folders are elsewhere."""

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "qchem-workbench"
# Folders the workbench creates are private to the user. Windows has no POSIX modes.
RESTRICT_PERMISSIONS = os.name != "nt"


@dataclass(frozen=True)
class Home:
    root: Path

    @property
    def index(self) -> Path:
        return self.root / "index.sqlite3"

    @property
    def registry(self) -> Path:
        return self.root / "projects.json"

    @property
    def targets(self) -> Path:
        return self.root / "targets.json"

    @property
    def settings(self) -> Path:
        return self.root / "settings.json"

    @property
    def service_file(self) -> Path:
        return self.root / "service.json"

    @property
    def token(self) -> Path:
        return self.root / "token"

    @property
    def lock(self) -> Path:
        return self.root / "service.lock"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def changes(self) -> Path:
        return self.root / "changes.jsonl"

    def ensure(self) -> None:
        # Only folders created here are restricted; an existing folder named by QCW_HOME or an
        # argument keeps the permissions its owner gave it.
        for folder in (self.root, self.logs):
            if folder.exists():
                continue
            folder.mkdir(parents=True)
            if RESTRICT_PERMISSIONS:
                os.chmod(folder, 0o700)


def resolve_home(explicit: Path | None = None) -> Home:
    if explicit is not None:
        return Home(Path(explicit))
    if os.environ.get("QCW_HOME"):
        return Home(Path(os.environ["QCW_HOME"]).expanduser())
    return Home(Path(user_data_dir(APP_NAME, appauthor=False, roaming=False)))


def default_projects_folder() -> Path:
    """Where new projects go when no folder is named. Reading it only to show it to the
    researcher is harmless; creating a project there goes through default_projects_root()."""
    return Path.home() / APP_NAME


def default_projects_root() -> Path:
    """The folder a new project is created in when the researcher names none. Tests replace
    this name with one that refuses, so that no test writes to the real projects folder."""
    return default_projects_folder()
