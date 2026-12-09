"""Single-use links for downloads that a browser starts by navigating.

A browser session needs the cookie and the X-QCW-Session-Key header, and a download that the
browser makes by following a link can send only the cookie. So the interface asks for a link
through the API, with its session, and the link carries a token that does one thing: fetch one
archive of one project, or one download for a paper, once, within 60 seconds. The token is bound
to the archive plan made when the link was issued, or to the ZIP built then, so the download
serves exactly the files that were reported. The token is a
random 256-bit value, is never written to a log (the service logs no access lines and no query
string), and is forgotten when it is used or expires. At most 16 are outstanding; the oldest are
dropped first. A ZIP for a paper is kept in a spooled temporary file (storage/paper.py), which is
closed, and so deleted, when its token is used, dropped or found expired at the next issue or
take.
"""

import re
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import anyio
from fastapi.responses import StreamingResponse

from ..storage.paper import PaperArchive

TTL_SECONDS = 60.0
MAX_OUTSTANDING = 16


def disposition(stem: str) -> str:
    """The Content-Disposition of a ZIP download named `stem`.zip, with the UTF-8 name as well
    when the name holds characters a plain header cannot carry."""
    return attachment(f"{stem}.zip")


def attachment(filename: str) -> str:
    """The Content-Disposition of a download saved as `filename`, with the UTF-8 name as well
    when the name holds characters a plain header cannot carry."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    header = f'attachment; filename="{safe}"'
    return header if safe == filename else f"{header}; filename*=UTF-8''{quote(filename)}"


@dataclass(frozen=True)
class ZipDownload:
    """A finished ZIP (a download for a paper) and the name it is saved under."""

    stem: str
    archive: PaperArchive

    @property
    def files(self) -> int:
        return self.archive.files

    def close(self) -> None:
        self.archive.close()


_CHUNK = 256 * 1024


class _ZipResponse(StreamingResponse):
    """The ZIP's bytes read from its temporary file in a worker thread, one chunk at a time. The
    file is closed, and so deleted, however the response ends."""

    def __init__(self, download: ZipDownload, **kwargs):
        file = download.archive.file

        async def body():
            while chunk := await anyio.to_thread.run_sync(file.read, _CHUNK):
                yield chunk

        super().__init__(body(), **kwargs)
        self._download = download

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._download.close()


def zip_response(download: ZipDownload) -> StreamingResponse:
    return _ZipResponse(download, media_type="application/zip", headers={
        "Content-Disposition": disposition(download.stem), "Cache-Control": "no-store",
        "Content-Length": str(download.archive.size),
        "X-QCW-Archive-Files": str(download.files)})


def _discard(payload: Any) -> None:
    """Close a payload that holds a temporary file, such as a ZipDownload."""
    close = getattr(payload, "close", None)
    if callable(close):
        close()


class DownloadTokens:
    def __init__(self, ttl: float = TTL_SECONDS, limit: int = MAX_OUTSTANDING,
                 clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl
        self._limit = limit
        self._clock = clock
        self._lock = threading.Lock()
        self._tokens: OrderedDict[str, tuple[str, float, Any]] = OrderedDict()

    def _expire(self) -> None:
        now = self._clock()
        for token in [t for t, (_, until, _p) in self._tokens.items() if until <= now]:
            _discard(self._tokens.pop(token)[2])

    def issue(self, project_id: str, payload: Any = None) -> str:
        """A new token for one archive of the project; `payload` is what the download serves."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._expire()
            while len(self._tokens) >= self._limit:
                _discard(self._tokens.popitem(last=False)[1][2])
            self._tokens[token] = (project_id, self._clock() + self._ttl, payload)
        return token

    def take(self, token: str | None) -> tuple[str, Any] | None:
        """The project and the payload the token is for, or None when it is unknown, used or
        expired. A token works once: it is forgotten here."""
        if not token:
            return None
        with self._lock:
            self._expire()
            entry = self._tokens.pop(token, None)
        return (entry[0], entry[2]) if entry else None

    def redeem(self, token: str | None) -> str | None:
        """The project the token is for; see `take`."""
        taken = self.take(token)
        return taken[0] if taken else None

    @property
    def ttl(self) -> int:
        return int(self._ttl)
