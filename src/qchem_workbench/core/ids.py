import re
import uuid

# The form of every job, job-set, project and result identifier that the workbench accepts from
# a caller. The workbench's own IDs are UUIDs, which match it. Storage builds folder and file
# paths from job and set IDs, so an ID of any other form (such as one holding "/" or "..") is
# refused before it reaches the storage.
ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
_ID = re.compile(ID_PATTERN)


def new_id() -> str:
    """Return a globally unique identifier (UUID4) for jobs, results and bundles."""
    return str(uuid.uuid4())


def is_plain_id(text: str) -> bool:
    return _ID.fullmatch(text) is not None
