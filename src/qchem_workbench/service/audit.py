"""The change log for settings and targets (spec section 7: every edit records its route)."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..storage.files import open_no_follow

SECRET_KEYS = frozenset({"password", "secret", "token"})


def _without_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _without_secrets(v) for k, v in value.items()
                if not (isinstance(k, str) and k.lower() in SECRET_KEYS)}
    if isinstance(value, list | tuple):
        return [_without_secrets(v) for v in value]
    return value


def record_change(path: Path, *, route: str, actor: str | None, kind: str,
                  data: dict[str, Any]) -> None:
    """Append one entry to the change log. It must never receive secrets: callers pass the
    fields that changed and never a password, token or secret. As a safeguard, any key named
    password, secret or token (at any depth) is dropped from data before the entry is written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps({"at": datetime.now(UTC).isoformat(), "route": route, "actor": actor,
                        "kind": kind, "data": _without_secrets(data)}, sort_keys=True)
            + "\n").encode("utf-8")
    try:
        fh = open_no_follow(path)
    except FileNotFoundError:
        fh = open_no_follow(path, exclusive=True)
    with fh:
        size = fh.seek(0, os.SEEK_END)
        if size:
            fh.seek(size - 1)
            if fh.read(1) != b"\n":
                # A crash left a torn last line; it was never acknowledged, so cut it off.
                fh.seek(0)
                fh.truncate(fh.read().rfind(b"\n") + 1)
        fh.seek(0, os.SEEK_END)
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())


def read_changes(path: Path) -> list[dict[str, Any]]:
    """The entries in order. A torn last line (no final newline) is skipped."""
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return []
    complete = raw.split(b"\n")[:-1]
    return [json.loads(line) for line in complete if line.strip()]
