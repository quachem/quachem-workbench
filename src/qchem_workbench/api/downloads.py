"""Single-use links for downloads that a browser starts by navigating.

A browser session needs the cookie and the X-QCW-Session-Key header, and a download that the
browser makes by following a link can send only the cookie. So the interface asks for a link
through the API, with its session, and the link carries a token that does one thing: fetch one
archive of one project, or one download for a paper, once, within 60 seconds. The token is bound
to the archive plan made when the link was issued, or to the ZIP built then, so the download
serves exactly the files that were reported. The token is a
random 256-bit value, is never written to a log (the service logs no access lines and no query
string), and is forgotten when it is used or expires. At most 16 are outstanding; the oldest are
dropped first.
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

from fastapi.responses import Response

TTL_SECONDS = 60.0
MAX_OUTSTANDING = 16


def disposition(stem: str) -> str:
    """The Content-Disposition of a ZIP download named `stem`.zip, with the UTF-8 name as well
    when the name holds characters a plain header cannot carry."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", stem)
    header = f'attachment; filename="{safe}.zip"'
    return header if safe == stem else f"{header}; filename*=UTF-8''{quote(stem)}.zip"


@dataclass(frozen=True)
class ZipDownload:
    """A ZIP built in memory (a download for a paper) and the name it is saved under."""

    stem: str
    data: bytes
    files: int


def zip_response(download: ZipDownload) -> Response:
    return Response(download.data, media_type="application/zip", headers={
        "Content-Disposition": disposition(download.stem), "Cache-Control": "no-store",
        "X-QCW-Archive-Files": str(download.files)})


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
            del self._tokens[token]

    def issue(self, project_id: str, payload: Any = None) -> str:
        """A new token for one archive of the project; `payload` is what the download serves."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._expire()
            while len(self._tokens) >= self._limit:
                self._tokens.popitem(last=False)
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
