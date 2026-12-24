"""Request checks for the local HTTP API.

Threat model: the service listens on 127.0.0.1, so other computers cannot reach it. Other user
accounts on the same computer can reach the port but cannot read the token file. Web pages in
the researcher's browser can send requests to localhost: the Host check stops DNS rebinding,
the Origin check and the SameSite=Strict cookie stop cross-site requests that change something,
and the absence of CORS headers stops cross-site pages from reading responses. Cookies are shared
by every port of 127.0.0.1, so a process of another user that listens on a different port could
capture the session cookie from the browser; a browser session therefore also needs the session
key, which the page keeps in sessionStorage (scoped to this origin and port) and sends in the
X-QCW-Session-Key header. Software that runs as the researcher can read the token, which spec
section 4 records as a documented limit.
"""

import re
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SESSION_COOKIE = "qcw_session"
ACTOR_HEADER = "X-QCW-Actor"
# Printable ASCII: an HTTP header carries bytes, so a character count and the schema's maxLength
# agree only for ASCII.
ACTOR_PATTERN = r"^[ -~]{1,100}$"
SESSION_KEY_HEADER = "X-QCW-Session-Key"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class Caller:
    route: Literal["cli", "interface"]
    actor: str | None
    scope: Literal["cli", "browser"]
    # For a browser session: the actor label of the request whose sign-in code made it.
    session_issued_by_actor: str | None = None


def _actor(request: Request) -> str | None:
    actor = request.headers.get(ACTOR_HEADER)
    if actor is None or actor == "":
        return None
    if re.fullmatch(ACTOR_PATTERN, actor) is None:
        raise HTTPException(400, f"the {ACTOR_HEADER} header must be 1 to 100 printable ASCII "
                                 "characters")
    return actor


def caller(request: Request) -> Caller:
    credentials = request.app.state.ctx.credentials
    actor = _actor(request)
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer ") and credentials.check_token(auth[len("Bearer "):]):
        return Caller(route="cli", actor=actor, scope="cli")
    session = request.cookies.get(SESSION_COOKIE)
    key = request.headers.get(SESSION_KEY_HEADER)
    grant = credentials.check_session_grant(session, key) if session and key else None
    if grant is not None:
        if request.method not in SAFE_METHODS and request.headers.get("origin") is None:
            raise HTTPException(403, "a browser request that changes something must carry an "
                                     "Origin header")
        return Caller(route="interface", actor=actor, scope="browser",
                      session_issued_by_actor=grant.issued_by_actor)
    raise HTTPException(401, "this request carries no valid credential; the command line reads "
                             "the token from the workbench's data folder, and the browser signs "
                             "in through qcw open and sends both the session cookie and the "
                             f"{SESSION_KEY_HEADER} header", headers={"WWW-Authenticate": "Bearer"})


def browser_caller(who: Annotated[Caller, Depends(caller)]) -> Caller:
    if who.scope != "browser":
        raise HTTPException(403, "only the researcher, in the workbench window, can approve jobs "
                                 "or change approval limits; run qcw open to open it")
    return who


class LocalOnlyMiddleware:
    """Reject requests whose Host or Origin is not this service's own address. Websocket
    handshakes get the same Host and Origin checks and are closed before they are accepted."""

    def __init__(self, app: ASGIApp, port: int):
        self.app = app
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {f"http://{host}" for host in self.hosts}

    async def _refuse(self, scope: Scope, receive: Receive, send: Send, status: int,
                      detail: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in scope.get("headers", [])}
        if headers.get("host") not in self.hosts:
            await self._refuse(scope, receive, send, 400, "unexpected Host header")
            return
        origin = headers.get("origin")
        cross_site = headers.get("sec-fetch-site") == "cross-site"
        checked = scope["type"] == "websocket" or scope["method"] not in SAFE_METHODS
        if checked and (cross_site or (origin is not None and origin not in self.origins)):
            await self._refuse(scope, receive, send, 403,
                               "requests from other sites are refused")
            return
        await self.app(scope, receive, send)
