"""The researcher's settings, saved as settings.json in the data folder."""

import json
import os
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .. import DEFAULT_IMAGE
from ..jobs.approval import ApprovalLimits
from ..jobs.notices import NoticeKind
from ..storage.files import open_no_follow, replace_text
from .audit import record_change

ALL_NOTICES: tuple[NoticeKind, ...] = ("job_finished", "job_failed", "job_cancelled",
                                       "set_ended", "approval_needed")

# The form of every default engine image so far: qcw-engine:<the workbench version> up to 0.2.0,
# then qcw-engine:<ENGINE_VERSION>. Settings saved by earlier versions hold the default of their
# day, which would keep an upgraded workbench on the old engine, so a stored image of this form
# means the current default. To keep an older engine, tag it with another name.
PAST_DEFAULT_IMAGE = re.compile(r"qcw-engine:\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.dev\d+)?")


class EmailSettings(BaseModel):
    """SMTP settings. The password is kept in the operating system's keyring, never here."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    smtp_host: str = Field(min_length=1)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    security: Literal["starttls", "ssl"] = "starttls"
    username: str = Field(min_length=1)
    from_address: str = Field(min_length=3)
    to_address: str = Field(min_length=3)
    # False (the default): an email names the kind of event, the project ID and the job IDs
    # only. True adds molecule and job-set names; some institutions restrict sending
    # unpublished compound names by email.
    include_names: bool = False


class NotificationSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    desktop: bool = True
    email: EmailSettings | None = None
    kinds: tuple[NoticeKind, ...] = ALL_NOTICES


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    port: int = Field(default=0, ge=0, le=65535)  # 0: choose a free port on first start
    engine_image: str = DEFAULT_IMAGE
    projects_root: str | None = None
    # How the service starts, recorded by qcw service install and uninstall. "login" needs no
    # administrator rights. "boot" needs them, and on Windows and macOS Docker Desktop starts
    # only at login, so jobs wait for a login; on Linux with Docker Engine it works fully.
    start_mode: Literal["none", "login", "boot"] = "none"
    approval: ApprovalLimits = ApprovalLimits()
    notifications: NotificationSettings = NotificationSettings()
    # Name lookup sends the typed molecule name to PubChem (NCBI) over HTTPS, and the interface
    # says so beside the name field. False: no name leaves this computer, and a lookup answers
    # 409. On by default, provisional (docs/decisions.md,
    # "Molecule name lookup").
    name_lookup: bool = True
    # Whether the researcher's own PySCF scripts may run as jobs. Any credential may switch them
    # off; only the workbench window switches them on (PUT /settings/script-jobs). The
    # administrator's policy file can switch them off whatever this says (service/policy.py).
    script_jobs: bool = True
    # True: a script submitted by a request with an actor label waits for the researcher's
    # approval. Only the workbench window, in a request without an actor label, turns it off
    # (PUT /settings/agent-script-approval); the policy file can force it on.
    agent_script_approval: bool = True

    @field_validator("engine_image")
    @classmethod
    def _current_default(cls, value: str) -> str:
        return DEFAULT_IMAGE if PAST_DEFAULT_IMAGE.fullmatch(value) else value


class SettingsError(Exception):
    """settings.json cannot be read or written; the message names the file."""


class SettingsUnusable(SettingsError):
    """settings.json cannot be parsed or validated. Reading never moves the file; the service
    moves it aside when it starts, or when it next writes the settings (SettingsStore.recover)."""

    def __init__(self, path: Path, why: str):
        super().__init__(f"the settings file {path} is unusable ({why}); the workbench moves it "
                         "aside and uses the default settings at its next start")
        self.why = why


@contextmanager
def hold_settings_lock(path: Path) -> Iterator[None]:
    """Hold an exclusive lock on a lock file beside the settings file; fail at once if another
    process holds it. Uses msvcrt.locking on Windows and fcntl.flock elsewhere."""
    lock_path = Path(path).with_name(Path(path).name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open_no_follow(lock_path, create=True) as fh:
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SettingsError(
                f"another process is writing {path}. The workbench service writes the settings, "
                "and a command line that finds no service running writes them while holding "
                "the data folder's lock; try again in a moment."
            ) from exc
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


class SettingsStore:
    """Reads and writes settings.json. The workbench service writes this file, and the command
    line changes settings through the HTTP API, except that `qcw settings set` writes the file
    itself when no service runs, holding the data folder's service lock so that no service can
    start meanwhile. update() holds a lock file beside the settings for its duration, so a
    second process that tries to write fails with SettingsError."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def load(self) -> Settings:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return Settings()
        except UnicodeDecodeError as exc:
            raise SettingsUnusable(self.path, f"it is not valid UTF-8 text ({exc.reason})"
                                   ) from exc
        except OSError as exc:
            raise SettingsError(
                f"cannot read the settings file {self.path}: {exc.strerror}") from exc
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise SettingsUnusable(self.path, f"it is not valid JSON ({exc})") from exc
        version = data.get("schema_version") if isinstance(data, dict) else None
        if isinstance(version, int) and not isinstance(version, bool) and version > 1:
            raise SettingsError(
                f"{self.path} was written by a newer version of the workbench (settings "
                f"version {version}); upgrade the workbench to read it. The file is unchanged.")
        try:
            return Settings.model_validate(data)
        except ValidationError as exc:
            raise SettingsUnusable(self.path, f"its contents are not valid settings "
                                   f"({exc.error_count()} errors)") from exc

    def load_or_recover(self) -> tuple[Settings, Path | None]:
        """The settings, after moving an unusable file aside: (settings, where it was moved, or
        None). Only the service calls this, when it starts and when it writes the settings, so
        reading the settings never moves a file."""
        try:
            return self.load(), None
        except SettingsUnusable as exc:
            return Settings(), self._set_aside(exc.why)

    def _set_aside(self, why: str) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        moved = self.path.with_name(f"{self.path.name}.corrupt-{stamp}")
        try:
            os.replace(self.path, moved)
        except OSError as exc:
            raise SettingsError(f"the settings file {self.path} is unusable ({why}) and could "
                                f"not be moved aside: {exc.strerror}") from exc
        record_change(self.path.with_name("changes.jsonl"), route="service", actor=None,
                      kind="settings_recovered", data={"file": str(self.path),
                                                       "moved_to": str(moved), "reason": why})
        return moved

    def save(self, settings: Settings) -> None:
        """Write the settings. The default engine image is left out, so a later version of the
        workbench uses its own default."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = settings.model_dump(mode="json")
        if settings.engine_image == DEFAULT_IMAGE:
            del data["engine_image"]
        replace_text(self.path, json.dumps(data, indent=2))

    def update(self, **changes) -> Settings:
        with self._lock, hold_settings_lock(self.path):
            merged = self.load_or_recover()[0].model_dump()
            merged.update({k: v.model_dump() if isinstance(v, BaseModel) else v
                           for k, v in changes.items()})
            settings = Settings.model_validate(merged)
            self.save(settings)
            return settings
