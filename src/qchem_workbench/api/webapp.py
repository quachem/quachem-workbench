"""The browser interface, served by the service (spec section 4, "Server and interface"): one
program, one address. The built bundle (web/app/dist) is installed inside the package as
qchem_workbench/web; a source checkout serves web/app/dist directly, and QCW_WEB_DIR names
another folder for development.

The interface page has the same strict policy as the service's sign-in page. The 2D sketcher page
(sketcher.html) runs Ketcher, which needs 'unsafe-eval', inline styles and a blob: worker; it gets
a wider policy of its own, and the interface opens it only in a sandboxed frame with an opaque
origin, so code in the sketcher cannot read the interface, its cookie or its session key. The
sketcher's files are fetched from that opaque origin, so files under /assets/ carry
Access-Control-Allow-Origin: * ; they are the public, static code of the bundle and hold no data.

The 3D editor page (editor.html) has the interface page's policy, except that the interface may
frame it (frame-ancestors 'self'). It runs in a frame of the interface's own origin, because the
editor sends its edits to the service with the browser session's key, as the interface does.

Only these paths are served from the bundle folder: /, /sketcher.html, /editor.html, /favicon.svg,
/third-party-licences.json and the files directly inside assets/. A name is looked up in a
folder, never joined to a path from the request, and a file that resolves outside the folder
(a symbolic link, for example) is 404.
"""

import os
from importlib import resources
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response

# font-src 'self' lets the interface load the typefaces in its own bundle (Inter and JetBrains
# Mono, docs/decisions.md); without it default-src 'none' refuses them. Fonts from any other origin
# stay blocked. This header is the page's only policy: the bundle check refuses a policy meta tag.
INTERFACE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                 "connect-src 'self'; img-src 'self' blob:; frame-src 'self'; base-uri 'none'; "
                 "form-action 'none'; frame-ancestors 'none'")
# The 3D editor page: the interface's policy, framed by the interface only. three.js and the
# viewer set style properties on elements, which style-src 'self' allows; the page adds no style
# elements or attributes (the bundle check refuses them).
EDITOR_CSP = INTERFACE_CSP.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
# The sandbox directive makes the page's origin opaque even when someone opens it as a top-level
# page, so the server enforces what the interface's sandboxed frame already does: code in the
# sketcher can never read the interface's cookie, storage or session key. allow-scripts is the
# only permission it grants.
#
# Every other directive was found by loading the real Ketcher (3.21.0, Indigo's JavaScript
# "no render" build) in Chromium with one allowance removed at a time and by opening each of its
# dialogs (docs/decisions.md, "The 2D sketcher (Ketcher)"). What it needs, and why:
# - script-src 'unsafe-eval': Ketcher and Indigo's JavaScript build evaluate strings; without it
#   the page stops at start with an EvalError.
# - style-src 'unsafe-inline': Ketcher's CSS-in-JS adds style elements and style attributes;
#   without it the toolbar loses its layout.
# - worker-src blob:: Ketcher starts Indigo in a Web Worker made from a blob: URL; without it no
#   structure can be read or written.
# - img-src data:: the Open dialog's background pattern is a data: SVG; without it the dialog
#   works but the browser reports a violation.
# Not needed, so not allowed: 'wasm-unsafe-eval' (the no-render Indigo build embeds its
# WebAssembly as base64, and 'unsafe-eval' already lets the browser compile it), fonts,
# connect-src, and images from the network.
SKETCHER_CSP = ("sandbox allow-scripts; "
                "default-src 'none'; script-src 'self' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; img-src data:; worker-src blob:; "
                "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
_PAGE_HEADERS = {"X-Frame-Options": "DENY", "Cache-Control": "no-store",
                 "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
NOT_BUILT = ("<!doctype html><html lang=en><meta charset=utf-8><title>Interface not built</title>"
             "<h1>The interface is not built</h1><p>Run <code>npm run build</code> in the "
             "<code>web</code> folder of the source checkout, then reload this page.</p></html>")
# Fixed, so that the type does not depend on the system's registry (Windows can map .js to
# text/plain).
_TYPES = {".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
          ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json",
          ".wasm": "application/wasm", ".woff2": "font/woff2", ".woff": "font/woff",
          ".png": "image/png", ".ico": "image/x-icon", ".html": "text/html; charset=utf-8",
          ".txt": "text/plain; charset=utf-8", ".map": "application/json"}

router = APIRouter(include_in_schema=False)


def _packaged_folder() -> Path:
    return Path(str(resources.files("qchem_workbench") / "web"))


def web_dir() -> Path | None:
    """The folder that holds index.html: QCW_WEB_DIR, the installed bundle, or the checkout's."""
    candidates = []
    if os.environ.get("QCW_WEB_DIR"):
        candidates.append(Path(os.environ["QCW_WEB_DIR"]))
    candidates.append(_packaged_folder())
    candidates.append(Path(__file__).resolve().parents[3] / "web" / "app" / "dist")
    return next((c for c in candidates if (c / "index.html").is_file()), None)


def _root(request: Request) -> Path | None:
    return getattr(request.app.state, "web_dir", None) or web_dir()


def _file(path: Path, headers: dict[str, str]) -> Response:
    media_type = _TYPES.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type, headers=headers)


def _page(name: str, request: Request, csp: str, *, framed: bool = False) -> Response:
    root = _root(request)
    headers = {**_PAGE_HEADERS, "Content-Security-Policy": csp}
    if framed:
        headers.pop("X-Frame-Options")  # the interface frames this page; frame-ancestors limits it
    if root is None:
        return HTMLResponse(NOT_BUILT, status_code=503, headers=headers)
    if not (root / name).is_file():
        return Response(status_code=404)
    return _file(root / name, headers)


@router.get("/")
def interface(request: Request) -> Response:
    return _page("index.html", request, INTERFACE_CSP)


@router.get("/sketcher.html")
def sketcher(request: Request) -> Response:
    return _page("sketcher.html", request, SKETCHER_CSP, framed=True)


@router.get("/editor.html")
def editor(request: Request) -> Response:
    return _page("editor.html", request, EDITOR_CSP, framed=True)


@router.get("/assets/{name}")
def asset(name: str, request: Request) -> Response:
    root = _root(request)
    if root is None or not name or name in (".", "..") or "/" in name or "\\" in name:
        return Response(status_code=404)
    try:
        folder = (root / "assets").resolve()
        path = (folder / name).resolve()
        found = path.parent == folder and path.is_file()
    except (ValueError, OSError):  # a NUL or another character the system cannot use in a path
        return Response(status_code=404)
    if not found:
        return Response(status_code=404)
    return _file(path, {"Access-Control-Allow-Origin": "*", "X-Content-Type-Options": "nosniff",
                        "Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/favicon.svg")
def favicon(request: Request) -> Response:
    root = _root(request)
    if root is None or not (root / "favicon.svg").is_file():
        return Response(status_code=404)
    return _file(root / "favicon.svg", {"X-Content-Type-Options": "nosniff"})


@router.get("/third-party-licences.json")
def licences(request: Request) -> Response:
    root = _root(request)
    if root is None or not (root / "third-party-licences.json").is_file():
        return Response(status_code=404)
    return _file(root / "third-party-licences.json", {"X-Content-Type-Options": "nosniff"})


@router.get("/approvals")
def approvals() -> RedirectResponse:
    """The old approvals page is the interface's Approvals page now (spec section 4)."""
    return RedirectResponse("/#/approvals", status_code=303)
