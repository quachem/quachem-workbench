from dataclasses import dataclass


class StorageError(Exception):
    """A project folder or the index could not be read or written."""


class StorageFull(StorageError):
    """The disk that holds a project or the index is full."""


class NotFound(StorageError, LookupError):
    """No project, job or job set has this identifier."""


class CorruptRecord(StorageError):
    """A record the workbench wrote cannot be read back; the message names the file."""


class ProjectExists(StorageError):
    """A project with this name or folder already exists."""


@dataclass(frozen=True)
class RebuildReport:
    projects: int
    jobs: int
    sets: int
    problems: tuple[str, ...]
