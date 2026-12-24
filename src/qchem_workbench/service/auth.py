"""Credentials for the local HTTP API.

The command line authenticates with a bearer token kept in a file that only the researcher can
read. The browser authenticates with two secrets: a session cookie, which it gets by redeeming a
one-time code, and a session key, which the sign-in page keeps in sessionStorage and sends as a
header with every request. Cookies are shared by every port of 127.0.0.1, so another user's
process that captures the cookie still lacks the key, which only this origin can read. Codes and
sessions are held in memory, so a restart of the service ends every browser session.

Files that hold a secret (the token, and the sign-in file that carries a one-time code) are made
by `write_private_file` (storage/private.py): the file is created under a temporary name with an
access list that admits only the current user, filled, flushed to disk and then renamed into
place.
"""

import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from ..storage import private as _private
from ..storage.private import UnsafePrivateFile, check_windows_security, write_private_file

__all__ = ["UnsafeTokenFile", "check_windows_security", "write_private_file", "read_private_file",
           "check_private_file", "TOKEN_ADVICE"]

CODE_SECONDS = 60
SESSION_SECONDS = 7 * 24 * 3600
MAX_OUTSTANDING_CODES = 16
_TOKEN_MIN_CHARS = 43


# The service's name for storage.private.UnsafePrivateFile; the same class.
UnsafeTokenFile = UnsafePrivateFile


class TooManyCodes(Exception):
    """Sixteen one-time codes are outstanding; wait for them to expire or be used."""


class BrowserSession(NamedTuple):
    session: str  # the cookie value
    key: str  # the value of the session-key header


@dataclass(frozen=True)
class SessionGrant:
    """What the service knows about a live browser session: the actor label of the request
    whose sign-in code made it (None for a request without one). The service refuses to make a
    code for a labelled request, so the label is a second check: a session that carries one
    never turns off the approval of agent scripts."""

    issued_by_actor: str | None


# --- Creating and checking private files --------------------------------------------------------
# The helpers are in storage/private.py; these names stay importable from here.

TOKEN_ADVICE = (". Delete the file and start the workbench again to make a new token that only "
                "you can read.")


def read_private_file(path: Path, advice: str = TOKEN_ADVICE) -> str:
    return _private.read_private_file(path, advice)


def check_private_file(path: Path) -> None:
    read_private_file(path)


def load_or_create_token(path: Path) -> str:
    path = Path(path)
    try:
        token = read_private_file(path).strip()
        if len(token) >= _TOKEN_MIN_CHARS:
            return token
    except FileNotFoundError:
        pass
    token = secrets.token_urlsafe(32)
    write_private_file(path, token + "\n")
    return token


# --- Tokens, one-time codes and sessions ----------------------------------------------------------

class Credentials:
    def __init__(self, token_path: Path, *, clock: Callable[[], float] = time.monotonic):
        self.token = load_or_create_token(token_path)
        self._clock = clock
        self._codes: dict[str, tuple[float, str | None]] = {}  # code -> (expiry, actor)
        # session -> (expiry, key, actor label of the request that made its code)
        self._sessions: dict[str, tuple[float, str, str | None]] = {}
        self._lock = threading.Lock()

    def check_token(self, presented: str) -> bool:
        return hmac.compare_digest(presented.encode(), self.token.encode())

    def _purge(self) -> None:
        now = self._clock()
        self._codes = {c: v for c, v in self._codes.items() if now <= v[0]}
        self._sessions = {s: v for s, v in self._sessions.items() if now <= v[0]}

    def issue_code(self, issued_by_actor: str | None = None) -> str:
        """A one-time sign-in code. issued_by_actor is the actor label of the request that
        asked for it, which the session it makes keeps (SessionGrant)."""
        with self._lock:
            self._purge()
            if len(self._codes) >= MAX_OUTSTANDING_CODES:
                raise TooManyCodes(f"{MAX_OUTSTANDING_CODES} one-time codes are outstanding; "
                                   "each lasts 60 seconds")
            code = secrets.token_urlsafe(24)
            self._codes[code] = (self._clock() + CODE_SECONDS, issued_by_actor)
            return code

    def outstanding_codes(self) -> int:
        with self._lock:
            self._purge()
            return len(self._codes)

    def redeem_code(self, code: str) -> BrowserSession | None:
        with self._lock:
            self._purge()
            issued = self._codes.pop(code, None)
            if issued is None:
                return None
            browser = BrowserSession(secrets.token_urlsafe(32), secrets.token_urlsafe(32))
            self._sessions[browser.session] = (self._clock() + SESSION_SECONDS, browser.key,
                                               issued[1])
            return browser

    def check_session(self, session: str, key: str) -> bool:
        """True when the cookie and the session-key header both belong to one live session."""
        return self.check_session_grant(session, key) is not None

    def check_session_grant(self, session: str, key: str) -> SessionGrant | None:
        """The live session that the cookie and the session-key header both belong to, or None.
        Every stored session is compared, in constant time, so the time taken does not show
        which part matched."""
        with self._lock:
            self._purge()
            matched: SessionGrant | None = None
            for stored, (_, stored_key, actor) in self._sessions.items():
                same_session = hmac.compare_digest(session.encode(), stored.encode())
                same_key = hmac.compare_digest(key.encode(), stored_key.encode())
                if same_session and same_key:
                    matched = SessionGrant(issued_by_actor=actor)
            return matched

    def revoke_session(self, session: str) -> bool:
        """Sign out: end one browser session now. False when it was not a live session."""
        with self._lock:
            return self._sessions.pop(session, None) is not None


def health_proof(token: str, nonce: str, instance: str, port: int) -> str:
    """HMAC-SHA256 under the token of the caller's nonce, the service's instance and its port,
    in hex. GET /health answers it, so a command can check, with the token it already holds,
    that it talks to this data folder's service before it sends the token anywhere. A
    recorded answer is useless to a replayer, because each check sends a fresh nonce."""
    message = "\n".join((nonce, instance, str(port))).encode()
    return hmac.new(token.encode(), message, hashlib.sha256).hexdigest()
