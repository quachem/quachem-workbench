"""The pages the browser opens before it holds a session: the sign-in page and its static files.

The session needs the cookie and the X-QCW-Session-Key header, and a page navigation cannot add a
header. So the sign-in response hands the key to a script served by this service, which keeps it
in sessionStorage, then opens the interface (webapp.py), whose code sends the key with each fetch.
The pages hold no inline script or style.
"""

from html import escape
from importlib import resources

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse

from ..service.auth import SESSION_SECONDS
from ..service.signin import safe_next
from .security import SESSION_COOKIE

router = APIRouter(include_in_schema=False)

_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                               "connect-src 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}

# The static files, by name: a request for any other name is 404.
_STATIC = {
    "signin.js": "text/javascript; charset=utf-8",
    "signin.css": "text/css; charset=utf-8",
}


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<link rel="stylesheet" href="/static/signin.css"><title>{escape(title)}</title>'
            f"</head><body>{body}</body></html>\n")
    return HTMLResponse(html, status_code=status, headers=_HEADERS)


@router.get("/auth/browser")
def sign_in(request: Request, code: str = "", next: str = "/") -> Response:
    ctx = request.app.state.ctx
    if ctx is None:
        raise HTTPException(503, "service not ready")
    session = ctx.credentials.redeem_code(code)
    if session is None:
        return _page("Sign-in link not accepted",
                     "<h1>This sign-in link is not accepted</h1>"
                     "<p>A sign-in link works once, for 60 seconds. Run <code>qcw open</code> "
                     "in a terminal to make a new one.</p>", status=401)
    ctx.sign_in_files.forget(code)
    response = _page(
        "Signing in",
        f'<meta name="qcw-session-key" content="{escape(session.key, quote=True)}">'
        f'<meta name="qcw-next" content="{escape(safe_next(next), quote=True)}">'
        '<p>Signing in...</p><script src="/static/signin.js"></script>')
    response.set_cookie(SESSION_COOKIE, session.session, max_age=SESSION_SECONDS, httponly=True,
                        samesite="strict", path="/")
    return response


@router.get("/static/{name}")
def static_file(name: str) -> Response:
    media_type = _STATIC.get(name)
    if media_type is None:
        raise HTTPException(404, "no such file")
    content = resources.files("qchem_workbench.api").joinpath("static", name).read_bytes()
    return Response(content, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})
